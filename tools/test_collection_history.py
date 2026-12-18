# SPDX-License-Identifier: AGPL-3.0-only
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collection_history as history
from common import ROOT, sha


class CollectionHistoryTests(unittest.TestCase):
    def setUp(self):
        self.ledger = ROOT / "catalogs/history/collections.json"
        self.item = json.loads(self.ledger.read_bytes())[0]
        self.index = self.ledger.parent / (self.item["index_sha256"] + ".json")

    def test_evidence_is_scoped(self):
        files, docs = history.load_history(ROOT, Path.read_bytes)
        self.assertEqual(set(files), set(self.item["candidates"]))
        self.assertEqual(set(docs), set(self.item["found_via"]))
        self.assertNotIn(
            self.item["article"],
            json.loads((ROOT / "vendor/kapa_skills/docs/law-index.json").read_bytes())[
                "articles"
            ],
        )

    def test_tampering(self):
        for target in [
            self.ledger,
            self.index,
            ROOT / next(iter(self.item["candidates"])),
        ]:
            with (
                self.subTest(target=target),
                self.assertRaisesRegex(ValueError, "digest mismatch"),
            ):
                history.load_history(
                    ROOT, lambda p: p.read_bytes() + (b" " if p == target else b"")
                )

    def test_existing_version_wrong_article(self):
        self.item["article"] = self.item["article"].split("#")[0] + "#a999999"
        data = json.dumps([self.item]).encode()
        with (
            patch.object(history, "LEDGER_SHA256", sha(data)),
            self.assertRaisesRegex(ValueError, "historical article missing"),
        ):
            history.load_history(
                ROOT, lambda p: data if p == self.ledger else p.read_bytes()
            )

    def test_current_citation_and_discovery_substitution_rejected(self):
        import validate

        original = Path.read_bytes
        old = self.item["article"]
        current = "law/009295@286797#a70"
        case = next((ROOT / "cases").rglob("2008두22129.md"))
        issue = ROOT / "issues/unpaid-land/README.md"

        def altered(path):
            data = original(path)
            if path == case:
                return data.replace(old.encode(), current.encode())
            if path == issue:
                return data.replace(current.encode(), old.encode())
            return data

        with patch.object(Path, "read_bytes", altered):
            errors, _, _ = validate.validate(ROOT)
        self.assertTrue(
            any("historical discovery evidence changed" in e for e in errors), errors
        )
        self.assertTrue(
            any("색인/판본에 참조 없음 " + old in e for e in errors), errors
        )
