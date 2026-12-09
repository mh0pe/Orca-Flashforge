# Cloud service and connection contracts

The `cloud`, `cloud_services` and `presets` modules build typed requests and
decode bounded responses from the retained desktop protocol. The `connection_events` module handles application
messages transported over MQTT. Neither module opens a connection. The HTTP and
MQTT features execute operations only against endpoints supplied by the host.

## Credentials and request plans

`CloudRequest` contains a method, a relative path with an optional encoded query,
request headers and an optional JSON body. It contains no backend hostname.
OAuth application IDs, user credentials, runtime client IDs and access tokens
are caller inputs. The SDK does not embed vendor application credentials.

Password and refresh requests follow the recovered empty-body POST contract.
Their parameters are encoded individually into the query. Creator profile
requests use a bearer authorization header. Device-service requests use the
separate `clientType`, `clientId` and `token` headers. These contracts are not
interchangeable. Sensitive request fields and token/MQTT credential DTOs have
redacted `Debug` implementations. Explicit serialization exposes the data for
the caller's own transport and must not be treated as a safe log record.

`HttpClient::execute_cloud_request` confines a plan to the client's configured
origin. It rejects absolute URLs, authority-relative paths, fragments and
transport-owned headers. Request headers are copied for one call and do not
change later calls. Redirects, proxy discovery and automatic replay remain
disabled. The normal response, deadline and cancellation limits apply.

`cloud_password_token`, `cloud_refresh_token` and `cloud_sms_token` decode the returned OAuth
outcome. HTTP 400 and 401 can produce a bounded, typed rejection, retaining the
HTTP status. A token-shaped response under a failed HTTP status is rejected;
it cannot become a successful grant. Token expiry is the reported interval in
seconds. The SDK does not start a refresh timer, persist credentials or replay
a failed job after a refresh.

## Pure bridge operations

All operations below run in an offline Python or JNI client as well as a
network-enabled client. `payload` means a parsed JSON value.

| Operation | Arguments |
| --- | --- |
| `codec.build_cloud_password_token_request` | `oauth_client_id`, `user_name`, `password`, `language`, `user_agent` |
| `codec.build_cloud_refresh_token_request` | `oauth_client_id`, `refresh_token`, `language`, `user_agent` |
| `codec.build_cloud_sms_token_request` | `oauth_client_id`, `user_name`, `sms_code`, `language`, `user_agent` |
| `codec.build_cloud_sms_code_request` | `phone_number`, `language`, `user_agent` |
| `codec.build_cloud_sign_out_request` | `access_token`, `user_agent` |
| `codec.build_cloud_creator_profile_request` | `access_token`, `user_agent` |
| `codec.build_cloud_device_list_request` | `session`, `query` |
| `codec.build_cloud_mqtt_config_request` | `client_id`, `access_token`, `user_agent` |
| `codec.build_cloud_device_product_detail_request` | `session`, `device_id` |
| `codec.build_cloud_device_gcode_list_request` | `session`, `device_id` |
| `codec.decode_cloud_token_response` | `payload` |
| `codec.decode_cloud_creator_profile_response` | `payload` |
| `codec.decode_cloud_device_list_response` | `payload` |
| `codec.decode_cloud_mqtt_config_response` | `payload` |
| `codec.decode_cloud_device_product_detail_response` | `payload` |
| `codec.decode_cloud_device_entry` | `payload`, containing the observed outer `pid` and inner `detail` |
| `codec.encode_sync_login` | `client_id` |
| `codec.build_sync_login_publication` | `client_id`, `user_topic` |
| `codec.connection_subscription_topics` | `config`, `selected_devices` |
| `codec.decode_connection_event` | `payload` |

A `session` has `client_id`, `access_token` and `user_agent`. A device-list
`query` has `current_page`, `app_id` and `platform_id`. The recovered page size
is 100; the SDK makes one request for the selected page and returns `has_next`.
It does not enumerate accounts or silently fetch all pages.

## Network bridge operations

Each operation requires a previously opened HTTP client and an explicit,
single-use operation token.

| Operation | Arguments beyond `client_id` and `operation_id` | Result |
| --- | --- | --- |
| `http.cloud_execute` | `request`: a `CloudRequest` plan | HTTP status and JSON body |
| `http.cloud_password_token` | `request`: password-token input fields | HTTP status and typed granted/rejected outcome |
| `http.cloud_refresh_token` | `request`: refresh-token input fields | HTTP status and typed granted/rejected outcome |
| `http.cloud_sms_token` | `request`: SMS-token input fields | HTTP status and typed granted/rejected outcome |
| `http.cloud_upload_object` | `plan`, `path`, optional `expected_size` | HTTP status, transferred bytes, object key and storage reference |
| `http.download_signed_file` | `url`, `destination`, `max_bytes` | Bytes atomically committed to a new destination |

For a device list, profile, product/detail or MQTT configuration, build the
corresponding plan, execute it once, then pass its response body to the matching
decoder. This uses the same Rust contract from Python and Java without copying
wire field handling into either binding.

## Device services, files and storage

These plan operations also run offline. Their execution requires the explicit
HTTP operation described above. Delete, bind, job and slice actions have side
effects even when the recovered method happens to be GET. The SDK never calls
them as part of polling or retries them automatically.

| Plan operation | Arguments |
| --- | --- |
| `codec.build_cloud_bind_device_request` | `session`, `request`: `serial_number`, `product_id`, `name` |
| `codec.build_cloud_unbind_device_request` | `session`, `device_id` |
| `codec.build_cloud_account_relationship_request` | `session`, `email` |
| `codec.build_cloud_time_lapse_list_request` | `session`, `device_id`, `page_size` |
| `codec.build_cloud_time_lapse_delete_request` | `session`, `job_ids` |
| `codec.build_cloud_local_file_job_request` | `session`, `job`: same fields as `codec.encode_cloud_local_file_job` |
| `codec.build_cloud_file_job_request` | `session`, `job`: same fields as `codec.encode_cloud_file_job` |
| `codec.build_cloud_cancel_slice_task_request` | `session`, `task_id` |
| `codec.build_cloud_retry_slice_task_request` | `session`, `task_id` |
| `codec.build_cloud_upload_policy_request` | `session`, `request`: `keys` |
| `codec.build_cloud_object_upload_plan` | `policy`, `key` |

Response operations accept `payload`: `codec.decode_cloud_bind_device_response`,
`codec.decode_cloud_account_relationship_response`,
`codec.decode_cloud_service_acknowledgement`,
`codec.decode_cloud_time_lapse_list_response`,
`codec.decode_cloud_gcode_list_response` and `codec.decode_cloud_job_results`.
`codec.decode_cloud_upload_policy_response` additionally requires
`requested_keys`; missing policy entries are errors. Accepted cloud jobs retain
their per-device job IDs. Rejected devices retain their reported error codes.
Neither result proves that the printer downloaded or started a job.

Timelapse listing uses one explicitly bounded page. Missing dimensions and
unknown resolution labels remain available as reported data. A returned URL is
not proof of media availability or a permanent storage location.

`download_signed_file` preserves the signed query while confining the URL to an
explicitly configured storage origin. It never inherits account headers,
follows no redirects, enforces the download byte limit and atomically commits
to a new path. Existing files are not overwritten. The host must authorize the
network destination and destination-file write before calling this method.

The verified object upload is a raw PUT with no explicit application headers,
not the generic multipart upload helper. `upload_cloud_object` streams a regular
file with a checked content length, bounded chunks, cancellation and progress.
It confines the signed upload URL to the storage client's configured origin,
rejects userinfo/fragments and explicit plan headers, and never inherits account
headers from that client. The signed upload URL, object key and resulting stored
reference have distinct roles. Only the signed URL is used for the PUT.

The host must permit and open the storage origin separately, audit the source
file read, protect the signed URL, and supply an expected file size when its
metadata is already known. Upload success acknowledges storage acceptance. A
job submission remains a separate explicit request. Cancellation after sending
bytes retains an unknown remote outcome.

`codec.encode_lan_wan_bind_notification` accepts `serial_number` and produces
the recovered serial-only body. `http.lan_notify_wan_bind` accepts the normal
LAN client/operation identity and calls `/notifyWanBind` once. This notification
does not establish device ownership or perform the cloud bind. The host may
request it after an authenticated cloud bind has actually been acknowledged.

## Preset synchronization

The implemented dialect is the pinned desktop binary's query/push/delete
contract. Both create and update use its push route. The different add/update
and optimistic timestamp interface described by a newer public header is not
silently substituted. The implemented service makes no compare-and-swap promise.

| Operation | Arguments |
| --- | --- |
| `codec.build_cloud_preset_query_request` | `client_id`, `access_token`, `user_agent` |
| `codec.build_cloud_preset_push_request` | `session`, `request`: `setting_id`, `name`, `preset_type`, `base_id`, `inherits`, `values` |
| `codec.build_cloud_preset_delete_request` | `session`, `setting_id` |
| `codec.decode_cloud_preset_query_response` | `payload` |
| `codec.decode_cloud_preset_push_response` | `payload` |
| `codec.decode_cloud_preset_delete_response` | `payload`, `expected_setting_id` |

`values` contains configuration strings only. Metadata is explicitly separated
and cannot impersonate an absent field. Rust hosts can use
`PresetPushRequest::from_orca_values` and `PresetRecord::orca_values` to convert
the stable host map. Reported timestamp text is preserved alongside normalized
Unix epoch milliseconds. Tombstones and absent values remain distinct. Delete
responses must identify the requested setting; the observed missing-setting
code becomes `already_absent`. No decoder modifies a local preset file or cache.

## MQTT application events

The recovered desktop synchronization publication uses the caller's user
topic and QoS 1. The bridge publication plan returns a JSON `payload`, `topic`
and `qos` suitable for `mqtt.publish`. The synchronization event is `kickoff`;
receiving it does not authenticate a client or prove login success.

User, selected-device and common subscription topics remain separate. The SDK
does not invent a subscription QoS, broker port or transport mode from an
unrecognized service value. A caller must select an explicitly supported
endpoint and supply the verified service credentials.

Connection decoding distinguishes device details, binding changes, online and
offline reports, keepalive, profile/unregister synchronization, slicing,
download and unzip events. It preserves unknown documents and does not execute
incoming command text. Slice timestamps remain reported integers because the
retained parser does not establish their unit or epoch. Download/unzip events
remain distinct from printer execution.

MQTT local acceptance and broker acknowledgment are separate events. Explicit
QoS 1 and 2 acknowledgments correlate with the local receipt and connection
epoch. Reconnects restore desired subscriptions without replaying publications.
See [MQTT.md](MQTT.md) for those transport semantics.

## Evidence and qualification

Wire contracts are derived from retained normal desktop producers and parsers,
with exact artifact/function references in [PROTOCOL_EVIDENCE.md](PROTOCOL_EVIDENCE.md)
and the protocol evidence files. Synthetic codec fixtures and local HTTP/MQTT
servers validate this implementation. These checks do not establish production
backend availability, an account entitlement, a broker admission or a physical
printer result.
