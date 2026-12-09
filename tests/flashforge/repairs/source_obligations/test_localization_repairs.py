"""Run the retained localization regressions with explicit repaired expectations.

The historical suite and its evidence are unchanged. Two original-defect
expectations are replaced only here. Input XML, deadline and filesystem-error
fixtures adapt explicitly to their dependency backend and native platform.
"""
from __future__ import annotations

import importlib.util
from contextlib import contextmanager
import _thread
import datetime
import errno
import gc
import os
from pathlib import Path
import signal
import struct
import sys
import threading
import unittest
from unittest.mock import patch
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
import XlsxWriter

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

    def test_po_export_preserves_control_characters_in_cell_text(self):
        values = ["ordinary", "\r", "\n", "\r\n", "\n\r", "\r\r\n\n",
                  "before\rmiddle\r\nafter\t\\\"", "λ<&>\r\n漢"]
        entries = [dict(msgctxt=f"context-{index}:{value}", msgid=f"id-{index}:{value}",
                        msgstr=f"translation-{index}:{value}", comment="translator\nnote")
                   for index, value in enumerate(values)]
        source = self.po("control-export.po", entries)
        expected = [(entry["msgctxt"], entry["msgid"], entry["msgstr"], entry["comment"])
                    for entry in entries]
        self.assertEqual([(e.msgctxt, e.msgid, e.msgstr, e.comment) for e in polib.pofile(source)], expected)
        target = self.home / "control-export.xlsx"
        legacy.modules["convertPoToXlsx"].convertPoToXlsx(source, target)
        book = openpyxl.load_workbook(target)
        try:
            self.assertEqual(list(book.active.values)[1:], expected,
                             "PO export changed worksheet cell text")
        finally:
            book.close()

    def test_unfinished_export_preserves_control_characters_in_cell_text(self):
        values = ["ordinary", "\r", "\n", "\r\n", "\n\r", "\r\r\n\n",
                  "before\rmiddle\r\nafter\t\\\"", "λ<&>\r\n漢"]
        entries = [dict(msgctxt=f"context-{index}:{value}", msgid=f"id-{index}:{value}",
                        msgstr="", comment="translator\nnote") for index, value in enumerate(values)]
        source = self.po("control-unfinished.po", entries)
        expected = [(entry["msgctxt"], entry["msgid"], None, entry["comment"]) for entry in entries]
        self.assertEqual([(e.msgctxt, e.msgid, None, e.comment) for e in polib.pofile(source)], expected)
        target = self.home / "control-unfinished.xlsx"
        legacy.modules["AutoGetUnfinishedXlsx"]._getUnfinishedXlsx(source, target)
        book = openpyxl.load_workbook(target)
        try:
            self.assertEqual(list(book.active.values)[1:], expected,
                             "Unfinished export changed worksheet cell text")
        finally:
            book.close()

    def test_xlsx_writer_preserves_types_formulas_and_unrelated_package_members(self):
        def workbook():
            book = openpyxl.Workbook()
            book.properties.created = datetime.datetime(2001, 2, 3, 4, 5, 6)
            sheet = book.active
            sheet.title = "Ordinary"
            sheet.append(["Name", "Count", "Fraction"])
            sheet.append(["plain", 17, 2.5, True, datetime.datetime(2026, 12, 8, 12, 34, 56),
                          "=B2+C2", "=literal"])
            sheet["G2"].data_type = "s"
            sheet["A1"].font = openpyxl.styles.Font(bold=True, color="123456")
            sheet["A2"].hyperlink = "https://example.invalid/unchanged"
            sheet["A2"].comment = openpyxl.comments.Comment("unchanged comment", "fixture")
            sheet.column_dimensions["A"].width = 31
            sheet.row_dimensions[2].height = 23
            sheet.freeze_panes = "B2"
            chart = openpyxl.chart.BarChart()
            chart.add_data(openpyxl.chart.Reference(sheet, min_col=2, max_col=3, min_row=1, max_row=2),
                           titles_from_data=True)
            sheet.add_chart(chart, "A5")
            control = book.create_sheet("Controls")
            for index, value in enumerate(["\r", "\n", "\r\n", "\n\r", "λ<&>\r\n漢"], 1):
                control.append([value, index, True, "ordinary"])
            control["F1"] = '= "first\r\nsecond" & "tail\n"'
            control["G1"] = "=literal\r\n"
            control["G1"].data_type = "s"
            return book

        original, repaired = self.home / "ordinary-writer.xlsx", self.home / "preserving-writer.xlsx"
        baseline_book, fixed_book = workbook(), workbook()
        baseline_book.save(original)
        XlsxWriter.save_workbook(fixed_book, repaired)
        baseline_book.close()
        fixed_book.close()

        def local_header(path, info):
            with path.open("rb") as stream:
                stream.seek(info.header_offset)
                header = list(struct.unpack("<4s5H3I2H", stream.read(30)))
                name = stream.read(header[9])
                extra = stream.read(header[10])
            self.assertEqual(header[0], b"PK\x03\x04")
            # Save time may cross a DOS two-second timestamp boundary.
            header[4:6] = [0, 0]
            return header, name, extra

        with ZipFile(original) as before, ZipFile(repaired) as after:
            self.assertEqual(before.namelist(), after.namelist())
            for name in before.namelist():
                old_info, new_info = before.getinfo(name), after.getinfo(name)
                for field in ("extract_version", "create_version", "create_system", "external_attr",
                              "compress_type", "flag_bits", "extra"):
                    self.assertEqual(getattr(new_info, field), getattr(old_info, field),
                                     "ZIP container policy changed: " + name + " " + field)
                if name == "xl/worksheets/sheet1.xml":
                    self.assertEqual(local_header(repaired, new_info), local_header(original, old_info),
                                     "Ordinary worksheet ZIP header changed")
                if name == "xl/worksheets/sheet2.xml":
                    self.assertNotIn(b"\r", after.read(name))
                    self.assertIn(b"&#13;", after.read(name))
                    continue
                expected, actual = before.read(name), after.read(name)
                if name == "docProps/core.xml":
                    # Both writers update save time. All other properties must
                    # remain byte-equivalent after removing that clock value.
                    expected_tree, actual_tree = map(ElementTree.fromstring, (expected, actual))
                    for tree in (expected_tree, actual_tree):
                        modified = tree.find("{http://purl.org/dc/terms/}modified")
                        self.assertIsNotNone(modified)
                        self.assertIsNotNone(modified.text)
                        modified.text = "save time"
                    expected, actual = map(ElementTree.tostring, (expected_tree, actual_tree))
                self.assertEqual(actual, expected, name)
        book = openpyxl.load_workbook(repaired)
        try:
            ordinary = book["Ordinary"]
            self.assertEqual([ordinary.cell(2, column).value for column in range(1, 8)],
                             ["plain", 17, 2.5, True, datetime.datetime(2026, 12, 8, 12, 34, 56),
                              "=B2+C2", "=literal"])
            self.assertEqual([ordinary.cell(2, column).data_type for column in range(1, 8)],
                             ["s", "n", "n", "b", "d", "f", "s"])
            self.assertTrue(ordinary["A1"].font.bold)
            self.assertEqual(ordinary["A2"].comment.text, "unchanged comment")
            self.assertEqual(ordinary["A2"].hyperlink.target, "https://example.invalid/unchanged")
            self.assertEqual(len(ordinary._charts), 1)
            control = book["Controls"]
            self.assertEqual([control.cell(row, 1).value for row in range(1, 6)],
                             ["\r", "\n", "\r\n", "\n\r", "λ<&>\r\n漢"])
            self.assertEqual((control["F1"].value, control["F1"].data_type),
                             ('= "first\r\nsecond" & "tail\n"', "f"))
            self.assertEqual((control["G1"].value, control["G1"].data_type), ("=literal\r\n", "s"))
        finally:
            book.close()

    def test_xlsx_writer_rejects_unsupported_modes_before_opening_destination(self):
        source = self.workbook("read-only-source.xlsx", [["unchanged"]])
        modes = [openpyxl.Workbook(write_only=True), openpyxl.load_workbook(source, read_only=True)]
        for book in modes:
            try:
                target = self.home / "existing-destination.xlsx"
                target.write_bytes(b"existing destination")
                with self.assertRaisesRegex(TypeError, "regular read-write workbook"):
                    XlsxWriter.save_workbook(book, target)
                self.assertEqual(target.read_bytes(), b"existing destination")
            finally:
                book.close()

    def test_xlsx_writer_closes_xml_and_archive_when_cell_serialization_fails(self):
        book = openpyxl.Workbook()
        book.active["A1"] = datetime.datetime(2026, 12, 8, tzinfo=datetime.timezone.utc)
        target = self.home / "failed-save.xlsx"
        unraisable = []
        with patch.object(sys, "unraisablehook", unraisable.append):
            with self.assertRaisesRegex(TypeError, "Excel does not support timezones"):
                XlsxWriter.save_workbook(book, target)
            gc.collect()
        self.assertEqual(unraisable, [])
        with ZipFile(target) as archive:
            self.assertNotIn("xl/worksheets/sheet1.xml", archive.namelist())
        target.unlink()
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
    print("FF_LOCALIZATION_XML_BACKEND=" + openpyxl.xml.functions.xmlfile.__module__, flush=True)
    unittest.main()
