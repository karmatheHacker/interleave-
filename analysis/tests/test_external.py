"""Constructed local Parquet fixtures only. No public records or network access."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import polars as pl

import external
from source import CANARY


SCHEMA = {
    "pull_request": pl.Struct(
        {"number": pl.Int64, "repository": pl.Struct({"full_name": pl.String})}
    ),
    "event_index": pl.Int64,
    "event": pl.String,
    "created_at": pl.Datetime("us", "UTC"),
    "actor": pl.Struct({"type": pl.String, "login": pl.String}),
    "message": pl.String,
}


def event(
    i,
    t,
    kind="committed",
    repo="Private/Repo",
    number=1,
    login="private-person",
    account="User",
):
    return dict(
        pull_request={"repository": {"full_name": repo}, "number": number},
        event_index=i,
        event=kind,
        created_at=None
        if t is None
        else datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=t),
        actor={"type": account, "login": login} if account else None,
        message="private-message",
    )


class ExternalStudy(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def shards(self, *frames):
        paths = []
        for n, rows in enumerate(frames):
            path = self.root / f"fixture{n}.parquet"
            pl.DataFrame(rows, schema=SCHEMA).write_parquet(path)
            paths.append(path)
        return paths

    def test_strict_boundaries_missing_actors_and_ties(self):
        records = [
            event(0, 12),
            event(1, 0),
            event(2, 3),
            event(3, 3),
            event(4, 9),
            event(5, 0, "commented"),
            event(6, 3, "reviewed"),
            event(7, 12, "reviewed"),
            event(8, 1, "commented", account=None),
            event(9, 1, "reviewed", login=None),
            event(10, 1, "reviewed", login="thing[bot]"),
            event(11, 1, "commented", account="Bot"),
            event(12, 1, "commented", login=""),
            event(13, 1, "assigned"),
            event(14, 5, "commented"),
            event(15, 6, "reviewed"),
            event(16, 10, "reviewed"),
        ]
        paths = self.shards(records)
        with patch.object(external, "evaluate", wraps=external.evaluate) as ev:
            report = external._analyze(paths, 4)
        sid, y, scores = ev.call_args.args
        self.assertEqual(sid.tolist(), [0, 0, 0, 0])
        self.assertEqual(y.tolist(), [False, False, True, True])
        self.assertEqual(scores["gap"].tolist(), [3, 0, 6, 3])
        self.assertEqual(report["counts"]["zero_duration_gaps"], 1)
        self.assertEqual(report["measurement"]["status"], "insufficient support")
        self.assertIsNone(report["measurement"]["point"]["gap_auroc"])
        self.assertIn("NA", external.markdown(report))

    def test_lowercase_transfer_excludes_previously_ranked_repos(self):
        paths = self.shards(
            [
                event(i, i, kind, repo=f"r{j}", account="user")
                for j in range(4)
                for i, kind in enumerate(("committed", "reviewed", "committed"))
            ]
        )
        with patch.object(external, "TARGET", 2):
            before = external._analyze(paths, 7)
            after = external._analyze(paths, 19, 7)
            events = external._projection(paths)
            first, _ = external._select(events, 7)
            later, _ = external._select(events, 19, 7)
        self.assertFalse(set(first["repo"]) & set(later["repo"]))
        self.assertEqual(before["measurement"]["positives"], 0)
        self.assertEqual(after["measurement"]["positives"], 2)
        self.assertEqual(after["counts"]["excluded_repositories"], 2)

    def test_deduplication_across_shards_and_invalid_events(self):
        paths = self.shards(
            [
                event(1, 0),
                event(2, None),
                event(3, 2, "commented"),
                event(4, 1, "assigned"),
                event(None, 4),
                event(6, 6, repo=None),
                event(7, 7, number=None),
            ],
            [
                event(1, 10),
                event(2, 3),
                event(3, 4),
                event(4, 4),
                event(5, 5, repo="Other/Repo"),
            ],
        )
        report = external._analyze(paths, 6)
        counts = report["counts"]
        self.assertEqual(counts["events"], 12)
        self.assertEqual(counts["invalid_events"], 4)
        self.assertEqual(counts["duplicate_events"], 3)
        self.assertEqual(counts["eligible_prs"], 1)
        self.assertEqual(counts["committed"], 2)
        self.assertEqual(report["measurement"]["positives"], 1)

    def test_sha256_ranking_and_global_cap_ignore_comments(self):
        prs = [(r, i) for r in ("A/R", "a/R", "C/S", "D/S") for i in (1, 2, 3)]
        seed = 184
        ranked = sorted(
            prs, key=lambda p: sha256(f"{seed}|{p[0]}|{p[1]}".encode()).digest()
        )
        best = {}
        for repo, number in ranked:
            best.setdefault(repo, number)
        expected = list(best.items())[:3]
        records = [event(i, i * 10, repo=r, number=n) for r, n in prs for i in range(2)]
        with patch.object(external, "TARGET", 3):
            for extras in (
                [],
                [event(8, 5, "commented", repo=r, number=n) for r, n in prs],
            ):
                paths = self.shards(records[::2], records[1::2] + extras)
                selected, counts = external._select(external._projection(paths), seed)
                self.assertEqual(selected.select("repo", "number").rows(), expected)
                self.assertEqual(counts["eligible_repositories"], 4)

    def test_empty_support_and_private_output(self):
        report = external._analyze(self.shards([event(1, 2)]), 42)
        self.assertEqual(report["measurement"]["sessions"], 0)
        self.assertEqual(report["canary"], CANARY)
        encoded = json.dumps(report, allow_nan=False) + external.markdown(report)
        self.assertNotIn("private", encoded.lower())
        self.assertIn(external.REVISION, encoded)

    def test_whole_pr_intervals(self):
        rows = []
        for i in range(36):
            rows.extend(
                event(j, t, k, repo=f"private/{i}")
                for j, (t, k) in enumerate(
                    [
                        (0, "committed"),
                        (1, "committed"),
                        (3, "commented"),
                        (5, "committed"),
                        (6, "reviewed"),
                        (9, "committed"),
                    ]
                )
            )
        report = external._analyze(self.shards(rows), 51)
        m = report["measurement"]
        self.assertEqual((m["sessions"], m["positives"], m["gaps"]), (36, 72, 108))
        self.assertEqual(m["point"]["gap_auroc"], 1.0)
        self.assertEqual(m["ci95"]["gap_auroc"]["valid"], 1000)
        self.assertNotIn("private", json.dumps(report, allow_nan=False).lower())
