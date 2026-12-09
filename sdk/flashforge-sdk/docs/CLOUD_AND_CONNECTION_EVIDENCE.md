# Cloud and connection contract evidence

## Scope and source custody

This receipt records offline interoperability analysis of the retained macOS
`libFlashNetwork.dylib`, SHA-256
`aeef420c2133bd9707eef3f3beb500b12b70e9375ed91c9277c522c960819b30`.
It was restored from `FlashNetwork-Ghidra-Evidence-20261208.zip`, SHA-256
`a16aad82aa396ba144057e3bd4f397e085c7881363a5d83dfe11fe3c0e00c31d`.
Its public interface reports version 3.0.0. This identifies one artifact, not
all releases or the currently deployed backend.

The follow-up used original x86-64 bytes, the Mach-O `LC_FUNCTION_STARTS`
boundary table, Capstone instruction decoding, retained Ghidra function names
and decompilation, and the retained public caller sources. No new Ghidra run,
vendor process execution, backend request, broker connection, printer request,
or physical print is claimed here. Function bounds and byte hashes are in
`CLOUD_AND_CONNECTION_EVIDENCE.json`; the instruction exports are kept in the
separate analysis archive. The SDK contains independent Rust code, synthetic
fixtures and protocol facts, not decompiled vendor implementation.

Public sources are pinned in `LAN_RESPONSE_EVIDENCE.json`:

- `FlashNetwork.h`, public commit `84b7074b252af144a75fec04a0db3c21e6e65536`.
- `ComWanConn.cpp`, `MultiComUtils.cpp`, and `MultiComMgr.cpp`, public commit
  `c45cc8216c184574c36873314ae7caea67c7a1ad`.
- `SingleDeviceState.cpp`, retained source file with its own byte hash.

The header and binary are separate evidence sources. Where their descriptions
disagree, the SDK names the supported wire dialect instead of combining them.

## Requests and authentication headers

`CloudRequest` is a serializable, bounded request plan. It contains a method,
relative path and query, explicit headers, and optional JSON body. It has no
backend origin, application credential, token acquisition side effect, or
automatic retry. `body_json: null` means no body, including OAuth POSTs.

| Operation | Method and exact relative route | Body | Binary anchors |
|---|---|---|---|
| Password token | POST `/oauth/token?grant_type=password&scope=*&password_type=password&client_id=...&username=...&password=...` | None | wrapper `0x375c0` |
| Refresh token | POST `/oauth/token?grant_type=refresh_token&client_id=...&refresh_token=...` | None | wrapper `0x37de0` |
| SMS token | POST `/oauth/token?grant_type=password&scope=*&password_type=captcha&client_id=...&username=...&password=...` | None; password query value is the supplied SMS code | wrapper `0x38b50` |
| Request SMS code | POST `/user/sendMobileCaptcha` | `mobile`, `node: "1"` | wrapper `0x38510`, builder `0x59840` |
| Sign out | POST `/user/signOut` | None | wrapper `0x39320` |
| Creator profile | GET `/api/v3/creator/self/profile` | None | wrapper `0x398b0` |
| Device list | GET `/api/v2/external/truck/device/list?currentPage=...&pageSize=100&appId=...&platform=...` | None | wrapper `0x3bb50` |
| Device product/detail | GET `/api/v2/external/truck/device/details?id=...` | None | wrapper `0x3cb60` |
| Printer file list | GET `/api/v2/external/truck/device/local_files?id=...` | None | wrapper `0x3d280` |
| MQTT config | GET `/api/v2/external/truck/device/mqtt/config` | None | implementation `0xfb6f0` |
| Bind printer | POST `/api/v2/external/truck/device/create` | `sn`, `name`, empty `modelName`, four-digit lowercase hexadecimal `pid` | wrapper `0x3a6e0`, builder `0x59a30` |
| Unbind printer | DELETE `/api/v2/external/truck/device/delete` | `id` | wrapper `0x3ae40`, builder `0x59d70` |
| Account relationship | POST `/api/v2/external/shop-center/apps/user_relation` | `email` | wrapper `0x3f850`, builder `0x5b580` |
| Timelapse list | GET `/api/v2/external/truck/device/delay_video/list?id=...&currentPage=1&pageSize=...` | None | wrapper `0x3d9a0` |
| Timelapse delete | DELETE `/api/v2/external/truck/device/batch/delay_video` | `ids`: array of job ID strings | wrapper `0x3e210`, builder `0x59ec0` |
| Job from printer-local file | POST `/api/v2/external/truck/device/localJob` | Existing `encode_cloud_local_file_job` body | wrapper `0x3e8f0`, builder `0x5a480` |
| Job from uploaded objects | POST `/api/v2/external/truck/slicer/cloud_job` | Existing `encode_cloud_file_job` body | wrapper `0x3f0d0`, builder `0x5a880` |
| Cancel slice | GET `/api/v3/model/orca_job/cancel?sliceTaskId=...` | None; effectful action, never polling | wrapper `0x4ba50` |
| Retry slice | POST `/api/v3/model/orca_job/retry?taskId=...` | None | wrapper `0x4c150` |
| Upload policy | POST `/api/v2/external/truck/device/upload/config` | `opType: "common"`, `keys`: caller-supplied object keys | wrapper `0x12ae90`, builder `0x5a130`, printing caller `0x119650` |

OAuth and SMS-code requests use `User-Agent`, `Accept-Language`, and
`Accept: application/json`. SMS-code requests also use JSON Content-Type.
Creator profile and sign-out use `Authorization: Bearer <access token>`,
`User-Agent`, and JSON Accept. Device, account-relation, upload-policy and
preset services use `clientType: pc`, `clientId`, `token`, and `User-Agent`;
requests with JSON bodies also set JSON Content-Type.

The OAuth application `client_id` and runtime `clientId` are different values.
Both must come from caller configuration or a legitimate authenticated flow.
No embedded vendor application identifier or credential is supplied by the SDK.
Query components are UTF-8 percent encoded; header control bytes are rejected.
These are explicit SDK correctness policies rather than claims about every
permissive input the original C++ code might accept.

The original binding `bindType` selects one of two configured service origins
at `0x3a914`; it is not part of the JSON body. The plan has no default for that
choice. Similarly, page/app/platform selectors are caller supplied. The SDK
does not infer model coverage, a global origin, or pagination completion.

`HttpIO::getSecure` at `0x51450` calls `getImpl` at `0x50e50`. That function name
does not establish a separate encrypted JSON envelope, so none is invented.

## Response contracts

| Decoder family | Envelope and fields | Anchors |
|---|---|---|
| Token | Top-level `access_token`, `refresh_token`, integer `expires_in`; no code/data wrapper | `0x6f1f0` |
| OAuth rejection | Top-level `error` takes precedence; message uses the first string from `message`, `msg`, `error_description` | `0x6f1f0`, `0x6a630` |
| Creator profile | Ordered object wrappers `data`, `result`, `profile`, `user`; exact alias selection below | `0x6fef0`, `0x70970`, `0x70b00`, `0x70c90` |
| Device list | Integer `code: 0`; `data.next` boolean; `data.detail` array | `0x71230`, entry parser `0x66a70` |
| MQTT config | Integer `code: 0`; `data.server`, `username`, `password`, `uTopic`; optional `commonTopics` string array | `0x7aff0` |
| Cloud product/detail | Integer `code: 0`; `data.product`, outer hexadecimal `data.pid`, `data.detail` | `0x71370`, `0x67be0`, `0x67e70` |
| Bind result | Integer `code: 0`; `data.id`, `data.sn` strings | `0x70e30` |
| Account relationship | Integer `code: 0`; `data.rewards_3d` boolean | `0x77280` |
| File list | Integer `code: 0`; **`data` is an array**, not an object | `0x72740`, `0x69f80` |
| Timelapse list | Integer `code: 0`; `data.videos` array | `0x72b60`, resolution helper `0x6a380` |
| Upload policy | Integer `code: 0`; `data.endpoint`, `bucket`, `keyMap` | `0x74440` |
| Uploaded-file job result | Integer `code: 0`; `data.startResult` and `data.startError` are objects keyed by device ID | `0x75440` |

Token expiry is a reported nonnegative interval in seconds. Required credentials
and IDs cannot be empty. Unknown OAuth error strings remain visible. Token-like
fields alongside an explicit error never become a successful grant.

Profile user ID aliases are `uid`, `id`, `userId`, `user_id`. Nickname aliases
are `nickname`, `nickName`, `name`, `username`, `userName`. Email uses `email`
then `mail`. Avatar lookup follows `headImgUrl`, `avatar`, `avatarUrl`,
`avatar_url`, `head_img_url`, `avatar.url`, `avatar.Icon`, `avatar.Avatar`,
`avatar.avatarUrl`, `avatar.avatar_url`, `image.url`, `picture.url`,
`headImg.url`, in that order. Integer identifiers retain their decimal text.
The parser does not require an invented code-zero wrapper for this endpoint.

Device entries have `deviceID`, `name`, `model`, `image`, `status`, `location`,
`sn`, `gTopic`. Optional `upgradingInfo` fields are `status`, `title`,
`content`, `tips`. List status is opaque connectivity metadata rather than an
assumed printing state. Broker server text is preserved without guessing a
scheme, port, certificate policy, or credentials. Cloud product has one
`circulate` air-filter capability. The original copies it to two fan fields;
the SDK keeps the one reported value instead of inventing independence.

Cloud file entries use `file_name`, `file_obj.url`, and optional `file_detail`.
Details use `printingTime` in seconds, `totalFilamentWeight` in grams,
`useMatlStation`, `gcodeToolCnt`, and `gcodeToolDatas`. Cloud tool identifiers
are **`toolID` and `slotID`**, unlike LAN `toolId` and `slotId`. Material keys
are `materialName`, `materialColor`, `filamentWeight`. Missing details remain
unknown. Known count/array disagreement is rejected when both are reported.

Timelapse entries require `jobID`, `filename`, `videoUrl`. Optional `thumbnail`
and string `resolution` are retained. The original splits `resolution` on
lowercase `x` and uses `atoi`; the SDK recognizes complete nonnegative decimal
WIDTHxHEIGHT values, retains future string formats, and does not invent zero
dimensions when resolution is absent. An invalid JSON type is an error.

`startResult` maps device IDs to accepted job ID strings; `startError` maps
device IDs to integer business codes. Unknown codes remain visible and neither
map proves execution. The SDK retains both result categories rather than
silently remapping future error codes to a generic enum.

## Object upload and stored URL roles

The upload policy callback at `0x74440` resolves each requested key through
`data.keyMap`. Its string is the actual upload URL: `uploadFileWithConfiguredCurl`
at `0x12bb90` uses that value as `CURLOPT_URL` and sets `CURLOPT_UPLOAD` to 1 at
`0x12bcdd`. The local libcurl header identifies option 46 as CURLOPT_UPLOAD.
[libcurl's primary documentation](https://curl.se/libcurl/c/CURLOPT_UPLOAD.html)
establishes that HTTP upload mode uses PUT. File contents form the raw body;
there is no multipart boundary or file form field in this path.

The normal printing caller at `0x119650` uploads G-code first, then thumbnail.
It passes false for the optional special-header mode. Thus the normal plan has
no explicit application/zip, cache, or Expect headers and never carries the
account service's token or Bearer header. The additional header mode seen at
`0x12b700` is not asserted for normal printing. The SDK enforces HTTPS and TLS
verification independently; it does not reproduce permissive transport modes
from the original implementation.

The stored reference URL is different from the signed upload URL.
`getUploadDestUrl` at `0x12c340` constructs `https://<bucket>.<endpoint>/...`
and percent-encodes the last filename with `urlEscape` at `0x12c7e0`.
[curl_easy_escape documentation](https://curl.se/libcurl/c/curl_easy_escape.html)
identifies the unreserved characters and byte-wise encoding. The SDK keeps the
directory prefix unchanged only when it is ASCII URL-safe and contains no dot
segments, validates bucket/endpoint as DNS names, and encodes the final filename.
Those restrictions avoid ambiguous URL concatenation and are SDK policy.

`ObjectUploadPlan` carries both URLs and the selected object key. Its Debug
output and `UploadPolicy` Debug output omit signed query credentials. Plans
perform no I/O. A transport must independently parse and validate the complete
URL, bind it to the caller's configured origin, enforce byte/timeout/cancellation
bounds, and omit account headers. Policy retrieval, upload completion, job
acknowledgement, telemetry execution, and physical outcome are separate states.

## Connection event framing and publication policy

`ConnDataProc::str2ReadData` at `0x55a0` gives `eventType` precedence over
`cmd`; `cmd` is considered only when `eventType` is absent. The decoder retains
unknown strings and the original JSON document. It does not execute received
commands, upload logs, change credentials, or infer lifecycle transitions.

| Event type | Selected content |
|---|---|
| `system_notice_message` | Opaque `payload` |
| `private_software_update_message` | Opaque `payload` |
| `app_slicer_sync` | `payload.action` equal to `updateUserProfile` or `userUnregister_cmd` |
| `kickoff` | `payload.clientType`, `payload.clientId` |
| `bind_device_sync`, `unbind_device_sync` | `payload.from`, `payload.deviceID` |
| `online_message`, `offline_message` | `payload.uid`, `payload.deviceID` |
| `device_action` | `payload.action_type: "device_status"`, then `payload.data` telemetry |
| `device_keep_alive` | **Root** `deviceID` |
| `slice_status_update` | Typed slice status fields below |
| `job_download`, `job_unzip` | Existing job event fields and percentage/error validation |

`syncLoginInfo2Str` at `0x3480` produces
`eventType: "kickoff"` with `payload.clientType: "pc"` and the supplied
`payload.clientId`. Despite the original method name, this is session
coordination, not authentication acknowledgement or a connected signal.

The retained `ComWanConn.cpp` publishes sync-login to the configured user
`uTopic` with QoS 1. Ordinary device commands/jobs go to a selected printer's
`gTopic`, also with QoS 1. `commonTopics` are separate subscription inputs.
`SubscriptionTopics` preserves all three classifications and does not invent
subscription QoS, wildcard expansion, implicit device selection, deduplication,
or authorization from the topic strings.

Slice status parsing at `0x72e0` requires `payload.sliceTaskId`, `deviceId`,
`status`, and integer `timestamp`. Optional fields are
`queueInfo.waitingCount`, `sliceProgress.percentage`, `fileMeta.fileName`,
`thumbnailPath`, `modelWeight`. Percentage is 0 through 100. Timestamp is
retained as a reported signed integer; no unproven epoch or unit is assigned.
Missing fields do not become zero. Job-event serde deserialization enforces the
same percentage bound as its wire decoder, including the neutral bridge path.

## Preset dialect and timestamp normalization

| Operation | Contract | Anchors |
|---|---|---|
| Query | GET `/api/v3/model/preset-setting/user-preset/query`; no body | `0x11ab40`, `0x11afb0` |
| Create/update in pinned artifact | POST `/api/v3/model/preset-setting/user-preset/push` | `0x11bd00`, `0x11d7b0`, `0x11cb10` |
| Push body | `settingId`, `type`, `name`, `baseId`, `inherits`, `values` object | `0x11c630` |
| Delete | POST `/api/v3/model/preset-setting/user-preset/delete`; `settingId` | `0x11de10` |
| Success envelope | `code` exactly 0 or 200, numeric or string; object `data` | `0x11cc30` |
| Query response | `data.settings` array including tombstones | `0x11b420`, `0x11e600` |
| Write response | `data.settingId`, optional `baseId`, `inherits`, required valid update timestamp | `0x11d170` |

The push builder excludes metadata keys `setting_id`, `updated_time`,
`user_id`, `name`, `type`, `base_id`, `baseId`, `inherits`, `deleted` from
the configuration `values` map (`isPresetMetadata`, `0x126e40`). It does
not add an update timestamp to the resulting body. The retained public header
describes separate add/update routes and ISO optimistic update timestamps;
this pinned binary instead uses push for both operations. No current-backend
conflict or compare-and-swap guarantee follows from this artifact.

Query metadata fields are `settingId`, `userId`, `type`, `name`, `baseId`,
`inherits`, `updatedTime` with `updateTime` fallback, and `deleted`.
Configuration values are a string map: existing strings stay strings, while
other JSON values are serialized (`stringMapObject`, `0x11efe0`,
`scalarToString`, `0x11f7c0`). The SDK retains missing metadata, explicit
tombstones, raw timestamp text, and normalized milliseconds. It does not
synthesize the original fallback type `print` or write any cache files.

The write response uses the opposite timestamp alias priority: `updateTime`
before `updatedTime`. The normalization helper at `0x11f130` accepts ten-digit
epoch seconds, thirteen-digit epoch milliseconds, and ISO extended timestamps.
An ISO value may use Z/z, a numeric timezone offset, or no suffix. No-suffix
values have the pinned helper's UTC interpretation. Fractional seconds are
normalized to milliseconds. The SDK checks Gregorian calendar validity,
1400 through 9999 year range, clock/offset bounds, at most six fractional
digits, and complete input; it rejects malformed known values rather than
coercing partial text. No date library or vendor implementation is copied.

Preset deletion business code 120003 means already absent. This is distinct
from an ordinary successful deletion response. For successful deletion the
SDK additionally requires the returned setting ID to match the requested ID
before a host can remove its corresponding local cache entry.

## Validation and limits

All JSON inputs and serialized request plans are bounded to 1 MiB. Required
identifiers are nonempty opaque strings. Optional JSON null and absent fields
remain unknown; documented empty-string fallbacks apply only where established.
Known invalid types, nonfinite/negative physical quantities, invalid count
relationships, and out-of-range percentages are rejected. Unknown event types,
future status strings, integer error/capability values, and resolution strings
are retained where their wire contracts permit them.

Tests in `cloud_contracts.rs`, `cloud_services_contracts.rs`,
`connection_events_contracts.rs`, and `preset_contracts.rs` use synthetic JSON.
This document records the cases and evidence, not a compiler or test execution.
Integration runs are reported in the build receipts maintained by the parent
task. No synthetic fixture is credited as live backend or hardware evidence.
