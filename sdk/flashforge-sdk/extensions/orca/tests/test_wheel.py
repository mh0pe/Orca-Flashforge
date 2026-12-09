import base64
import csv
import hashlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
import zipfile

SPEC = importlib.util.spec_from_file_location("wheel_backend", Path(__file__).parents[1] / "wheel_backend.py")
BACKEND = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BACKEND)


class WheelTests(unittest.TestCase):
    def test_portable_wheel_has_explicit_entry_dependency_license_and_valid_record(self):
        with tempfile.TemporaryDirectory() as temporary:
            wheel = BACKEND.build(Path(temporary))
            self.assertTrue(wheel.name.endswith("py3-none-any.whl"))
            with zipfile.ZipFile(wheel) as archive:
                metadata = archive.read(BACKEND.DIST_INFO + "/METADATA").decode()
                self.assertIn("Import-Name: flashforge_orca\n", metadata)
                self.assertIn("Requires-Dist: flashforge-sdk-native==0.1.0\n", metadata)
                self.assertIn("GNU AFFERO GENERAL PUBLIC LICENSE", archive.read(BACKEND.DIST_INFO + "/licenses/LICENSE.txt").decode())
                record = archive.read(BACKEND.DIST_INFO + "/RECORD").decode()
                for filename, encoded_hash, length in csv.reader(io.StringIO(record)):
                    if not encoded_hash:
                        continue
                    content = archive.read(filename)
                    expected = base64.urlsafe_b64encode(hashlib.sha256(content).digest()).rstrip(b"=").decode()
                    self.assertEqual(encoded_hash, "sha256=" + expected)
                    self.assertEqual(int(length), len(content))

    def test_rebuilding_unchanged_portable_wheel_is_byte_reproducible(self):
        with tempfile.TemporaryDirectory() as temporary:
            wheel = BACKEND.build(Path(temporary))
            before = wheel.read_bytes()
            self.assertEqual(BACKEND.build(Path(temporary)).read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
