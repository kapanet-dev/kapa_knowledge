# SPDX-License-Identifier: AGPL-3.0-only
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_navigation as nav


class NavigationTests(unittest.TestCase):
    def test_complete_map(self):
        text = nav.render()
        self.assertEqual(nav.TARGET.read_bytes(), text.encode())
        index, _, _ = nav.load_index()
        for section in ("standards", "articles", "laws"):
            for key in index[section]:
                self.assertEqual(
                    text.count("`" + ("law/" if section == "laws" else "") + key + "`"),
                    1,
                    key,
                )
        self.assertEqual(text.count("[case/대법원/2008두22129]"), 4)
        self.assertIn("applies, cites", text)

    def test_unknown_reference(self):
        with patch.object(nav, "references", return_value=({}, {"unknown": {}})):
            with self.assertRaisesRegex(ValueError, "Unmapped"):
                nav.render()
