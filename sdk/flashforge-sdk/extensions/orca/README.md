# Flashforge printer agent for OrcaSlicer

This extension adapts the independent Rust Flashforge SDK to OrcaSlicer's actual Python printer-agent interface. Its compatibility target is **OrcaSlicer v2.5.3, commit `40c05129f566f3aef354ef4f9a6b3761fc678365`**. The agent ID is `io.github.mh0pe.flashforge` and remains stable across package updates.

The adapter has no proprietary FlashNetwork binary dependency. Network codecs, TLS, cancellation and streaming transfers run in `flashforge_sdk_native`; only the host conversion, scheduling and packaging live in Python. The extension does not provide a slicing engine, a replacement desktop application, or an Android plugin runtime.

## Installation artifacts

Two wheel forms are produced from the same adapter source:

| Artifact | Purpose |
| --- | --- |
| `flashforge_orca-0.1.0-py3-none-any.whl` | Portable adapter source; declares `flashforge-sdk-native==0.1.0` as a dependency |
| `flashforge_orca-0.1.0-cp312-abi3-<platform>.whl` | Self-contained desktop plugin, including the matching Rust native module; no dependency download needed |
| `*-offline.zip` | The self-contained wheel, portable wheel, original native SDK wheel, licenses and SHA-256 manifest |

Use the **self-contained platform wheel** with Orca's existing local plugin installer. Its `Import-Name: flashforge_orca` metadata selects the plugin entry module even though the wheel also contains the native SDK package. The platform wheel is intended for CPython 3.12 or a later compatible GIL-enabled interpreter; the pinned Orca host uses CPython 3.12. Actual platform availability is determined by successful release CI artifacts.

The native dependency makes the combined artifact platform-specific. An outer `py3-none-any` filename alone does not establish Android compatibility. The current SDK Android JNI/AAR artifact is a separate language boundary; the selected mobile application still needs a compatible printer-agent host.

After installation, enable `use_printer_agents` in Orca's Developer preferences and assign the intended printer preset's `printer_agent` to `io.github.mh0pe.flashforge`. The stable host disables printer-agent routing by default. Accept the normal threading permission request. Destination and file access are requested through the host's audit hooks when used.

## Configuration and pairing

The capability uses Orca's normal JSON configuration editor. Configuration contains addresses and ordinary options; pairing codes are read from the host's `PrinterConnectionParams.password` or the corresponding print parameters. The adapter does not persist them or manufacture vendor credentials.

For an explicitly chosen printer, a configuration can look like this. Replace the example serial and address with the printer's actual values, and choose the correct G-code tool count for the selected profile:

```json
{
  "schema_version": 1,
  "allow_plaintext": false,
  "poll_interval_seconds": 2,
  "request_timeout_ms": 10000,
  "shutdown_timeout_seconds": 2,
  "max_upload_bytes": 1073741824,
  "gcode_tool_count": 1,
  "material_mappings": [],
  "devices": [
    {
      "serial_number": "REPLACE-WITH-PRINTER-SERIAL",
      "host": "192.0.2.10",
      "port": 443,
      "use_ssl": true,
      "name": "My Flashforge printer",
      "model": ""
    }
  ],
  "discovery": null
}
```

`192.0.2.10` is a documentation address, not a default destination. TLS verification remains enabled. If the actual printer only exposes plaintext LAN HTTP, explicitly set `allow_plaintext` to `true` and configure its actual HTTP port and `use_ssl: false`. A host-provided CA file is read through ordinary audited Python I/O. No certificate-verification bypass is available.

The serial number is the protocol identity; an IP-derived or arbitrary GUI device ID is not substituted for it. A configured or discovered device can supply `bind_detect` information for the host's LAN selection flow. That operation describes the endpoint only. Vendor account binding/unbinding is not performed by it.

Optional UDP discovery requires all fields below. The host chooses a concrete local IPv4 interface and one to sixteen explicit destinations. There is no automatic network-range scan. Probe tail bytes remain explicit; `[0, 0]` corresponds to the separately documented Creator 5 Pro firmware receiver profile and is not an assertion about every firmware revision.

```json
{
  "bind_address": "192.0.2.20:0",
  "targets": ["192.0.2.10:8899"],
  "probe_trailing_bytes": [0, 0],
  "timeout_ms": 1500,
  "max_devices": 16,
  "max_datagrams": 64
}
```

Put this object in the `discovery` configuration field only after replacing the example addresses and port. Advertisements are unauthenticated. Unknown connection/binding codes are not relabeled as trusted LAN devices, and product IDs are not guessed into printer models.

## Implemented behavior

The adapter implements all **44 operations dispatched by the pinned printer-agent trampoline**, including explicit failure results where a capability is unavailable. It registers the actual `PrinterAgentBase` capability and does not create a new C++ extension ABI.

LAN connections run in owned workers. Successful first telemetry establishes the connected callback. Polling updates temperatures, progress, state and remaining time in the inherited Orca DeviceManager format. The complete typed SDK telemetry remains available in `diagnostics()` and under the message's `flashforge` object, preserving unknown fields and model-specific values.

Supported host controls are translated into typed SDK operations: current-job pause/resume/cancel, homing, relative XYZ movement when reported available, bed/nozzle setpoints when the other setpoints can be preserved, and explicit status/version refresh. Arbitrary Bambu G-code and unsupported inherited calibration/AMS commands return `-7010`. Unavailable runtime data or a missing model mapping returns `-7020`.

Temperature control writes all Flashforge setpoint fields. The adapter therefore queues heater intent and obtains fresh reported targets immediately before dispatch. A subsequent other-heater change is refused until the earlier target is observed, including when its acknowledgement was lost. Host setpoints use whole degrees to match the scalar wire representation. Complete reported targets and a qualified nozzle index mapping are required; missing targets are never filled with zero or an undocumented sentinel. Multi-nozzle heater selection needs a model-specific host mapping.

Local jobs accept `.gcode` or an Orca 3MF with a one-based selected plate. Only `Metadata/plate_<index>.gcode` is extracted, within bounded file/entry limits, into host-owned plugin storage. A missing selected plate is an error; another plate is not selected silently. Temporary files are removed only after the native transfer has returned.

The stable host first issues a separate `verify_job` request using its bundled `check_access_code.txt`. The adapter recognizes that exact admission probe and performs a paired `/detail` request. It requires neither print options nor a dummy upload. If the response carries an identity, it must match the selected serial; LAN firmware that omits identity does not gain an invented identity field.

Upload-only sends use `print_now=false`. A local print performs upload and `/printGcode` as separate requests. Existing remote-file prints use `/printGcode` without an upload. Successful responses establish request acknowledgement. The adapter does not label them as observed execution. A cancelled or failed request that might have reached the printer retains an unknown remote outcome and is not automatically retried.

Camera getters preserve a reported HTTP, HTTPS or RTSP URL and its separate format hint. Media playback remains the host's responsibility. Starting the vendor camera stream through a connection-only command has no qualified LAN translation here.

## Lifecycle and permissions

Every connection and callback carries a generation. Switching or disconnecting invalidates queued callbacks, closes native admission, cancels active operations and joins owned workers. Detaching a callback invalidates its queued deliveries. A timeout returns a shutdown failure; it does not falsely report that a worker joined. Upload cancellation is checked while the actual Rust request is running and prevents the subsequent print-start request.

Rust I/O does not automatically emit CPython audit events. The adapter emits the corresponding standard `urllib.Request`, `open`, `socket.bind`, `socket.sendto` and native-worker thread events before calling Rust, and propagates permission denial. This follows the pinned upstream host's own pattern for native file export. It neither edits permission sidecars nor opts out of the audit system. URI permissions cover the actual configured destination; no broad network wildcard is requested.

## Build and validation

Build the portable wheel using only the Python standard library:

```sh
python3 extensions/orca/wheel_backend.py --output /absolute/path/dist
```

Create a self-contained platform wheel and offline ZIP using a matching successful SDK native build:

```sh
python3 extensions/orca/wheel_backend.py \
  --output /absolute/path/dist \
  --native-wheel /absolute/path/flashforge_sdk_native-0.1.0-cp312-abi3-manylinux_2_34_x86_64.whl \
  --bundle
```

Run contract/unit tests from the SDK root:

```sh
PYTHONPATH=extensions/orca python3 -m unittest discover -s extensions/orca/tests -v
```

After installing the self-contained wheel into an isolated Python environment, run `extensions/orca/tests/native_smoke.py --receipt <output.json>` with that interpreter. It uses the actual Rust module for loopback HTTP/UDP, file upload, current-job control, cancellation and audit-denial checks. The Orca host in that suite is a contract double.

`integration/HostTests.cmake` adds an opt-in test to the actual upstream `slic3rutils_tests` target. It is disabled by default so ordinary upstream test runs do not require an external wheel. Enabling `FLASHFORGE_ORCA_HOST_TESTS` makes missing bundled Python or the wheel a test failure. See `integration/README.md` for the precise setup. Successful Python contract tests or native loopback tests are not evidence of embedded Orca loader execution.

The repository receipts distinguish source-bound contract checks, installed native I/O checks, actual embedded-host loading, and physical-device qualification. Physical printers and production vendor services are outside these automated fixtures.

## Remaining migration responsibilities

`docs/FEATURE_MAPPING.md` lists implemented behavior and its qualification gaps.
Pages implements configured-provider login/refresh and binding, local files and
material editors, account events, existing-file fleet admission and saved-device
metadata preview/save. The selected-agent slicing hook implements metadata
placement. Actual host execution is tested separately from the installed-native
loopback and browser fixtures. Remaining work is explicitly scoped to generic
cloud printer-agent routing, uploaded-object/multi-plate fleet workflows, account
credential-store policy, rich history/media presentation and model-qualified
multi-nozzle behavior. The containing rebase and mobile integration have their
own native build/runtime gates.

The existing SDK remains reusable independently of Orca. Its HTTP/MQTT transport and codecs already cover more operations than this stable host can expose through a generic printer-agent capability. Those gaps require explicit adapters or generic host enhancements, not a second protocol implementation.

## Primary source contract

The immutable source hashes and every trampoline operation signature are recorded in `tests/host_contract.json`. Key upstream paths at the pinned revision are:

- `src/slic3r/plugin/pluginTypes/printerAgent/PrinterAgentPluginCapability{,Trampoline}.hpp` and `.cpp`: capability methods, Python value types and exception behavior.
- `src/slic3r/Utils/IPrinterAgent.hpp` and `bambu_networking.hpp`: return codes, callback shapes, connection parameters and print stages.
- `src/slic3r/plugin/PluginLoader.cpp`, `PluginFsUtils.cpp`, `PythonPluginBridge.cpp`: wheel loading, `Import-Name`, permissions and capability configuration.
- `src/slic3r/plugin/host/PluginHostApp.cpp`: explicit audit event before native file I/O.
- `src/slic3r/GUI/DeviceCore/DevManager.cpp`, `DeviceManager.cpp`, `Jobs/PrintJob.cpp`: discovery fields, telemetry interpretation and job callbacks.

Source links use `https://github.com/OrcaSlicer/OrcaSlicer/blob/40c05129f566f3aef354ef4f9a6b3761fc678365/<path>` so later upstream changes do not silently redefine this compatibility record.
