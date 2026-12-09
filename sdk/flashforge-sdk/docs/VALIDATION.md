# Validation of the initial Rust SDK

Executed December 8, 2026, America/Los_Angeles. This is SDK validation; the
existing original-source and firmware coverage denominators are unchanged.

## Results

| Check | Executed result |
| --- | --- |
| Rust 1.100.1, Linux x86-64, all-target tests | 53 passed: 32 unit tests and 21 protocol contract tests |
| Rust 1.85.0 minimum version, same host, all-target tests | Same 53 tests passed |
| Clippy, all targets, warnings denied | Passed |
| rustfmt check | Passed |
| Offline integration example, both toolchains | Passed; no network operations |
| API documentation with warnings denied | Passed |
| Android AArch64 library check | Passed |
| Linux x86-64 release rlib | Built; archive contains x86-64 object code |
| Android AArch64 release rlib | Built; archive contains AArch64 object code |

The final all-target runs also compile the example. Its assertions are executed
by the separate example runs, and are not added to the 53-test count.

## What the tests cover

The tests exercise exact expected wire objects, LAN/WAN color mapping, dialect
and key spelling differences, independent units, missing versus reported zero,
unknown states, malformed known fields, bounded JSON, request integer widths,
material-map cardinality, and string escaping.

Lifecycle tests cover callback identity before connection creation, stale
session/job events, stop/quiescence/destruction ordering, reordered observations,
terminal conflicts, transfer consistency and transactional rejection of invalid
observations. Local cancellation and transport failure retain unknown remote
outcomes.

Batch tests exercise broadcast and paired inputs, invalid shapes, partial
failure, stable failure positions, unattempted suffixes, cancellation before and
during dispatch, and the distinction between accepted and unsent work.

## Retained evidence

- [Initial run summary](validation/initial-sdk-summary.json): toolchain versions,
  commands, counts and the source/fixture snapshot.
- [Final run summary](validation/final-sdk-summary.json): final tests, example,
  lints and documentation results, with source hashes.
- [Release build records](validation/release-artifacts.json): commands, archive
  sizes and hashes, and ELF architecture checks.
- Individual command logs and receipts are retained in `validation/`.

The release builds used the same library inputs as the passing test runs. Their
hashes identify the locally observed artifacts; they are not a claim that builds
in different environments will produce identical archive bytes.

## Limits

The fixtures are synthetic examples grounded in recovered contracts. No live
service, account, printer, or firmware was contacted or executed. The tests do
not establish complete vendor API coverage, and no coverage percentage is
claimed for the new SDK.

Android validation covers Rust compilation and object-code generation. It does
not cover NDK/shared-library linking, JNI, packaging, an emulator, or an Android
application run. The initial local environment provides no macOS or Windows
runtime result. The repository workflow adds those platform test jobs; their
status must be read from the matching GitHub Actions run.

Python bindings, Orca printer-agent integration, actual HTTP/MQTT clients and
physical printer qualification remain separate implementation milestones.
