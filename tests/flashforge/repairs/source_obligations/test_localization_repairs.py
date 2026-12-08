"""Run the retained localization regressions with explicit repaired expectations.

The historical suite and its evidence are unchanged. Two original-defect
expectations are replaced only here. Input XML, deadline and filesystem-error
fixtures adapt explicitly to their dependency backend and native platform.
"""
from __future__ import annotations

import importlib.util
from contextlib import contextmanager
import _thread
import errno
import os
from pathlib import Path
import signal
import threading
import unittest
from xml.etree import ElementTree
from zipfile import ZipFile

import openpyxl
import polib

ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location(
    "original_localization_cases",
    ROOT / "tests/flashforge/localization/test_localization.py",
)
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)

# Keep the historical POSIX fixture unchanged. Windows has no SIGALRM; a
# fixture watchdog interrupts Python's main thread instead, with the same
# exception contract. Production modules are never replaced or mocked.
if not hasattr(signal, "SIGALRM"):
    @contextmanager
    def portable_deadline(seconds=0.15):
        expired = threading.Event()
        def interrupt():
            expired.set()
            _thread.interrupt_main()
        timer = threading.Timer(seconds, interrupt)
        timer.daemon = True
        timer.start()
        try:
            try:
                yield
            except KeyboardInterrupt:
                if expired.is_set():
                    raise legacy.DeadlineExceeded("script exceeded its fixture deadline") from None
                raise
        finally:
            timer.cancel()
    legacy.deadline = portable_deadline


def multiline_fixture_cells(rows):
    return {f"{openpyxl.utils.get_column_letter(column)}{row_number}": value
            for row_number, row in enumerate(rows, 1)
            for column, value in enumerate(row, 1)
            if isinstance(value, str) and ("\n" in value or "\r" in value)}


def restore_fixture_worksheet_text(data, values):
    # Values come from the fixture's original rows, before either XML parsing
    # or the writer's native text-mode newline conversion can change them.
    # Serializing directly to bytes avoids native newline conversion, while
    # character references preserve data CR through subsequent XML parsing.
    sheet = ElementTree.fromstring(data)
    ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    for address, value in values.items():
        text = sheet.find(f".//{ns}c[@r='{address}']/{ns}is/{ns}t")
        if text is None:
            raise AssertionError(f"Missing inline-string fixture cell {address}")
        text.text = value
    return ElementTree.tostring(sheet, encoding="utf-8").replace(b"\r", b"&#13;")


class RepairedLocalizationTests(legacy.LocalizationTests):
    test_multi_language_blank_numeric_and_non_ascii_source_fail_before_null_guard = None
    test_translation_wrapping_long_unbroken_word_does_not_make_progress = None

    def workbook(self, name, rows):
        rows = [list(row) for row in rows]
        values = multiline_fixture_cells(rows)
        path = super().workbook(name, rows)
        if not values:
            return path
        # Restore only generated input cells. Production output is untouched.
        with ZipFile(path) as archive:
            members = [(info, archive.read(info)) for info in archive.infolist()]
        with ZipFile(path, "w") as archive:
            for info, data in members:
                if info.filename == "xl/worksheets/sheet1.xml":
                    data = restore_fixture_worksheet_text(data, values)
                archive.writestr(info, data)
        return path

    def test_workbook_fixture_preserves_xml_carriage_return_characters(self):
        values = ["\r", "\r\n", "\n\r", "before\rmiddle\r\nafter\t\\\""]
        source = self.workbook("carriage-returns.xlsx", [[value] for value in values])
        with ZipFile(source) as archive:
            sheet = archive.read("xl/worksheets/sheet1.xml")
        self.assertNotIn(b"\r", sheet)
        self.assertIn(b"&#13;", sheet)
        book = openpyxl.load_workbook(source)
        try:
            self.assertEqual([row[0] for row in book.active.values], values)
        finally:
            book.close()

    def test_fixture_multiline_values_survive_transport_newline_expansion(self):
        rows = [["line\nfeed", "\r", "\r\n", "\n\r", "before\r\n<>&\"after"]]
        source = super().workbook("transport.xlsx", rows)
        with ZipFile(source) as archive:
            members = [(info, archive.read(info)) for info in archive.infolist()]
        for expand_newlines in (False, True):
            with self.subTest(extra_crlf_transport=expand_newlines):
                target = self.home / f"transport-{expand_newlines}.xlsx"
                with ZipFile(target, "w") as archive:
                    for info, data in members:
                        if info.filename == "xl/worksheets/sheet1.xml":
                            if expand_newlines:
                                data = data.replace(b"\n", b"\r\n")
                            data = restore_fixture_worksheet_text(data, multiline_fixture_cells(rows))
                            self.assertNotIn(b"\r", data)
                        archive.writestr(info, data)
                book = openpyxl.load_workbook(target)
                try:
                    self.assertEqual([list(row) for row in book.active.values], rows)
                finally:
                    book.close()

    def test_merge_xlsx_temporary_output_open_failure_preserves_destination(self):
        dest = self.po("destination.po", [dict(msgid="key", msgstr="old")])
        source = self.workbook("source.xlsx", [["msgid", "msgstr"], ["key", "new"]])
        original = dest.read_bytes()
        (self.home / "temp.po").mkdir()
        error_type = PermissionError if os.name == "nt" else IsADirectoryError
        expected_errno = errno.EACCES if os.name == "nt" else errno.EISDIR
        with self.assertRaises(error_type) as raised:
            legacy.M._mergeXlsx(source, dest, False)
        self.assertEqual(raised.exception.errno, expected_errno)
        self.assertEqual(raised.exception.filename, "temp.po")
        self.assertEqual(dest.read_bytes(), original)
        self.assertTrue((self.home / "temp.po").is_dir())

    def test_multi_language_blank_source_is_skipped_before_decoding(self):
        book = openpyxl.Workbook()
        book.active.append(["source", "translation"])
        book.active.append([None, "must not become a PO header"])
        book.active.append(['"First"', "premier"])
        book.active.append([None, None])
        book.active.append(['"Second"', None])
        target = self.home / "blank-source.po"
        legacy.modules["convertXlsxToMultiPo"]._convertXlsxToPo(book.active, 1, 2, target)
        self.assertEqual([(e.msgid, e.msgstr) for e in polib.pofile(target)],
                         [("First", "premier"), ("Second", "")])
        book.close()

    def test_multi_language_invalid_source_types_keep_existing_error_behavior(self):
        for value, error in [(123, AttributeError), ("你好", UnicodeEncodeError)]:
            with self.subTest(value=value):
                book = openpyxl.Workbook()
                book.active.append(["source", "translation"])
                book.active.append([value, "translated"])
                with self.assertRaises(error):
                    legacy.modules["convertXlsxToMultiPo"]._convertXlsxToPo(
                        book.active, 1, 2, self.home / "invalid.po")
                book.close()

    def test_long_unbroken_translations_terminate_and_roundtrip(self):
        values = ["x" * n for n in [73, 79, 80, 100, 10000]]
        values += ["λ" * 100, "字" * 100, "https://example.invalid/" + "x" * 100,
                   "prefix " + "x" * 100, "x" * 100 + " tail",
                   "x" * 100 + "\ntrailing line", "x" * 100 + "\\n literal",
                   "x" * 100 + '\\"quoted"']
        for value in values:
            with self.subTest(value=value[:30], length=len(value)):
                lines = []
                with legacy.deadline(1.0):
                    legacy.M._appendMsgStrLines(lines, polib.escape(value), True)
                target = self.text("wrapped.po", 'msgid "value"\n' + "".join(lines))
                self.assertEqual(polib.pofile(target)[0].msgstr, value)
                self.assertLessEqual(len(lines), len(value) + 2)

    def test_long_word_uses_one_continuation_line(self):
        lines = []
        with legacy.deadline(0.15):
            legacy.M._appendMsgStrLines(lines, "x" * 100, True)
        self.assertEqual(lines, ['msgstr ""\n', '"' + "x" * 100 + '"\n'])

    def test_multi_language_cli_accepts_blank_rows(self):
        source = self.workbook("blanks.xlsx", [
            ["index", "source", "fr", "de"],
            [1, None, "unused", "unused"],
            [2, '"Hello\\nWorld"', "Bonjour", "Hallo"],
        ])
        _, error, pauses = self.main("convertXlsxToMultiPo", [source])
        self.assertEqual((error, pauses), ("", []))
        for language, expected in [("fr", "Bonjour"), ("de", "Hallo")]:
            self.assertEqual([(e.msgid, e.msgstr) for e in
                              polib.pofile(self.home / ("blanks_" + language + ".po"))],
                             [("Hello\nWorld", expected)])

    def test_merge_long_translation_updates_output_once_and_is_idempotent(self):
        value = "Unbroken" * 1000
        source = self.workbook("long.xlsx", [["msgid", "msgstr"], ["key", value]])
        target = self.po("long.po", [dict(msgid="key", msgstr="old")])
        with legacy.deadline(2.0):
            legacy.M._mergeXlsx(source, target, True)
        self.assertEqual(polib.pofile(target)[0].msgstr, value)
        first = target.read_bytes()
        with legacy.deadline(2.0):
            legacy.M._mergeXlsx(source, target, True)
        self.assertEqual(target.read_bytes(), first)


if __name__ == "__main__":
    unittest.main()
