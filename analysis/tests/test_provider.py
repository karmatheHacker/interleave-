"""Synthetic transport and accounting tests. Never contact OpenAI or read .env."""

import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import provider

MODEL = "gpt-4.1-mini-2025-04-14"
CONFIG = {
    "cap_usd": 40,
    "rates": {MODEL: {"input": 0.40, "cached": 0.10, "output": 1.60}},
}
ARGS = dict(model=MODEL, n=5, temperature=1, max_tokens=100)
SECRET = "synthetic-test-key"


def response():
    return {
        "choices": [
            {
                "index": i,
                "finish_reason": "stop",
                "message": {"content": json.dumps({"a": i})},
            }
            for i in range(5)
        ],
        "usage": {
            "prompt_tokens": 14,
            "completion_tokens": 32,
            "prompt_tokens_details": {"cached_tokens": 4},
            "total_tokens": 46,
        },
    }


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.env = self.path / ".env"
        self.enterContext(patch.object(provider, "DOTENV", self.env))
        self.enterContext(
            patch.dict(
                os.environ, {"OPENAI_API_KEY": SECRET, "INTERLEAVE_OFFLINE": "0"}
            )
        )
        self.https = self.enterContext(
            patch.object(provider.http.client, "HTTPSConnection")
        )
        self.conn = self.https.return_value
        self.reply = self.conn.getresponse.return_value
        self.reply.status = 200
        self.reply.read.return_value = json.dumps(response()).encode()
        self.api = provider.Provider(CONFIG, self.path)

    def test_offline_never_charges_a_cache_miss(self):
        with patch.dict(os.environ, {"INTERLEAVE_OFFLINE": "1"}):
            self.assertFalse(self.api.has_key)
            with self.assertRaisesRegex(RuntimeError, "complete local cache"):
                self.api.generate("absent", **ARGS)
        self.https.assert_not_called()
        self.assertEqual(self.api.reserved_usd, 0)

    def test_one_explicit_post_key_in_header_cache_offline_and_persistent_accounting(
        self,
    ):
        self.assertTrue(self.api.has_key)
        self.assertEqual(self.api.reserved_usd, 0)
        self.https.assert_not_called()
        texts = self.api.generate("hello", **ARGS)
        self.assertEqual(texts, [json.dumps({"a": i}) for i in range(5)])
        args, kwargs = self.conn.request.call_args
        self.assertEqual(args, ("POST", "/v1/chat/completions"))
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer " + SECRET)
        self.assertEqual(
            json.loads(kwargs["body"]),
            {
                "messages": [{"role": "user", "content": "hello"}],
                "model": MODEL,
                "response_format": {"type": "json_object"},
                "max_completion_tokens": 100,
                "store": False,
                "n": 5,
                "temperature": 1,
            },
        )
        os.environ.pop("OPENAI_API_KEY")
        offline = provider.Provider({**CONFIG, "cap_usd": 0}, self.path)
        self.assertFalse(offline.has_key)
        self.assertEqual(offline.generate("hello", **ARGS), texts)
        self.conn.request.assert_called_once()
        expected = (10 * 0.40 + 4 * 0.10 + 32 * 1.60) / 1_000_000
        self.assertEqual(offline.spent_usd, expected)
        self.assertEqual(self.api.reserved_usd, expected)
        for path in self.path.iterdir():
            contents = path.read_text()
            self.assertNotIn(SECRET, contents)
            for line in contents.splitlines():
                self.assertEqual(json.loads(line)["canary"], provider.CANARY)

    def test_only_uncached_settings_and_prompts_require_key(self):
        os.environ.pop("OPENAI_API_KEY")
        with self.assertRaisesRegex(RuntimeError, "KEY"):
            self.api.generate("hello", **ARGS)
        self.assertEqual(self.api.reserved_usd, 0)
        self.env.write_text(f'export OPENAI_API_KEY="{SECRET}" # sample\n')
        self.assertTrue(self.api.has_key)
        self.api.generate("hello", **ARGS)
        self.api.generate("hello", **{**ARGS, "temperature": 0.7})
        self.api.generate("other", **ARGS)
        self.assertEqual(self.conn.request.call_count, 3)

    def test_hard_ceiling_and_reservation_before_any_traffic(self):
        with self.assertRaises(ValueError):
            provider.Provider({**CONFIG, "cap_usd": 40.01}, self.path)
        with self.assertRaisesRegex(RuntimeError, "cap"):
            self.api.generate("x", **{**ARGS, "max_tokens": 20_000_000})
        with self.assertRaises(ValueError):
            self.api.generate("x", **{**ARGS, "model": "unpriced"})
        self.https.assert_not_called()

    def test_second_client_sees_durable_inflight_reservation(self):
        config = {**CONFIG, "cap_usd": 0.0015}
        other = provider.Provider(config, self.path)
        bound = ((128 + 2) * 0.40 + 5 * 132 * 1.60) / 1_000_000

        def during_request():
            self.assertEqual(other.spent_usd, 0)
            self.assertEqual(other.reserved_usd, bound)
            with self.assertRaisesRegex(RuntimeError, "cap"):
                other.generate("x", **ARGS)
            with self.assertRaisesRegex(RuntimeError, "unresolved"):
                other.generate("é", **ARGS)
            return json.dumps(response()).encode()

        self.reply.read.side_effect = during_request
        self.api.generate("é", **ARGS)
        self.assertEqual(other.reserved_usd, self.api.spent_usd)
        self.conn.request.assert_called_once()

    def test_timeout_and_missing_usage_never_release_unknown_charges(self):
        self.conn.request.side_effect = TimeoutError(SECRET)
        with self.assertRaises(RuntimeError) as caught:
            self.api.generate("x", **ARGS)
        self.assertNotIn(SECRET, str(caught.exception))
        self.conn.request.side_effect = None
        self.reply.read.return_value = b'{"choices":[]}'
        with self.assertRaisesRegex(RuntimeError, "usage"):
            self.api.generate("y", **ARGS)
        other = provider.Provider(CONFIG, self.path)
        self.assertEqual(other.spent_usd, 0)
        self.assertAlmostEqual(
            other.reserved_usd, 2 * (129 * 0.40 + 660 * 1.60) / 1_000_000, places=12
        )
        with self.assertRaisesRegex(RuntimeError, "unresolved"):
            other.generate("x", **ARGS)
        self.assertEqual(self.conn.request.call_count, 2)

    def test_invalid_choices_still_cost_money_and_total_tokens_are_conservative(
        self,
    ):
        data = response()
        data["usage"]["total_tokens"] = 54
        data["choices"][0]["finish_reason"] = "length"
        self.reply.read.return_value = json.dumps(data).encode()
        with self.assertRaises(RuntimeError):
            self.api.generate("too long", **ARGS)
        with self.assertRaises(RuntimeError):
            self.api.generate("too many", **{**ARGS, "n": 1})
        self.assertAlmostEqual(
            self.api.spent_usd,
            2 * (10 * 0.40 + 4 * 0.10 + 40 * 1.60) / 1_000_000,
            places=12,
        )
        self.assertEqual(self.api.spent_usd, self.api.reserved_usd)

    def test_explicit_client_rejections_are_retryable_at_zero_charge(self):
        self.reply.read.return_value = json.dumps({"error": SECRET}).encode()
        for code in (429, 400):
            self.reply.status = code
            with self.assertRaises(provider.RequestRejected) as caught:
                self.api.generate("x", **ARGS)
            self.assertEqual(caught.exception.status, code)
            self.assertEqual(self.api.reserved_usd, 0)
            self.assertEqual(self.api.spent_usd, 0)
        self.reply.status = 200
        self.reply.read.return_value = json.dumps(response()).encode()
        other = provider.Provider(CONFIG, self.path)
        other.generate("x", **ARGS)
        self.api.generate("x", **ARGS)
        self.assertEqual(self.conn.request.call_count, 3)
        self.assertEqual(len(list(self.path.glob("*.response.json"))), 3)
        for path in self.path.glob("*.response.json"):
            self.assertNotIn(SECRET, path.read_text())

    def test_server_error_is_ambiguous_and_never_retried(self):
        self.reply.status = 500
        self.reply.read.return_value = json.dumps({"error": SECRET}).encode()
        with self.assertRaisesRegex(RuntimeError, "500"):
            self.api.generate("x", **ARGS)
        with self.assertRaisesRegex(RuntimeError, "unresolved"):
            self.api.generate("x", **ARGS)
        self.conn.request.assert_called_once()
        self.assertGreater(self.api.reserved_usd, 0)
        self.assertEqual(self.api.spent_usd, 0)

    def test_concurrent_clients_cannot_reserve_more_than_the_cap(self):
        config = {**CONFIG, "cap_usd": 0.0023}
        self.conn.request.side_effect = TimeoutError()

        def attempt(i):
            api = provider.Provider(config, self.path)
            with self.assertRaises(RuntimeError) as caught:
                api.generate(str(i), **ARGS)
            return str(caught.exception)

        with ThreadPoolExecutor(max_workers=8) as pool:
            errors = list(pool.map(attempt, range(8)))
        self.assertEqual(sum("cap" in err for err in errors), 6)
        self.assertEqual(self.conn.request.call_count, 2)
        self.assertAlmostEqual(self.api.reserved_usd, 0.0022152, places=12)

    def test_overrun_halts_further_generations_even_after_restart(self):
        data = response()
        data["usage"]["total_tokens"] = 10000
        self.reply.read.return_value = json.dumps(data).encode()
        with self.assertRaisesRegex(RuntimeError, "exceeded reservation"):
            self.api.generate("x", **ARGS)
        other = provider.Provider(CONFIG, self.path)
        with self.assertRaisesRegex(RuntimeError, "overrun"):
            other.generate("new", **ARGS)
        self.conn.request.assert_called_once()
