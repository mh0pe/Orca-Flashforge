"""The shared export hook must honor a host's captured printer-agent route.

These are Python capability contracts using the explicit host double. They do
not qualify the Android engine or its JNI entry point.
"""

import tempfile
from pathlib import Path
import types
import unittest
from unittest.mock import patch

import fake_host

fake_host.install()

from flashforge_orca.constants import AGENT_ID
from flashforge_orca.postprocess import FlashforgeMetadata


class ExportRoutingTests(unittest.TestCase):
    def test_absent_and_other_agents_do_not_touch_export(self):
        for selected in (None, "", "another.loaded.agent"):
            with self.subTest(selected=selected), tempfile.TemporaryDirectory() as directory:
                path = Path(directory, "export.gcode")
                content = b"; HEADER_BLOCK_END\nG1 X1\n; filament used [mm] = 1\n"
                path.write_bytes(content)
                context = types.SimpleNamespace(
                    step=fake_host.HOST.slicing.Step.psGCodePostProcess,
                    config_value=lambda key: selected,
                    gcode_path=str(path),
                    cancelled=lambda: False,
                )
                with patch("flashforge_orca.postprocess.reorder_metadata") as transform:
                    result = FlashforgeMetadata().execute(context)
                self.assertEqual(result.status, "skipped")
                transform.assert_not_called()
                self.assertEqual(path.read_bytes(), content)

    def test_captured_flashforge_route_activates_only_export_step(self):
        context = types.SimpleNamespace(
            step=fake_host.HOST.slicing.Step.psGCodePostProcess,
            config_value=lambda key: AGENT_ID,
            gcode_path="host-owned-export.gcode",
            cancelled=lambda: False,
        )
        with patch("flashforge_orca.postprocess.reorder_metadata", return_value={"changed": False}) as transform:
            self.assertEqual(FlashforgeMetadata().execute(context).status, "success")
            transform.assert_called_once_with(context.gcode_path, context.cancelled)
            transform.reset_mock()
            context.step = "another_step"
            self.assertEqual(FlashforgeMetadata().execute(context).status, "skipped")
            transform.assert_not_called()


if __name__ == "__main__":
    unittest.main()
