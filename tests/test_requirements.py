"""The fallback for a Galaxy outage installs the same versions as requirements.yml."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# community.docker needs it. Galaxy finds it alone, git does not.
DEPENDENCY = "community.library_inventory_filtering_v1"


class RequirementsTest(unittest.TestCase):
    def test_both_files_have_the_same_versions(self) -> None:
        galaxy = re.findall(
            r'- name: (\S+)\n    version: "?([\d.]+)', (ROOT / "requirements.yml").read_text()
        )
        git = re.findall(
            r"- name: https://github\.com/\S+\.git\n    type: git\n"
            r"    version: [0-9a-f]{40} # (\S+) ([\d.]+)\n",
            (ROOT / "requirements-git.yml").read_text(),
        )
        self.assertGreater(len(galaxy), 0)
        self.assertEqual(dict(galaxy), {k: v for k, v in git if k != DEPENDENCY})
        self.assertIn(DEPENDENCY, dict(git))


if __name__ == "__main__":
    unittest.main()
