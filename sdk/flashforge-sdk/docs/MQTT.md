# MQTT transport

The optional **mqtt** feature supplies a concrete MQTT 3.1.1 adapter backed by
rumqttc 0.25.1 and an owned Tokio event worker. The application supplies the
broker endpoint, client identity, credentials, subscriptions and limits.
The adapter has no built-in Flashforge endpoint or credential.

## Public interface

| Interface | Purpose |
| --- | --- |
| MqttEndpoint::tls(host, port) | Verified TLS using the bundled public trust roots |
| MqttEndpoint::tls_with_ca(host, port, pem) | Verified TLS using an explicit PEM CA set |
| MqttEndpoint::plaintext(host, port) | Explicit plaintext transport for a selected LAN or test broker |
| MqttCredentials::new(username, password) | Validated, owned credentials with redacted Debug |
| MqttConfig::new(endpoint, client_id) | Bounded defaults, with explicit tuning fields |
| MqttAdapter::start(config) | Start the worker and return (adapter, events) |
| adapter.wait_connected(timeout, cancellation) | Wait for MQTT CONNACK without consuming events |
| adapter.publish_message(topic, payload, cancellation) | Admit one QoS 0 publication locally |
| adapter.publish_message_with_qos(topic, payload, qos, cancellation) | Admit one explicitly selected QoS 0, 1 or 2 publication locally |
| adapter.subscribe(subscription, cancellation) | Admit a subscription and retain desired state |
| adapter.unsubscribe(filter, cancellation) | Admit an unsubscribe and remove desired state |
| events.try_recv() | Nonblocking event retrieval |
| events.recv_timeout(timeout) | Bounded event wait |
| adapter.status() | Read connected state, transport epoch and terminal reason |
| adapter.shutdown() | Stop admission, request disconnect, and join the worker |

The adapter also implements the SDK's PublishTransport trait, so existing batch
plans use the concrete transport without changing their result semantics.
Publish, subscribe and shutdown methods use shared references and internal
bounded channels. A host need not hold an outer lock throughout a network
operation. The event receiver is a separate single-consumer value.

Synchronous waits and shutdown belong on a host worker. A mobile or desktop UI
should receive posted events instead of performing blocking calls on its UI
thread.

## Delivery and reconnect contract

A successful publish result establishes **local admission only**. Its local
receipt ID is not an MQTT packet identifier, broker acknowledgement, cloud job
ID, or proof of printer execution.

Outgoing publications default to QoS 0 and always use retain=false. For explicit
QoS 1 or QoS 2, `PublicationAcknowledged` reports the later PUBACK or PUBCOMP,
including the connection epoch, packet ID, local receipt ID and QoS. PUBREC
alone does not establish completion of the QoS 2 handshake. A broker
acknowledgment establishes broker receipt, not printer admission or execution.
The adapter does not replay
publications across a failed connection. Every reconnect creates a fresh
rumqttc client and event loop with clean_session=true, discarding the previous
protocol queue and in-flight state. Replaying an uncertain print command could
submit a duplicate job.

Each application command captures the transport connection epoch before
queueing. The worker checks that epoch, cancellation token and deadline before
protocol admission. An old queued command cannot become a new connection's
publication. The host must additionally retain the SDK session generation and
job identity when correlating transport events into JobTracker.

Desired subscriptions are different from job commands. Their filter/QoS intent
is retained and restored after each CONNACK. Dynamic subscriptions are bounded
to 1,024 entries. A subscription's immediate result is local admission;
SubscriptionAcknowledged reports the later broker SUBACK. Consumers should
wait for that event when their workflow requires an active subscription.
UnsubscriptionAcknowledged reports the later broker UNSUBACK independently
from local unsubscribe admission.

Incoming publications preserve the connection epoch, topic, payload, QoS and
retain flag. MQTT acknowledgements for inbound QoS 1/2 are handled by rumqttc.
They do not establish that the application consumed the event. This adapter
does not claim durable or exactly-once application delivery.

## Bounded queues and failure behavior

| Limit | Default |
| --- | --- |
| Application and rumqttc request queue capacities | 32 each |
| Event queue capacity | 128 |
| Incoming/outgoing packet budget | 256 KiB |
| Command admission timeout | 3 seconds |
| Connection timeout | 10 seconds |
| Shutdown/join timeout | 3 seconds |
| Keepalive | 20 seconds |
| Initial reconnect delay | 250 milliseconds |
| Maximum reconnect delay | 30 seconds |
| Maximum consecutive connection failures | 10 |

Configuration validates queue counts, durations, packet sizes, MQTT string
lengths and filter syntax before starting a worker. Each incoming packet and
admitted publication has a size bound. No queue is unbounded.

Initial subscription filters must be unique. A later subscribe call for an
existing filter replaces its desired QoS; unsubscribe removes that filter.
Both desired subscriptions and the restoration queue remain bounded by the
1024-subscription limit. Queued restoration entries are discarded when a
dynamic update changes their desired QoS or removes their filter.

A full command queue waits only to the command deadline and observes
cancellation. A full protocol queue returns an explicit NotSent failure.
There is no automatic retry of that command.

A full event queue stops the worker with EventQueueOverflow. The event that
does not fit is not delivered. The terminal reason remains available through
status() and through the receiver after its buffered events are drained.
The adapter does not silently drop a status event and pretend that the stream
remained complete. A host should reconcile state before treating a replacement
event stream as continuous.

Transient failures use bounded exponential backoff with stable per-client
jitter. A successful CONNACK resets the consecutive-failure count. Credential,
client-ID and protocol-version refusals terminate the worker. Broker
service-unavailable responses remain eligible for bounded retry. An explicit
None maximum-attempt setting reconnects until stopped.

Errors expose categories instead of formatting arbitrary broker packets,
payloads or credentials into diagnostics.

## Cancellation and shutdown

Use a fresh CancellationToken for each new operation. Cancellation is
irreversible.

- Cancellation before queue/protocol admission returns NotSent when the worker
  can establish that fact.
- Cancellation after application queueing can race protocol admission, so the
  caller may receive an Unknown delivery outcome.
- An already available successful local receipt is preserved even if
  cancellation was requested concurrently.
- Cancellation never claims that a remote job was cancelled or rolled back.

Shutdown stops new admission and wakes the event worker. For an established
connection it makes a bounded, best-effort MQTT DISCONNECT attempt, then drops
the transport and joins the owned worker. Previously accepted operations may
reach the wire during graceful draining; their remote outcome requires
separate evidence.

Explicit shutdown reports a timeout or worker panic instead of claiming a
successful join. Drop also requests bounded cleanup. Hosts should call explicit
shutdown and retain its result when lifecycle correctness matters. Dropping
the event receiver requests worker shutdown as well.

An OS DNS lookup can outlive cancellation inside Tokio's blocking resolver.
The worker's runtime shutdown therefore uses a bounded timeout. Such a resolver
task owns its data and cannot invoke this adapter's event delivery after the
event worker exits. The SDK does not forcibly interrupt an OS resolver call.

## TLS and credentials

TLS verifies both certificate chain and configured hostname. Supplying a custom
CA set changes trusted roots; it does not disable verification. There is no
insecure-verifier option or automatic downgrade to plaintext. Plaintext has a
separate explicit constructor for a selected LAN or test broker.

The SDK creates an explicit rustls ClientConfig using the ring provider without
changing the process-wide crypto provider. It does not require OpenSSL or
libmosquitto. The crypto provider can still require native build tools on some
targets, so host compilation alone does not establish Android linking.
This selected provider supports ordinary TLS 1.2/1.3 and does not advertise
post-quantum key exchange; the SDK makes no post-quantum compatibility claim.

Credentials and client IDs are redacted from configuration Debug output.
MqttMessage Debug reports payload length rather than payload bytes. Its
Serialize implementation intentionally exposes the actual application message
for host integration; the host controls where those data are logged.
Credential refresh is a host responsibility: stop the old adapter and create a
new one with refreshed values.

## Local validation

tests/mqtt_loopback.rs implements a small MQTT fixture broker using ephemeral
loopback listeners and bounded socket reads. It exercises actual CONNECT,
SUBSCRIBE, SUBACK, PUBLISH, UNSUBSCRIBE and DISCONNECT traffic.

The suite covers supplied authentication fields, subscriptions, incoming
messages, local publish admission, clean join, cancellation, reconnect without
job replay at all three QoS levels, delayed QoS 1/PUBACK and QoS 2/PUBCOMP
correlation, dynamic subscribe/unsubscribe, terminal authentication refusal,
stalled handshake cancellation, explicit queue overflow, and event-consumer
drop. TLS tests cover trusted custom-CA success, untrusted certificate rejection
and hostname mismatch rejection despite a trusted certificate.

TLS certificates and keys are generated per test with rcgen. No test uses a
third-party broker, physical printer, backend account or production credential.

~~~sh
cargo test --features mqtt --lib --test mqtt_loopback
~~~

These tests qualify the transport against the controlled fixture broker. They
do not establish compatibility with every vendor broker policy, device firmware,
authentication flow or platform runtime.

## Primary implementation references

- [rumqttc 0.25.1 AsyncClient](https://docs.rs/rumqttc/0.25.1/rumqttc/struct.AsyncClient.html)
- [rumqttc feature definitions](https://docs.rs/crate/rumqttc/0.25.1/features)
- [Pinned rumqttc event loop](https://github.com/bytebeamio/rumqtt/blob/f1e9e8d558783f942993046679cdf3c8c3a3d36b/rumqttc/src/eventloop.rs)
- [Pinned rumqttc TLS implementation](https://github.com/bytebeamio/rumqtt/blob/f1e9e8d558783f942993046679cdf3c8c3a3d36b/rumqttc/src/tls.rs)
- [rustls configuration and verification](https://docs.rs/rustls/0.23.35/rustls/)

The fresh-loop reconnect policy, explicit overflow outcome and domain receipt
semantics are SDK decisions. They are not claims about proprietary FlashNetwork.
