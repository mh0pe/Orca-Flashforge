import hashlib,json,sys,tempfile
from pathlib import Path
from zipfile import ZipFile
import openpyxl
with tempfile.TemporaryDirectory() as directory:
 path=Path(directory)/"probe.xlsx"
 expected="last\n\r\t\\\""
 book=openpyxl.Workbook()
 book.active["A1"]=expected
 book.save(path)
 book.close()
 with ZipFile(path) as archive:
  xml=archive.read("xl/worksheets/sheet1.xml")
 book=openpyxl.load_workbook(path)
 actual=book.active["A1"].value
 book.close()
 print(json.dumps({"python":sys.version,"openpyxl":openpyxl.__version__,"lxml_enabled":openpyxl.LXML,"xmlfile_module":openpyxl.xml.functions.xmlfile.__module__,"expected":expected,"actual":actual,"roundtrip_equal":actual==expected,"literal_cr_count":xml.count(b"\r"),"cr_entity_count":xml.count(b"&#13;"),"worksheet_xml":xml.decode(),"worksheet_sha256":hashlib.sha256(xml).hexdigest()},indent=2))
