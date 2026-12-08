"""Record real exporter round trips against an explicitly selected source copy."""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
from pathlib import Path
import sys

import et_xmlfile
import openpyxl
import polib


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = args.source.resolve()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    sys.path.insert(0, str(source))
    sys.dont_write_bytecode = True
    values = ["ordinary", "\r", "\n", "\r\n", "\n\r", "\r\r\n\n",
              "before\rmiddle\r\nafter\t\\\"", "λ<&>\r\n漢"]
    results = []
    for name, function, unfinished in [("convertPoToXlsx", "convertPoToXlsx", False),
                                       ("AutoGetUnfinishedXlsx", "_getUnfinishedXlsx", True)]:
        module = importlib.import_module(name)
        po = polib.POFile()
        expected = []
        for index, value in enumerate(values):
            entry = polib.POEntry(msgctxt=f"context-{index}:{value}", msgid=f"id-{index}:{value}",
                                 msgstr="" if unfinished else f"translation-{index}:{value}",
                                 comment="ordinary comment")
            po.append(entry)
            expected.append([entry.msgctxt, entry.msgid, entry.msgstr or None, entry.comment])
        original = output / (name + ".po")
        converted = output / (name + ".xlsx")
        po.save(original)
        parsed = polib.pofile(original)
        assert [[entry.msgctxt, entry.msgid, entry.msgstr or None, entry.comment] for entry in parsed] == expected
        getattr(module, function)(original, converted)
        book = openpyxl.load_workbook(converted)
        try:
            actual = [list(row) for row in list(book.active.values)[1:]]
            types = [[cell.data_type for cell in row] for row in list(book.active.rows)[1:]]
        finally:
            book.close()
        results.append({"module": name, "function": function, "expected": expected, "actual": actual,
                        "cell_types": types, "roundtrip_equal": actual == expected,
                        "ordinary_row_unchanged": actual[0] == expected[0],
                        "source_sha256": hashlib.sha256((source / (name + ".py")).read_bytes()).hexdigest(),
                        "po_sha256": hashlib.sha256(original.read_bytes()).hexdigest(),
                        "xlsx_sha256": hashlib.sha256(converted.read_bytes()).hexdigest()})
    report = {"scope": "Local direct production calls; no fixture workbook rewriting",
              "source_directory": str(source), "python": sys.version,
              "openpyxl": openpyxl.__version__, "et_xmlfile": et_xmlfile.__version__, "polib": polib.__version__,
              "lxml_enabled": openpyxl.LXML, "xml_writer": openpyxl.xml.functions.xmlfile.__module__,
              "source_sha256": {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                                for path in sorted(source.glob("*.py"))}, "results": results}
    (output / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"xml_writer": report["xml_writer"],
                      "results": [{key: item[key] for key in ("module", "roundtrip_equal", "ordinary_row_unchanged")}
                                  for item in results]}, indent=2))


if __name__ == "__main__":
    main()
