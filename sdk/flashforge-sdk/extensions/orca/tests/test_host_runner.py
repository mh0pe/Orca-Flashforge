"""Receipt-gate tests; these do not simulate or qualify the actual Orca host."""

import importlib.util
from pathlib import Path
import tempfile
import unittest


spec = importlib.util.spec_from_file_location("host_runner", Path(__file__).parents[1] / "integration/run_host_tests.py")
RUNNER = importlib.util.module_from_spec(spec)
spec.loader.exec_module(RUNNER)


class HostReceiptGateTests(unittest.TestCase):
    def _parse(self, case):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.xml"
            path.write_text("<testsuite>" + case + "</testsuite>", encoding="utf-8")
            return RUNNER.parse_junit(path)

    def test_host_case_must_be_present_once(self):
        with self.assertRaises(ValueError):
            self._parse('<testcase name="another test"/>')
        case = f'<testcase name="{RUNNER.HOST_TEST}"/>'
        with self.assertRaises(ValueError):
            self._parse(case + case)

    def test_skipped_failed_and_not_run_cases_cannot_qualify_host(self):
        for child in ("skipped", "failure", "error"):
            with self.subTest(child=child), self.assertRaises(ValueError):
                self._parse(f'<testcase name="{RUNNER.HOST_TEST}"><{child}/></testcase>')
        with self.assertRaises(ValueError):
            self._parse(f'<testcase name="{RUNNER.HOST_TEST}" status="notrun"/>')

    def test_passing_fixture_keeps_whole_suite_failure_counts(self):
        result = self._parse(f'<testcase name="{RUNNER.HOST_TEST}" status="run" time="1.5"/>'
                             '<testcase name="upstream regression"><failure/></testcase>')
        self.assertTrue(result["passed"])
        self.assertEqual(result["suite_test_cases"], 2)
        self.assertEqual(result["suite_failures"], 1)


if __name__ == "__main__":
    unittest.main()
