#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Read-only snapshot check, also required when the tool suite is path-skipped."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from common import run_cli
from doc_snapshot import (
    document_snapshot as document_snapshot,
    repository_snapshot_difference,
)

ROOT = Path(__file__).resolve().parents[2]


def main(root=ROOT):
    difference = repository_snapshot_difference(root)
    if difference:
        print(difference)
        return 1
    print("Documentation snapshot matches.")
    return 0


if __name__ == "__main__":
    sys.exit(run_cli(main))
