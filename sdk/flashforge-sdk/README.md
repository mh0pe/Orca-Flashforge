# Flashforge Rust SDK

Initial portable SDK for the Orca desktop/mobile migration. It contains actual
wire codecs, validated models, deterministic lifecycle reducers, and a host
publication interface. It has no dependency on Orca, Python, JNI, wxWidgets,
an asynchronous runtime, or the proprietary FlashNetwork library.

The crate is intentionally a protocol and state foundation. Concrete network
clients and application bindings are the next integration layer.

## Build and run

Rust 1.85 or newer is required. The crate uses the Rust 2024 edition.

```sh
cargo test --locked --all-targets
cargo clippy --locked --all-targets -- -D warnings
cargo fmt --all -- --check
cargo run --locked --example offline_job
```

`offline_job` prepares a cloud HTTP request, decodes synthetic status and
acknowledgement messages, demonstrates cancellation with an unknown remote
outcome, and rejects a late event from a replaced session. It opens no sockets.

To compile the Rust library for Android after installing the standard library:

```sh
rustup target add aarch64-linux-android
cargo build --locked --release --lib --target aarch64-linux-android
```

That produces a Rust `rlib`. Android shared-library linking, JNI packaging and
runtime qualification require additional work; this command does not establish
them. See [validation results](docs/VALIDATION.md) for checks actually executed.

## Implemented contract

| Module | Implemented behavior |
| --- | --- |
| `models` | Opaque IDs, validated units and progress, optional telemetry, known and unknown device states, material maps, print options |
| `protocol` | LAN/WAN material encoders; cloud HTTP local-file and uploaded-file job bodies; selected LAN/cloud/connection telemetry; connection job events; local-file job acknowledgement |
| `lifecycle` | Session generations; start/stop/quiescence/close; correlated job observations; independent transfer, acknowledgement, admission, execution and cancellation state |
| `transport` | Host-provided publication trait; cancellation token; checked MQTT publication topics; broadcast or paired batch planning; per-topic results and unattempted positions |

All request and response data is owned Rust data. Unsafe code is forbidden.
Serde deserialization goes through the same quantity and ID validation as
ordinary constructors. Errors do not copy entire response bodies.

## Protocol distinctions

The transport dialect is explicit. In particular:

- `encode_cloud_local_file_job` creates a cloud HTTP request to print an existing
  printer file. It is not a LAN upload payload.
- `encode_cloud_file_job` references already-uploaded G-code and thumbnail
  metadata. It does not upload those objects.
- Neither HTTP encoder emits an MQTT command envelope.
- `decode_device_detail` accepts an inner detail object, without guessing an
  outer HTTP envelope. `decode_connection_status_event` accepts the recovered
  `payload.data` envelope.
- Device progress is a fraction. Connection job-event progress is an integer
  percentage. Cumulative minutes and explicitly reported cumulative seconds are
  separate values.
- HTTP acknowledgement uses `data.jobID`; connection job events use
  `payload.jobId`. The capitalization is deliberate.

The codecs preserve the recovered WAN color correspondence: `sRgb` receives the
tool color and `tRgb` receives the slot color. Golden fixtures contain different
colors so swapping those fields fails the contract tests.

The SDK uses a 1 MiB JSON-document limit and rejects invalid known field types,
nonfinite numbers, negative durations and out-of-range progress. These are SDK
validation choices, not claims about every vendor parser. Missing or null
telemetry stays unavailable; a reported zero remains present. Unknown status
strings survive decoding.

Exact source and binary provenance, supported fields and policy differences are
in [PROTOCOL_EVIDENCE.md](docs/PROTOCOL_EVIDENCE.md). All included wire fixtures
are synthetic. They are not device captures or credentials.

## Host integration

The host owns network endpoints, authentication, connection establishment,
timeouts, worker execution, callback draining and credential storage. The SDK
does not invent endpoints from incomplete evidence or start background workers.

Implement `PublishTransport` with the host's chosen MQTT/network client. Its
synchronous method belongs on a worker and must observe cancellation during
bounded blocking operations. `dispatch_batch` checks cancellation between
calls, attempts each topic at most once, and performs no automatic retry.

One payload can be broadcast to several topics, or equal counts can be paired
by position. Multiple payloads to one topic are rejected. A report distinguishes
local acceptance, failed attempts and positions never attempted. Local
acceptance does not establish remote acknowledgement or printer execution.

Create a fresh `CancellationToken` for each operation. A token cannot be reset.
If cancellation races with a successful local publication, retain that receipt
and stop subsequent work. Do not rewrite the accepted request as unsent.

Capture the session generation and local operation/job ID before starting I/O.
When delivering a callback, first use `SessionLifecycle::accepts_events`, then
apply a `CorrelatedJobEvent` to its `JobTracker`. Never stamp an old callback
with the currently selected session. A generation is scoped to its owning
session manager; independent managers are not one shared generation namespace.

`mark_quiescent` records a host assertion. The host must actually stop and drain
workers before calling it. The reducer itself cannot establish quiescence.
Transport errors and local cancellation preserve an unknown remote outcome.

## Desktop and mobile direction

The Rust crate is the shared implementation. A future Orca Python adapter can
use native bindings, and an Android host can use JNI or the same Python binding
through its embedded runtime. Native artifacts must be built for each target;
the Rust decision supersedes the earlier universal pure-Python wheel proposal.

Keep application UI and Orca host translation outside this crate. Keep printer
profiles separately versioned. The existing desktop rebase gate and source
coverage evidence are unchanged by these new SDK tests.

## Remaining implementation

- Concrete HTTP/MQTT adapters, authentication, reconnect and subscription work.
- Proven discovery framing and actual multipart/file streaming.
- Connection command encoders and broader telemetry such as material-station,
  camera and nozzle-array data.
- Python bindings and Orca printer-agent capability.
- Android printer-agent hosting and JNI/package integration.
- Qualification of complete workflows and supported device/firmware versions.

The present tests establish the implemented contracts and SDK invariants. They
do not establish full FlashNetwork API coverage or physical printer behavior.

## License

AGPL-3.0-only, consistent with the containing project's AGPL v3 license. See
[LICENSE.txt](LICENSE.txt). The implementation is newly written from protocol
contracts. It does not copy decompiled vendor implementation code.
