# HTTP adapter

Enable the `http` feature and create `HttpClient` with a base origin,
`HttpOptions` and `RequestHeaders`. HTTPS is the default; ordinary LAN HTTP is
available only through explicit `allow_plaintext`. Optional CA PEM certificates
extend the public root set without disabling hostname verification.

## Authentication and routes

Headers are scoped to the configured origin. `RequestHeaders::bearer` and
`replace_bearer` accept host-provided tokens; all header Debug output is redacted.
A token rotation affects subsequent requests and never replays an old request.
Host, length, content type, transfer encoding and connection headers belong to
the adapter and cannot be injected through this API.

Routes must be absolute paths on that origin. Authority changes, query strings,
fragments and control characters are rejected. Redirects, ambient proxy
configuration and automatic retries are disabled. The SDK does not scrape
credentials or implement an invented account-login/refresh flow.

`get_json`, `post_json` and `post_encoded_json` return actual HTTP status/body
receipts. Body decoding remains explicit. Non-2xx status is an error, and
response bodies are bounded even when the server uses chunked encoding.

`LanClient` adds these recovered contracts:

| Operation | Route and encoding | Result handling |
| --- | --- | --- |
| `product` | POST `/product`, serialNumber/checkCode JSON | Raw bounded HTTP receipt |
| `detail` | POST `/detail`, same general JSON | Requires integer code=0 and top-level detail; returns extended telemetry |
| `gcode_list` | POST `/gcodeList`, same general JSON | Raw bounded HTTP receipt |
| `gcode_thumbnail` | POST `/gcodeThumb`, adds fileName | Raw bounded HTTP receipt |
| `control` | POST `/control`, general fields plus command under payload | Requires integer application code=0 |
| `print_gcode` | POST `/printGcode`, verified existing-file job body | Requires integer application code=0 |
| `upload_gcode` | POST `/uploadGcode`, one multipart gcodeFile | Requires integer application code=0 |

For raw receipt methods, callers must decode the specific application payload
before claiming successful remote behavior. A 2xx status is not a printer job
admission. For the confirmed general response parser, nonzero raw codes are
preserved in `DeviceRejected`; the SDK does not adopt the vendor's lossy remap.

The LAN upload uses these headers: serialNumber, checkCode, fileSize,
printNow, levelingBeforePrint, flowCalibration, firstLayerInspection,
timeLapseVideo, useMatlStation, gcodeToolCnt and materialMappings. Flags are
literal `true`/`false`; mappings use the LAN dialect. There is one multipart
file field named gcodeFile, and the caller supplies its destination basename.

## Streaming and progress

Files stream in 64 KiB chunks. No whole-file buffer is allocated. Source files
must be regular files and remain stable during the transfer. Size changes
observed before or during streaming fail the request; same-size concurrent
content edits are not detected. Hosts should use immutable prepared artifacts.

`TransferMonitor` can be polled from another thread. `processed_bytes` means
file bytes read by the upload producer or written during a download. It is not
TCP delivery, server acceptance, application admission or physical execution.

`upload_cloud_pair` takes two independent `MultipartTarget`s with scoped
clients/routes and host-supplied form policy fields. It streams G-code first,
then the thumbnail, with cumulative file-byte progress. The first error stops
the sequence. After G-code succeeds, a thumbnail failure returns `PartialUpload`
with the first status and original second error. Composite delivery is then
unknown even if the thumbnail itself was never sent. No rollback or retry is
invented, and no signing secret is embedded.

## Deadlines, cancellation and delivery

Options set connect, total-request and read deadlines. Preparation metadata is
also inside a cancellable deadline. Cancellation before request admission is
`NotSent`; after admission the adapter conservatively reports `Unknown`.
An acknowledgement that is ready at the same instant as cancellation is
retained. Hosts must reconcile ambiguous submissions before deciding to retry.

Cloud-pair preparation and each of its two requests have a bounded deadline;
the request deadline is not one shared deadline for the entire three-stage
sequence. Authentication/configuration errors are not interpreted as successful
remote cancellation.

Downloads stream to a newly created temporary file in the destination directory.
The creation and every blocking write own their cleanup guard, so abandoning
an await cannot lose the cleanup owner. Cleanup closes the file before removal,
including on Windows. An outstanding OS filesystem call may finish before
cleanup can run; it cannot be forcibly interrupted by Rust cancellation.

The final non-overwriting hard-link commit begins only after a cancellation
check. Once started, the adapter awaits its real result rather than returning
cancellation while the destination could still appear later. This small local
commit lies outside the network/transfer cancellation deadline. Existing files
are never overwritten. Filesystems without same-directory hard-link support
return an explicit file error. Cancellation does not delete an existing user
file or a successfully committed download.

## Tests

`tests/http_loopback.rs` exercises actual request bytes, token rotation,
redirect refusal, bounded declared/chunked bodies, deadlines, pre-send and
in-flight cancellation, LAN multipart headers, detail envelope validation,
application error rejection, ordered/partial object uploads, download commit,
existing-file refusal, failure/cancellation cleanup, and verified/untrusted/
wrong-hostname TLS. Servers bind only to loopback. Results are reported in
VALIDATION.md; none is a production-cloud or physical-printer test.
