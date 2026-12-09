# Flashforge Rust SDK

Shared Flashforge protocol, transport, and lifecycle implementation for desktop
and mobile hosts. The workspace includes a dependency-light offline core,
concrete HTTP/MQTT clients, bounded IPv4 discovery, a versioned native bridge,
CPython bindings, and Android/JVM JNI bindings.

The implementation does not load the proprietary FlashNetwork library. The
wire contracts come from the retained desktop/mobile/firmware analysis, with
function and byte provenance recorded in [PROTOCOL_EVIDENCE.md](docs/PROTOCOL_EVIDENCE.md).
All shipped fixtures are synthetic.

## Build and validate

Rust 1.85 or newer is required. The workspace uses edition 2024. Dependency
versions are locked, and CI checks the stated MSRV separately from stable.

```sh
# Offline core and a complete synthetic job/lifecycle example.
cargo test --locked -p flashforge-sdk
cargo run --locked --example offline_job

# Actual transport tests use only loopback HTTP/MQTT/UDP servers.
cargo test --locked -p flashforge-sdk --all-targets --features full
cargo test --locked -p flashforge-sdk-bridge --features network

# Workspace checks.
cargo fmt --all -- --check
cargo clippy --locked --workspace --all-targets --all-features -- -D warnings
```

Use `CARGO_BUILD_JOBS=1` on a small executor. See
[VALIDATION.md](docs/VALIDATION.md) for executed checks and their limits.

## Workspace and features

| Component | Responsibility |
| --- | --- |
| `flashforge-sdk`, default features | Validated models; protocol/command/telemetry/discovery codecs; session and job reducers; publication planning |
| `http` feature | Verified TLS, scoped authentication headers, bounded JSON, typed LAN routes, streaming uploads/downloads, cancellation and progress |
| `mqtt` feature | MQTT 3.1.1 worker, credentials, verified TLS, subscriptions and acknowledgements, bounded events, reconnect and shutdown |
| `discovery` feature | One bounded discovery attempt on an explicit IPv4 interface and explicit destinations |
| `full` feature | All three transport features |
| `bindings/bridge` | Versioned JSON API, resource ownership, operation cancellation and bounded registries |
| `bindings/python` | CPython 3.12+ stable-ABI native module, with the GIL released during dispatch |
| `bindings/android` | JNI library, Java/Kotlin-callable wrapper, JVM smoke tests and Android AAR packaging |

The default core has no asynchronous runtime, Python, JNI, GUI, or Orca
integration dependency. The Rust core and shared bridge forbid unsafe code.
The JNI crate confines unsafe work to the required native entry points and
uses the `jni` crate's checked environment handling.

## Implemented protocol surface

| Module | Behavior |
| --- | --- |
| `models` | Opaque IDs, validated units and progress, optional telemetry, unknown device states, material maps and print options |
| `cloud` | Caller-credential request plans, token/profile/device/MQTT response contracts |
| `cloud_services` | Binding, account relations, timelapse, file/job results, slice actions and signed object upload plans |
| `presets` | Pinned query/push/delete dialect, metadata separation, timestamp normalization and delete correlation |
| `connection_events` | Session synchronization, typed application events, explicitly selected subscriptions and MQTT 3.1.1 topic-filter matching |
| `saved_devices` | Offline historical metadata import, bounded conflict-preserving merge and credential exclusion |
| `lan` | Typed product controls, legacy/detailed file lists and opaque thumbnails |
| `protocol` | LAN/WAN material encoders; cloud HTTP local-file/uploaded-file job bodies; scalar telemetry; connection job events and local-job acknowledgement |
| `commands` | Connection local/cloud job envelopes; 19 normal controls; verified LAN control, existing-file print and thumbnail request bodies |
| `telemetry` | Additional nozzle, material-station, independent-material, camera, capability, position and device fields; explicit LAN/HTTP/connection envelopes |
| `discovery` | Legacy and extended advertisements, explicit eight-byte probe construction, bounded socket client |
| `lifecycle` | Session generations; stop/quiescence/close; independent transfer, acknowledgement, admission, execution and cancellation observations |
| `transport` | Checked publication topics, immutable batches, per-topic receipts/failures and unattempted positions |

Transport dialects are explicit. LAN material mappings and WAN material
mappings are different contracts. Cloud HTTP job bodies and connection command
envelopes are separate encoders. LAN detail uses a top-level `detail`; connection
status uses `payload.data`. HTTP job acknowledgement uses `data.jobID`, while
connection job events use `payload.jobId`.

Device progress is a fraction; connection job-event progress is an integer
percentage. Cumulative minutes and explicitly reported seconds are separate
values. Missing/null telemetry stays unavailable, reported zero stays present,
and unknown status/capability values remain inspectable.

The SDK rejects malformed known fields, nonfinite numbers and out-of-range
validated quantities. JSON codecs have a 1 MiB document limit. Those bounds and
validation rules are SDK policy, not claims about every vendor parser.

## Concrete networking

`HttpClient` uses verified HTTPS by default, with optional explicit CA roots.
Plaintext LAN HTTP requires `allow_plaintext=true`. Authentication is injected
by the host and scoped to one configured origin. Redirects, proxies and
request replay are disabled. A bearer token can be rotated for later calls.
Typed cloud request plans and token outcomes use that same client without
embedding a backend hostname or vendor credentials. See [CLOUD.md](docs/CLOUD.md).

`LanClient` implements the recovered `/product`, `/detail`, `/gcodeList`,
`/gcodeThumb`, `/control`, `/printGcode`, `/notifyWanBind`, and `/uploadGcode` routes. An upload
streams one `gcodeFile` multipart part, while identity, access code, file size,
print flags and material mappings are sent as the recovered HTTP headers.
Application error codes from upload/control/print remain errors even when HTTP
returns 200. No delete route has been invented.

Generic multipart targets support host-provided authenticated object-store
forms. `upload_cloud_pair` sends G-code before the thumbnail and preserves
partial completion if the second request fails. The recovered normal cloud
policy uses a separate raw PUT operation; it does not use that multipart helper.
Signed upload/download APIs preserve queries on an explicitly selected origin
and never inherit account headers. Download staging is owned
across cancellation and commits to a new destination without overwriting an
existing file. [HTTP.md](docs/HTTP.md) explains deadlines, progress and local
filesystem commit semantics.

`MqttAdapter` uses caller-supplied broker credentials, verified TLS, bounded
queues and packet sizes, and explicit subscription events. A reconnect
restores desired subscriptions in a fresh protocol session. Publications default
to QoS 0; explicit QoS 1 and QoS 2 return separately correlated broker
acknowledgments. Publications are not replayed after reconnect. See
[MQTT.md](docs/MQTT.md).

Discovery requires a concrete local IPv4 address, explicit destinations, a
short deadline and result limits. An explicit profile for the inspected Creator
5 Pro firmware selects zero tail bytes: that artifact's receiver does not
interpret the probe payload and replies to the UDP source address. Other
firmware retains explicit caller-supplied bytes. This is static evidence for one
artifact, not a hardware compatibility matrix. Advertisements are
unauthenticated candidates for later pairing. See
[DISCOVERY_RECEIVER_EVIDENCE.md](docs/DISCOVERY_RECEIVER_EVIDENCE.md).

## Native use

Build an installable CPython wheel:

```sh
python -m pip install maturin==1.16.0
maturin build --release --locked --manifest-path bindings/python/Cargo.toml --out dist
python -m pip install dist/*.whl
python bindings/python/tests/native_smoke.py --expect-network
```

The module exposes an independently owned `Client`. Python and JNI use the
same request and response schema:

```python
import json
from flashforge_sdk_native import Client

with Client() as client:
    reply = json.loads(client.dispatch(json.dumps({
        "api_version": 1,
        "operation": "sdk.info",
        "args": {},
    })))
    print(reply["result"]["operations"])
```

[NETWORK_API.md](docs/NETWORK_API.md) documents actual HTTP/MQTT/discovery
operations and cancellation. [BINDINGS.md](docs/BINDINGS.md) covers packaging,
native ownership and JVM/Android use. [examples/lan_snapshot.py](examples/lan_snapshot.py)
is a read-only native-client example with explicitly supplied connection
configuration.

CI builds and imports wheels on Linux, Windows and macOS, exercises JNI on a
real JVM, and links/packages an Android arm64 AAR with the NDK. The Android AAR
contains `arm64-v8a` native code, the Java wrapper, manifest and consumer keep
rules. Its minimum Android API is 26. Actual run status is recorded in the
validation report; the workflow definition alone is not a passing result.

## Delivery and host lifecycle

Local queue acceptance, HTTP completion, application acknowledgement, job
admission and physical execution are separate observations. A successful upload
or publish is never promoted automatically to a physical printing state.
Cancellation after transmission preserves an unknown remote outcome. The SDK
has no automatic retry of an uncertain job submission.

Create one cancellation token per operation. Capture the session generation
and job ID before I/O. Apply callbacks only to that captured session; never
stamp an old callback with the currently selected generation. A generation is
local to its owning session manager.

`mark_quiescent` records a host assertion. Hosts must actually stop and drain
workers before making that assertion. Application UI, credential storage,
account login/refresh policy, topic routing, device operating limits and
remote reconciliation remain host responsibilities.

## Application integration and qualification

The `extensions/orca` package registers printer-agent, Pages and slicing-pipeline
capabilities. The printer agent handles LAN selection, polling, transfer and
qualified controls. Pages supplies typed local and account workflows, explicit
MQTT sessions, bounded existing-file fleet admission and saved-device metadata
preview/save. The slicing hook relocates selected Flashforge metadata while
preserving executable G-code. These hosts share the Rust protocol implementation.

The portable Python source is packaged with the native module into self-contained
platform wheels. `integrations/mobile` prepares the pinned open-source Android
host, its reviewed source patches and an Android wheel containing those same
capabilities. Both desktop and mobile start from OrcaSlicer v2.5.3 commit
`40c05129f566f3aef354ef4f9a6b3761fc678365`; each application has an explicit build
and runtime gate. See [mobile build instructions](integrations/mobile/BUILD.md)
and [desktop host qualification](extensions/orca/integration/README.md).

Installed-wheel loopback, Chromium with a bridge double, standalone JNI on ART,
actual desktop loader tests and actual Android host instrumentation have separate
qualification records. An AAR, a wheel or a successful compile does not establish
the later runtime gate. The full desktop rebase and profile migration live in the
containing integration branch.

The current transport tests are loopback tests. Production backends,
physical print delivery, camera media sessions and the physical printer/firmware
matrix remain separate qualification. No camera signaling codec
is represented as a video decoder. The discovery profile is limited to its
identified firmware artifact; other probe contracts remain explicit.

## License

AGPL-3.0-only, consistent with the containing project. See [LICENSE.txt](LICENSE.txt).
The implementation is newly written from protocol contracts. It contains no
copied decompiled vendor implementation.
