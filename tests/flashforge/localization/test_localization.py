"""Characterize unchanged localization tools with real PO/XLSX fixtures.

Recovered from retained source excerpts and patches. The conversion-main and
automatic input fixture sections were reconstructed after workspace loss.
"""
from __future__ import annotations
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import importlib
import io
import os
from pathlib import Path
import signal
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
import openpyxl
import polib

ROOT = Path(__file__).resolve().parents[3]
SOURCE = Path(os.environ.get("FF_LOCALIZATION_SOURCE", ROOT / "localization/tools")).resolve()
MODULES = ["AutoConvertToXlsx", "AutoGetUnfinishedXlsx", "AutoMergeDestPo", "AutoMergeXlsx", "PoRW",
           "convertPoToXlsx", "convertXlsxToMultiPo", "convertXlsxToPo", "diffByMsgId", "extractMsgId",
           "getUnfinishedMsg", "removeFuzzyMsgStr"]
sys.path.insert(0, str(SOURCE))
modules = {name: importlib.import_module(name) for name in MODULES}
P, M, D = modules["PoRW"], modules["AutoMergeXlsx"], modules["AutoMergeDestPo"]


class DeadlineExceeded(Exception):
    pass


@contextmanager
def deadline(seconds=0.15):
    def expired(signum, frame):
        raise DeadlineExceeded("unchanged script did not finish within its bounded fixture deadline")
    old = signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)


class LocalizationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="localization-fixture-", dir=os.environ.get("FF_TEST_TMP"))
        self.home = Path(self.temporary.name)
        self.old_cwd = Path.cwd()
        os.chdir(self.home)

    def tearDown(self):
        os.chdir(self.old_cwd)
        self.temporary.cleanup()

    def text(self, name, contents):
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents, encoding="utf-8")
        return path

    def read(self, contents, vanished=False, comments=False):
        path = self.text("fixture.po", contents)
        output = io.StringIO()
        with redirect_stdout(output):
            messages, invalid = P.readMsgList(path, vanished, comments)
        return messages, invalid, output.getvalue()

    def workbook(self, name, rows):
        book = openpyxl.Workbook()
        for row in rows:
            book.active.append(row)
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        book.save(path)
        book.close()
        return path

    def po(self, name, entries, metadata=False):
        po = polib.POFile()
        if metadata:
            po.metadata = {"Project-Id-Version": "test", "Content-Type": "text/plain; charset=UTF-8"}
        for item in entries:
            po.append(item if isinstance(item, polib.POEntry) else polib.POEntry(**item))
        path = self.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if metadata:
            po.save(path)
        else:
            # Serialize valid headerless custom fragments using real POEntry.
            path.write_text("\n".join(str(entry) for entry in po), encoding="utf-8")
        return path

    def main(self, name, args=()):
        """Execute original bytes, relocating only path-derived fixture metadata."""
        source = SOURCE / (name + ".py")
        relocated = self.home / "localization/tools" / source.name
        relocated.parent.mkdir(parents=True, exist_ok=True)
        stdout, stderr, pauses = io.StringIO(), io.StringIO(), []
        def system(command):
            if command != "pause":
                raise AssertionError("Unexpected external command: " + command)
            pauses.append(command)
            return 0
        namespace = {"__name__": "__main__", "__file__": str(relocated), "__package__": None}
        with patch.object(sys, "argv", [str(source), *map(str, args)]), patch.object(os, "system", system), \
                redirect_stdout(stdout), redirect_stderr(stderr):
            exec(compile(source.read_bytes(), str(source), "exec"), namespace)
        return stdout.getvalue(), stderr.getvalue(), pauses

    def test_message_keys_and_initial_state(self):
        message = P.Msg()
        self.assertIsNone(message.msgCtxt)
        self.assertIsNone(message.msgId)
        self.assertIsNone(message.msgIdPlural)
        self.assertIsNone(message.msgStr)
        self.assertIsNone(message.msgStrPlural)
        self.assertEqual(message.lines, [])
        self.assertEqual(P.getMsgKeyRaw("", "same"), "same")
        self.assertEqual(P.getMsgKeyRaw("menu", "same"), "menu{+}same")
        message.msgId = "same"
        self.assertEqual(P.getMsgKey(message), "same")
        message.msgCtxt = "menu"
        self.assertEqual(P.getMsgKey(message), "menu{+}same")

    def test_parser_context_plural_continuations_and_exact_round_trip(self):
        contents = '# translator\nmsgctxt "menu"\n" context"\nmsgid "one "\n"thing"\nmsgid_plural "many "\n"things"\nmsgstr[0] "une "\n"chose"\nmsgstr[1] "plusieurs "\n"choses"\n\nmsgid "plain"\nmsgstr "value"\n\n'
        messages, invalid, output = self.read(contents)
        self.assertEqual(invalid, [])
        self.assertEqual(output, "")
        self.assertEqual(len(messages), 2)
        first = messages[0]
        self.assertEqual((first.msgCtxt, first.msgId, first.msgIdPlural, first.msgStr, first.msgStrPlural),
                         ("menu context", "one thing", "many things", "une chose", "plusieurs choses"))
        target = self.home / "roundtrip.po"
        P.saveMsgList(messages, target)
        self.assertEqual(target.read_text(), contents.rstrip("\n") + "\n")
        P.saveMsgList([], target)
        self.assertEqual(target.read_text(), "")

    def test_parser_comments_header_and_vanished_variants(self):
        header = 'msgid ""\nmsgstr ""\n"Project-Id-Version: test\\n"\n\n'
        contents = '\n\n# standalone comment\n\n' + header + '#~ msgid "gone"\n#~ msgstr "old"'
        messages, invalid, output = self.read(contents)
        self.assertEqual((messages, invalid, output), ([], [], ""))
        messages, invalid, output = self.read(contents, vanished=True, comments=True)
        self.assertEqual(len(messages), 3)
        self.assertEqual(invalid, [])
        self.assertEqual(messages[0].lines, ['# standalone comment\n'])
        self.assertEqual(messages[1].msgId, "")
        self.assertEqual(messages[2].msgId, "gone")
        self.assertEqual(messages[2].msgStr, "old")
        messages, invalid, output = self.read('msgid ""\nmsgstr ""\n"Other: value\\n"\n')
        self.assertEqual(len(invalid), 1)
        self.assertIn("invalid message", output)
        self.assertEqual(self.read("")[:2], ([], []))

    def test_parser_rejects_duplicate_and_unquoted_fields(self):
        fields = ["msgctxt", "msgid", "msgid_plural", "msgstr", "msgstr[0]", "msgstr[1]"]
        for field in fields:
            with self.subTest(field=field, kind="duplicate"):
                messages, invalid, output = self.read(f'{field} "first"\n{field} "second"\n')
                self.assertEqual(messages, [])
                self.assertEqual(len(invalid), 1)
                self.assertIn("invalid message", output)
            with self.subTest(field=field, kind="unquoted"):
                self.assertEqual(len(self.read(f'{field} unquoted\n')[1]), 1)
        for contents in ['"orphan"\n', '# comment\n"orphan"\n', 'nonsense\n', 'msgid "a"\n']:
            self.assertEqual(len(self.read(contents)[1]), 1)
        message = P.Msg()
        self.assertFalse(P._procLineWithKey('"not-terminated', message, "msgId"))
        self.assertFalse(P._procLineWithKey('not-started"', message, "msgId"))

    def test_parser_malformed_bare_keyword_and_empty_value_raise_index_error(self):
        for keyword in ["msgctxt", "msgid", "msgid_plural", "msgstr", "msgstr[0]", "msgstr[1]"]:
            with self.subTest(keyword=keyword):
                with self.assertRaises(IndexError):
                    self.read(keyword + "\n")
        with self.assertRaises(IndexError):
            P._procLineWithKey("", P.Msg(), "msgId")
        with self.assertRaises(FileNotFoundError):
            P.readMsgList(self.home / "missing.po", False)

    def test_diff_respects_context_and_order(self):
        left, _, _ = self.read('msgid "same"\nmsgstr "a"\n\nmsgctxt "menu"\nmsgid "same"\nmsgstr "b"\n\nmsgid "last"\nmsgstr "c"\n')
        right = [left[0]]
        self.assertEqual(modules["diffByMsgId"]._diffMsgList(left, right), left[1:])
        self.assertEqual(modules["diffByMsgId"]._diffMsgList([], left), [])
        self.assertEqual(modules["diffByMsgId"]._diffMsgList(left, left), [])

    def test_extract_ids_keeps_existing_context_concatenation(self):
        messages, _, _ = self.read('msgid "plain"\nmsgstr "a"\n\nmsgctxt "menu"\nmsgid "item"\nmsgstr "b"\n')
        output = self.home / "ids.txt"
        modules["extractMsgId"]._saveMsgId(messages, output)
        self.assertEqual(output.read_text(), "plain\n\nmenuitem\n\n")

    def test_unfinished_singular_and_plural(self):
        messages, _, _ = self.read('msgid "empty"\nmsgstr ""\n\nmsgid "done"\nmsgstr "value"\n\nmsgid "single"\nmsgid_plural "plural"\nmsgstr[0] "one"\nmsgstr[1] ""\n\nmsgid "complete"\nmsgid_plural "complete plural"\nmsgstr[0] "one"\nmsgstr[1] "many"\n')
        tool = modules["getUnfinishedMsg"]
        self.assertEqual(tool._getUnfinishedMsg(messages), [messages[0], messages[2]])
        self.assertFalse(tool._hasMsgStrPlural(messages[1]))
        self.assertTrue(tool._hasMsgStrPlural(messages[2]))

    def test_fuzzy_removal_requires_fuzzy_and_previous_id(self):
        tool = modules["removeFuzzyMsgStr"]
        contents = '#, fuzzy\n#| msgid "previous"\n# translator\nmsgctxt "menu"\nmsgid "new "\n"id"\nmsgstr "old "\n"translation"\n\n#, fuzzy\nmsgid "keep fuzzy"\nmsgstr "kept"\n\n#| msgid "previous"\nmsgid "keep previous"\nmsgstr "kept too"\n'
        messages, invalid, _ = self.read(contents)
        self.assertEqual(invalid, [])
        result = tool._removeFuzzyMsgStr(messages)
        self.assertIs(result[0], messages[0])
        self.assertEqual(result[0].msgStr, "")
        self.assertEqual(result[0].lines, ['msgctxt "menu"\n', 'msgid "new "\n', '"id"\n', 'msgstr ""\n'])
        self.assertEqual(result[1].msgStr, "kept")
        self.assertEqual(result[2].msgStr, "kept too")
        plural, _, _ = self.read('#, fuzzy\n#| msgid "previous"\nmsgid "one"\nmsgid_plural "many"\nmsgstr[0] "a"\n"b"\nmsgstr[1] "c"\n"d"\n')
        tool._removeFuzzyMsgStr(plural)
        self.assertEqual(plural[0].lines[-2:], ['msgstr[0] ""\n', 'msgstr[1] ""\n'])
        self.assertEqual(plural[0].msgStrPlural, "cd")

    def test_export_po_to_xlsx_keeps_context_comments_and_fuzzy_row_gap(self):
        source = self.po("source.po", [
            dict(msgctxt="menu", msgid="hello", msgstr="bonjour", comment="translator note"),
            dict(msgid="guess", msgstr="guessed", flags=["fuzzy"]), dict(msgid="unfinished", msgstr="")])
        target = self.home / "export.xlsx"
        modules["convertPoToXlsx"].convertPoToXlsx(source, target)
        book = openpyxl.load_workbook(target)
        sheet = book.active
        self.assertEqual(list(sheet.values), [("msgctxt", "msgid", "msgstr", "comments"),
            ("menu", "hello", "bonjour", "translator note"), (None, None, None, None),
            (None, "unfinished", None, None)])
        self.assertEqual(sheet.column_dimensions["A"].width, 25)
        self.assertEqual(sheet.column_dimensions["D"].width, 50)
        for row in sheet:
            for cell in row:
                self.assertEqual((cell.alignment.horizontal, cell.alignment.vertical), ("center", "center"))
        book.close()

    def test_export_unfinished_filters_fuzzy_and_records_plural_limitation(self):
        source = self.po("unfinished.po", [dict(msgid="done", msgstr="value"),
            dict(msgid="todo", msgstr="", msgctxt="menu", comment="note"),
            dict(msgid="guess", msgstr="", flags=["fuzzy"]),
            dict(msgid="one", msgid_plural="many", msgstr_plural={0:"one",1:"many"})])
        target = self.home / "unfinished.xlsx"
        modules["AutoGetUnfinishedXlsx"]._getUnfinishedXlsx(source, target)
        book = openpyxl.load_workbook(target)
        rows = list(book.active.values)
        self.assertEqual(rows[1], ("menu", "todo", None, "note"))
        self.assertEqual(rows[2][1], "one")
        self.assertEqual(len(rows), 5)
        self.assertTrue(all(row[1] not in {"done", "guess"} for row in rows[1:]))
        book.close()

    def test_xlsx_to_po_with_context_numeric_values_and_blank_rows(self):
        source = self.workbook("context.xlsx", [["msgctxt", "msgid", "msgstr"],
            ["menu", "Hello", "Salut"], [None, "Blank", None], ["ignored", None, "skip"], [42, 123, 456]])
        target = self.home / "context.po"
        modules["convertXlsxToPo"]._convertXlsxToPo(source, target)
        parsed = polib.pofile(target)
        self.assertEqual([(e.msgctxt, e.msgid, e.msgstr) for e in parsed],
                         [("menu", "Hello", "Salut"), (None, "Blank", ""), ("42", "123", "456")])
        source = self.workbook("simple.xlsx", [["msgid", "msgstr"], ["One", "Un"], [None, "skip"], ["Empty", None]])
        modules["convertXlsxToPo"]._convertXlsxToPo(source, target)
        self.assertEqual([(e.msgctxt, e.msgid, e.msgstr) for e in polib.pofile(target)],
                         [(None, "One", "Un"), (None, "Empty", "")])

    def test_multi_language_conversion_decodes_quoted_escape_sequences(self):
        tool = modules["convertXlsxToMultiPo"]
        self.assertEqual(tool._getSrcMsgid('"first\\n"\n"second\\t\\u03bb"'), "first\nsecond\tλ")
        self.assertEqual(tool._getSrcMsgid(""), "")
        source = self.workbook("multi.xlsx", [["index", "source", "fr", "de"],
            [1, '"Hello\\nWorld"', "Bonjour", "Hallo"], [2, '"Empty"', None, None]])
        book = openpyxl.load_workbook(source)
        target = self.home / "multi.po"
        tool._convertXlsxToPo(book.active, 2, 3, target)
        self.assertEqual([(e.msgid, e.msgstr) for e in polib.pofile(target)],
                         [("Hello\nWorld", "Bonjour"), ("Empty", "")])
        book.close()

    def test_multi_language_blank_numeric_and_non_ascii_source_fail_before_null_guard(self):
        tool = modules["convertXlsxToMultiPo"]
        for value, error in [(None, AttributeError), (123, AttributeError), ("你好", UnicodeEncodeError)]:
            with self.subTest(value=value):
                book = openpyxl.Workbook()
                book.active.append(["source", "translation"])
                book.active.append([value, "translated"])
                with self.assertRaises(error):
                    tool._convertXlsxToPo(book.active, 1, 2, self.home / "invalid.po")
                book.close()

    def test_xlsx_map_context_escaping_duplicates_and_blank_cells(self):
        source = self.workbook("map.xlsx", [["msgctxt", "msgid", "msgstr"],
            [None, "id", "first"], ["ctx", "id", "other"], [None, "id", 'last\n\r\t\\"'],
            ["skip", None, "unused"], [None, "empty", None]])
        self.assertEqual(M._getXlsxMsgStrMap(source), {"id": 'last\\n\\r\\t\\\\\\"', "ctx{+}id": "other", "empty": ""})
        source = self.workbook("map-simple.xlsx", [["msgid", "msgstr"], ["plain", "value"], [None, "skip"], ["empty", None]])
        self.assertEqual(M._getXlsxMsgStrMap(source), {"plain": "value", "empty": ""})

    def test_translation_wrapping_boundaries_newlines_spaces_hyphens_and_nonspace(self):
        inputs = ["", "a" * 72, "a" * 73, "line\\n", "first\\nsecond", "a" * 79,
                  "a" * 80, "a" * 79 + "\\ntail", "word " * 30, "prefix-" * 20]
        for value in inputs:
            for split in [False, True]:
                if split and len(value) > 79 and " " not in value and "-" not in value and "\\n" not in value[:78]:
                    continue
                with self.subTest(length=len(value), split=split):
                    lines = []
                    with deadline():
                        M._appendMsgStrLines(lines, value, split)
                    parsed, invalid, _ = self.read('msgid "wrapped"\n' + "".join(lines))
                    self.assertEqual(invalid, [])
                    self.assertEqual(parsed[0].msgStr, value)
        lines = []
        M._appendMsgStrLines(lines, "tail\\n", False)
        self.assertEqual(lines, ['msgstr ""\n', '"tail\\n"\n'])

    def test_translation_wrapping_long_unbroken_word_does_not_make_progress(self):
        lines = []
        with self.assertRaises(DeadlineExceeded):
            with deadline():
                M._appendMsgStrLines(lines, "x" * 100, True)
        self.assertGreater(len(lines), 2)
        self.assertEqual(lines[0], 'msgstr ""\n')
        self.assertTrue(all(line == '"' + "x" * 100 + '"\n' for line in lines[1:]))

    def test_replace_translation_lines_retains_metadata_and_original_plural_behavior(self):
        messages, _, _ = self.read('# note\nmsgctxt "menu"\nmsgid "one"\n" item"\nmsgstr "old"\n" text"\n')
        self.assertEqual(M._getNewMsgLines(messages[0], "new", True),
                         ['# note\n', 'msgctxt "menu"\n', 'msgid "one"\n', '" item"\n', 'msgstr "new"\n'])
        plural, _, _ = self.read('msgid "one"\nmsgid_plural "many"\nmsgstr[0] "first"\n" continued"\nmsgstr[1] "second"\n')
        self.assertEqual(M._getNewMsgLines(plural[0], "replacement", False), ['msgid "one"\n', 'msgid_plural "many"\n'])

    def test_merge_xlsx_applies_updates_keeps_empty_identical_and_unlisted_values(self):
        source = self.workbook("merge.xlsx", [["msgctxt", "msgid", "msgstr"],
            [None, "change", "new"], [None, "keep", "same"], [None, "blank", None]])
        dest = self.po("dest.po", [dict(msgid="change",msgstr="old"), dict(msgid="keep",msgstr="same"),
            dict(msgid="blank",msgstr="preserved"), dict(msgid="unlisted",msgstr="also kept")])
        M._mergeXlsx(source, dest, True)
        self.assertEqual({entry.msgid:entry.msgstr for entry in polib.pofile(dest)},
                         {"change":"new","keep":"same","blank":"preserved","unlisted":"also kept"})
        self.assertTrue((self.home / "temp.po").exists())

    def test_merge_xlsx_unknown_ids_or_bad_po_leave_destination_unchanged(self):
        source = self.workbook("merge.xlsx", [["msgid", "msgstr"], ["unknown", "new"]])
        dest = self.po("dest.po", [dict(msgid="existing",msgstr="old")])
        original = dest.read_bytes()
        output = io.StringIO()
        with redirect_stdout(output):
            M._mergeXlsx(source, dest, False)
        self.assertIn("not found", output.getvalue())
        self.assertEqual(dest.read_bytes(), original)
        self.assertFalse((self.home / "temp.po").exists())
        dest.write_text('msgid "broken"\n')
        output = io.StringIO()
        with redirect_stdout(output):
            M._mergeXlsx(source, dest, False)
        self.assertIn("bad po file", output.getvalue())
        self.assertEqual(dest.read_text(), 'msgid "broken"\n')

    def test_merge_xlsx_preserves_context_and_escaped_values_but_drops_metadata(self):
        identifier = 'line\n"quoted"'
        translation = 'résumé\nnext\t\\"end'
        source = self.workbook("context-merge.xlsx", [["msgctxt", "msgid", "msgstr"], ["menu", identifier, translation]])
        dest = self.po("context-merge.po", [dict(msgctxt="menu", msgid=identifier, msgstr="old"),
            dict(msgctxt="dialog", msgid=identifier, msgstr="other context")], metadata=True)
        M._mergeXlsx(source, dest, True)
        parsed = polib.pofile(dest)
        self.assertEqual(parsed.find(identifier, msgctxt="menu").msgstr, translation)
        self.assertEqual(parsed.find(identifier, msgctxt="dialog").msgstr, "other context")
        self.assertEqual(parsed.metadata, {})
        first = dest.read_bytes()
        M._mergeXlsx(source, dest, True)
        self.assertEqual(dest.read_bytes(), first)

    def test_merge_xlsx_numeric_cells_fail_before_writing_destination(self):
        dest = self.po("numeric.po", [dict(msgid="key", msgstr="preserved")])
        original = dest.read_bytes()
        for row in [[123, "key", "value"], [None, 123, "value"], [None, "key", 123]]:
            with self.subTest(row=row):
                source = self.workbook("numeric.xlsx", [["msgctxt", "msgid", "msgstr"], row])
                with self.assertRaises(AttributeError):
                    M._mergeXlsx(source, dest, False)
                self.assertEqual(dest.read_bytes(), original)
                self.assertFalse((self.home / "temp.po").exists())

    def test_merge_xlsx_temporary_output_open_failure_preserves_destination(self):
        dest = self.po("destination.po", [dict(msgid="key", msgstr="old")])
        source = self.workbook("source.xlsx", [["msgid", "msgstr"], ["key", "new"]])
        original = dest.read_bytes()
        (self.home / "temp.po").mkdir()
        with self.assertRaises(IsADirectoryError):
            M._mergeXlsx(source, dest, False)
        self.assertEqual(dest.read_bytes(), original)

    def test_replace_dest_po_matches_context_and_retains_unmatched_entries(self):
        original = self.po("orca.po", [dict(msgid="same",msgstr="base"),
            dict(msgctxt="menu",msgid="same",msgstr="context base"), dict(msgid="keep",msgstr="kept")], metadata=True)
        replacements = self.po("replace.po", [dict(msgctxt="menu",msgid="same",msgstr="context replacement"),
            dict(msgid="missing",msgstr="ignored")])
        output = io.StringIO()
        with redirect_stdout(output):
            D._replaceMsgStr(original, replacements)
        self.assertIn("msgid not found: missing", output.getvalue())
        parsed = polib.pofile(original)
        self.assertEqual(parsed.find("same").msgstr, "base")
        self.assertEqual(parsed.find("same",msgctxt="menu").msgstr, "context replacement")
        self.assertEqual(parsed.find("keep").msgstr, "kept")
        self.assertEqual(parsed.metadata["Project-Id-Version"], "test")

    def test_replace_dest_rejects_each_invalid_input(self):
        valid = self.po("valid.po", [dict(msgid="key",msgstr="value")])
        broken = self.text("broken.po", 'msgid "broken"\n')
        for left, right in [(broken, valid), (valid, broken)]:
            with self.subTest(left=left.name):
                original = left.read_bytes()
                with redirect_stdout(io.StringIO()):
                    with self.assertRaises(D.MyException):
                        D._replaceMsgStr(left,right)
                self.assertEqual(left.read_bytes(), original)

    def test_append_dest_no_duplicates_cross_duplicates_and_internal_duplicates(self):
        orca = self.po("orca.po", [dict(msgid="base",msgstr="base text")])
        ff = self.po("ff.po", [dict(msgid="custom",msgstr="custom text")])
        output = self.home / "joined.po"
        D._appendPo(orca, ff, output)
        self.assertEqual([entry.msgid for entry in polib.pofile(output)], ["base","custom"])
        self.assertEqual(output.read_text(), orca.read_text() + "\n" + ff.read_text())
        for entries in [[dict(msgid="base",msgstr="duplicate")],
                        [dict(msgid="one",msgstr="a"),dict(msgid="one",msgstr="b")]]:
            ff = self.po("ff.po", entries)
            original = output.read_bytes()
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(D.MyException,"duplicate"):
                    D._appendPo(orca,ff,output)
            self.assertEqual(output.read_bytes(), original)
        ff.write_text('msgid "invalid"\n')
        original = output.read_bytes()
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(D.MyException,"bad input"):
                D._appendPo(orca,ff,output)
        self.assertEqual(output.read_bytes(), original)

    def test_append_dest_does_not_reject_invalid_base_records(self):
        orca = self.text("orca.po", 'msgid "broken"\n')
        ff = self.po("ff.po", [dict(msgid="custom",msgstr="text")])
        output = self.home / "joined.po"
        with redirect_stdout(io.StringIO()):
            D._appendPo(orca,ff,output)
        self.assertIn('msgid "broken"',output.read_text())
        self.assertIn('msgid "custom"',output.read_text())

    def test_simple_command_mains_success_and_caught_missing_arguments(self):
        valid = self.po("input.po", [dict(msgid="one",msgstr=""),dict(msgctxt="menu",msgid="two",msgstr="done")])
        rhs = self.po("rhs.po",[dict(msgid="one",msgstr="")])
        cases = [("extractMsgId",[valid],self.home/"msgId.txt"),
                 ("getUnfinishedMsg",[valid],self.home/"localization/tools/unfinished.po"),
                 ("removeFuzzyMsgStr",[valid],self.home/"removeFuzzy.po"),
                 ("diffByMsgId",[valid,rhs],self.home/"localization/tools/diff.po")]
        for name,args,expected in cases:
            with self.subTest(name=name,kind="success"):
                out,error,pauses=self.main(name,args)
                self.assertEqual(error,"")
                self.assertEqual(pauses,[])
                self.assertTrue(expected.is_file())
            with self.subTest(name=name,kind="error"):
                out,error,pauses=self.main(name)
                self.assertIn("IndexError",error)
                self.assertEqual(pauses,["pause"])

    def test_simple_command_mains_write_invalid_record_sidecars(self):
        invalid = self.text("invalid.po", 'msgid "bad"\n\nmsgid "good"\nmsgstr ""\n')
        for name in ["extractMsgId","getUnfinishedMsg","removeFuzzyMsgStr"]:
            out,error,pauses=self.main(name,[invalid])
            self.assertEqual(error,"")
            self.assertIn("invalid message",out)
            self.assertEqual((self.home/"localization/tools/invalid.po").read_text(),'msgid "bad"\n')
        out,error,pauses=self.main("diffByMsgId",[invalid,invalid])
        self.assertEqual(error,"")
        for side in ["lhsInvalid.po","rhsInvalid.po"]:
            self.assertEqual((self.home/"localization/tools"/side).read_text(),'msgid "bad"\n')

    def test_conversion_command_mains_success_and_missing_arguments(self):
        # Reconstructed from the retained case description and original CLI code.
        source = self.po("cli.po",[dict(msgid="Hello",msgstr="Salut")])
        out,error,pauses=self.main("convertPoToXlsx",[source])
        self.assertEqual((error,pauses),("",[]))
        self.assertTrue((self.home/"cli.xlsx").is_file())
        out,error,pauses=self.main("convertXlsxToPo",[self.home/"cli.xlsx"])
        self.assertEqual((error,pauses),("",[]))
        self.assertEqual(polib.pofile(self.home/"cli.po")[0].msgstr,"Salut")
        multi=self.workbook("cli-multi.xlsx",[["index","source","fr","de"],[1,'"Hello"',"Bonjour","Hallo"]])
        out,error,pauses=self.main("convertXlsxToMultiPo",[multi])
        self.assertEqual((error,pauses),("",[]))
        self.assertEqual(polib.pofile(self.home/"cli-multi_fr.po")[0].msgstr,"Bonjour")
        self.assertEqual(polib.pofile(self.home/"cli-multi_de.po")[0].msgstr,"Hallo")
        for name in ["convertPoToXlsx","convertXlsxToPo","convertXlsxToMultiPo"]:
            out,error,pauses=self.main(name)
            self.assertIn("IndexError",error)
            self.assertEqual(pauses,["pause"])

    def automatic_po_inputs(self):
        # Reconstructed temporary fixtures, never the real localization tree.
        for language in ["de","en","es","fr","ja","ko","lt"]:
            self.po(f"localization/flashforge/{language}/flashforge_{language}.po",[dict(msgid="key",msgstr="")])

    def test_auto_export_mains_all_languages_and_error_paths(self):
        self.automatic_po_inputs()
        for name,prefix in [("AutoConvertToXlsx","flashforge_all_"),("AutoGetUnfinishedXlsx","flashforge_")]:
            out,error,pauses=self.main(name)
            self.assertEqual((error,pauses),("",[]))
            for language in ["de","en","es","fr","ja","ko","lt"]:
                self.assertTrue((self.home/f"localization/tools/{prefix}{language}.xlsx").is_file())
        (self.home/"localization/flashforge/de/flashforge_de.po").unlink()
        for name in ["AutoConvertToXlsx","AutoGetUnfinishedXlsx"]:
            out,error,pauses=self.main(name)
            self.assertIn("Traceback",error)
            self.assertEqual(pauses,["pause"])

    def test_auto_merge_xlsx_main_existing_missing_and_invalid_workbooks(self):
        self.automatic_po_inputs()
        for language,value in [("de","new value"),("ja","日本語")]:
            self.workbook(f"localization/tools/flashforge_{language}.xlsx",[["msgid","msgstr"],["key",value]])
        out,error,pauses=self.main("AutoMergeXlsx")
        self.assertEqual(error,"")
        self.assertEqual(pauses,["pause"])
        self.assertIn("not found",out)
        self.assertEqual(polib.pofile(self.home/"localization/flashforge/de/flashforge_de.po")[0].msgstr,"new value")
        self.assertEqual(polib.pofile(self.home/"localization/flashforge/ja/flashforge_ja.po")[0].msgstr,"日本語")
        (self.home/"localization/tools/flashforge_de.xlsx").write_bytes(b"invalid workbook")
        out,error,pauses=self.main("AutoMergeXlsx")
        self.assertIn("Traceback",error)
        self.assertEqual(pauses,["pause"])

    def auto_dest_inputs(self):
        for language in ["de","en","es","fr","ja","ko","lt","ru","zh_CN"]:
            self.po(f"localization/flashforge/{language}/flashforge_{language}.po",[dict(msgid="custom",msgstr="custom text")])
            (self.home/f"resources/i18n/{language}").mkdir(parents=True,exist_ok=True)
            if language != "ru":
                self.po(f"localization/i18n/{language}/OrcaSlicer_{language}.po",[dict(msgid="base",msgstr="old")])
            if language in ["de","en","es","fr","ja","ko","zh_CN"]:
                self.po(f"localization/flashforge/{language}/orca_{language}.po",[dict(msgid="base",msgstr="replacement")])

    def test_auto_merge_destination_main_replacement_append_and_copy(self):
        self.auto_dest_inputs()
        out,error,pauses=self.main("AutoMergeDestPo")
        self.assertEqual(error,"")
        self.assertEqual(pauses,["pause"])
        for language in ["de","en","es","fr","ja","ko","lt","ru","zh_CN"]:
            parsed=polib.pofile(self.home/f"resources/i18n/{language}/Orca-Flashforge_{language}.po")
            if language=="ru":
                self.assertEqual([e.msgid for e in parsed],["custom"])
            else:
                self.assertEqual(parsed.find("base").msgstr,"old" if language=="lt" else "replacement")
                self.assertEqual(parsed.find("custom").msgstr,"custom text")

    def test_auto_merge_destination_main_known_and_generic_exceptions(self):
        self.auto_dest_inputs()
        bad=self.home/"localization/flashforge/de/flashforge_de.po"
        bad.write_text('msgid "base"\nmsgstr "duplicate"\n')
        out,error,pauses=self.main("AutoMergeDestPo")
        self.assertIn("duplicate msgid",out)
        self.assertEqual(error,"")
        self.assertEqual(pauses,["pause","pause"])
        (self.home/"localization/i18n/de/OrcaSlicer_de.po").unlink()
        out,error,pauses=self.main("AutoMergeDestPo")
        self.assertIn("FileNotFoundError",error)
        self.assertEqual(pauses,["pause"])


if __name__ == "__main__":
    unittest.main()
