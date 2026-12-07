# SPDX-License-Identifier: AGPL-3.0-only
"""Validate, preview, or collect Markdown changelog fragments for this checkout."""

import argparse
from collections.abc import Iterator
import os
from pathlib import Path
import re
import stat
import sys
from tempfile import mkstemp


FRAGMENT_NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,79}\.md")
UNRELEASED = b"## [Unreleased]"
SECTION_HEADING = re.compile(rb" {0,3}#{1,2}(?:[ \t]|$)")
LIST_ITEM = re.compile(rb"(?:[-*+]|[0-9]{1,9}[.)])[ \t]+\S")
FENCE = re.compile(rb" {0,3}(`{3,}|~{3,})(.*)")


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
        raise ValueError(f"line {number}: expected a nonempty '- ' bullet or indented continuation")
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
                raise ValueError("expected <slug>.md (1–80 lowercase letters, digits, '.', '_' or '-')")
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
    """Yield physical lines outside fenced code blocks, without line endings."""
    fence = b""
    for index, raw in enumerate(lines):
        line = raw.rstrip(b"\r\n")
        match = FENCE.fullmatch(line)
        if fence:
            if match and match[1].startswith(fence) and not match[2].strip():
                fence = b""
        elif match:
            fence = match[1]
        else:
            yield index, line


def insert_bullets(changelog: bytes, bullets: bytes) -> bytes:
    lines = changelog.splitlines(keepends=True)
    visible = list(markdown_lines(lines))
    headings = [index for index, line in visible if line == UNRELEASED]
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
        if LIST_ITEM.match(line):
            last_item = index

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
        index = last_item + 1
        # Keep indented continuations (including paragraphs after a blank line)
        # with their bullet; do not move past trailing prose or reference links.
        for position in range(index, end):
            line = lines[position]
            if not line.strip():
                continue
            if not line.startswith((b"  ", b"\t")):
                break
            index = position + 1
        separator = b""

    before = b"".join(lines[:index])
    after = b"".join(lines[index:])
    if not before.endswith(b"\n"):
        separator = newline + separator
    trailing = newline if after and lines[index].strip() else b""
    return before + separator + bullets.replace(b"\n", newline) + trailing + after


def replace_changelog(path: Path, data: bytes, mode: int) -> None:
    # Do not truncate the original or remove fragments if writing fails.
    fd, name = mkstemp(dir=path.parent, prefix=".changelog-")
    temporary = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        temporary.chmod(stat.S_IMODE(mode))
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    command = parser.add_mutually_exclusive_group(required=True)
    command.add_argument("--check", action="store_true", help="validate fragments")
    command.add_argument("--preview", action="store_true", help="print the assembled bullets")
    command.add_argument("--collect", action="store_true", help="append bullets to Unreleased and remove fragments")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]

    try:
        fragments, errors = read_fragments(root / "changes")
        if errors:
            print("\n".join(errors), file=sys.stderr)
            return 1
        if args.check:
            return 0
        bullets = "".join(text.removesuffix("\n") + "\n" for _, text in fragments).encode("utf-8")
        if args.preview:
            sys.stdout.buffer.write(bullets)
            return 0

        path = root / "CHANGELOG.md"
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or is_link(info):
            raise ValueError("CHANGELOG.md: expected a regular file, not a link")
        updated = insert_bullets(path.read_bytes(), bullets)
        if not fragments:
            print("No changelog fragments to collect.")
            return 0
        replace_changelog(path, updated, info.st_mode)
        for fragment, _ in fragments:
            fragment.unlink()
        print(f"Collected {len(fragments)} changelog fragment(s) into Unreleased.")
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
