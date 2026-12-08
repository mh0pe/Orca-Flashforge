"""Reproduce the recorded Windows fixture failure with explicit XML text streams."""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
from xml.etree import ElementTree

import et_xmlfile

HERE = Path(__file__).resolve().parent
FIXTURE = HERE.parents[1] / "test_localization_repairs.py"
spec = importlib.util.spec_from_file_location("fixture_under_test", FIXTURE)
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)

report_path = HERE / "windows-ci-results.json"
recorded = json.loads(report_path.read_text())
failure = next(detail for detail in recorded["failures"]
               if detail.startswith("test_workbook_fixture_preserves_xml_carriage_return_characters"))
match = re.search(r"AssertionError: Lists differ: (.*?) != (.*?)\n", failure)
observed_actual, observed_expected = map(ast.literal_eval, match.groups())
assert recorded["xml_backend"]["xmlfile_module"] == "et_xmlfile.xmlfile"
assert recorded["xml_backend"]["lxml_enabled"] is False
assert recorded["versions"]["et_xmlfile"] == et_xmlfile.__version__ == "2.0.0"

rows = [[value] for value in observed_expected]
ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
sheet = ElementTree.Element(ns + "worksheet")
data = ElementTree.SubElement(sheet, ns + "sheetData")
for row_number, row in enumerate(rows, 1):
    element = ElementTree.SubElement(data, ns + "row", {"r": str(row_number)})
    cell = ElementTree.SubElement(element, ns + "c", {"r": f"A{row_number}", "t": "inlineStr"})
    inline = ElementTree.SubElement(cell, ns + "is")
    ElementTree.SubElement(inline, ns + "t").text = row[0]

def values(xml):
    return [node.text for node in ElementTree.fromstring(xml).iter(ns + "t")]

results = []
for transport_newline in ("\n", "\r\n"):
    buffer = io.BytesIO()
    stream = io.TextIOWrapper(buffer, encoding="utf-8", newline=transport_newline)
    with et_xmlfile.xmlfile(stream, encoding="unicode") as writer:
        writer.write(sheet)
    stream.flush()
    raw = buffer.getvalue()
    old_actual = values(raw.replace(b"\r", b"&#13;"))
    restored = fixture.restore_fixture_worksheet_text(raw, fixture.multiline_fixture_cells(rows))
    corrected_actual = values(restored)
    assert corrected_actual == observed_expected
    if transport_newline == "\r\n":
        assert old_actual == observed_actual
    else:
        assert old_actual == observed_expected
    results.append({"transport_newline": transport_newline,
                    "raw_xml": raw.decode("utf-8"),
                    "old_fixture_actual": old_actual,
                    "old_result_matches_windows_artifact": old_actual == observed_actual,
                    "restored_actual": corrected_actual,
                    "restored_matches_intended_input": corrected_actual == observed_expected})
    stream.close()

output = {"scope": "Local transport reproduction; not a native Windows execution",
          "windows_report_sha256": hashlib.sha256(report_path.read_bytes()).hexdigest(),
          "windows_checkout_commit": recorded["checkout_commit"],
          "windows_xml_backend": recorded["xml_backend"],
          "windows_versions": recorded["versions"],
          "fixture_sha256": hashlib.sha256(FIXTURE.read_bytes()).hexdigest(),
          "observed_expected": observed_expected, "observed_actual": observed_actual,
          "results": results}
(HERE / "transport-reproduction.json").write_text(json.dumps(output, indent=2) + "\n")
print(json.dumps({"status": "passed", "transport_modes": len(results),
                  "windows_failure_exactly_reproduced": True,
                  "restored_inputs_match": True}, indent=2))
