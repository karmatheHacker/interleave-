"""Protect each plan independently of later append-only amendments."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import registration
import study


class Plans(TestCase):
    def test_exact_registered_prefixes_and_crlf(self):
        raw = Path("PREREG.md").read_bytes().replace(b"\r\n", b"\n")
        with TemporaryDirectory() as d:
            p = Path(d) / "protocol.md"
            p.write_bytes(raw.replace(b"\n", b"\r\n"))
            for rev, (_, digest) in registration.PLANS.items():
                self.assertEqual(registration.verify_plan(rev, p), digest)
            for changed in (
                raw[1:],
                raw + b"\n",
                raw[:-1],
                raw.replace(b"reply", b"replY", 1),
            ):
                p.write_bytes(changed)
                with self.assertRaises(ValueError):
                    registration.verify_plan("10132b7", p)

    def test_original_entrypoint_passes_registration_before_inventory(self):
        with patch.object(
            study, "inventory", side_effect=RuntimeError("stop before logs")
        ):
            with self.assertRaisesRegex(RuntimeError, "stop before logs"):
                study.main()
