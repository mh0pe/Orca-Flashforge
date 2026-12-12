# Protocol contract and evidence

This SDK is an independent Rust implementation of the selected contracts below.
It does not embed the proprietary library or copy its decompiled implementation.
Tests use synthetic data and establish the behavior of this SDK. They are not
live-device results, backend acceptance results, or new execution coverage of
the original firmware or plugin.

## Pinned evidence

The public comparison header is FlashForge/Orca-Flashforge commit
`84b7074b252af144a75fec04a0db3c21e6e65536`:

[FlashNetwork.h](https://github.com/FlashForge/Orca-Flashforge/blob/84b7074b252af144a75fec04a0db3c21e6e65536/src/slic3r/GUI/FlashForge/FlashNetwork.h)

The retained copy has SHA-256
`f7f6cc83922956e01d58f4741c7e709b8f92d29731b6f9c67461ebd6e7a0f4ba`.

The implementation observations come from the x86_64 `libFlashNetwork.dylib`
distributed with official Flash Studio Desktop 1.7.15. The original binary
SHA-256 is
`aeef420c2133bd9707eef3f3beb500b12b70e9375ed91c9277c522c960819b30`.
The retained acquisition records, original instructions and byte-verification
receipts establish that artifact identity. Matching release membership and API
version do not establish the exact source commit used to build that binary.

The existing evidence packet contains:

| Retained evidence artifact | SHA-256 |
| --- | --- |
| `desktop-plugin/job-contract/RESULTS.md` | `5afc4ed3af06f874715460d7a66800357d57090bbc8ec235ceb91ef6d07f0be8` |
| `desktop-plugin/job-contract/findings.json` | `d556e344b9e1303ed0fe30449240811d3553652b21a1b9b5cab49fea87a77136` |
| LAN detail parser export at `0x634c0` | `1f5cc6256bb893c5748bc6c8173ce44a99ed6a3701c7c8273f6612baaee50867` |
| WAN detail parser export at `0x67e70` | `9b1dcbed77f6135d4925bda4eb5301e4d45adcee6523605671a5dbc1a8a6d534` |
| Connection detail parser export at `0x90e0` | `67532811afe4ec5a1591acb49cd298fba74ee5240310d3f9358629ca283e9d32` |

Parser-export hashes refer to the retained evidence files, not to source code
included in this crate. All addresses here are original Mach-O virtual
addresses with image base zero. Earlier incomplete decompiler paths are retained
in the evidence packet; this implementation uses the reviewed field contracts
and byte-bound follow-up, rather than inferred decompiler tails.

## Implemented codecs

| SDK API | Established contract | Original anchor |
| --- | --- | --- |
| `encode_material_mappings(Lan, ...)` | LAN material field names and colors | `lanMaterialMapping2Arr`, `0x56c60` |
| `encode_material_mappings(Wan, ...)` | WAN material field names and colors | `wanMaterialMapping2Arr`, `0x96eb0` |
| `encode_cloud_local_file_job` | Cloud HTTP job request for a file stored on the printer | `makeWanDevAddJob`, `0x5a480` |
| `encode_cloud_file_job` | Cloud HTTP job request referencing uploaded objects | `makeWanDevAddCloundJob`, `0x5a880` |
| `decode_device_detail(LanHttp, ...)` | Selected fields from the inner LAN detail object | `getLanDevDetail`, `0x634c0` |
| `decode_device_detail(CloudHttp, ...)` | Selected fields from the inner cloud `detail` object | `getWanDevDetail`, `0x67e70` |
| `decode_device_detail(Connection, ...)` | Selected fields from connection detail data | `getDevDetail`, `0x90e0` |
| `decode_connection_status_event` | `payload.data` envelope followed by connection detail parsing | `getDevStatus`, `0x7170` |
| `decode_local_job_response` | Code-zero response containing `data.jobID` and `data.thumbPath` | `parseWanDevAddJob`, `0x75040` |
| `decode_job_event` | `payload.jobId`, `deviceId`, `status`, optional integer `percentage` and `errorCode` | `getJobInfo`, `0x7ee0` |

### Transport and file location are different concepts

`encode_cloud_local_file_job` is a **cloud HTTP** request for a file already on a
printer. Its name is deliberately different from a LAN upload. Both job request
encoders in this version use the WAN material mapping dialect.

The connected/MQTT forms are different again: `commands` implements the
`newLocalJob_cmd` and `newJob_cmd` envelopes, with their different file-key
spelling and job information. A cloud HTTP body cannot be sent unchanged
through that channel.

### Material mapping

| SDK field | LAN key | WAN key |
| --- | --- | --- |
| `tool_id` | `toolId` | `tNum` |
| `slot_id` | `slotId` | `slot` |
| `material_name` | `materialName` | `mt` |
| `tool_material_color` | `toolMaterialColor` | `sRgb` |
| `slot_material_color` | `slotMaterialColor` | `tRgb` |

The WAN color correspondence is intentional. The two synthetic fixture colors
are different so reversing that correspondence causes a test failure.

### Cloud job bodies

The local-file request emits `deviceID`, `fileName`, `printNow`, `leveling`,
`flowCalibration`, `firstLayerInspection`, `timeLapseVideo`, `useMs`, `tCount`
and `ms`. It does not use the connection command's client-supplied job ID or
thumbnail fields.

The uploaded-file request emits the device-ID array, `bucket`, `endpoint`,
`fileMeta`, `thumbMeta`, the six print/material flags, `tCount`, `ms`, `unionId`
and `plateNo`. Its leveling key is `levelingBeforePrint`. Each file metadata
object contains `name`, `contentType`, `md5`, `size`, `storageUrl` and
`storageKey`.

These are JSON body encoders. They do not select network endpoints, acquire
credentials, upload files, publish MQTT messages or start a printer.

## Selected device telemetry

`decode_device_detail` accepts an **inner detail object**, not an unspecified
full HTTP response. The caller must supply the documented object for its
transport. The separate connection helper consumes the proven `payload.data`
envelope.

| Neutral field | LAN HTTP key | Cloud HTTP key | Connection key |
| --- | --- | --- | --- |
| Device identity | Not supplied in this subset | `deviceID` | `deviceID` |
| Job identity | Not supplied in this subset | `jobID` | `jobID` |
| Name | `name` | `printerName` | `printerName` |
| Firmware version | `firmwareVersion` | `firmwareVersion` | `firmwareVersion` |
| Status | `status` | `status` | `status` |
| Progress ratio | `printProgress` | `progress` | `progress` |
| Elapsed seconds | `printDuration` | `duration` | `duration` |
| Estimated seconds | `estimatedTime` | `estimateTime` | `estimateTime` |
| Remaining storage in GB | `remainingDiskSpace` | `remainMemory` | `remainMemory` |
| Cumulative minutes | `cumulativePrintTime` | `cumulativePrintTime` | `cumulativePrintTime` |
| Explicit cumulative seconds | Unavailable | Unavailable | `cumulativePrintTimeSecond` |
| Cumulative filament in mm | `cumulativeFilament` | `cumulativeFilament` | `cumulativeFilament` |
| Right temperature | `rightTemp` | `rightTemperature` | `rightTemperature` |
| Right target | `rightTargetTemp` | `rightTargetTemperature` | `rightTargetTemperature` |
| Left temperature | `leftTemp` | `leftTemperature` | `leftTemperature` |
| Left target | `leftTargetTemp` | `leftTargetTemperature` | `leftTargetTemperature` |
| Bed temperature | `platTemp` | `platformCurTemperature` | `platformCurTemperature` |
| Bed target | `platTargetTemp` | `platformTargetTemperature` | `platformTargetTemperature` |
| Chamber temperature | `chamberTemp` | `chamberTemperature` | `chamberTemp` |
| Chamber target | `chamberTargetTemp` | `chamberTargetTemperature` | `chamberTargetTemp` |

The public header supplies the physical units. The retained implementation
establishes the selected key-to-field assignments without parser-side scaling.
The HTTP parsers do not populate the appended cumulative-seconds validity pair.
The connection parser does so only when that value is reported. The SDK
therefore never derives seconds availability by multiplying the minute total.

The scalar snapshot remains a stable subset. The `telemetry` module adds nozzle
arrays, material-station and independent-material structures, camera metadata,
capability codes, position, fans, switches, and selected speed fields without
changing the snapshot's units or missing-value behavior.

## Deliberate SDK validation and normalization policies

The following are SDK design decisions. They are not assertions that every
vendor parser or firmware version enforces the same restrictions:

- Encoded and decoded JSON documents are bounded to 1 MiB. Normal serde_json
  nesting checks remain enabled.
- Optional telemetry and optional event fields map missing or JSON null to
  `None`. A reported zero is `Some(0)`. A known field with an incompatible type
  fails instead of becoming a default value.
- Durations, lengths and storage quantities must be finite and nonnegative.
  Celsius values must be finite and can be negative. Progress ratios are
  bounded to `[0,1]`.
- Job-event percentages must be JSON integers in `[0,100]`. They are not
  silently treated as device progress ratios. The original parser's absent
  percentage default is deliberately not reproduced: absence remains `None`.
- Unknown device status strings are retained. Other unrecognized detail fields
  are ignored, allowing additions to the protocol without inventing meanings.
- Required acknowledgement/event IDs are nonempty opaque strings. Their
  spacing, case and content are preserved. An empty telemetry `jobID` is
  normalized to `None`, representing no active job; an empty provided device
  ID is rejected.
- A request must target at least one device. File sizes must fit the recovered
  signed 64-bit field and tool counts must fit the signed 32-bit field.
- An empty material array is permitted even with a positive tool count, matching
  the recovered null-mapping behavior. A nonempty array must contain exactly
  the declared number of tool entries. Rust owns the array and never relies on
  a caller-provided pointer allocation.
- A successful HTTP job response produces `LocalJobAcknowledgement`. It does
  not mutate a lifecycle object or claim that the printer executed the job.
- A nonzero HTTP application code remains `CodecError::RemoteFailure` and does
  not require success-only response fields.

## Extended normal protocol contracts

The additional observations were exported from a freshly imported, locally
owned Ghidra project using the same pinned binary. The original retained
project had a different recorded owner; its ownership record was not changed.
The new pass disabled global analysis and disassembled only functions bounded
by original Mach-O `LC_FUNCTION_STARTS` metadata. Direct callee entry definitions
were added to improve analysis. Ghidra instruction receipts compare every
exported instruction against original file bytes. Selected decompiler outputs
can continue into adjacent routines after an unresolved nonreturning import;
only operations within the metadata bounds were used as contract evidence.

Some larger exports were killed by the environment's memory limit. Completed
exports below provide the cited instructions. A planned nonreturn annotation
for the standard stack-check failure import was not successfully saved and is
not claimed as part of these completed exports. Small library helper and
response slices were additionally inspected using `objdump`; these inspect
bytes and do not run the vendor library.

| Completed additional receipt | Manifest SHA-256 |
| --- | --- |
| `essentials-export/manifest.json` | `26f2f3505bd41ebf87c0f223e1b760663b2bd28d02b620b4bf46c52a812f593c` |
| `commands-export/manifest.json` | `dde3601b95973aade63af53322495c5099e9b7344c56e9fda742e59a95003237` |
| `lan-control-export/manifest.json` | `0cf78a085046b4c4c575cd32f14ada6a6b96b470b46b63a45b32ca6831a9fdb9` |
| `routes-instructions-export/manifest.json` | `3623184f268c7c99a93785992163120935416fddfd258d9be1e284a6c51843da` |

`PROTOCOL_EVIDENCE_INDEX.json` records the completed export counts, hashes and
function-bound hashes. The companion protocol-evidence archive retains the
receipts, analysis configuration, preparation scripts and selected exports.
Neither the binary nor decompiled implementation is included in this SDK.

### Connection job encoders

`encode_connection_local_file_job` follows `startJob2Str` at `0x3940`:

```json
{"cmd":"newLocalJob_cmd","args":{"jobId":"synthetic-job","thumbPath":"thumb.png","fileName":"file.3mf","printNow":true,"leveling":false,"flowCalibration":false,"firstLayerInspection":false,"timeLapseVideo":false,"useMs":false,"tCount":0,"ms":[]}}
```

`encode_connection_cloud_file_job` follows `startCloundJob2Str` at `0x4080`.
Its `jobInfo` is an array of two-element arrays, each containing the device
serial number and its already allocated job ID. These are not objects and
not cloud device IDs. The args keys are `filename`, `fileMd5`, `filepath`,
`thumbPath`, the same six flags, `tCount`, and `ms`. The file and thumbnail
paths correspond to their already uploaded storage URLs. The command does
not contain cloud HTTP `fileMeta`, `thumbMeta`, `bucket`, or `endpoint`.

Both connection encoders use the WAN material mapping. They preserve the
single-file and cloud-file filename capitalization difference. Pairing each
serial number with its job ID in one Rust record removes the original
parallel-pointer-array requirement without changing the wire shape.

### Normal connection and LAN controls

`DeviceCommand` is a neutral serializable SDK DTO. `encode_connection_command`
creates a JSON object with exactly `cmd` and `args`. The table below specifies
the recovered command contract; a name in one column does not imply aliases
in other transports.

| Command | `cmd` | `args` keys | Original function |
| --- | --- | --- | --- |
| Refresh detail | `deviceUpdateDetail_cmd` | Empty object | `updateDetail2Str`, `0x3760` |
| Temperature | `temperatureCtl_cmd` | `platform`, `rightNozzle`, `leftNozzle`, `chamber`, `nozzles` | `tempCtrl2Obj`, `0x93e00` |
| Light | `lightControl_cmd` | `status` | `lightCtrl2Obj`, `0x94430` |
| Air filter | `circulateCtl_cmd` | `internal`, `external` | `airFilterCtrl2Obj`, `0x94690` |
| Clear fan | `clearFan_cmd` | `status` | `clearFanCtrl2Obj`, `0x94930` |
| Move | `moveCtrl_cmd` | `axis`, `delta` | `moveCtrl2Obj`, `0x94b90` |
| Extrude | `extrudeCtrl_cmd` | `axis`, `delta` | `extrudeCtrl2Obj`, `0x94e60` |
| Home | `homingCtrl_cmd` | Empty object | `homingCtrl2Obj`, `0x95100` |
| Material station | `ms_cmd` | `slot`, `action` | `matlStationCtrl2Obj`, `0x952b0` |
| Independent material | `ipdMs_cmd` | `action` | `indepMatlCtrl2Obj`, `0x95580` |
| Print adjustments | `printerCtl_cmd` | `zAxisCompensation`, `speed`, `chamberFan`, `coolingFan`, `coolingLeftFan` | `printCtrl2Obj`, `0x957e0` |
| Job control | `jobCtl_cmd` | `jobID`, `action` | `jobCtrl2Obj`, `0x95c90` |
| Clear platform | `stateCtrl_cmd` | `action` | `stateCtrl2Obj`, `0x95f30` |
| Clear error | `errorCodeCtrl_cmd` | `action`, `errorCode` | `errorCodeCtrl2Obj`, `0x96190` |
| Plate detection | `plateDetectControl_cmd` | `action` | `plateDetectCtrl2Obj`, `0x96460` |
| First-layer detection | `firstLayerDetectControl_cmd` | `action` | `firstLayerDetectCtrl2Obj`, `0x96690` |
| Camera stream | `streamCtrl_cmd` | `action` | `cameraStreamCtrl2Str`, `0x51c0` |
| Station configuration | `msConfig_cmd` | `slot`, `mt`, `rgb` | `matlStationConfig2Obj`, `0x968f0` |
| Independent configuration | `ipdMsConfig_cmd` | `mt`, `rgb` | `indepMatlConfig2Obj`, `0x96c10` |

The public header establishes action values: switch and camera actions are
`open` or `close`; job actions are `pause`, `continue`, or `cancel`; detector
actions are `continue` or `stop`; material actions are integer 0 for load and
1 for unload. Clear platform uses `setClearPlatform`; clear error uses
`clearErrorCode`. Movement axes are `x`, `y`, `z`, and extrusion uses `e`.
Delta and Z compensation are signed millimeters.

Scalar temperature fields and print adjustment percentages are rounded to
whole signed 32-bit values by the recovered implementation. The SDK uses
nearest-integer rounding with half values away from zero and rejects values
outside the integer range. Nozzle-array temperatures and Z compensation retain
fractional values. The finite signed control fields intentionally do not
invent printer-specific sentinel or operating-limit rules. Hosts apply the
printer's capabilities and operating limits before sending physical controls.

The empty refresh/home `args` value is an object, not an array or JSON null.
The relevant constructors are at `0x85d0`/`0xba20`; the linked Boost helper
`maybe_object` at `0x8e2e0` returns true for the empty list, and `make_value` at
`0x91a90` takes the object branch. This was checked against the pinned binary
rather than assuming an initializer-list representation.

### LAN HTTP routes, request bodies and acknowledgements

These are observed normal desktop routes. Authentication and destination
selection use caller-owned pairing values and explicit endpoints.

| Method and path | Request contract | Original anchors |
| --- | --- | --- |
| `POST /product` | JSON `serialNumber`, `checkCode` | Wrapper `0x30b40`, builder `0x56430` |
| `POST /detail` | Same general JSON | Wrapper `0x31080`, builder `0x56430` |
| `POST /gcodeList` | Same general JSON | Wrapper `0x31450`, builder `0x56430` |
| `POST /gcodeThumb` | General JSON plus `fileName` | Wrapper `0x31830`, builder `0x56620` |
| `POST /printGcode` | Body described below | Wrapper `0x31c10`, builder `0x56810` |
| `POST /control` | General JSON plus `payload: {cmd, args}` | Wrappers `0x31fe0..0x35e90`; builders `0x570c0..0x591e0` |
| `POST /uploadGcode` | Multipart part and headers described below | Wrapper `0x36260`, `postLanGcode` at `0x4fbd0` |

The JSON routes set `Content-Type: application/json`. Normal `/control`
builders embed the shared command object as `payload`, alongside
`serialNumber` and `checkCode`. The SDK deliberately rejects the detail
refresh and camera stream variants in `encode_lan_control`, because the
retained interface does not establish LAN control wrappers for them.

`/printGcode` writes `serialNumber`, `checkCode`, `fileName`,
`levelingBeforePrint`, `flowCalibration`, `firstLayerInspection`,
`timeLapseVideo`, `useMatlStation`, `gcodeToolCnt`, and LAN `materialMappings`.
It does not emit `printNow`, a caller-supplied job ID, or a thumbnail path.
`LanPrintJob` therefore exposes the exact applicable options rather than
silently ignoring a generic print-now option.

`/uploadGcode` uses multipart part name `gcodeFile`. Its submitted filename is
the requested destination name, not necessarily the source path basename.
`serialNumber`, `checkCode`, `fileSize`, `printNow`, `levelingBeforePrint`,
`flowCalibration`, `firstLayerInspection`, `timeLapseVideo`, `useMatlStation`,
`gcodeToolCnt`, and `materialMappings` are HTTP headers. The six boolean headers
use literal `true`/`false`, and `materialMappings` is LAN-key JSON. The multipart
implementation supplies a valid boundary rather than manually copying a
bare content-type header from a vendor curl setup.

Upload, print and normal control wrappers invoke `parseLanGeneral` at
`0x5e350`. Its response callback at `0x6e6f0` reads integer `code`: zero
succeeds. The vendor maps 1 to 1001, 2 to 2, 3 to 3, and other nonzero values
to -1. The SDK preserves a raw nonzero application code instead of losing
that information through this remapping. A successful response alone says
nothing about physical execution.

The LAN detail callback at `0x6e950` selects the top-level `detail` object
after code zero. `decode_lan_detail_response` implements this exact envelope.
`data.detail` is not accepted as a substitute. G-code listing uses
`gcodeListDetail` if present and otherwise `gcodeList`, as established by the
retained callback at `0x6ea30`. The `lan` module now provides typed product,
legacy/detailed listing, tool metadata and canonical Base64 thumbnail decoders.
Their original-byte provenance and capability-code distinctions are documented
in `LAN_RESPONSE_EVIDENCE.md`.

No LAN file-delete route was identified in the retained public header and
selected function inventory. This SDK does not invent one.

### Extended telemetry

`decode_extended_device_detail` accepts the same inner object as the scalar
decoder. `decode_extended_connection_status_event` accepts `payload.data`.
The `DeviceTelemetry.snapshot` member retains the existing scalar model.

| Field group | LAN spelling | Cloud/connection spelling | Evidence |
| --- | --- | --- | --- |
| Nozzle count | `nozzleCnt` | `nozzleCount` | Detail parsers `0x634c0`, `0x67e70`, `0x90e0` |
| Nozzle metadata | `nozzleStyle`, `nozzleModel` | Same | Same parsers |
| Temperature arrays | `nozzleTemps`, `nozzleTargetTemps` | Same | Same parsers, helper `0x98e80` |
| Capabilities | `lidar`, `camera`, `moveCtrl`, `extrudeCtrl` | Same | Same parsers and public header |
| Left filament | `hasLeftFilament` | `hasLeftFilement` | Same parsers; WAN spelling is intentional |
| Right filament | `hasRightFilament` | Same | Same parsers |
| Material station present | `hasMatlStation` | `hasMs` | Same parsers |
| Current speed, mm/s | `currentPrintSpeed` | `currentSpeed` | Same parsers and public header |
| Speed multiplier, percent | `printSpeedAdjust` | `entiretySpeed` | Same parsers and public header |
| Fan percentages | `coolingFanSpeed`, `coolingFanLeftSpeed`, `chamberFanSpeed` | `coolingFan`, `coolingLeftFan`, `chamberFan` | Same parsers and public header |
| Fan switch states | `internalFanStatus`, `externalFanStatus`, `clearFanStatus` | `internal`, `external`, `clearFan` | Same parsers |
| Door/light states | `doorStatus`, `lightStatus` | `door`, `light` | Same parsers |
| Camera URL | `cameraStreamUrl` | `hlsStream` | Same parsers, helper `0x98080` |
| Camera format hint | `liveFormat` | `liveFormat` | Helper `0x98080` |

Capabilities keep raw integer codes: 1 enabled, 2 disabled, 0 unspecified.
Other integer codes remain visible. `nozzleStyle` similarly retains unknown
codes; the header documents 0 independent and 1 non-independent.

The optional `matlStationInfo` object has `slotCnt`, `currentSlot`,
`currentLoadSlot`, `stateAction`, `stateStep`, and `slotInfos`. Each slot uses
`slotId`, JSON boolean `hasFilament`, `materialName`, and `materialColor`.
The optional `indepMatlInfo` object has `stateAction`, `stateStep`,
`materialName`, and `materialColor`. LAN helpers are `0x65500` and `0x65a20`;
WAN/connection helpers are `0x974d0` and `0x97a10`. These structures have the
same JSON field names in the three recovered transports.

Known action codes are 0 idle, 1 loading, 2 unloading, 3 cancelling load or
unload, 4 printing, 5 busy, and 6 paused. Known step codes are 0 undefined,
1 heating, 2 pushing, 3 purging, 4 cutting, 5 retracting, and 6 complete.
The SDK retains all reported integers, including negative sentinel values
and future codes. Absent values do not become the vendor's default zero/-1.

`coordinate` is an array of exactly three finite signed millimeter positions,
established by `getCoordinate` at `0x972e0`. Reported nozzle and material-slot
counts are nonnegative signed-32-bit values. If a count and its array are both
present, the SDK requires the lengths to agree. An absent array is not filled
with default entries. This consistency rule is an SDK policy, distinct from
the vendor's allocation/default behavior.

Fan wire percentages are explicitly converted to validated `Fraction` values;
they must be between zero and 100. The reported speed multiplier can exceed
100, so it is retained as a finite nonnegative percentage. Switch-state strings
remain strings so unknown future values are preserved.

Camera URLs are reported verbatim with a separate format hint. The original
helper can rewrite the path suffix using `liveFormat` and a per-device cache.
This SDK does not invent or replay that cache. For a connection event, an outer
`payload.liveFormat` is used only if `payload.data` lacks that key, following
the source-object selection visible in `0x7170` and `0x98080`. An explicit
inner null remains unavailable and prevents fallback. The SDK does not fetch
the URL, replace its suffix, infer a stream protocol, or claim playback.

### Discovery framing and bounded client

`read_recv_data` at `0x113900` and `ScanLanDev::scanDev` at `0x113f90`
establish the normal discovery frame and sender. The fixed C output structure
was not used as a substitute for wire evidence.

| Response offset | Width | Interpretation |
| --- | --- | --- |
| 0 | 128 | NUL-terminated printer name |
| 134 | 2 | Vendor ID, big-endian |
| 136 | 2 | Product ID, big-endian |
| 140 | 2 | Signature `0x5a02`, big-endian |
| 142 | 2 | Printer service port, big-endian |
| 144 | 1 | Connection mode |
| 145 | 1 | Binding status |
| 146 | 128 | NUL-terminated serial number |
| 274 | 2 | Optional extended signature `0x5a02` |
| 276 | 1 | Extended binding type |

The minimum legacy frame length is 276 bytes; the extended layout is used
only at 280 bytes or more and with its second signature. Other bytes have no
assigned meaning in this decoder. The IP address comes from the UDP sender.
An absent or invalid extended signature yields an absent binding type, rather
than synthesizing zero. Unknown mode/status/type byte values are preserved.

The sender targets multicast `225.0.0.9:19000` and a selected interface's
broadcast address on port 48899. The probe length is eight bytes: four IPv4
address bytes and two big-endian reply-port bytes are explicitly assigned.
**The retained sender does not establish the meaning or initialization of
the final two bytes.** Generic `encode_probe` and `DiscoveryConfig` therefore
continue to require an explicit tail.

The later [original firmware receiver analysis](DISCOVERY_RECEIVER_EVIDENCE.md)
closes the static acceptance question for one exact artifact: retained Creator
5 Pro `firmwareExe`, SHA-256
`43fd21cd0a7566e7580b42ddb0024bc9d92f4fed2d32fb93f4c2b3cdd6c8c81d`.
Its receiver at `0x008d4cb0` does not parse the payload and replies to the UDP
source endpoint. `ProbeProfile::Creator5ProFirmware43fd21` consequently selects
`[0, 0]` as a canonical SDK tail. `encode_probe_for_profile` and
`DiscoveryConfig::for_profile` require that profile to be chosen explicitly.
Zero is not assigned an invented wire meaning, and the profile does not qualify
other firmware or claim a physical-printer test.

The optional `discovery` feature supplies one bounded UDP attempt over an
explicit interface and target list. It performs no interface enumeration and
has no implicit default network targets or retries. It checks cancellation
between receive waits of at most 20 ms, bounds time, datagrams and device
count, uses multicast TTL 1, and deduplicates first valid advertisements by
source IP, matching the desktop receiver's identity rule. Application limits
are one to sixteen targets, 1..60000 milliseconds, at most 4096 devices and
65536 datagrams. These bounds are SDK policy, not wire claims.

The decoder bounds responses to the retained 1472-byte receive size, requires
UTF-8 strings terminated inside their respective 128-byte fields, rejects
empty serial numbers and zero service ports, and never reads past a field.
These strict validation choices are SDK policy. Discovered advertisements are
unauthenticated claims; the returned serial and address do not establish
pairing or authorization.

## Test scope and qualification limits

The fixtures under `tests/fixtures/` are synthetic and have no real device or
account identifiers. They cover the distinct material colors and key names,
job body shapes, telemetry dialect equivalence, units, missing versus zero,
unknown statuses, malformed known values, required IDs, error responses,
envelope selection and bounded input/output.

Pure codecs perform no network operation. The discovery client tests use only
an explicitly created loopback UDP peer. The HTTP/MQTT transports and language
bindings are separate SDK modules with their own integration evidence.
No test here contacts Flashforge infrastructure or a physical printer.
Successful local tests establish this SDK's contract behavior, not firmware
acceptance, camera playback, cloud login compatibility, or print execution.
Generic discovery retains explicit tail configuration. One named receiver
profile now has original-code support; physical acceptance and all other
firmware remain separate qualification gates.

## Follow-up cloud, connection, and desktop-consumed contracts

`CLOUD_AND_CONNECTION_EVIDENCE.md` records typed account/device/file/timelapse
request and response contracts, object upload policy and raw PUT plans, cloud
job results, connection session events, topic publication policy, and the pinned
preset service dialect. `PROTOCOL_COMPLETION_MATRIX.md` separates implemented
contracts, genuinely missing vendor-service surfaces, unresolved source
dialects, backend qualification, and physical printer execution. Neither
document changes historical coverage denominators or credits static evidence
as executed firmware.

`encode_lan_wan_bind_notification` emits the dedicated serialNumber-only body
for POST `/notifyWanBind` (wrapper `0x368a0`, builder `0x59470`). The public
`MultiComMgr::bindWanDev` calls this after authenticated cloud binding succeeds.
It is not the general control wrapper and does not by itself establish account
ownership or successful binding. The codec validates a nonempty caller-supplied
serial number and performs no I/O.
