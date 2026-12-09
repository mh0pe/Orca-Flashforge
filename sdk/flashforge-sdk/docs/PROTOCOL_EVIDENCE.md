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

The connected/MQTT forms are different again: the recovered implementation uses
`newLocalJob_cmd` or `newJob_cmd` envelopes, with different file-key spelling and
job information. This crate does not pretend that a cloud HTTP body can be sent
unchanged through that channel. Connected command encoders remain future work.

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

The SDK supports a selected scalar snapshot, not the full device-detail ABI.
Nozzle arrays, material-station structures, camera configuration, capability
flags and other fields are intentionally outside this initial codec surface.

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

## Test scope and deferred integration

The fixtures under `tests/fixtures/` are synthetic and have no real device or
account identifiers. They cover the distinct material colors and key names,
job body shapes, telemetry dialect equivalence, units, missing versus zero,
unknown statuses, malformed known values, required IDs, error responses,
envelope selection and bounded input/output.

No network operation is performed by these codecs. Live discovery, HTTP/MQTT
transport implementations, cloud authentication, multipart file upload,
connection command encoders, platform credential storage, Python/JNI bindings,
and physical printer qualification remain separate work. This version must not
be advertised as a complete replacement for the vendor networking library.
