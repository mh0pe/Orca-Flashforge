# Native network API, version 1

Python `Client.dispatch` and Java/Kotlin `FlashforgeSdk.dispatch` execute the
same Rust bridge. Send one JSON object and receive one JSON object. Calls are
synchronous and belong on a host worker; another host thread can cancel or poll
progress. The Python adapter releases the GIL during dispatch.

```json
{"api_version":1,"request_id":"optional-correlation","operation":"sdk.info","args":{}}
```

Success contains `ok:true,result`. Failure contains `ok:false,error`, whose
`code` is machine-readable and `message` omits transport credentials and raw
server bodies. `request_id` is echoed when valid. Malformed input, unsupported
versions and unknown operations return errors instead of crossing the native
boundary as panics. Use `sdk.info` for the operation list supported by the
actual loaded binary.

## Owned resources

| Operation | Arguments | Behavior |
| --- | --- | --- |
| `operation.create` | `id` | Allocate a fresh one-use cancellation/progress token |
| `operation.status` | `id` | Created/running/finished, cancellation flag, transfer snapshot |
| `operation.cancel` | `id` | Request cancellation without waiting for the dispatch thread |
| `operation.remove` | `id` | Remove a created/finished token; running removal is rejected |
| `http.open` | `id`, `base_url`, optional `options`, `headers` | Configure a client; opens no request |
| `http.close` | `id` | Stop admission for that client and cancel its reserved operations |
| `http.set_bearer` | `client_id`, `token` | Change later request authorization without replay |
| `mqtt.open` | See broker options below | Start an independently owned bounded worker |
| `mqtt.close` | `id` | Cancel reserved operations and stop/join its worker |

IDs contain 1..128 bytes without control characters. There are at most 128
registered operations, 16 HTTP clients and 16 MQTT clients per native client.
Remove finished tokens and close unused resources to recover capacity. Reusing
a running or finished token is an error, including after cancellation. A newly
created token may be cancelled before its first dispatch, which prevents
request transmission.

Closing the native client stops new admission. Concurrent/repeated close calls
wait for and return the same recorded shutdown result. Active HTTP callers may
finish their cancellation return separately. Application callback draining and
session `mark_quiescent` are distinct responsibilities.

## HTTP configuration and calls

An HTTP client configuration can look like this, using a loopback test origin:

```json
{
  "api_version":1,
  "operation":"http.open",
  "args":{
    "id":"printer-http",
    "base_url":"http://127.0.0.1:18080",
    "options":{
      "allow_plaintext":true,
      "connect_timeout_ms":5000,
      "request_timeout_ms":60000,
      "read_timeout_ms":15000,
      "max_response_bytes":1048576
    }
  }
}
```

Production hosts supply their actual configured origin and credentials.
HTTPS is the default. Options also accept `additional_ca_pem`; `headers` is a
map of explicitly scoped header names and values. Native timeout values are
1..86400000 ms, and the native response bound is 1..1048576 bytes. Neither
redirect following nor ambient proxy configuration is enabled.

Every HTTP I/O call requires `client_id` and a previously created
`operation_id`. Common routes are absolute paths without another authority,
query string or fragment.

| Operation | Additional arguments | Result |
| --- | --- | --- |
| `http.get_json` | `route` | HTTP status and decoded body |
| `http.post_json` | `route`, `body` | HTTP status and decoded body |
| `http.upload_multipart` | `route`, `file`, optional `fields` | HTTP status and body |
| `http.download_file` | `route`, `destination`, `max_bytes` | Committed file byte count |
| `http.upload_cloud_pair` | `operation_id`, `gcode`, `thumbnail` | Separate HTTP receipts and cumulative transfer snapshot |
| `http.lan_product` | `serial_number`, `check_code` | Raw bounded product receipt |
| `http.lan_detail` | `serial_number`, `check_code` | Normalized extended telemetry |
| `http.lan_gcode_list` | `serial_number`, `check_code` | Raw bounded file-list receipt |
| `http.lan_gcode_thumbnail` | Pairing fields, `file_name` | Raw bounded thumbnail receipt |
| `http.lan_control` | Pairing fields, typed `command` | Application-checked control receipt |
| `http.lan_print_gcode` | Pairing fields, typed `job` | Application-checked existing-file print receipt |
| `http.lan_upload_gcode` | Pairing fields, typed `upload` | Application-checked streamed upload receipt |

A multipart `file` has `path`, `file_name` and `field_name`. `fields` is a map of
host-supplied text form fields, such as authenticated object-store policy data.
Each cloud-pair part has its own `client_id`, `route`, `file` and `fields`; the
pair uses one operation token. HTTP clients may differ so credentials remain
scoped to the appropriate origin.

A LAN upload contains `path`, `file_name`, `options`, `gcode_tool_count` and
`material_mappings`. Print options use the Rust DTO snake_case fields. A
`LanPrintJob` has the exact individual flags documented in commands.rs and no
`print_now` option. Typed control commands use `kind` and, where needed,
`parameters`; codec operations expose the same DTOs.

HTTP results have `status` and `body`. Empty bodies become null, valid JSON is
decoded, and another bounded response becomes text. Hosts must interpret raw
application responses explicitly. Download responses identify an actual local
commit. Upload and control receipts do not establish physical execution.

Errors include `cancelled`, `timeout`, `invalid_arguments`,
`response_too_large`, `http_error` and `partial_upload`. Delivery certainty is
included in diagnostics. `partial_upload` means the G-code request already
completed before the thumbnail failed; callers must not treat the entire
operation as unsent. See HTTP.md for exact cancellation/commit semantics.

## MQTT configuration and calls

`mqtt.open` requires `id`, `host`, `port` and the wire `client_id`. `tls` defaults
to true; `tls:false` is an explicit LAN/test choice. Optional `ca_pem` replaces
the public trust set for that broker while preserving hostname verification.
Optional `credentials` contains `username` and `password`.

Optional settings are `subscriptions` (objects with `filter` and integer `qos`),
`event_capacity`, `request_capacity`, `max_packet_bytes`, `command_timeout_ms`,
`connection_timeout_ms`, `shutdown_timeout_ms`, `keep_alive_secs`,
`reconnect_initial_ms`, `reconnect_maximum_ms`, and `reconnect_maximum_attempts`.
The native packet bound cannot exceed 262144 bytes. The MQTT module validates
all queues, timeouts, filters, packet sizes and unique initial subscriptions.

| Operation | Arguments | Result |
| --- | --- | --- |
| `mqtt.status` | `id` | Connectivity, connection epoch, terminal stop reason |
| `mqtt.events` | `client_id`, optional `max_events` (1..64) | Nonblocking event batch and current status |
| `mqtt.wait_connected` | `client_id`, `operation_id`, `timeout_ms` | CONNACK connection epoch |
| `mqtt.publish` | `client_id`, `operation_id`, `topic`, JSON `payload`, optional `qos` (0, 1 or 2; default 0) | Local queue acceptance only |
| `mqtt.subscribe` | `client_id`, `operation_id`, `subscription` | Local queue acceptance only |
| `mqtt.unsubscribe` | `client_id`, `operation_id`, `filter` | Local queue acceptance only |

`payload` is a JSON value encoded by the bridge. This avoids base64 or raw
pointer ownership across native boundaries. Incoming message events include
raw payload bytes so hosts can choose the appropriate verified decoder.
Event batches are capped below the bridge response limit and retain an event
that did not fit for the next poll.

CONNACK does not imply subscription acknowledgement. Subscription and
unsubscription acknowledgements are explicit events. QoS 0 publication returns
local acceptance, not broker acknowledgement. Explicit QoS 1 and 2 add a later
`publication_acknowledged` event containing `connection_epoch`, `packet_id`,
`local_message_id` and `qos`. QoS 2 emits it after PUBCOMP. This event does not
establish application delivery or print execution. Reconnect restores desired
subscriptions but never replays old publications. Stop reasons and event
queue overflow are visible, not silently discarded.

## Discovery

`discovery.discover` takes `operation_id` and `config`:

```json
{
  "bind_address":"127.0.0.1:0",
  "targets":["127.0.0.1:19000"],
  "probe_trailing_bytes":[0,0],
  "timeout_ms":250,
  "max_devices":16,
  "max_datagrams":64
}
```

These are illustrative loopback values. The caller must choose the actual
interface and destinations. `codec.discovery_probe_profile` accepts
`{reply_to, profile:"creator5_pro_firmware_43fd21"}` and returns the eight probe
bytes, selected tail bytes and exact firmware SHA-256. That profile is supported
by static evidence that this firmware's receiver ignores the probe payload.
Generic `codec.encode_discovery_probe` retains explicit tail bytes for other
contracts. The recovered targets are available as Rust constants. The client does
not enumerate interfaces or invent a network sweep. The result contains
unauthenticated advertisements plus rejection/duplicate/limit counters.

## Codecs and lifecycle

The same bridge also exposes `codec.*`, `session.*` and `job.*` operations.
Those operations are available in an offline native client. They open no
network connections. Lifecycle operations record supplied observations; they
never infer physical printing from an HTTP or MQTT local receipt.
