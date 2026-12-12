"""Read a configured printer snapshot through the installed native SDK.

Required environment: FLASHFORGE_BASE_URL, FLASHFORGE_SERIAL, FLASHFORGE_CHECK_CODE.
For ordinary LAN HTTP, also set FLASHFORGE_ALLOW_HTTP=1 explicitly.
This example never submits a print or sends a control command.
"""
import json
import os
from flashforge_sdk_native import Client


def call(client, operation, args):
    reply = json.loads(client.dispatch(json.dumps({
        "api_version": 1, "operation": operation, "args": args,
    })))
    if not reply["ok"]:
        raise RuntimeError(reply["error"]["code"] + ": " + reply["error"]["message"])
    return reply["result"]


def main():
    with Client() as client:
        call(client, "http.open", {
            "id": "printer",
            "base_url": os.environ["FLASHFORGE_BASE_URL"],
            "options": {"allow_plaintext": os.environ.get("FLASHFORGE_ALLOW_HTTP") == "1"},
        })
        call(client, "operation.create", {"id": "snapshot"})
        snapshot = call(client, "http.lan_detail", {
            "client_id": "printer", "operation_id": "snapshot",
            "serial_number": os.environ["FLASHFORGE_SERIAL"],
            "check_code": os.environ["FLASHFORGE_CHECK_CODE"],
        })
        print(json.dumps(snapshot, indent=2))


if __name__ == "__main__":
    main()
