"""Run the retained localization regressions with explicit repaired expectations.

The historical suite and its evidence are unchanged. These two old defect
expectations are replaced only in this new suite; all other cases are inherited.
"""
from __future__ import annotations

import importlib.util
from contextlib import contextmanager
import _thread
from pathlib import Path
import signal
import threading
import unittest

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


class RepairedLocalizationTests(legacy.LocalizationTests):
    test_multi_language_blank_numeric_and_non_ascii_source_fail_before_null_guard = None
    test_translation_wrapping_long_unbroken_word_does_not_make_progress = None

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
