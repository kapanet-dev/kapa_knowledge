# SPDX-License-Identifier: AGPL-3.0-only
"""Validate, preview, or collect Markdown changelog fragments for this checkout."""

import argparse
from collections.abc import Iterator
import os
from pathlib import Path
import re
import stat
import sys

# This copy is adapted for kapa_knowledge's checked staging and CLI redaction helpers.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, check_tracked_links, run_cli, safe_write_bytes, staged_files


FRAGMENT_NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,79}\.md")
UNRELEASED = b"## [Unreleased]"
SECTION_HEADING = re.compile(rb" {0,3}##(?: |$)")
LIST_ITEM = re.compile(rb" {0,3}(?:[-*+]|[0-9]{1,9}[.)]) {1,4}(?=\S)")
FENCE = re.compile(rb" {0,3}(`{3,}|~{3,})(.*)")
ITEM_FENCE = re.compile(rb"(?:^| +)(`{3,}|~{3,})(.*)")


def is_link(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def validate_fragment(data: bytes) -> str:
    if not data:
        raise ValueError("empty fragment")
    if b"\r" in data:
        raise ValueError("use LF line endings (not CRLF or CR)")
    text = data.decode("utf-8")
    for number, line in enumerate(text.removesuffix("\n").split("\n"), 1):
        if line.startswith("- ") and line[2:].strip():
            continue
        if number > 1 and line.startswith("  ") and line.strip():
            continue
        raise ValueError(
            f"line {number}: expected a nonempty '- ' bullet or indented continuation"
        )
    return text


def read_fragments(directory: Path) -> tuple[list[tuple[Path, str]], list[str]]:
    try:
        info = directory.lstat()
    except FileNotFoundError:
        return [], []
    if not stat.S_ISDIR(info.st_mode) or is_link(info):
        raise ValueError("changes/: expected a directory, not a link")

    fragments = []
    errors = []
    for path in sorted(directory.iterdir(), key=lambda path: path.name):
        if path.name == "README.md":
            continue
        try:
            if not FRAGMENT_NAME.fullmatch(path.name):
                raise ValueError(
                    "expected <slug>.md (1–80 lowercase letters, digits, '.', '_' or '-')"
                )
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or is_link(info):
                raise ValueError("expected a regular file, not a link")
            fragments.append((path, validate_fragment(path.read_bytes())))
        except UnicodeDecodeError:
            errors.append(f"changes/{path.name}: not valid UTF-8")
        except (OSError, ValueError) as error:
            errors.append(f"changes/{path.name}: {error}")
    return fragments, errors


def markdown_lines(lines: list[bytes]) -> Iterator[tuple[int, bytes]]:
    """Yield top-level lines outside fences, with tabs expanded for indentation."""
    fence = b""
    fence_indent = 0
    item_indent = 0
    for index, raw in enumerate(lines):
        line = raw.rstrip(b"\r\n").expandtabs(4)
        if not line.strip():
            continue  # Blank lines do not end a list item or fence.
        indent = len(line) - len(line.lstrip(b" "))
        if fence and indent >= fence_indent:
            match = FENCE.fullmatch(line[fence_indent:])
            if match and match[1].startswith(fence) and not match[2].strip():
                fence = b""
            continue
        fence = b""  # A dedent can end a list-contained fence implicitly.

        if item_indent and indent >= item_indent:
            match = FENCE.fullmatch(line[item_indent:])
        else:
            item_indent = 0
            item = LIST_ITEM.match(line)
            if item:
                item_indent = item.end()
                # Yield the item even when its first line opens a fence, so
                # insertion stays after the item and its continuation lines.
                yield index, line
                match = ITEM_FENCE.search(line[item_indent:])
            else:
                match = FENCE.fullmatch(line)
                if not match:
                    yield index, line
        # A backtick in a backtick fence's info string instead indicates inline
        # code (e.g. '- Use ```code```'), not a fence that hides later lines.
        if match and (match[1].startswith(b"~") or b"`" not in match[2]):
            fence = match[1]
            fence_indent = item_indent


def insert_bullets(changelog: bytes, bullets: bytes) -> bytes:
    lines = changelog.splitlines(keepends=True)
    visible = list(markdown_lines(lines))
    headings = [
        index
        for index, line in visible
        if line.lstrip(b" ") == UNRELEASED and not line.startswith(b"    ")
    ]
    if len(headings) != 1:
        raise ValueError("CHANGELOG.md: expected exactly one '## [Unreleased]' heading")
    if not bullets:
        return changelog

    heading = headings[0]
    end = len(lines)
    last_item = None
    for index, line in visible:
        if index <= heading:
            continue
        if SECTION_HEADING.match(line):
            end = index
            break
        if item := LIST_ITEM.match(line):
            last_item = (index, item.end())

    newline = b"\r\n" if lines[heading].endswith(b"\r\n") else b"\n"
    if last_item is None:
        index = heading + 1
        # Reuse a blank line below the heading, if there is one.
        if index < end and not lines[index].strip() and lines[index].endswith(b"\n"):
            index += 1
            separator = b""
        else:
            separator = newline
    else:
        item_index, item_indent = last_item
        index = item_index + 1
        # Keep indented continuations (including paragraphs after a blank line)
        # with their bullet; do not move past trailing prose or reference links.
        for position in range(index, end):
            line = lines[position].expandtabs(4)
            if not line.strip():
                continue
            if not line.startswith(b" " * item_indent):
                break
            index = position + 1
        separator = b""

    before = b"".join(lines[:index])
    after = b"".join(lines[index:])
    if not before.endswith(b"\n"):
        separator = newline + separator
    trailing = newline if after and lines[index].strip() else b""
    return before + separator + bullets.replace(b"\n", newline) + trailing + after


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_mutually_exclusive_group(required=True)
    command.add_argument("--check", action="store_true", help="validate fragments")
    command.add_argument(
        "--preview", action="store_true", help="print the assembled bullets"
    )
    command.add_argument(
        "--collect",
        action="store_true",
        help="append bullets to Unreleased and remove fragments",
    )
    args = parser.parse_args()

    try:
        if args.collect:
            check_tracked_links(ROOT)
        fragments, errors = read_fragments(ROOT / "changes")
        if errors:
            print("\n".join(errors), file=sys.stderr)
            return 1
        if args.check:
            return 0
        bullets = "".join(text.removesuffix("\n") + "\n" for _, text in fragments)
        if args.preview:
            print(bullets, end="")
            return 0

        path = ROOT / "CHANGELOG.md"
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or is_link(info):
            raise ValueError("CHANGELOG.md: expected a regular file, not a link")
        updated = insert_bullets(path.read_bytes(), bullets.encode("utf-8"))
        if not fragments:
            print("No changelog fragments to collect.")
            return 0
        with staged_files(
            [path], remove=[p for p, _ in fragments], preserve_mode=True
        ) as staged:
            safe_write_bytes(staged[path], updated)
        print(f"Collected {len(fragments)} changelog fragment(s) into Unreleased.")
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(newline="\n")  # Keep --preview UTF-8/LF on Windows, too.
    sys.exit(run_cli(main))
