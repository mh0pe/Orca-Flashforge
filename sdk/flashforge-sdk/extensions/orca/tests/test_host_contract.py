"""Source-bound shape checks, distinct from execution in the actual Orca host."""

import inspect
import json
from pathlib import Path
import unittest

from fake_host import install
install()

from flashforge_orca.agent import FlashforgeAgent


class HostContractTests(unittest.TestCase):
    def test_all_pinned_trampoline_operations_have_explicit_matching_overrides(self):
        contract = json.loads((Path(__file__).parent / "host_contract.json").read_text())
        self.assertEqual(contract["upstream_commit"], "40c05129f566f3aef354ef4f9a6b3761fc678365")
        self.assertEqual(len(contract["methods"]), 44)
        for name, entry in contract["methods"].items():
            with self.subTest(operation=name):
                self.assertIn(name, FlashforgeAgent.__dict__)
                signature = inspect.signature(FlashforgeAgent.__dict__[name])
                parameters = list(signature.parameters.values())
                self.assertEqual(len(parameters) - 1, entry["argument_count"])
                self.assertTrue(all(parameter.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD for parameter in parameters))


if __name__ == "__main__":
    unittest.main()
