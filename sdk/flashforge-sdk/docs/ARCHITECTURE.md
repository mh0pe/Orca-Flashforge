# Rust SDK boundary

The shared Rust implementation owns protocol representations, transport policy
and deterministic state. Thin Python and JNI adapters use one versioned bridge.
Application hosts own UI, credential storage, operating limits and translation
into their printer-agent contracts.

## Dependency direction

`models` supports `protocol`, `commands`, `telemetry` and `lifecycle`.
`transport` supplies cancellation, owned batches and publication traits.
Discovery codecs also remain available without networking. Optional `http`,
`mqtt` and `discovery` features add concrete I/O; `full` enables them together.

The bridge depends on the SDK. Python and JNI depend on the bridge, so error,
codec, operation and resource behavior is implemented once. Native request and
response envelopes have API version 1 and bounded JSON sizes. Neither adapter
holds a global registry lock or Python's GIL while network work runs.

The core and shared bridge forbid unsafe code. JNI's required native entry
points form a narrow, separately reviewed boundary. Java stores opaque numeric
handles, not exposed native pointers. The native handle registry clones an
`Arc` before releasing its short lock and dispatching.

## Observations and resource ownership

A job has independent observations for transfer completion, local acceptance,
remote acknowledgement, admission, execution and cancellation. Events can
arrive out of order. Terminal execution cannot silently change to a
contradictory result; rejected events do not partially mutate the snapshot.

Each operation captures a session generation and job ID before I/O. Session
replacement invalidates old callbacks. Stop admission, cancel I/O, drain
callbacks and record quiescence are separate host actions. The SDK does not
persist job deduplication across process restarts or replay uncertain jobs.

Native network resources use independent client IDs. Each blocking call uses a
one-use operation ID created in advance. Cancellation and progress polling can
run concurrently with dispatch. Admission, resource reservation and close are
serialized under a short registry lock; the actual I/O is outside that lock.
Closing a resource cancels its registered operations. Closing the bridge stops
new admission, cancels operations and joins owned MQTT workers according to the
configured shutdown bounds. A running HTTP call can return its cancellation
outcome after close has stopped admission; close is not an application callback
quiescence assertion.

## Transport contracts

HTTP clients stay on one configured origin. Redirects, automatic retry and
proxy discovery are disabled, and TLS verifies certificate chains and hostnames.
Authentication is supplied explicitly. Upload headers are copied for each
LAN request to prevent mutation races between uploads. File bodies stream in
bounded chunks and responses have configured size limits.

Download file ownership spans blocking filesystem tasks so cancellation does
not abandon a newly created staging file. The final atomic non-overwriting
commit is awaited to retain its actual result if cancellation races it. OS
filesystem operations cannot be forcibly interrupted; this local commit is
outside the network/transfer cancellation deadline. Download commit is not a
printer acknowledgement.

MQTT publication defaults to QoS 0, is non-retained and is admitted only for the
current connection epoch. Explicit QoS 1 and QoS 2 preserve a bounded mapping
from packet IDs to local receipts; broker PUBACK/PUBCOMP produce separate
correlated events. A reconnect starts a fresh protocol queue and restores the
bounded desired subscription set. Queued publications are not replayed. Event
overflow terminates the worker explicitly instead of silently dropping state.

The batch dispatcher preserves zero-based topic positions, failed attempts and
unattempted suffixes. It attempts each topic at most once. Neither its stop-on-
failure nor explicit continue policy retries a topic.

Publication topic validation follows the mandatory empty-string, UTF-8 byte
length, NUL and wildcard requirements in the
[OASIS MQTT 3.1.1 specification](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html).
Additional host/device constraints remain separate.

## Compatibility boundaries

Synthetic fixtures establish SDK behavior for the enumerated recovered
contracts. They add no coverage to the original binary/firmware analysis.
Source provenance is in PROTOCOL_EVIDENCE.md and its machine-readable index.

A desktop wheel is a native platform artifact, not a universal pure-Python
extension. An Android NDK link and AAR package establish packaging for that ABI;
they do not establish execution on an emulator/device or complete app plugin
hosting. UI/host translation and the original desktop rebase remain independent
workstreams.
