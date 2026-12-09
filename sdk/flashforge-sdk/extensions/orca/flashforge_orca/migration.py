"""Explicit preview and persistence of credential-free historical metadata."""

import copy
import json
import uuid

from .config import Settings, text
from .constants import AgentError, INVALID_RESULT, NOT_AVAILABLE
from .native import NativeContext


MAX_IMPORT_BYTES = 1024 * 1024


class SavedDeviceImport:
    """One single-use preview per page; source configuration is never retained."""

    def __init__(self, owner):
        self._owner = owner
        self._pending = None

    def forget(self):
        self._pending = None

    def current(self):
        return copy.deepcopy(Settings.parse(self._owner.get_config())["saved_device_metadata"])

    def preview(self, payload):
        self.forget()
        if not isinstance(payload, str) or len(payload.encode("utf-8")) > MAX_IMPORT_BYTES:
            raise AgentError(INVALID_RESULT, "select a configuration file no larger than one MiB")
        current = Settings.parse(self._owner.get_config()).values
        native = NativeContext(getattr(self._owner, "_client_factory", None))
        try:
            plan = native.call("codec.plan_saved_device_import", payload=payload,
                               existing=current["saved_device_metadata"])
        finally:
            native.close()
        proposed = copy.deepcopy(current)
        proposed["saved_device_metadata"] = plan["devices"]
        Settings.parse(json.dumps(proposed, ensure_ascii=False, allow_nan=False))
        token = uuid.uuid4().hex
        self._pending = (token, current, copy.deepcopy(plan))
        return dict(plan, preview_id=token)

    def apply(self, preview_id):
        preview_id = text(preview_id, "import preview ID", maximum=32)
        pending = self._pending
        self.forget()
        if pending is None or preview_id != pending[0]:
            raise AgentError(NOT_AVAILABLE, "preview this import before saving it")
        current = Settings.parse(self._owner.get_config()).values
        if current != pending[1]:
            raise AgentError(NOT_AVAILABLE, "configuration changed; preview the import again")
        plan = pending[2]
        current["saved_device_metadata"] = copy.deepcopy(plan["devices"])
        encoded = json.dumps(current, ensure_ascii=False, allow_nan=False)
        if not self._owner.save_config(encoded):
            # The host may retain a dirty in-memory configuration after disk
            # failure. Do not overwrite it with an attempted rollback or report
            # durable success. The next explicit preview reads current state.
            raise AgentError(NOT_AVAILABLE, "host configuration persistence did not complete")
        return {key: copy.deepcopy(plan[key]) for key in ("devices", "added", "unchanged", "conflicts")}
