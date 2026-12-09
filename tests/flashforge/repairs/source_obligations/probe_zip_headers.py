"""Record worksheet ZIP headers for the standard or an explicitly selected writer."""
from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
from zipfile import ZipFile

import openpyxl


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--writer", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    book = openpyxl.Workbook()
    book.properties.created = datetime.datetime(2001, 2, 3, 4, 5, 6)
    book.active.append(["ordinary", 42, True, "=B1*2"])
    target = output / "ordinary.xlsx"
    if args.writer is None:
        book.save(target)
        writer_hash = None
    else:
        source = args.writer.resolve()
        spec = importlib.util.spec_from_file_location("selected_xlsx_writer", source)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.save_workbook(book, target)
        writer_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    book.close()
    with ZipFile(target) as archive:
        info = archive.getinfo("xl/worksheets/sheet1.xml")
        contents = archive.read(info)
        central = {field: getattr(info, field) for field in
                   ("extract_version", "create_version", "create_system", "external_attr",
                    "compress_type", "flag_bits", "CRC", "file_size", "compress_size")}
        central["extra_hex"] = info.extra.hex()
    with target.open("rb") as stream:
        stream.seek(info.header_offset)
        header = list(struct.unpack("<4s5H3I2H", stream.read(30)))
        assert header[0] == b"PK\x03\x04"
        name = stream.read(header[9])
        extra = stream.read(header[10])
    header[0] = header[0].hex()
    normalized = list(header)
    normalized[4:6] = [0, 0]
    report = {"scope": "Observed ZIP format; no Excel application was executed",
              "openpyxl": openpyxl.__version__, "xml_writer": openpyxl.xml.functions.xmlfile.__module__,
              "selected_writer_sha256": writer_hash,
              "xlsx_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
              "worksheet_sha256": hashlib.sha256(contents).hexdigest(),
              "central_header": central, "local_header": header,
              "local_header_without_timestamp": normalized,
              "local_filename_hex": name.hex(), "local_extra_hex": extra.hex()}
    (output / "results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
