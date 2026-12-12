# SDK protocol completion matrix

This is a surface inventory, not a percentage-complete metric. It does not
change any previous reverse-engineering denominator. Source implementation,
offline verification, host integration, backend qualification, and physical
printer execution are separate claims.

The principal source contract is the retained desktop network library and its
public caller interface. One retained Creator 5 Pro firmware receiver adds
artifact-specific discovery evidence. There is no model-wide certification.
See `PROTOCOL_EVIDENCE.md`, `LAN_RESPONSE_EVIDENCE.md`,
`CLOUD_AND_CONNECTION_EVIDENCE.md`, and `DISCOVERY_RECEIVER_EVIDENCE.md` for
hashes and exact anchors.

## Implemented normal printing and account contracts

| Surface | Rust implementation | Qualification still separate |
|---|---|---|
| Discovery | Eight-byte probe, 280-byte advertisement codec; bounded UDP client; generic explicit tail; named verified firmware receiver profile | Real networks, other firmware/model acceptance, multicast behavior |
| LAN identity and capabilities | Product response, raw future product capability codes | Model capability semantics beyond the observed contract |
| LAN detail | Job/thermal/progress fields, nozzle/station/material/camera/capability telemetry; consumed desktop fields and units | Device freshness, actual heater behavior, material sensors |
| LAN files | Legacy/detailed G-code list, metadata, thumbnail Base64 | Real file inventory, image format support |
| LAN upload/print | Proven multipart contract, separate printGcode request, application acknowledgement | File storage and physical print execution |
| LAN controls | Proven control builders and dedicated current-job empty-ID action | Physical motion, temperature, fans, load/unload and detection behavior |
| Cloud account | Password/refresh/SMS token plans; SMS-code request; sign-out; profile aliases; relation result | Caller-owned application identity, deployed account policy, current service behavior |
| Cloud printers | Paged listing, product/detail, bind/unbind plans and typed responses; dedicated LAN bind notification | Binding origins/authorization, modern backend model support |
| Cloud files and timelapse | File listing, timelapse listing/deletion; typed optional dimensions | Actual storage content, signed link lifetime, media playback |
| Cloud upload | Common-policy request, requested-key response selection, raw PUT plan, separate stored reference URL | Current policy signatures, storage origin allowlist, authorization and availability |
| Cloud jobs | Local-file and uploaded-object request plans; per-device acceptance/errors | Download, unzip, start, finish, physical result |
| MQTT commands | Known device commands, material mapping, jobs, refresh and camera signaling | Firmware behavior and negotiated media path |
| Cloud slice actions | Exact cancellation GET and retry POST request plans | Current backend task ownership, actual cancellation/retry effects |
| MQTT connection events | Sync-login kickoff, profile/account notifications, binding/online/offline, detail/keepalive, slicing/download/unzip, unknown retention | Current backend delivery and session conflict policy |
| MQTT publication policy | Caller-selected user/device/common topic classification; QoS1 outgoing normal commands | Broker authorization, exactly which callbacks a live backend emits |
| Preset synchronization | Pinned query/push/delete plans, string-map conversion, tombstones, epoch/ISO normalization, delete correlation | Current service dialect, simultaneous writers and server conflicts |

The transport and native-binding modules are integrated by the parent task;
their test/build receipts describe what actually ran. A codec appearing here
does not imply that every UI control, platform binary, or live service path has
been qualified.

## Concrete omissions and unresolved source contracts

| Surface | Present evidence | Remaining work or deliberate boundary |
|---|---|---|
| Current preset add/update and optimistic concurrency | Public header describes separate add/update routes and ISO update timestamp; retained binary uses push and strips updated_time | Obtain the matching updated implementation or a legitimate current API contract before emitting a new dialect. Do not claim conflict protection from the implemented push route. |
| LAN file deletion | No such route identified in the retained public interface/selected inventory | Do not invent an endpoint. Add only if a corresponding original contract is recovered. |
| Additional discovery receiver profiles | One hash-pinned firmware receiver does not inspect the normal probe payload | Other models/firmware remain unqualified. Generic explicit-tail API remains available. |
| Camera video transport and playback | Telemetry URLs and control signaling are modeled | Video decoding, stream negotiation and per-platform player integration are separate from those codecs. |
| Vendor AI generation services | Header/inventory expose image upload, points, pipeline create, model jobs, image/text generation, polling and abort | No dedicated typed Rust service wrappers yet. These are vendor backend features rather than slicing-core or printer-transport prerequisites. They remain visible as unimplemented surfaces. |
| Vendor model marketplace/community | Header exposes print-list add/remove, like/report, click count, tracking, messages, and generic business GET/POST | Dedicated typed contracts and host workflows are not implemented in this batch. Generic HTTP is not counted as completing them. |
| Log upload and feedback linkage | Header exposes uploadLogFileCloud/Ex and feedback IDs | No automatic log gathering/upload or incoming-command execution. A future explicit user workflow requires an independently reviewed data selection contract. |
| Browser/website and marketing URLs | Vendor exports home-page URL and generic service helpers | Host configuration concerns, not hardcoded vendor origins in the SDK. |

## Qualification that cannot be replaced by more synthetic tests

Real printer tests must establish discovery on the target network, identity and
capability reporting, file upload and print sequencing, pause/resume/cancel,
motion and heater behavior, material mapping, and error recovery for each
supported model/firmware combination. Backend tests require legitimate caller
credentials and approved configuration, and must cover OAuth, account/device
ownership, MQTT topics, policy URL lifetimes, object upload, job correlation,
and presets. None of these live actions was performed during offline contract
recovery. A unit test does not clear a hardware or backend qualification row.
