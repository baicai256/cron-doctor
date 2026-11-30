import tempfile
import textwrap
import unittest
from pathlib import Path

from cron_doctor.checks import ERROR, INFO, WARN, Issue
from cron_doctor.cli import _collect, filter_issues


class FilterTests(unittest.TestCase):
    def setUp(self):
        self.issues = [
            Issue(ERROR, "E", "f.yml", "错误", ""),
            Issue(WARN, "W", "f.yml", "警告", ""),
            Issue(INFO, "I", "f.yml", "提示", ""),
        ]

    def test_min_level_error(self):
        result = filter_issues(self.issues, "error")
        self.assertEqual([i.code for i in result], ["E"])

    def test_min_level_warn(self):
        result = filter_issues(self.issues, "warn")
        self.assertEqual([i.code for i in result], ["E", "W"])

    def test_min_level_info_keeps_all(self):
        self.assertEqual(len(filter_issues(self.issues, "info")), 3)


class CollectTests(unittest.TestCase):
    def _make(self, tmp: Path, name: str, cron: str = "0 21 * * *") -> None:
        (tmp / name).write_text(
            textwrap.dedent(
                f"""
                name: {name}
                on:
                  schedule:
                    - cron: "{cron}"
                jobs:
                  a:
                    runs-on: ubuntu-latest
                    steps:
                      - run: echo hi
                """
            ),
            encoding="utf-8",
        )

    def test_collects_yml_and_yaml(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make(root, "a.yml")
            self._make(root, "b.yaml")
            issues, files = _collect([root])
            self.assertEqual({f.name for f in files}, {"a.yml", "b.yaml"})
            self.assertTrue(issues)

    def test_exclude_by_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make(root, "keep.yml")
            self._make(root, "release-x.yml")
            issues, files = _collect([root], ["release-*.yml"])
            self.assertEqual([f.name for f in files], ["keep.yml"])
            self.assertTrue(all("release" not in i.file for i in issues))


if __name__ == "__main__":
    unittest.main()
