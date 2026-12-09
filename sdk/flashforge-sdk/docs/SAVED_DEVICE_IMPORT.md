# Historical saved-device metadata import

The shared Rust function `saved_devices::plan_legacy_device_import` produces an
offline merge plan from an explicitly supplied historical application
configuration. Python and Android use the same
`codec.plan_saved_device_import` operation with `payload` and `existing`.
The payload may be a JSON object or the raw UTF-8 file string, including the
recognized Windows checksum trailer.

## Retained source contract

The source is `mh0pe/Orca-Flashforge` commit
`c45cc8216c184574c36873314ae7caea67c7a1ad`:

| Source | Git blob | Relevant contract |
| --- | --- | --- |
| `src/libslic3r/AppConfig.cpp` | `5f6b2cbc5ad95f9eee8b29b05f0f89e6d74cea94` | `load`, `save`, `get_local_mahcines`, `save_bind_machine_to_config` |
| `src/libslic3r/AppConfig.hpp` | `45e3081d71d8e6de21fedc384a2a743c1e609306` | `MacInfoMap`, `LocalMacInfo`, unsigned 16-bit product number |

The original JSON array `local_machines` contains `dev_id`, `dev_name`, and
optional `dev_placement` and `dev_pid`. The product number is stored as a
base-10 string. The SDK keeps the opaque identity, name, optional placement and
optional numeric product identifier. It does not infer an address, a model
name, a serial-number equivalence, credentials, an account binding or active
printer selection from that metadata.

All other configuration fields are discarded. A recognized final
`# MD5 checksum ` line with exactly 32 hexadecimal digits is accepted as a
legacy format detail. Its presence is reported; the import does not claim to
verify that checksum or authenticate the source.

## Merge and limits

The source is limited to one MiB and each metadata list to 256 devices. The native bridge reserves a four-MiB envelope for this operation so JSON escaping and the existing metadata list do not reject otherwise valid bounded input. Other bridge operations retain their two-MiB request limit. Text
fields are limited to 1,024 UTF-8 bytes and cannot contain control characters.
Device identities must be nonempty and unique. Product numbers must fit the
retained unsigned 16-bit range. Missing optional values remain absent.

Existing metadata wins. Identical entries count as unchanged, new identities
are appended in source order, and conflicting identities are reported without
overwriting existing entries. A duplicate or invalid input rejects the whole
plan. Repeating an accepted import produces no additional entries.

The planner performs no file writes or network access. Its result contains
only `devices`, `added`, `unchanged`, `conflicts` and
`checksum_trailer_present`. It never returns or logs the original file.

## Extension persistence

`flashforge_orca.migration.SavedDeviceImport` holds one single-use preview per
page. Preview retains the sanitized plan and the current configuration, then
releases the original configuration text. Apply requires the matching preview
ID and rejects a configuration changed since preview. Cancel or unload discards
the pending plan. The extension stores only `saved_device_metadata` through
the real host capability `save_config` API; the existing connection settings
remain intact.

A false host persistence result is a failure, even if the host kept dirty
in-memory values. The extension does not attempt a competing rollback or reuse
the save token. A new explicit preview reads the host's current state. The
host API does not expose transactional compare-and-swap against concurrent
external configuration editors, so the preview comparison is not described as
such a transaction.

## Verification

Four Rust contract tests cover the retained input shape, credential exclusion,
idempotence/conflicts, exact legacy trailer syntax, malformed input and bounds.
The native bridge tests exercise the shared operation with both raw-string and
object payloads. Five Python tests cover explicit persistence, source disposal,
repeat imports, stale/cancelled previews and failed durable saves. Runtime and
embedded UI receipts must identify the revision that includes this operation.
