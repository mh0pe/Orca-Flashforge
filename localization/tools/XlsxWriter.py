"""Preserve worksheet text with either of openpyxl's XML serializers.

The exporters create ordinary read-write workbooks. Their cell values, types,
formulas and package members remain under openpyxl's normal writers; only the
worksheet byte sink changes. This adapter is verified with openpyxl 3.1.5.
"""
import datetime
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl.drawing.spreadsheet_drawing import SpreadsheetDrawing
from openpyxl.worksheet._writer import WorksheetWriter
from openpyxl.writer.excel import ExcelWriter


class _XmlByteWriter:
    def __init__(self, stream):
        self.stream = stream

    def write(self, data):
        # UTF-8 XML cannot contain a data CR in a multibyte codepoint. Existing
        # character references and all other serialized bytes are untouched.
        self.stream.write(data.replace(b"\r", b"&#13;"))
        return len(data)


class _TextPreservingExcelWriter(ExcelWriter):
    def write_worksheet(self, worksheet):
        worksheet._drawing = SpreadsheetDrawing()
        worksheet._drawing.charts = worksheet._charts
        worksheet._drawing.images = worksheet._images
        # A binary file-like sink makes et_xmlfile use newline='\n', avoiding
        # the native LF-to-CRLF translation of its filename/text-mode path.
        with TemporaryDirectory(prefix="localization-xlsx-") as directory:
            with NamedTemporaryFile(mode="wb", dir=directory, delete=False) as stream:
                writer = WorksheetWriter(worksheet, out=_XmlByteWriter(stream))
                try:
                    writer.write()
                finally:
                    writer.close()
            worksheet._rels = writer._rels
            # Match the original writer's known-size ZIP64 selection and
            # tempfile permissions. Small sheets retain ordinary ZIP headers.
            self._archive.write(stream.name, worksheet.path[1:])
        self.manifest.append(worksheet)


def save_workbook(workbook, filename):
    """Save an ordinary workbook without normalizing cell/formula CR or LF."""
    if workbook.read_only or workbook.write_only:
        raise TypeError("Localization export requires a regular read-write workbook")
    workbook.properties.modified = datetime.datetime.now(tz=datetime.timezone.utc).replace(tzinfo=None)
    with ZipFile(filename, "w", ZIP_DEFLATED, allowZip64=True) as archive:
        _TextPreservingExcelWriter(workbook, archive).write_data()
