"""Explicit OpenAI calls with a persistent, cache-directory-wide USD ceiling."""

import hashlib
import http.client
import json
import os
import re
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from threading import Lock

from source import CANARY

HOST = "api.openai.com"
DOTENV = Path(".env")
KEY = "OPENAI_API_KEY"
HARD_CAP = Decimal(40)
JOURNAL_LOCK = Lock()


def _key():
    if os.environ.get("INTERLEAVE_OFFLINE") == "1":
        return None
    if value := os.environ.get(KEY, "").strip():
        return value
    if DOTENV.is_file():
        for line in DOTENV.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.strip().removeprefix("export ").partition("=")
            if name.strip() == KEY:
                value = value.partition("#")[0].strip().strip("\"'")
                if value:
                    return value
    return None


def _request(body, key):
    # A single POST, no retries or redirects that could forward the key.
    conn = http.client.HTTPSConnection(HOST, timeout=120)
    try:
        conn.request(
            "POST",
            "/v1/chat/completions",
            body=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + key,
            },
        )
        response = conn.getresponse()
        return response.status, response.read()
    finally:
        conn.close()


def _cost(rates, inputs, outputs, cached=0):
    return (
        rates[0] * (inputs - cached) + rates[1] * outputs + rates[2] * cached
    ) / 1_000_000


def _usage(response):
    usage = response.get("usage")
    if not isinstance(usage, dict):
        return None
    prompt = usage.get("prompt_tokens")
    output = usage.get("completion_tokens")
    total = usage.get("total_tokens", 0)
    details = usage.get("prompt_tokens_details") or {}
    cached = details.get("cached_tokens", 0) if isinstance(details, dict) else None
    if any(type(t) is not int or t < 0 for t in (prompt, output, total, cached)):
        return None
    if not prompt or not output or cached > prompt:
        return None
    # The API reports one input and all n completions together.
    return prompt, max(output, total - prompt), cached


def _texts(response, n):
    choices = response.get("choices")
    if not isinstance(choices, list) or len(choices) != n:
        raise RuntimeError("OpenAI choice count mismatch")
    results = []
    for choice in choices:
        if choice.get("finish_reason") != "stop":
            raise RuntimeError("OpenAI completion truncated or blocked")
        message = choice["message"]
        text = message.get("content")
        if message.get("refusal") or not isinstance(text, str) or not text.strip():
            raise RuntimeError("OpenAI completion refused or empty")
        results.append(text)
    return results


class RequestRejected(RuntimeError):
    """An explicit API rejection with no generation or usage, safe to retry."""

    def __init__(self, status):
        self.status = status
        super().__init__(f"OpenAI HTTP {status} rejected before generation")


def _write(file, record):
    line = json.dumps({"canary": CANARY, **record}, allow_nan=False) + "\n"
    file.write(line.encode("utf-8"))
    file.flush()
    os.fsync(file.fileno())


def _lock(file):
    """The OS releases this exclusive lock when the handle closes, even on crash."""
    if os.name == "nt":
        import msvcrt

        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_LOCK, 1)
    else:
        import fcntl

        fcntl.flock(file, fcntl.LOCK_EX)


class Provider:
    """Share one directory across all runs. Preserve the ledger alongside the cache."""

    def __init__(self, config, directory=Path(".cache/replay")):
        self.directory = Path(directory)
        self.cap = Decimal(str(config.get("cap_usd", 40)))
        if not self.cap.is_finite() or not 0 <= self.cap <= HARD_CAP:
            raise ValueError("Replay cap must be between USD 0 and 40")
        self.rates = {}
        for model, rates in config["rates"].items():
            cached = rates.get("cached", rates.get("cached_input", 0.10))
            prices = tuple(
                Decimal(str(v)) for v in (rates["input"], rates["output"], cached)
            )
            if prices[2] > prices[0]:
                raise ValueError("Cached input rate exceeds input rate")
            if any(not price.is_finite() or price <= 0 for price in prices):
                raise ValueError("Prices must be positive USD per million tokens")
            self.rates[model] = prices
        self._offset = 0
        self._records = {}
        self._spent = self._reserved = Decimal(0)
        self._overrun = False

    @property
    def has_key(self):
        return bool(_key())

    def _apply(self, entry):
        key = entry["id"]
        previous = self._records.get(key)
        charge = Decimal(entry["usd"])
        if (
            not charge.is_finite()
            or charge < 0
            or (charge == 0) != (entry["state"] == "rejected")
        ):
            raise RuntimeError("Invalid replay ledger charge")
        if previous is None or previous["state"] == "rejected":
            if entry["state"] != "pending":
                raise RuntimeError("Missing replay reservation")
            self._reserved += charge
        else:
            if previous["state"] != "pending" or entry["state"] not in (
                "billed",
                "unknown",
                "rejected",
            ):
                raise RuntimeError("Invalid replay ledger transition")
            bound = Decimal(previous["usd"])
            if entry["state"] in ("billed", "rejected"):
                self._spent += charge
                self._reserved += charge - bound
                self._overrun |= charge > bound
            elif charge != bound:
                raise RuntimeError("Invalid unresolved replay reservation")
        self._records[key] = entry

    @contextmanager
    def _journal(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        with JOURNAL_LOCK, (self.directory / "ledger.jsonl").open("a+b") as file:
            _lock(file)
            size = os.fstat(file.fileno()).st_size
            if size < self._offset:
                raise RuntimeError("Replay ledger was truncated")
            if not size:
                if any(self.directory.glob("*.response.json")):
                    raise RuntimeError(
                        "Missing cost history for existing response cache"
                    )
                _write(file, {"state": "ledger-v1"})
            file.seek(self._offset)
            for line in file:
                entry = json.loads(line)
                if not line.endswith(b"\n") or entry.get("canary") != CANARY:
                    raise RuntimeError("Invalid replay ledger record")
                if self._offset:
                    self._apply(entry)
                elif entry.get("state") != "ledger-v1":
                    raise RuntimeError("Invalid replay ledger header")
                self._offset += len(line)
            yield file

    @property
    def spent_usd(self):
        """Cost confirmed from OpenAI usage."""
        with self._journal():
            return float(self._spent)

    @property
    def reserved_usd(self):
        """Confirmed cost plus every pending or ambiguous request at its full bound."""
        with self._journal():
            return float(self._reserved)

    def generate(self, prompt, *, model, n, temperature, max_tokens, schema=None):
        if model not in self.rates or not re.fullmatch(r"[A-Za-z0-9._-]+", model):
            raise ValueError("Unpriced or invalid OpenAI model")
        if any(type(i) is not int or i <= 0 for i in (n, max_tokens)):
            raise ValueError(
                "Candidate count and output limit must be positive integers"
            )
        if (
            not isinstance(prompt, str)
            or not prompt.strip()
            or not 0 <= temperature <= 2
        ):
            raise ValueError("Invalid prompt or temperature")
        body = json.dumps(
            {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "n": n,
                "temperature": float(temperature),
                "max_completion_tokens": max_tokens,
                "response_format": (
                    {"type": "json_object"}
                    if schema is None
                    else {"type": "json_schema", "json_schema": schema}
                ),
                "store": False,
            },
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
        digest = hashlib.sha256(model.encode() + b"\0" + body).hexdigest()
        rates = self.rates[model]
        extra = len(json.dumps(schema).encode("utf-8")) if schema else 0
        bound = _cost(
            rates, len(prompt.encode("utf-8")) + extra + 128, n * (max_tokens + 32)
        )
        with self._journal() as ledger:
            previous = self._records.get(digest)
            attempt = previous["attempt"] if previous else 1
            if previous and previous["state"] == "rejected":
                attempt += 1
                previous = None
            cache = self.directory / f"{digest}.{attempt}.response.json"
            if previous:
                if previous["state"] != "billed" or previous["error"]:
                    raise RuntimeError(
                        "Earlier OpenAI request failed or remains unresolved"
                    )
                cached = json.loads(cache.read_bytes())
                if cached.get("canary") != CANARY or cached.get("id") != digest:
                    raise RuntimeError("Invalid OpenAI response cache")
                return _texts(cached["response"], n)
            if cache.exists() or self._overrun:
                raise RuntimeError("Unreconciled OpenAI cache or cost overrun")
            if self._reserved + bound > self.cap:
                raise RuntimeError("OpenAI reservation would exceed USD cap")
            if os.environ.get("INTERLEAVE_OFFLINE") == "1":
                raise RuntimeError("Offline replay requires a complete local cache")
            secret = _key()
            if not secret:
                raise RuntimeError("Set OPENAI_API_KEY for uncached calls")
            _write(
                ledger,
                dict(
                    id=digest,
                    attempt=attempt,
                    state="pending",
                    model=model,
                    task=schema["name"] if schema else "baseline",
                    usd=str(bound),
                ),
            )

        # Never release an ambiguous charge. A crash leaves the durable pending
        # record in place, so the same request cannot be silently sent again.
        usage, error, status = None, None, None
        rejected = False
        try:
            status, raw = _request(body, secret)
            raw = raw.replace(secret.encode(), b"[redacted]")
            if status != 200:
                # Authentication errors can echo part of a credential.
                raw = re.sub(rb"\bsk-[a-zA-Z0-9_*-]{10,}", b"[redacted]", raw)
            try:
                response = json.loads(raw)
            except (ValueError, UnicodeError):
                response = raw.decode("utf-8", errors="replace")
            with cache.open("xb") as file:
                _write(
                    file, dict(id=digest, model=model, status=status, response=response)
                )
            if isinstance(response, dict):
                usage = _usage(response)
                rejected = (
                    status in (400, 401, 403, 404, 413, 422, 429)
                    and "error" in response
                    and not response.get("usage")
                    and not response.get("choices")
                )
            if status != 200:
                error = f"OpenAI HTTP {status}"
            elif usage is None:
                error = "Missing or inconsistent OpenAI usage metadata"
            else:
                results = _texts(response, n)
        except Exception as exc:
            # No server body, prompt, headers or exception text in the ledger.
            error = f"OpenAI request or response failed ({type(exc).__name__})"
        charge = Decimal(0) if rejected else _cost(rates, *usage) if usage else bound
        if charge > bound:
            error = "OpenAI usage exceeded reservation. Further calls disabled"
        with self._journal() as ledger:
            _write(
                ledger,
                dict(
                    id=digest,
                    attempt=attempt,
                    state="rejected" if rejected else "billed" if usage else "unknown",
                    usd=str(charge),
                    status=status,
                    error=error,
                    tokens=usage,
                ),
            )
        if rejected:
            raise RequestRejected(status)
        if error:
            raise RuntimeError(error)
        return results
