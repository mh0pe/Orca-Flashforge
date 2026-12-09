# Synthetic protocol fixtures

Every JSON file in this directory is hand-authored synthetic test data. None is
a device capture, account record, production response, or assertion of live
printer compatibility. Hostnames use the reserved `.invalid` domain.

Field names, type distinctions, and transport-specific mappings come from the
retained evidence indexed in `docs/PROTOCOL_EVIDENCE.md`. Values deliberately
separate tool color from slot color, minutes from reported seconds, and ratios
from integer percentages so accidental conversions are observable.

The three detail fixtures represent the same selected scalar telemetry through
different dialects. LAN lacks identity/job fields in this recovered subset.
The connection fixture reports zero cumulative seconds despite a nonzero
minute count to verify that availability is independent of numerical value.
The fixture does not assert that a real printer would emit those totals together.

Expected request JSON is an independent contract fixture. Its object key order
is insignificant; tests compare parsed JSON structures.

## Expanded fixtures

`connection_controls.json` contains nineteen independently specified input and
wire examples. Input objects use the SDK's `kind`/`parameters` DTO schema; wire
objects use the recovered `cmd`/`args` schema. The examples distinguish integer
scalar rounding from fractional nozzle temperatures, `jobID` control spelling
from `jobId` creation spelling, and empty objects from arrays.

`extended_lan_detail.json` and `extended_connection_status.json` exercise
nozzles, capabilities, materials, camera hints, fans and explicit dialect
differences. Unknown integer and switch states are deliberately synthetic.
The connection fixture carries conflicting LAN aliases to verify that the
decoder reads the proven connection keys.

`discovery_legacy.bin` and `discovery_extended.bin` are generated synthetic
byte arrays, not captured packets. They contain the name `Synthetic fixture
printer`, serial `SYNTHETIC-SN-001`, vendor ID `0x2b71`, product ID `0x0102`,
port 8898, and signatures at the offsets documented in
`docs/PROTOCOL_EVIDENCE.md`. The legacy fixture is 276 bytes. The extended
fixture is 280 bytes and reports binding type 1. Unassigned bytes are zero
only as a fixture construction choice; no firmware requirement is claimed.

## Desktop response follow-up

`lan_product.json` and `lan_gcode_list_detail.json` exercise the distinct product
capability convention, list precedence, fractional seconds/grams, future codes,
explicit zero, and `filamentWeight` spelling. `desktop_lan_telemetry.json` and
`desktop_cloud_device_entry.json` separate outer cloud product identity,
left-filament capitalization, signed offsets, minutes, millimeter lengths and
model weight from per-nozzle scalars. See `docs/LAN_RESPONSE_EVIDENCE.md`.

`cloud_device_list.json` and `cloud_mqtt_config.json` are synthetic response
shapes, not account records. The broker host uses `.invalid`; every
credential-like value explicitly starts with `SYNTHETIC`. No real username,
password, application secret, token or live topic assignment appears here.
Their sources are indexed in `docs/CLOUD_AND_CONNECTION_EVIDENCE.md`.

Additional cloud service fixtures are synthetic, not backend captures:

- `cloud_time_lapse.json`: optional resolution/thumbnail behavior from callbacks `0x72b60` and `0x6a380`.
- `cloud_upload_policy.json`: code/data/keyMap/bucket/endpoint from callback `0x74440`; every URL and signature is synthetic.
- `cloud_presets.json`: query settings and scalar/configuration mapping from `0x11b420`, `0x11e600`, `0x11efe0`; no user presets are included.

Their provenance and dialect limits are in `docs/CLOUD_AND_CONNECTION_EVIDENCE.md`. Adding a fixture records a synthetic test case, not live service or printer acceptance.
