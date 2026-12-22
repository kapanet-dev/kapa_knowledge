# SPDX-License-Identifier: AGPL-3.0-only
"""Regression examples for docs/CLAIM-AMENDMENT.md."""

from copy import deepcopy
from dataclasses import replace
from datetime import date
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from claim_amendment import Amendment, ClaimLink, Review, merge_preview, preview


CHANGE = Amendment("law/5/1", "A", "B", date(2026, 1, 1))
LIMIT = ClaimLink(
    "C1:v3", "R1:v2", "law/5/1", "A", "counterevidence", "X", date(2026, 2, 1)
)


class PreviewTests(unittest.TestCase):
    def test_example_and_repeatability(self):
        support = replace(
            LIMIT,
            paragraph="law/5/2",
            role="support",
            relation_revision="R2:v1",
            condition="",
        )
        background = replace(
            LIMIT,
            claim_revision="C2:v1",
            role="background",
            relation_revision="R3:v1",
            condition="",
        )
        links = [
            support,
            LIMIT,
            background,
            replace(support, claim_revision="C2:v1", relation_revision="R4:v1"),
        ]
        original = links.copy()
        for _ in range(2):
            self.assertEqual(preview(CHANGE, links), (Review(LIMIT, CHANGE, None),))
            self.assertEqual(links, original)

    def test_exact_revision_and_duplicate_links(self):
        support = replace(LIMIT, role="support")
        links = [replace(LIMIT, source_revision="B"), support, support]
        self.assertEqual(preview(CHANGE, links), (Review(support, CHANGE, None),))

    def test_holds(self):
        pending = replace(LIMIT, uncertainty="transitional rule unresolved")
        citation = replace(LIMIT, role="unverified-citation", relation_revision="R5:v1")
        self.assertEqual(
            preview(CHANGE, [pending, citation]),
            (
                Review(pending, CHANGE, pending.uncertainty),
                Review(citation, CHANGE, "dependency unverified"),
            ),
        )

    def test_invalid_contracts(self):
        with self.assertRaises(ValueError):
            preview(replace(CHANGE, after="A"), [])
        with self.assertRaises(ValueError):
            preview(CHANGE, [replace(LIMIT, relation_revision=" ")])
        with self.assertRaises(ValueError):
            preview(CHANGE, [replace(LIMIT, role="unknown")])

    def test_validate_before_filtering_and_deduplication(self):
        for fields in ({"after": "A "}, {"before": None}, {"effective": "2026-01-01"}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                preview(replace(CHANGE, **fields), [])
        for fields in (
            {"role": "unknown"},
            {"condition": []},
            {"uncertainty": None},
            {"as_of": None},
            {"source_revision": " A"},
            {"claim_revision": 3},
        ):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                preview(CHANGE, [LIMIT, replace(LIMIT, paragraph="law/5/2", **fields)])

    def test_distinct_conditions_survive_replay(self):
        other = replace(LIMIT, condition="Y")
        links = (LIMIT, other, LIMIT)
        expected = (Review(LIMIT, CHANGE, None), Review(other, CHANGE, None))
        self.assertEqual(preview(CHANGE, iter(links * 2)), expected)

    def test_merge_replayed_preview_preserves_accepted_revisions(self):
        accepted = [
            replace(LIMIT),
            replace(LIMIT, condition="Y", uncertainty="pending"),
        ]
        change = replace(CHANGE)
        previous = Review(accepted[0], replace(change, after="C"), None)
        existing = [previous, previous]
        snapshot = deepcopy((accepted, change, existing))

        first = merge_preview(existing, preview(change, accepted))
        self.assertEqual(
            first,
            (
                previous,
                Review(accepted[0], change, None),
                Review(accepted[1], change, "pending"),
            ),
        )

        # Reconstruct the inputs as on a retry, with a different delivery order.
        retry = preview(replace(change), (replace(link) for link in reversed(accepted)))
        self.assertEqual(merge_preview(first, retry), first)
        self.assertEqual((accepted, change, existing), snapshot)
