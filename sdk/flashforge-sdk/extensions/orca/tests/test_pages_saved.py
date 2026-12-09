"""Saved-device Pages admission and cancellation, with the pure codec doubled."""

import copy
import json
import threading
import unittest
from unittest.mock import patch

from test_pages import PageOwner, RecordingPage
from flashforge_orca.constants import CANCELLED
from flashforge_orca.migration import MAX_IMPORT_BYTES
from flashforge_orca.pages import MAX_IMPORT_MESSAGE_BYTES


DEVICE = {"device_id": "saved-fixture", "name": "Workshop", "placement": "Desk", "product_id": 42}


class ImportNative:
    calls = []
    started = threading.Event()
    release = threading.Event()
    blocked = False

    def __init__(self, _):
        self.closed = False

    def call(self, operation, **arguments):
        self.calls.append(operation)
        if self.blocked:
            self.started.set()
            if not self.release.wait(3):
                raise AssertionError("import fixture was not released")
        return {"devices": copy.deepcopy(arguments["existing"] or [DEVICE]),
                "added": 0 if arguments["existing"] else 1,
                "unchanged": 1 if arguments["existing"] else 0,
                "conflicts": [], "checksum_trailer_present": False}

    def close(self):
        self.closed = True


class SavingPage(RecordingPage):
    def __init__(self, owner):
        super().__init__(owner)
        self.saves = []

    def save_config(self, value):
        self.saves.append(value)
        self.config = value
        return True


class SavedPagesTests(unittest.TestCase):
    def setUp(self):
        self.owner = PageOwner()
        self.page = SavingPage(self.owner)
        self.page.on_load()
        ImportNative.calls = []
        ImportNative.started.clear()
        ImportNative.release.clear()
        ImportNative.blocked = False
        self.codec = patch("flashforge_orca.migration.NativeContext", ImportNative)
        self.codec.start()

    def tearDown(self):
        ImportNative.release.set()
        self.page.on_unload()
        self.codec.stop()

    def test_larger_preview_has_its_own_bound_and_does_not_connect_or_save(self):
        payload = json.dumps({"padding": "x" * 70000, "user_token": "synthetic-source-secret",
                              "local_machines": []})
        result = self.page.send("saved.preview", {"payload": payload})
        self.assertTrue(result["ok"], result)
        self.assertEqual(self.page.saves, [])
        self.assertEqual(self.owner.calls, [])
        self.assertNotIn("synthetic-source-secret", json.dumps(self.page.messages))
        self.assertFalse(self.page.send("state", {"payload": payload})["ok"])
        saved = self.page.send("saved.apply", {"preview_id": result["result"]["preview_id"]})
        self.assertTrue(saved["ok"], saved)
        self.assertEqual(self.page.send("saved.list")["result"]["devices"], [DEVICE])
        self.assertEqual(json.loads(self.page.saves[0])["devices"], [])
        self.assertIsNone(self.page._lan)

    def test_oversized_preview_is_rejected_before_the_codec(self):
        self.assertFalse(self.page.send("saved.preview", {"payload": "x" * (MAX_IMPORT_BYTES + 1)})["ok"])
        self.assertFalse(self.page.send("saved.preview", {"payload": "x" * MAX_IMPORT_MESSAGE_BYTES})["ok"])
        self.assertEqual(ImportNative.calls, [])
        self.assertEqual(self.page.saves, [])

    def test_cancel_during_codec_work_cannot_repopulate_a_preview(self):
        ImportNative.blocked = True
        active = self.page.send("saved.preview", {"payload": "{}"}, wait=False)
        self.assertTrue(ImportNative.started.wait(3))
        self.assertTrue(self.page.send("cancel")["ok"])
        ImportNative.release.set()
        self.assertEqual(self.page.reply(active)["error"]["code"], CANCELLED)
        self.assertIsNone(self.page._saved_import._pending)
        self.assertEqual(self.page.saves, [])

    def test_unload_discards_the_preview_and_apply_is_single_use(self):
        preview = self.page.send("saved.preview", {"payload": "{}"})["result"]["preview_id"]
        self.assertTrue(self.page.send("saved.apply", {"preview_id": preview})["ok"])
        self.assertFalse(self.page.send("saved.apply", {"preview_id": preview})["ok"])
        self.assertEqual(len(self.page.saves), 1)
        self.page.send("saved.preview", {"payload": "{}"})
        self.page.on_unload()
        self.assertIsNone(self.page._saved_import._pending)


if __name__ == "__main__":
    unittest.main()
