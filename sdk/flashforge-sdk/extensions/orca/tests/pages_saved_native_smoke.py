"""Installed Pages import flow and actual Rust migration codec, without I/O."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import unittest

from fake_host import install
install()
import flashforge_sdk_native
from flashforge_orca import migration, pages
from flashforge_orca.config import DEFAULT_CONFIG, Settings
from pages_native_smoke import RecordingPage


class SavingPage(RecordingPage):
    def __init__(self):
        super().__init__()
        self.config = json.dumps(DEFAULT_CONFIG)
        self.saves = []
        self.persist = True

    def save_config(self, value):
        self.saves.append(value)
        self.config = value
        return self.persist


def source(name="Workshop"):
    return json.dumps({"local_machines": [{
        "dev_id": "saved-one", "dev_name": name, "dev_placement": "Desk 灯", "dev_pid": "0042",
        "password": "synthetic-row-secret", "host": "ignored.example"},
    ], "user_token": "synthetic-import-secret", "padding": "x" * 70000})


class NativeSavedPagesTests(unittest.TestCase):
    def setUp(self):
        self.page = SavingPage()
        self.page.on_load()

    def tearDown(self):
        self.page.on_unload()

    def result(self, operation, arguments=None):
        result = self.page.send(operation, arguments)
        self.assertTrue(result["ok"], result)
        return result["result"]

    def test_actual_codec_preview_apply_is_explicit_and_credentials_are_discarded(self):
        preview = self.result("saved.preview", {"payload": source()})
        self.assertEqual(self.page.saves, [])
        self.assertEqual(preview["devices"], [{
            "device_id": "saved-one", "name": "Workshop", "placement": "Desk 灯", "product_id": 42}])
        result = self.result("saved.apply", {"preview_id": preview["preview_id"]})
        self.assertTrue(result["saved"])
        self.assertEqual(self.result("saved.list")["devices"], preview["devices"])
        self.assertEqual(Settings.parse(self.page.config)["devices"], [])
        self.assertFalse(Settings.parse(self.page.config)["allow_plaintext"])
        self.assertEqual(self.page._contexts, {})
        self.assertIsNone(self.page._lan)
        self.assertIsNone(self.page._cloud)
        for secret in ("synthetic-import-secret", "synthetic-row-secret", "ignored.example"):
            self.assertNotIn(secret, json.dumps(self.page.responses))
            self.assertNotIn(secret, self.page.config)
        self.assertFalse(self.page.send("saved.apply", {"preview_id": preview["preview_id"]})["ok"])
        self.assertEqual(len(self.page.saves), 1)

        # Exercise the import-specific native envelope allowance through the
        # installed Python binding, including escaped source and existing rows.
        maximum = migration.MAX_IMPORT_BYTES
        empty = json.dumps({"local_machines": [], "padding": ""}, separators=(",", ":"))
        escaped = json.dumps({"local_machines": [], "padding": "\\" * ((maximum - len(empty)) // 2)},
                             separators=(",", ":"))
        escaped += " " * (maximum - len(escaped))
        self.assertEqual(len(escaped.encode()), maximum)
        settings = Settings.parse(self.page.config).values
        settings["saved_device_metadata"] = [
            {"device_id": f"device-{index}", "name": "\\" * 1024,
             "placement": "\\" * 1024, "product_id": None} for index in range(256)]
        self.page.config = json.dumps(settings)
        boundary = self.result("saved.preview", {"payload": escaped})
        self.assertEqual(len(boundary["devices"]), 256)
        self.assertEqual(boundary["added"], 0)
        self.assertEqual(len(self.page.saves), 1)
        self.assertEqual(self.page._contexts, {})

    def test_actual_codec_preserves_conflicts_and_import_is_idempotent(self):
        first = self.result("saved.preview", {"payload": source()})
        self.result("saved.apply", {"preview_id": first["preview_id"]})
        repeated = self.result("saved.preview", {"payload": source()})
        self.assertEqual((repeated["added"], repeated["unchanged"]), (0, 1))
        changed = source("Changed name") + "\n# MD5 checksum " + "0" * 32
        conflict = self.result("saved.preview", {"payload": changed})
        self.assertEqual(conflict["conflicts"], ["saved-one"])
        self.assertTrue(conflict["checksum_trailer_present"])
        self.assertEqual(conflict["devices"][0]["name"], "Workshop")
        self.result("saved.apply", {"preview_id": conflict["preview_id"]})
        self.assertEqual(self.result("saved.list")["devices"][0]["name"], "Workshop")

    def test_actual_persistence_failure_is_reported_without_replay_or_false_success(self):
        preview = self.result("saved.preview", {"payload": source()})
        self.page.persist = False
        result = self.page.send("saved.apply", {"preview_id": preview["preview_id"]})
        self.assertFalse(result["ok"])
        self.assertEqual(len(self.page.saves), 1)
        self.assertFalse(self.page.send("saved.apply", {"preview_id": preview["preview_id"]})["ok"])
        self.assertEqual(len(self.page.saves), 1)
        refreshed = self.result("saved.preview", {"payload": source()})
        self.assertEqual(refreshed["added"], 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", type=Path)
    args, remaining = parser.parse_known_args()
    program = unittest.main(argv=[sys.argv[0], *remaining], exit=False, verbosity=2)
    result = program.result
    receipt = {"schema_version": 1, "suite": "installed_native_pages_saved_import",
               "tests_run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
               "actual_orca_config_persistence": False, "host_save_callback": "contract_double",
               "native_package": flashforge_sdk_native.__file__, "network_operations": 0,
               "source_hashes": {module.__name__: hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()
                                 for module in (pages, migration)},
               "fixture_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    native_libraries = list(Path(flashforge_sdk_native.__file__).parent.glob("*.so"))
    native_libraries += list(Path(flashforge_sdk_native.__file__).parent.glob("*.pyd"))
    receipt["native_libraries"] = [
        {"file_name": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        for path in sorted(native_libraries)
    ]
    if args.receipt:
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        args.receipt.write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt))
    raise SystemExit(0 if result.wasSuccessful() else 1)
