"""The stable Orca export hook for the Flashforge comment metadata layout."""

import json

import orca

from .constants import AGENT_ID
from .metadata import reorder_metadata


class FlashforgeMetadata(orca.slicing.SlicingPipelineCapabilityBase):
    def get_name(self):
        return "Flashforge G-code metadata"

    def execute(self, context):
        if (context.step != orca.slicing.Step.psGCodePostProcess
                or context.config_value("printer_agent") != AGENT_ID):
            return orca.ExecutionResult.skipped("not a Flashforge export")
        try:
            result = reorder_metadata(context.gcode_path, context.cancelled)
            return orca.ExecutionResult.success("Flashforge metadata prepared", json.dumps(result))
        except (OSError, ValueError):
            # The host receives a failure without local paths, configuration
            # contents or credentials copied into its diagnostic message.
            return orca.ExecutionResult.failure(orca.PluginResult.RecoverableError,
                                                "Flashforge metadata preparation failed; export was not replaced")
