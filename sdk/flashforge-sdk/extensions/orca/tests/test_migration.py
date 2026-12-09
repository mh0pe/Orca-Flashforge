"""Host import lifecycle tests; native field parsing is qualified in Rust."""

import copy
import json
import unittest
from unittest.mock import patch

import fake_host
fake_host.install()

from flashforge_orca.config import Settings
from flashforge_orca.constants import AgentError
from flashforge_orca.migration import SavedDeviceImport


DEVICE = {"device_id": "fixture-id", "name": "Workshop", "placement": "Desk", "product_id": 10}


class Owner:
    def __init__(self):
        self.config = "{}"
        self.saves = []
        self.persist = True
        self._client_factory = None

    def get_config(self):
        return self.config

    def save_config(self, value):
        self.saves.append(value)
        self.config = value
        return self.persist


class Native:
    instances = []

    def __init__(self, factory):
        self.closed = False
        self.instances.append(self)

    def call(self, operation, **args):
        assert operation == "codec.plan_saved_device_import"
        current = args["existing"]
        return {"devices": copy.deepcopy(current or [DEVICE]), "added": 0 if current else 1,
                "unchanged": 1 if current else 0, "conflicts": [], "checksum_trailer_present": False}

    def close(self):
        self.closed = True


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.patch = patch("flashforge_orca.migration.NativeContext", Native)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.owner = Owner()
        self.importer = SavedDeviceImport(self.owner)

    def test_preview_requires_explicit_save_and_does_not_retain_source_credentials(self):
        source = '{"user_token":"secret-not-retained","local_machines":[]}'
        result = self.importer.preview(source)
        self.assertEqual(self.owner.saves, [])
        self.assertTrue(Native.instances[-1].closed)
        self.assertNotIn("secret-not-retained", repr(self.importer._pending))
        applied = self.importer.apply(result["preview_id"])
        self.assertEqual(applied["added"], 1)
        self.assertEqual(self.importer.current(), [DEVICE])
        values = Settings.parse(self.owner.config)
        self.assertEqual(values["devices"], [])
        self.assertFalse(values["allow_plaintext"])
        with self.assertRaises(AgentError):
            self.importer.apply(result["preview_id"])
        self.assertEqual(len(self.owner.saves), 1)

    def test_repeated_import_is_idempotent_and_preserves_other_configuration(self):
        self.owner.config = json.dumps({"request_timeout_ms": 1234})
        first = self.importer.preview("{}")
        self.importer.apply(first["preview_id"])
        replay = self.importer.preview("{}")
        self.assertEqual((replay["added"], replay["unchanged"]), (0, 1))
        self.importer.apply(replay["preview_id"])
        self.assertEqual(Settings.parse(self.owner.config)["request_timeout_ms"], 1234)
        self.assertEqual(self.importer.current(), [DEVICE])

    def test_stale_changed_or_cancelled_preview_cannot_write(self):
        first = self.importer.preview("{}")
        second = self.importer.preview("{}")
        with self.assertRaises(AgentError):
            self.importer.apply(first["preview_id"])
        self.assertEqual(self.owner.saves, [])
        changed = self.importer.preview("{}")
        self.owner.config = '{"request_timeout_ms":1234}'
        with self.assertRaises(AgentError):
            self.importer.apply(changed["preview_id"])
        self.assertEqual(self.owner.saves, [])
        pending = self.importer.preview("{}")
        self.importer.forget()
        with self.assertRaises(AgentError):
            self.importer.apply(pending["preview_id"])

    def test_persistence_failure_is_not_reported_as_success_or_rolled_back(self):
        self.owner.persist = False
        result = self.importer.preview("{}")
        with self.assertRaises(AgentError):
            self.importer.apply(result["preview_id"])
        self.assertEqual(len(self.owner.saves), 1)
        # The real host can retain the new in-memory value after disk failure.
        # Read it on the next preview; do not replay a consumed save token.
        next_preview = self.importer.preview("{}")
        self.assertEqual(next_preview["added"], 0)

    def test_import_and_saved_configuration_are_bounded_and_strict(self):
        for payload in [None, {}, "x" * (1024 * 1024 + 1)]:
            with self.assertRaises(AgentError):
                self.importer.preview(payload)
        for invalid in [dict(DEVICE, password="secret"), dict(DEVICE, product_id=True),
                        dict(DEVICE, placement="bad\nplace")]:
            with self.assertRaises(AgentError):
                Settings.parse(json.dumps({"saved_device_metadata": [invalid]}))
        with self.assertRaises(AgentError):
            Settings.parse(json.dumps({"saved_device_metadata": [DEVICE, DEVICE]}))


if __name__ == "__main__":
    unittest.main()
