# SPDX-License-Identifier: AGPL-3.0-only
"""Exact collection evidence only. Never merge archived keys into the live index."""

import re
from common import readjson, sha

LEDGER_SHA256 = "b9ee76fbd331bbf17bf14aa4424bc5812b68a855c00cdb32360c263de7b00bf3"


def load_history(root, read):
    folder = root / "catalogs/history"
    raw = read(folder / "collections.json")
    if sha(raw) != LEDGER_SHA256:
        raise ValueError("collection ledger digest mismatch")
    candidates, discovery = {}, {}
    for item in readjson(raw.decode("utf8")):
        digest = item["index_sha256"]
        if not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("invalid archive digest")
        data = read(folder / (digest + ".json"))
        if sha(data) != digest:
            raise ValueError("historical index digest mismatch")
        article = item["article"]
        if article not in readjson(data.decode("utf8"))["articles"]:
            raise ValueError("historical article missing")
        for path, expected in item["candidates"].items():
            if sha(read(root / path)) != expected:
                raise ValueError("collection candidate digest mismatch")
            candidates.setdefault(path, set()).add(article)
        for doc, records in item["found_via"].items():
            if not any(row.get("article") == article for row in records):
                raise ValueError("historical discovery article missing")
            if doc in discovery and discovery[doc][0] != records:
                raise ValueError("conflicting discovery evidence")
            discovery.setdefault(doc, (records, set()))[1].add(article)
    return candidates, discovery
