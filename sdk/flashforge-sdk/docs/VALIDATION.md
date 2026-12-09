# SDK validation

Executed December 8, 2026, America/Los_Angeles. This report covers the Rust SDK
and its native interfaces. Original desktop-source/firmware coverage and the
separate rebase acceptance ledger are unchanged.

## Current extension/rebase continuation

The expanded local Rust core passed **181 tests** and the shared native bridge
passed **23 tests**, for **204 total** across the full and focused continuation runs. This includes typed LAN/cloud responses,
password/refresh/SMS and account request plans, device binding, files/timelapse,
object policies and raw PUT, presets, connection events, firmware-pinned
discovery and QoS 1/2 publication correlation. New object-upload tests execute
real loopback requests, verify account-header isolation and preserve unknown
delivery after in-flight cancellation. Bridge loopback also checks an explicit
WAN-bind notification and an empty HTTP 204 object response.

A final fresh local repeat was interrupted while compiling the unchanged
`rustls` dependency with rustc SIGKILL, before any tests ran. Its failed receipt
and log are retained as `expanded-rebase-sdk-local*`; it is not counted as a
passing full rerun. The unchanged optimized native wheel subsequently passed
the installed adapter and Pages loopback suites. CI remains the fresh complete
source and platform gate.

The previous published checkpoint `982970a7d065dbab01f98f4b02a99b7e59d1a88c`
passed all four contract/MSRV jobs, all three installed wheel/JVM jobs and the
Android arm64 link/AAR job in
[Actions run 48257793234](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48257793234).
Its formatting job failed. The continuation source is formatted, and its
updated exact-commit CI run remains the authoritative next platform result.
That earlier checkpoint does not qualify later code merely because it is on
the same branch.

The v2.5.3 rebase workflow additionally builds the actual desktop host on Linux,
Windows and macOS with an opt-in installed-extension C++ fixture, then runs the
host's full applicable Release suite. Its native jobs build self-contained
extension wheels and execute adapter loopback fixtures. A separate Android
x86_64 emulator job executes DEX through ART with CheckJNI. Definitions and
local Java compilation do not count as successful host or emulator execution;
retain the resulting exact-commit receipts and logs.

## Prior 136-test SDK baseline

| Check | Executed result |
| --- | --- |
| Rust 1.100.1, Linux x86-64, full SDK and bridge | **136 tests passed**, zero failed |
| Rust 1.85.0 minimum version, same host/features | **136 tests passed**, zero failed |
| All four native/core crates checked on Rust 1.85 | Passed |
| Workspace Clippy, all targets/features, warnings denied | Passed |
| Workspace rustfmt check | Passed |
| API documentation, all crates/features, warnings denied | Passed |
| Offline job example | Passed; no sockets opened |

The 136 tests consist of 119 SDK tests and 17 bridge tests:

| Contract area | Tests |
| --- | ---: |
| Model, lifecycle, publication and MQTT configuration unit tests | 37 |
| Original protocol contracts | 21 |
| Added connection/LAN commands | 11 |
| Extended telemetry | 11 |
| Discovery codecs and bounded UDP loopback behavior | 11 |
| Actual HTTP/TLS/file loopback behavior | 17 |
| Actual MQTT/TLS broker loopback behavior | 11 |
| Shared native bridge unit contracts | 9 |
| Native JSON network dispatch and resource ownership | 8 |

The example has its own assertions but is not counted as another unit test.
The bridge MQTT test exercises the actual JSON interface through authenticated
CONNECT, subscription, acknowledgement, publication, incoming message events
and clean close.

## Native execution and packaging evidence

The Python and JNI adapters were compiled and executed locally. The Python
smoke suite checks nine ABI/lifecycle/concurrency cases. A separate local HTTP
fixture exercises GET, POST, normalized LAN detail, plaintext policy, token
reuse and concurrent cancellation while the response remains withheld.

JNI smoke uses a real JVM with `-Xcheck:jni`, 45 base response records including
32 concurrent dispatches, and a separate 16-record network scenario. This proves
native calls reach the shared Rust transport and that cancellation can execute
concurrently with a blocked network request. It is not an Android app run.

The Linux release wheel is an actual CPython 3.12+ abi3 wheel, built with
maturin 1.16.0, installed into an isolated environment and imported by the smoke
suites. The package inspection checks ZIP integrity, the native extension,
license metadata and byte-identical project license. Native artifact receipts
record the source input hashes and resulting binary/wheel hashes.

The Android AAR packager validates AArch64 ELF identity, 16 KiB LOAD alignment
and rounded RELRO protection against unrelated writable data. Eight synthetic
ELF regression tests cover the concrete page-boundary errors found during
review. They are separate from the 136 Rust tests and do not establish an
Android runtime result. An actual NDK link and AAR package are CI gates below.

## Repository platform gates

The scoped `Flashforge Rust SDK` workflow now has nine jobs:

- Full Rust transport/contract runs on Linux, Windows and macOS with Rust
  1.100.1, plus Linux with Rust 1.85.0.
- Strict formatting, lints and documentation.
- Native Python wheel installation/tests and actual JVM JNI tests on Linux,
  Windows and macOS.
- An Android AArch64 JNI shared-library link with the NDK, followed by real AAR
  packaging and ELF layout validation.

The workflow uploads the platform wheels, JVM native libraries and Android
AAR as build artifacts. The authoritative CI result is the workflow run for the
exact branch commit; a workflow definition is not itself a passing run. See
[the SDK pull request](https://github.com/mh0pe/Orca-Flashforge/pull/2) and its
matching Actions run for the current platform outcomes and artifact downloads.
The initial 53-test foundation previously passed its own five-job matrix;
that older run is not used as evidence for the new transports or bindings.

## What the checks establish

HTTP tests inspect actual request bytes and verify origin-scoped credentials,
token rotation, redirect refusal, bounded declared/chunked responses, total
request deadlines, in-flight cancellation, exact LAN multipart headers,
application error handling, ordered/partial cloud-form uploads, non-overwriting
download commit, failure/cancellation cleanup and verified TLS trust/hostname
behavior. An upload teardown regression retains terminal progress despite late
producer work.

MQTT tests cover credentials, topic/filter rules, acknowledgements, bounded
queues, explicit event overflow, broker rejection, cancel/stop/join, trusted and
untrusted TLS, and reconnect restoring subscriptions without replaying jobs.

Bridge tests cover bounded registries, one-use tokens, actual concurrent
cancellation after server receipt, no request replay, admission after resource
close, cross-transport dispatch, concurrent close result retention and shutdown
panic conversion. Lifecycle reducers keep transfer, acceptance, admission and
physical execution as independent observations.

## Retained records

[validation/continuation-summary.json](validation/continuation-summary.json)
indexes the final local checks and source snapshot. Numbered logs 28 and 29
contain the final complete Rust suites; 30 is Clippy; 34 is successful strict
rustdoc; 35 checks every crate at the MSRV; 36 runs the offline example; 37 is
the final formatting check. Named Python/JNI/wheel receipts record actual native
commands, source hashes, artifact hashes and smoke results.

Failed or interrupted attempts remain in the evidence. Earlier parallel builds
were killed by executor memory pressure. One release-wheel build was interrupted
when the executor reset its temporary filesystem. One rustdoc attempt caught an
unquoted generic type in a doc comment; the corrected strict run passed. None of
those attempts is counted as a successful check.

The first expanded CI run also exposed inherited nonblocking sockets in the
macOS and Windows test fixtures. The three TCP fixture helpers now explicitly
restore blocking mode before applying bounded timeouts. The 36 affected
HTTP/MQTT/bridge tests, strict Clippy and formatting passed locally after the
fix. `ci-platform-fixture-fix.json` records the exact changed test hashes and
failed job IDs. Compiled library/binding inputs did not change; the follow-up
CI run validates the updated fixtures on the affected operating systems.
The first Windows JVM run also exposed ambient console-code-page decoding in
the smoke harness. Both Java harnesses now emit UTF-8 and both Python runners
decode UTF-8 explicitly. Original Unicode assertions remain intact; both local
JVM suites passed with the unchanged native library.
`windows-jni-utf8-fixture-fix.json` records that correction.

The next CI run passed macOS and both Linux contract jobs, but Windows exhausted
the 500 ms MQTT fixture connection deadline in three TLS cases. That timing and
rumqttc's sequential hostname-address connection attempts support an inferred
localhost address-family mismatch with the IPv4-only fixture; the Windows log
did not record the resolved addresses. TLS fixtures now bind through localhost
using the same resolver while retaining the deadline, hostname verification and
strict bad-CA/wrong-name assertions. All 11 MQTT tests passed locally after this
change. Categorical event diagnostics expose future timeout-versus-TLS failures;
`windows-mqtt-localhost-fixture-fix.json` records observed evidence separately
from that inference. The follow-up Windows CI result remains the platform gate.

The earlier initial-sdk and release-rlib receipts are retained as historical
records. They describe the initial 53-test core and are superseded for the new
feature scope by this report and the continuation records.

## Limits

Only synthetic fixtures and local HTTP/MQTT/UDP peers were used. No production
account/backend, physical printer, physical print, live camera media stream or
firmware runtime was contacted or executed. No complete vendor API or device/
firmware compatibility percentage is claimed.

Native wheel/JVM execution, Android linking and Android device execution are
different qualification levels. The AAR does not establish app installation,
UI integration, camera decoding, printer-agent hosting or a device/emulator run.
The desktop application rebase, Orca capability adapter and Android application
host migration retain their separate implementation and acceptance gates.

The inspected Creator 5 Pro firmware receiver accepts payloads without
interpreting the probe and replies to the UDP source address. Its explicit
artifact profile therefore selects zero tail bytes. The generic API still
requires caller configuration, and no hardware acceptance result is claimed.
The exact function bounds, byte hashes and call evidence are retained in
`DISCOVERY_RECEIVER_EVIDENCE.md` and its machine-readable companion.
