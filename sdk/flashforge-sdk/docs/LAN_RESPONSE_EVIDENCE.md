# LAN response and desktop telemetry contracts

This follow-up uses original macOS x64 `libFlashNetwork.dylib`, SHA-256
`aeef420c2133bd9707eef3f3beb500b12b70e9375ed91c9277c522c960819b30`, restored
from the preserved desktop evidence archive. It combines retained Ghidra
decompilation with bounded instruction review of original bytes. No Ghidra
process or vendor code was executed for this follow-up. There were no printer,
broker or cloud requests. The Rust implementation is independent.

`LAN_RESPONSE_EVIDENCE.json` records original function boundaries, byte counts
and SHA-256 values. Boundaries come from Mach-O `LC_FUNCTION_STARTS`. It also
pins the public header and desktop caller files. This is static protocol
evidence, not a compiler/test receipt.

## Typed LAN responses

| Response | Exact successful shape | Source anchors |
| --- | --- | --- |
| Product | Integer `code: 0`, root `product` object | Callback `0x6e870`; parser `0x631a0` |
| File list | Integer `code: 0`; root `gcodeListDetail` array if the key exists; otherwise root `gcodeList` string array | Callback `0x6ea30`; old parser `0x65e80`; detailed parser `0x66210` |
| Thumbnail | Integer `code: 0`, root `imageData` Base64 string | Callback `0x6eb70` |

Product requires six integer capability fields: `nozzleTempCtrlState`,
`chamberTempCtrlState`, `platformTempCtrlState`, `lightCtrlState`,
`internalFanCtrlState`, and `externalFanCtrlState`. The header defines 0 disabled
and 1 enabled. This differs from detail capability codes: 1 enabled, 2 disabled,
0 unspecified. Future codes remain uninterpreted. Product does not provide a
model name or product identifier in this recovered parser.

Detailed list entries require `gcodeFileName`, `printingTime` in seconds,
`totalFilamentWeight` in grams, `useMatlStation`, and `gcodeToolCnt`. Optional
`gcodeToolDatas` entries contain `toolId`, `slotId`, `materialName`,
`materialColor`, and **`filamentWeight`** in grams. The header's member typo
`filemanetWeight` is not the wire key. Helper `0x66630` establishes the spelling.

Legacy metadata remains unavailable instead of reproducing zero-initialized C
fields. An absent/null tool array also remains unavailable even with a reported
count. Present arrays must match the count. Known wrong types, negative
durations/weights/counts, and invalid success envelopes are rejected. A present
malformed detailed-list key never falls back to the legacy list.

Thumbnail bytes remain opaque. Canonical padded standard Base64 is an SDK
validation rule; the original parser uses Boost Beast Base64 decode. The one
MiB document limit bounds encoded and decoded size. `image_data_base64()` lets
bridges avoid expanding bytes into a large JSON integer array.

## Additional desktop telemetry

Sources are LAN `getLanDevDetail` (`0x634c0`), cloud `getWanDevDetail` (`0x67e70`),
and connection `getDevDetail` (`0x90e0`).

| Meaning | LAN inner detail | Cloud inner detail | Connection inner detail |
| --- | --- | --- | --- |
| Product ID | Integer `pid` | **Outside detail**, outer hexadecimal-string `pid` | Hexadecimal-string `pid` |
| Build dimensions | `measure` | `measure` | `measure` |
| MAC/address | `macAddr`, `ipAddr` | `mac`, `ipAddress` | `mac`, `ipAddress` |
| Location | `location` | `location` | `location` |
| File/thumbnail | `printFileName`, `printFileThumbUrl` | `fileName`, `thumbnailPath` | `fileName`, `thumbnailPath` |
| Layers | `printLayer`, `targetPrintLayer` | `printLayer`, `targetLayer` | `printLayer`, `targetLayer` |
| Fill percentage | `fillAmount` | `fillingAmount` | `fillingAmount` |
| Signed Z offset in mm | `zAxisCompensation` | `zAxisCompensation` | `zAxisCompensation` |
| Left filament | `leftFilamentType` | **`LeftFilamentType`** | `leftFilamentType` |
| Lengths in mm | `estimatedRightLen`, `estimatedLeftLen` | `estimateLengthRight`, `estimateLengthLeft` | `estimateLengthRight`, `estimateLengthLeft` |
| Weight scalars | `estimatedRightWeight`, `estimatedLeftWeight` | `modelWeight` | `modelWeight` |
| Automatic shutdown | `autoShutdown`, `autoShutdownTime` | `delayClose`, `delayTime` | `delayClose`, `delayTime` |
| TVOC scalar | `tvoc` | `tvoc` | `tvoc` |

Automatic-shutdown time is minutes. Fill percentages become fractions. Build
dimensions remain opaque strings. Reported network addresses are metadata, not
authenticated identities. Z offsets can be negative.

`decode_cloud_device_entry` accepts the observed `{pid, detail}` object; it is
not an HTTP success-envelope decoder. The inner-only cloud decoder ignores
`pid` in the wrong scope. Complete hexadecimal IDs with optional `0x`/`0X` must
fit a signed 32-bit integer. Rejecting suffixes/whitespace is an explicit SDK
policy rather than reproducing `std::stoi` prefix parsing.

The header inconsistently labels estimated weight fields as `mm`.
`SingleDeviceState.cpp` displays `estimatedRightWeight` with `g`. Cloud and
connection parsers put `modelWeight` into that C field and force left weight
to zero. The SDK keeps LAN right/left and cloud model weight separate, with no
conversion or fabricated left zero. Neutral names do not assert a consistently
proved left-weight unit. TVOC has no inferred unit or alarm threshold.

The retained desktop passes `estimatedTime` directly to its remaining-time
display and `convertSecondsToHMS`; it does not subtract `printDuration`. This
supports the desktop's remaining-seconds interpretation without qualifying
all firmware revisions.

## Current LAN job control

LAN detail explicitly constructs an empty C job ID at field offset `0x80`.
The desktop pause/resume/cancel handlers pass it directly to `ComJobCtrl`.
`makeCtrlLanDevJob` (`0x58580`) invokes `jobCtrl2Obj` (`0x95c90`), which serializes
the ID without a nonempty guard. The normal LAN producer therefore sends:

```json
{"serialNumber":"synthetic-serial","checkCode":"synthetic-check","payload":{"cmd":"jobCtl_cmd","args":{"jobID":"","action":"pause"}}}
```

`encode_lan_current_job_control` exposes this contract for pause, continue and
cancel. Connection `JobId` validation stays nonempty. This proves the client
producer contract, not physical execution on a printer.

## Validation scope

Fixtures are synthetic. Test source covers scope, invalid values, unknown
states, reported zero, unavailable metadata, list selection, canonical Base64,
current-job control and document limits. Actual execution belongs to integration
receipts in `VALIDATION.md`. Writing a test is not credited as running it.
