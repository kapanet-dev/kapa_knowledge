# SPDX-License-Identifier: AGPL-3.0-only
"""Keep secret-free checks separate from the credential-bearing job."""

from pathlib import Path
import re
import unittest

WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml"


class WorkflowTests(unittest.TestCase):
    def test_secret_is_first_repository_run_and_scoped_to_one_step(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        offline, credential = text.split("\n  credential-scan:\n", 1)
        self.assertNotIn("secrets.", offline)
        self.assertNotIn("--require", offline)
        commands = re.findall(r"^\s+run: (.+)$", credential, re.MULTILINE)
        self.assertEqual(
            commands,
            [
                "|",
                "|",
                'python -I -B "$TRUSTED_SCANNER/secret_scan.py" --require --worktree',
            ],
        )
        self.assertEqual(text.count("${{ secrets.LAW_OC }}"), 1)
        self.assertEqual(text.count("LAW_OC:"), 1)
        self.assertIn(
            "      - name: Scan actual LAW_OC value\n"
            "        if: env.RUN_TRUSTED_SCAN == 'true' && steps.scanner.outcome == 'success'\n"
            "        env:\n          TRUSTED_SCANNER: ${{ steps.scanner.outputs.directory }}\n"
            "          LAW_OC: ${{ secrets.LAW_OC }}\n"
            '        run: python -I -B "$TRUSTED_SCANNER/secret_scan.py" --require --worktree',
            credential,
        )
        preparation, scanner = credential.split(
            "      - name: Scan actual LAW_OC value", 1
        )
        self.assertNotIn("secrets.", preparation)
        self.assertIn("python -I -B - <<'PY'", preparation)
        self.assertNotIn("from tools", preparation)
        self.assertNotIn("sys.path", preparation)
        self.assertIn(
            "('secret_scan.py', 'credentials.py', 'git_read.py')", preparation
        )
        self.assertIn(
            "CI_PR_BASE_REF: ${{ github.event.pull_request.base.ref }}", preparation
        )
        self.assertLess(
            preparation.index("os.environ.get('CI_PR_BASE_REF')"),
            preparation.index("revision = os.environ['CI_PR_BASE']"),
        )
        self.assertIn(
            "if: env.RUN_TRUSTED_SCAN == 'true' && steps.scanner.outcome == 'success'",
            text,
        )
        for command in re.findall(r"^\s+run: (.+)$", text, re.MULTILINE):
            if command.startswith("python "):
                self.assertTrue(command.startswith("python -I -B "))
        self.assertNotIn("echo", "\n".join(commands))

    def test_basic_hosted_runner_and_triggers(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("on:\n  pull_request:\n  push:\n  workflow_dispatch:\n", text)
        for required in (
            "    runs-on: ubuntu-latest",
            "          python-version: '3.12'",
            "permissions:\n  contents: read",
            "persist-credentials: false",
            'PYTHONDONTWRITEBYTECODE: "1"',
        ):
            self.assertIn(required, text)
        self.assertNotIn("pull_request_target", text)
        self.assertNotIn("schedule:", text)
        self.assertNotIn("matrix:", text)
        self.assertEqual(text.count("    runs-on:"), 3)
        self.assertEqual(text.count("persist-credentials: false"), 3)

    def test_credential_reports_success_without_accessing_secrets_if_ineligible(self):
        credential = WORKFLOW.read_text(encoding="utf-8").split(
            "\n  credential-scan:\n", 1
        )[1]
        self.assertEqual(
            credential.split("    runs-on:", 1)[0],
            "    if: github.event_name != 'push' || github.ref == 'refs/heads/main'\n",
        )
        steps = credential.split("    steps:\n", 1)[1]
        self.assertEqual(steps.count("if: env.RUN_TRUSTED_SCAN == 'true'"), 4)
        self.assertIn("if: env.RUN_TRUSTED_SCAN != 'true'", steps)
        self.assertIn("secret-free checks are separate", steps)

    def test_credential_gate_event_matrix(self):
        credential = WORKFLOW.read_text(encoding="utf-8").split(
            "\n  credential-scan:\n", 1
        )[1]
        gate = (
            credential.split("RUN_TRUSTED_SCAN: >-\n", 1)[1]
            .split("${{", 1)[1]
            .split("}}", 1)[0]
        )
        cases = (
            (
                "pull_request",
                "refs/pull/5/merge",
                True,
                "main",
                "contributor",
                "contributor",
                True,
            ),
            (
                "pull_request",
                "refs/pull/5/merge",
                False,
                "main",
                "contributor",
                "contributor",
                False,
            ),
            (
                "pull_request",
                "refs/pull/5/merge",
                True,
                "release",
                "contributor",
                "contributor",
                False,
            ),
            (
                "pull_request",
                "refs/pull/5/merge",
                True,
                "main",
                "dependabot[bot]",
                "contributor",
                False,
            ),
            (
                "pull_request",
                "refs/pull/5/merge",
                True,
                "main",
                "contributor",
                "dependabot[bot]",
                False,
            ),
            (
                "pull_request",
                "refs/pull/5/merge",
                True,
                "main",
                "dependabot[bot]",
                "dependabot[bot]",
                False,
            ),
            ("push", "refs/heads/main", False, "", "", "dependabot[bot]", True),
            (
                "push",
                "refs/heads/release",
                True,
                "main",
                "contributor",
                "contributor",
                False,
            ),
            (
                "workflow_dispatch",
                "refs/heads/release",
                False,
                "",
                "",
                "dependabot[bot]",
                True,
            ),
        )
        for event, ref, same_repo, base, author, actor, expected in cases:
            with self.subTest(
                event=event,
                ref=ref,
                same_repo=same_repo,
                base=base,
                author=author,
                actor=actor,
            ):
                expression = gate
                values = {
                    "github.event.pull_request.head.repo.full_name": "owner/repo"
                    if same_repo
                    else "fork/repo",
                    "github.event.pull_request.user.login": author,
                    "github.repository": "owner/repo",
                    "github.event_name": event,
                    "github.base_ref": base,
                    "github.actor": actor,
                    "github.ref": ref,
                }
                for name, value in values.items():
                    expression = expression.replace(name, repr(value))
                expression = expression.replace("&&", "and").replace("||", "or")
                self.assertEqual(
                    eval(" ".join(expression.split()), {"__builtins__": {}}), expected
                )

    def test_offline_checks_always_validate_and_test(self):
        text = (
            WORKFLOW.read_text(encoding="utf-8")
            .split("\n  offline-checks:\n", 1)[1]
            .split("\n  credential-scan:\n", 1)[0]
        )
        for command in (
            "tools/secret_scan.py --worktree",
            "tools/validate.py --check-links",
            "tools/validate.py",
            ".github/ci/ci_docs.py",
            ".github/ci/ci_tests_supervise.py",
            ".github/ci/ci_integrity.py",
        ):
            self.assertIn("run: python -I -B " + command + "\n", text)
        self.assertEqual(
            text.count("        if:"), 1
        )  # Only the fallback selector is conditional.
        self.assertEqual(text.count("run: bash .github/ci/ruff.sh"), 1)
        self.assertIn("ruff==0.14.10", text)
        self.assertIn('run: bash .github/ci/ci_whitespace.sh "$BASE_SHA"', text)


if __name__ == "__main__":
    unittest.main()
