"""Verify each immutable plan at its exact Git byte boundary, normalizing CRLF."""

from hashlib import sha256
from pathlib import Path

# bytes and SHA-256 of PREREG.md from each preregistration commit
PLANS = {
    "10132b7": (
        13232,
        "2faebcb6f194bc70738d9974bc536929e3080c42d09267c2a04c8c4171a9b2cc",
    ),
    "b19d463": (
        19940,
        "00cfca8b2ff3d8eb32e0cfc7cd87be10de2ef8e92ba42dcb2bc6b7aed2c811d0",
    ),
    "e132a92": (
        21243,
        "eb0cf71a93ca0df691f3cde996db53d321c700128f21ebc8c4a8b73de42e2f46",
    ),
    "f6f1a76": (
        25448,
        "1d90b2b3d395934af9ffd302a236341ced267c51c38db537c2069d7654a5b2f2",
    ),
    "6f99892": (
        26461,
        "a496fca0e10e9a59d14f520766b78f95793993e92df35cd8bc75eadf001ae622",
    ),
    "319b9a6": (
        28256,
        "ca373109661af212ee9f99ea28e35d69b9ebc219fb4de43e498fb553ee8027fd",
    ),
    "df22324": (
        31997,
        "300c5bef6e064adda95be8af88cd526c1b94ea4561122aba79adedad8499923c",
    ),
}


def verify_plan(revision, path=Path("PREREG.md")):
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    for commit, (size, expected) in PLANS.items():
        if sha256(raw[:size]).hexdigest() != expected:
            raise ValueError(f"Registration differs from {commit}")
    if len(raw) != list(PLANS.values())[-1][0]:
        raise ValueError(
            "Unregistered amendment. Record the new commit before analysis."
        )
    return PLANS[revision[:7]][1]
