"""Prevent missing, stale or skipped host cases from qualifying a mobile build."""

import tempfile
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from qualification import HOST_TEST_CLASS, REQUIRED_HOST_TESTS, inspect_jvm_reports


class JvmQualificationTests(unittest.TestCase):
    def report(self, directory, *, skip=None, omit=None, duplicate=None, failure=False):
        suite = ET.Element("testsuite", tests="999", failures="0", errors="0", skipped="0")
        for name in sorted(REQUIRED_HOST_TESTS):
            if name == omit:
                continue
            case = ET.SubElement(suite, "testcase", classname=HOST_TEST_CLASS, name=name)
            if name == skip:
                ET.SubElement(case, "skipped")
            if name == duplicate:
                ET.SubElement(suite, "testcase", classname=HOST_TEST_CLASS, name=name)
        if failure:
            ET.SubElement(ET.SubElement(suite, "testcase", classname="another.Test", name="failed"), "failure")
        path = Path(directory) / "TEST-host.xml"
        ET.ElementTree(suite).write(path, encoding="utf-8")
        return path

    def test_counts_executed_cases_instead_of_trusting_aggregate(self):
        with tempfile.TemporaryDirectory() as directory:
            result = inspect_jvm_reports([self.report(directory)])
        self.assertEqual(len(REQUIRED_HOST_TESTS), result["tests"])
        self.assertEqual(sorted(REQUIRED_HOST_TESTS), result["required_host_tests"])

    def test_rejects_skipped_missing_duplicate_and_other_failures(self):
        chosen = sorted(REQUIRED_HOST_TESTS)[0]
        for args in ({"skip": chosen}, {"omit": chosen}, {"duplicate": chosen}, {"failure": True}):
            with self.subTest(args=args), tempfile.TemporaryDirectory() as directory:
                with self.assertRaises(ValueError):
                    inspect_jvm_reports([self.report(directory, **args)])

    def test_rejects_empty_reports(self):
        with self.assertRaises(ValueError):
            inspect_jvm_reports([])


if __name__ == "__main__":
    unittest.main()
