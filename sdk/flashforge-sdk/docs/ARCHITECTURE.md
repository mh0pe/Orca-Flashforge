# Rust SDK boundary

The shared Rust crate owns protocol representations and deterministic state.
Platform hosts own I/O, execution and application integration. This preserves
one protocol implementation across desktop and Android while allowing each
host to use its own network runtime and UI.

## Dependency direction

`models` is shared by `protocol` and `lifecycle`. `transport` provides owned
publication planning and host traits independently of an HTTP/MQTT library.
The SDK has only serde, serde_json and thiserror as direct dependencies.

Python/JNI adapters should live outside the core crate. Keep ownership transfer,
exception mapping and interpreter/thread attachment in those bindings. The
core forbids unsafe code; a future FFI layer will need its own explicit review
and narrow ownership contract.

## Observation model

A job has independent observations for transfer completion, local acceptance,
remote acknowledgement, admission, execution and cancellation. They cannot be
collapsed into a single strictly linear state because events can be reordered.

A terminal execution result cannot silently change to a contradictory result.
Invalid observations are rejected without partially mutating the snapshot.
Unknown or older observations do not erase a stronger terminal observation.
The execution field is an observation, not a promise of current connectivity.

An operation captures a session generation and its local job ID before I/O.
Session replacement invalidates old callbacks. Stop, callback quiescence and
object destruction remain separate host actions.

The SDK does not deduplicate jobs across process restarts, claim delivery based
on a local publish receipt, or retry uncertain submissions. Those features
need explicit transport and remote reconciliation contracts.

## Network boundaries

Wire codecs return bytes or typed values and open no connections. HTTP request
bodies, LAN material records and connection events have separate entry points.
Concrete adapters will add known endpoint selection, authentication and response
envelopes after those contracts are documented.

The initial publication trait is synchronous and belongs on a worker. Hosts
must enforce bounded waits and observe the cancellation token inside blocking
work. The batch dispatcher cannot interrupt an uncooperative transport.

Per-topic failure reports preserve zero-based indices and distinguish a failed
attempt from an unattempted suffix. The default stops after a failure; continuing
other topics is an explicit policy. Neither policy retries a topic.

The MQTT publication-topic validation follows the mandatory empty-string,
UTF-8 byte length, NUL and wildcard rules in the
[OASIS MQTT 3.1.1 specification](https://docs.oasis-open.org/mqtt/mqtt/v3.1.1/os/mqtt-v3.1.1-os.html).
It does not assert that every broker accepts all remaining Unicode characters.

## Compatibility claims

The new SDK's fixtures are synthetic examples of recovered field contracts.
Their success does not add coverage to the original desktop binary or firmware.
The supported subset is enumerated in PROTOCOL_EVIDENCE.md.

The project remains a source crate. Native bindings, platform distributions and
application plugin-host parity are separate deliverables. An Android rlib build
does not establish a JNI link or an Android application run.
