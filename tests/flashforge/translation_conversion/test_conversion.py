"""Characterize the original PO/XLSX utility using real polib and openpyxl files."""
import importlib.util
import os
from pathlib import Path
import runpy
import tempfile
import unittest

import openpyxl
import polib

ROOT = Path(__file__).resolve().parents[3]
SOURCE = Path(os.environ.get("FLASHFORGE_TRANSLATION_SOURCE", ROOT / "tools/convertionTrasnlate/convertion.py"))
spec = importlib.util.spec_from_file_location("original_translation_conversion", SOURCE)
original = importlib.util.module_from_spec(spec)
spec.loader.exec_module(original)


class ConversionTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="flashforge-translation-")
        self.previous = Path.cwd()
        os.chdir(self.directory.name)

    def tearDown(self):
        os.chdir(self.previous)
        self.directory.cleanup()

    def workbook(self, rows, filename="input.xlsx"):
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.append(["msgid", "msgstr", "comments"])
        for row in rows:
            sheet.append(row)
        workbook.save(filename)
        workbook.close()

    def test_preprocessor_removes_only_column_zero_obsolete_prefixes(self):
        text = '#~ msgid "old"\n#~ msgstr "discarded"\nmsgid "kept"\nmsgstr "retained"\n #~ indented\n\n'
        Path("source.po").write_text(text)
        original.preprocess_po("source.po", "clean.po")
        self.assertEqual(Path("clean.po").read_text(), 'msgid "kept"\nmsgstr "retained"\n #~ indented\n\n')
        self.assertEqual(Path("source.po").read_text(), text)

    def test_preprocessor_empty_file_replaces_previous_output(self):
        Path("source.po").write_text("")
        Path("clean.po").write_text("previous")
        original.preprocess_po("source.po", "clean.po")
        self.assertEqual(Path("clean.po").read_bytes(), b"")

    def test_po_export_preserves_values_comments_column_widths_and_alignment(self):
        catalog = polib.POFile()
        catalog.append(polib.POEntry(msgid='quote " and\\slash', msgstr="한글\nsecond line", comment="translator note"))
        catalog.append(polib.POEntry(msgid="untranslated", msgstr="", comment=""))
        catalog.append(polib.POEntry(msgid="obsolete", msgstr="discarded", obsolete=True))
        catalog.save("source.po")
        original.po_to_xlsx("source.po", "output.xlsx")
        workbook = openpyxl.load_workbook("output.xlsx")
        sheet = workbook.active
        self.assertEqual(list(sheet.values), [("msgid", "msgstr", "comments"),
                                             ('quote " and\\slash', "한글\nsecond line", "translator note"),
                                             ("untranslated", None, None)])
        self.assertEqual([sheet.column_dimensions[column].width for column in "ABC"], [30, 50, 50])
        for row in sheet:
            for cell in row:
                self.assertEqual((cell.alignment.horizontal, cell.alignment.vertical), ("center", "center"))
        self.assertNotIn("obsolete", Path("temp.po").read_text())
        workbook.close()

    def test_empty_po_exports_only_aligned_header(self):
        polib.POFile().save("empty.po")
        original.po_to_xlsx("empty.po", "output.xlsx")
        workbook = openpyxl.load_workbook("output.xlsx")
        self.assertEqual(list(workbook.active.values), [("msgid", "msgstr", "comments")])
        self.assertEqual(workbook.active["A1"].alignment.horizontal, "center")
        workbook.close()

    def test_xlsx_import_skips_missing_ids_and_defaults_blank_values(self):
        self.workbook([(None, "ignored", "ignored"), ("blank", None, None),
                       ("translated", "übersetzt", "comment"), ("no comment", "value", None)])
        original.xlsx_to_po("input.xlsx", "output.po")
        po = polib.pofile("output.po")
        self.assertEqual([(e.msgid, e.msgstr, e.comment) for e in po],
                         [("blank", "", ""), ("translated", "übersetzt", "comment"), ("no comment", "value", "")])

    def test_import_preserves_whitespace_quotes_backslashes_and_unicode(self):
        rows = [(' a "quoted" id ', ' value\\path\n새로운 ', "two\ncomments"),
                ("   ", " \t ", " spaced ")]
        self.workbook(rows)
        original.xlsx_to_po("input.xlsx", "output.po")
        po = polib.pofile("output.po")
        self.assertEqual([(e.msgid, e.msgstr) for e in po], [(r[0], r[1]) for r in rows])
        self.assertEqual(po[0].comment, "two\ncomments")

    def test_header_only_import_overwrites_existing_catalog(self):
        self.workbook([])
        Path("output.po").write_text('msgid "old"\nmsgstr "old"\n')
        original.xlsx_to_po("input.xlsx", "output.po")
        self.assertEqual(len(polib.pofile("output.po")), 0)

    def test_round_trip_retains_supported_columns_and_drops_context_and_flags(self):
        po = polib.POFile()
        po.metadata = {"Language": "ko"}
        po.append(polib.POEntry(msgid="same", msgstr="first", msgctxt="context", flags=["fuzzy"], comment="note"))
        po.append(polib.POEntry(msgid="same", msgstr="second", msgctxt="another"))
        po.save("source.po")
        original.po_to_xlsx("source.po", "output.xlsx")
        original.xlsx_to_po("output.xlsx", "roundtrip.po")
        actual = polib.pofile("roundtrip.po")
        self.assertEqual([(e.msgid, e.msgstr, e.comment) for e in actual], [("same", "first", "note"), ("same", "second", "")])
        self.assertTrue(all(e.msgctxt is None and e.flags == [] for e in actual))
        self.assertNotIn("Language", actual.metadata)

    def test_export_fixed_temporary_file_is_overwritten_and_left_present(self):
        Path("temp.po").write_text("previous temporary contents")
        po = polib.POFile()
        po.append(polib.POEntry(msgid="new", msgstr="new value"))
        po.save("source.po")
        original.po_to_xlsx("source.po", "output.xlsx")
        self.assertEqual(Path("temp.po").read_bytes(), Path("source.po").read_bytes())

    def test_original_main_reads_korean_workbook_and_writes_ko_catalog(self):
        self.workbook([("Print", "인쇄", "button")], filename="korean.xlsx")
        runpy.run_path(str(SOURCE), run_name="__main__")
        po = polib.pofile("ko.po")
        self.assertEqual([(e.msgid, e.msgstr, e.comment) for e in po], [("Print", "인쇄", "button")])


if __name__ == "__main__":
    unittest.main()
