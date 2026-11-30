import tempfile
import textwrap
import unittest
from pathlib import Path

from cron_doctor.checks import check_file


def run_checks(yaml_text: str):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "wf.yml"
        path.write_text(textwrap.dedent(yaml_text), encoding="utf-8")
        return check_file(path)


def codes(issues):
    return {i.code for i in issues}


class TriggerTests(unittest.TestCase):
    def test_no_schedule_returns_empty(self):
        issues = run_checks(
            """
            name: ci
            on: [push]
            jobs:
              test:
                runs-on: ubuntu-latest
                steps:
                  - run: echo hi
            """
        )
        self.assertEqual(issues, [])

    def test_invalid_yaml(self):
        issues = run_checks("name: [unclosed\n")
        self.assertIn("INVALID_YAML", codes(issues))

    def test_invalid_cron(self):
        issues = run_checks(
            """
            name: bad
            on:
              schedule:
                - cron: "0 25 * * *"
            jobs:
              a:
                runs-on: ubuntu-latest
                steps:
                  - run: echo hi
            """
        )
        self.assertIn("INVALID_CRON", codes(issues))


class HygieneTests(unittest.TestCase):
    def test_full_warnings(self):
        issues = run_checks(
            """
            name: nightly
            on:
              schedule:
                - cron: "0 21 * * *"
            jobs:
              run:
                runs-on: ubuntu-latest
                steps:
                  - run: echo hi
            """
        )
        found = codes(issues)
        self.assertIn("SINGLE_SCHEDULE", found)
        self.assertIn("NO_CONCURRENCY", found)
        self.assertIn("NO_TIMEOUT", found)
        self.assertIn("NO_MANUAL_TRIGGER", found)
        self.assertIn("NO_PERMISSIONS", found)
        self.assertIn("INACTIVITY_RISK", found)

    def test_healthy_workflow(self):
        issues = run_checks(
            """
            name: healthy
            on:
              schedule:
                - cron: "17 21 * * *"
                - cron: "17 9 * * *"
              workflow_dispatch:
            permissions:
              contents: write
            concurrency:
              group: nightly
            jobs:
              run:
                runs-on: ubuntu-latest
                timeout-minutes: 5
                steps:
                  - run: git push
            """
        )
        self.assertEqual(codes(issues), set())


class FrequencyTests(unittest.TestCase):
    def test_too_frequent(self):
        issues = run_checks(
            """
            name: fast
            on:
              schedule:
                - cron: "*/1 * * * *"
            jobs:
              a:
                runs-on: ubuntu-latest
                timeout-minutes: 5
                concurrency: g
                steps:
                  - run: git push
            """
        )
        self.assertIn("TOO_FREQUENT", codes(issues))

    def test_duplicate(self):
        issues = run_checks(
            """
            name: dup
            on:
              schedule:
                - cron: "0 21 * * *"
                - cron: "0 21 * * *"
            jobs:
              a:
                runs-on: ubuntu-latest
                timeout-minutes: 5
                concurrency: g
                steps:
                  - run: git push
            """
        )
        self.assertIn("DUPLICATE_CRON", codes(issues))


if __name__ == "__main__":
    unittest.main()
