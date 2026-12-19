# SPDX-License-Identifier: AGPL-3.0-only
"""Integration tests for the repository's changelog-fragment CLI."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


TOOL = Path(__file__).with_name("changelog_fragments.py").resolve()


class ChangelogFragmentsTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(
            self.enterContext(
                tempfile.TemporaryDirectory(dir=os.environ.get("KK_TEST_TMP"))
            )
        )
        self.env = {
            name: value
            for name, value in os.environ.items()
            if name.upper() not in {"LAW_OC", "LAW_OC_FILE"}
            and not name.upper().startswith("GIT_")
        }
        self.git("init", "--quiet")
        self.changes = self.root / "changes"
        self.changes.mkdir()
        self.changelog = self.root / "CHANGELOG.md"

    def git(self, *args, input=None):
        return subprocess.run(
            ["git", "-c", "core.fsmonitor=false", *args],
            cwd=self.root,
            env=self.env,
            input=input,
            capture_output=True,
            check=True,
            timeout=10,
        ).stdout.strip()

    def run_tool(self, *args, **environment):
        return subprocess.run(
            [sys.executable, "-I", "-B", str(TOOL), *args],
            cwd=self.root,
            capture_output=True,
            timeout=10,
            env={**self.env, "KK_ROOT": str(self.root), **environment},
        )

    def test_check_rejects_invalid_names_and_content(self):
        errors = {
            "-bad.md": b"- Invalid first character\n",
            "Capital.md": b"- Invalid case\n",
            "a" * 81 + ".md": b"- Name too long\n",
            "bad.txt": b"- Wrong extension\n",
            "empty.md": b"",
            "blank-bullet.md": b"-  \n",
            "blank-line.md": b"- First\n\n- Second\n",
            "crlf.md": b"- Wrong line ending\r\n",
            "indent.md": b"- First\n one space\n",
            "orphan.md": b"  No preceding bullet\n- A bullet\n",
            "prose.md": b"- First\nNot a continuation\n",
            "utf8.md": b"- \xff\n",
        }
        for name, data in errors.items():
            (self.changes / name).write_bytes(data)
        (self.changes / "dir.md").mkdir()
        result = self.run_tool("--check")
        self.assertEqual(result.returncode, 1, result.stderr)
        for name in [*errors, "dir.md"]:
            self.assertIn(f"changes/{name}:".encode(), result.stderr)
        self.assertIn(b"not valid UTF-8", result.stderr)
        self.assertIn(b"use LF line endings", result.stderr)

    def test_preview_orders_files_and_ignores_readme(self):
        (self.changes / "README.md").write_bytes(b"# Ignored\r\n")
        (self.changes / "z-last.md").write_bytes("- 마지막".encode("utf-8"))
        (self.changes / ("0" + "a" * 79 + ".md")).write_bytes(
            b"- First\n  Continued\n- Second\n"
        )
        check = self.run_tool("--check")
        self.assertEqual(check.returncode, 0, check.stderr)
        preview = self.run_tool("--preview")
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertEqual(
            preview.stdout, "- First\n  Continued\n- Second\n- 마지막\n".encode("utf-8")
        )
        self.assertEqual(len(list(self.changes.iterdir())), 3)
        self.assertFalse(self.changelog.exists())

    def test_cli_redacts_preview_content_and_check_filenames(self):
        synthetic = "fragment-fixture-value"
        (self.changes / "one.md").write_text(f"- {synthetic}", encoding="utf-8")
        preview = self.run_tool("--preview", LAW_OC=synthetic)
        self.assertEqual(
            (preview.returncode, preview.stdout, preview.stderr),
            (0, b"[redacted]", b""),
        )
        (self.changes / f"{synthetic}.md").write_bytes(b"invalid")
        check = self.run_tool("--check", LAW_OC=synthetic)
        self.assertEqual(
            (check.returncode, check.stdout, check.stderr), (1, b"", b"[redacted]")
        )

    def test_collect_appends_to_list_preserving_bytes_and_removes_only_fragments(self):
        before = (
            "# 변경 기록\r\n\r\n## [Unreleased]\r\n\r\n- 기존  \r\n  계속\r\n".encode()
        )
        after = b"\r\n[link]: /somewhere\r\n\r\n## [0.1.0]\n\n- Older release"
        self.changelog.write_bytes(before + after)
        (self.changes / "z-last.md").write_bytes(b"- Last\n")
        (self.changes / "a-first.md").write_bytes(b"- First\n  Detail\n- Second\n")
        readme = self.changes / "README.md"
        readme.write_bytes(b"# Instructions\n")

        collected = self.run_tool("--collect")
        self.assertEqual(collected.returncode, 0, collected.stderr)
        self.assertIn(b"Collected 2", collected.stdout)
        expected = before + b"- First\r\n  Detail\r\n- Second\r\n- Last\r\n" + after
        self.assertEqual(self.changelog.read_bytes(), expected)
        self.assertEqual(list(self.changes.iterdir()), [readme])
        self.assertEqual(readme.read_bytes(), b"# Instructions\n")

        timestamp = self.changelog.stat().st_mtime_ns
        repeated = self.run_tool("--collect")
        self.assertEqual(repeated.returncode, 0, repeated.stderr)
        self.assertEqual(self.changelog.read_bytes(), expected)
        self.assertEqual(self.changelog.stat().st_mtime_ns, timestamp)

    def test_collect_inserts_below_empty_unreleased_and_ignores_fenced_heading(self):
        before = b"# Changelog\n\n## [Unreleased]\n\n"
        after = b"## [0.1.0]\n\n```markdown\n## [Unreleased]\n```\n"
        self.changelog.write_bytes(before + after)
        (self.changes / "one.md").write_bytes(b"- New")
        result = self.run_tool("--collect")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.changelog.read_bytes(), before + b"- New\n\n" + after)

    def test_collect_keeps_indented_heading_in_existing_bullet(self):
        before = b"## [Unreleased]\n\n- Existing\n\n  ## [Unreleased]\n  Continued\n- Another\n"
        # The same indent is top-level once the list ends at trailing prose.
        after = b"\nTrailing prose.\n\n  ## [0.1.0]\n\n- Released\n"
        self.changelog.write_bytes(before + after)
        (self.changes / "one.md").write_bytes(b"- New\n")
        result = self.run_tool("--collect")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.changelog.read_bytes(), before + b"- New\n" + after)

    def test_collect_preserves_list_fences_and_recognizes_later_headings(self):
        fragment = self.changes / "one.md"
        for item in (
            b"- Example ```markdown\n  ## Not a release\n  ````\n",
            b"- ```markdown\n  ## Not a release\n  ```\n",
            b"10. Example ~~~~markdown\n    ~~~\n    ## Not a release\n    ~~~~\n",
            b"- Example ```markdown\n  ## Not a release\n",
            b"- Inline ```code``` still belongs to the list\n",
        ):
            with self.subTest(item=item):
                before = b"## [Unreleased]\n\n" + item + b"- Existing\n"
                after = b"\n## [0.1.0]\n\n- Released\n"
                self.changelog.write_bytes(before + after)
                fragment.write_bytes(b"- New\n")
                result = self.run_tool("--collect")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(
                    self.changelog.read_bytes(), before + b"- New\n" + after
                )

    def test_collect_rejects_tracked_links_before_touching_changelog_or_fragments(self):
        original = b"## [Unreleased]\n\n- Existing\n"
        self.changelog.write_bytes(original)
        fragment = self.changes / "one.md"
        fragment.write_bytes(b"- New\n")
        oid = self.git("hash-object", "-w", "--stdin", input=b"fixture-only").decode(
            "ascii"
        )
        # Use index metadata so the test does not need symlink privileges or a submodule checkout.
        for mode, kind in [("120000", "symlinks"), ("160000", "gitlinks")]:
            with self.subTest(mode=mode):
                self.git(
                    "update-index", "--add", "--cacheinfo", f"{mode},{oid},elsewhere"
                )
                result = self.run_tool("--collect")
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(f"tracked {kind} are not allowed".encode(), result.stderr)
                self.assertEqual(self.changelog.read_bytes(), original)
                self.assertEqual(list(self.changes.iterdir()), [fragment])
                self.assertEqual(fragment.read_bytes(), b"- New\n")

    def test_collect_separates_unterminated_existing_bullet(self):
        original = b"## [Unreleased]\n\n- Existing"
        self.changelog.write_bytes(original)
        (self.changes / "one.md").write_bytes(b"- New\n")
        result = self.run_tool("--collect")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.changelog.read_bytes(), original + b"\n- New\n")

    def test_collect_rejects_missing_or_duplicate_heading_without_changes(self):
        fragment = self.changes / "good.md"
        fragment.write_bytes(b"- New\n")
        for original in [b"## Unreleased\n", b"## [Unreleased]\n\n## [Unreleased]\n"]:
            with self.subTest(original=original):
                self.changelog.write_bytes(original)
                result = self.run_tool("--collect")
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(b"expected exactly one", result.stderr)
                self.assertEqual(self.changelog.read_bytes(), original)
                self.assertEqual(fragment.read_bytes(), b"- New\n")

    def test_collect_rejects_invalid_fragments_without_changes(self):
        original = b"## [Unreleased]\n"
        self.changelog.write_bytes(original)
        (self.changes / "bad.md").write_bytes(b"Not a bullet\n")
        (self.changes / "good.md").write_bytes(b"- New\n")
        result = self.run_tool("--collect")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn(b"changes/bad.md:", result.stderr)
        self.assertEqual(self.changelog.read_bytes(), original)
        self.assertEqual(
            sorted(path.name for path in self.changes.iterdir()), ["bad.md", "good.md"]
        )


if __name__ == "__main__":
    unittest.main()
