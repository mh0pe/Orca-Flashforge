"""Concrete exporter contracts; synthetic inputs confer no native coverage."""
import copy
from pathlib import PureWindowsPath
import unittest

from coverage_tools import CoverageError, exact_source, gcov_summary, llvm_summary, normalized_source


SOURCE = "/repo/src/slic3r/GUI/FlashForge/FFTextCtrl.cpp"


def llvm_document(version="2.0.1"):
    return {
        "type": "llvm.coverage.json.export", "version": version,
        "data": [{
            "files": [{"filename": SOURCE, "summary": {
                "lines": {"count": 9, "covered": 8, "percent": 88.8888888889},
                "functions": {"count": 4, "covered": 3, "percent": 75},
                "instantiations": {"count": 7, "covered": 5},
                "regions": {"count": 15, "covered": 12},
                "branches": {"count": 10, "covered": 6},
            }}],
            # LLVM can retain global functions from unrelated files even with
            # a source-file export filter. They cannot set this denominator.
            "functions": [{"name": "unrelated"}] * 30,
        }],
    }


class CoverageContracts(unittest.TestCase):
    def test_windows_native_separators_drive_case_and_repository_key(self):
        expected = r"C:\Repo\src\slic3r\GUI\FlashForge\FFTextCtrl.cpp"
        self.assertEqual(normalized_source(expected), normalized_source(
            "c:/repo/src/slic3r/GUI/FlashForge/FFTextCtrl.cpp"))
        relative = PureWindowsPath(expected).relative_to(PureWindowsPath("C:/Repo")).as_posix()
        self.assertEqual(relative, "src/slic3r/GUI/FlashForge/FFTextCtrl.cpp")
        self.assertNotEqual(normalized_source("/repo/Source.cpp"), normalized_source("/repo/source.cpp"))

    def test_relative_windows_gcov_paths_and_repeated_lines(self):
        document = {
            "format_version": "2", "gcc_version": "13.3.0",
            "current_working_directory": r"C:\Repo\build",
            "files": [{"file": r"..\src\FFTextCtrl.cpp", "lines": [
                {"line_number": 5, "count": 0},
                {"line_number": 5, "count": 2, "branches": [{"count": 2}, {"count": 0, "throw": True}]},
                {"line_number": 6, "count": 0},
            ], "functions": [{"execution_count": 2}, {"execution_count": 0}]}],
        }
        result = gcov_summary(document, "c:/Repo/src/FFTextCtrl.cpp")
        self.assertEqual(result["metrics"]["line_records"], {"count": 3, "covered": 1})
        self.assertEqual(result["metrics"]["unique_lines"], {"count": 2, "covered": 1})
        self.assertEqual(result["metrics"]["functions"], {"count": 2, "covered": 1})
        self.assertEqual(result["metrics"]["raw_branch_outcomes"], {"count": 2, "covered": 1})

    def test_same_basename_elsewhere_is_rejected(self):
        with self.assertRaises(CoverageError) as caught:
            exact_source([{"file": "/other/src/slic3r/GUI/FlashForge/FFTextCtrl.cpp"}], SOURCE)
        self.assertEqual(caught.exception.status, "source_match_failed")

    def test_duplicate_source_is_rejected(self):
        document = llvm_document()
        document["data"][0]["files"].append(copy.deepcopy(document["data"][0]["files"][0]))
        with self.assertRaises(CoverageError) as caught:
            llvm_summary(document, SOURCE)
        self.assertEqual(caught.exception.status, "source_match_failed")

    def test_llvm_versions_preserve_exporter_file_denominators(self):
        for version in ("2.0.1", "3.1.0"):
            with self.subTest(version=version):
                document = llvm_document(version)
                result = llvm_summary(document, SOURCE)
                self.assertEqual(result["export_format_version"], version)
                self.assertEqual(result["metrics"], document["data"][0]["files"][0]["summary"])
                self.assertEqual(result["metrics"]["functions"]["count"], 4)
                self.assertEqual(result["metrics"]["instantiations"]["count"], 7)
                self.assertEqual(result["metrics"]["branches"]["count"], 10)

    def test_llvm_missing_optional_metrics_stay_unavailable(self):
        document = llvm_document()
        del document["data"][0]["files"][0]["summary"]["branches"]
        del document["data"][0]["files"][0]["summary"]["instantiations"]
        result = llvm_summary(document, SOURCE)
        self.assertIsNone(result["metrics"]["branches"])
        self.assertIsNone(result["metrics"]["instantiations"])

    def test_llvm_wrong_export_type_is_rejected(self):
        document = llvm_document()
        document["type"] = "another.export"
        with self.assertRaises(CoverageError) as caught:
            llvm_summary(document, SOURCE)
        self.assertEqual(caught.exception.status, "invalid_export")


if __name__ == "__main__":
    unittest.main(verbosity=2)
