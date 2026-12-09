"""OrcaSlicer plugin entry point. The Rust SDK itself does not import Orca."""

import orca

from .agent import FlashforgeAgent
from .constants import AGENT_ID, VERSION

__version__ = VERSION


@orca.plugin
class FlashforgeExtension(orca.base):
    def register_capabilities(self):
        # Native Tokio workers and Python connection workers both require the
        # same host permission. Per-destination/file requests are audited when
        # the configured operation is performed, without broad wildcard grants.
        orca.request_permissions(threading=True)
        orca.register_capability(FlashforgeAgent)
