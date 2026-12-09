# Actual native GTK, Cocoa and MSW result

All three native jobs in [run 48207199690](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48207199690)
completed successfully. The focused production integration suite passes on
each platform, with library assertions enabled and no skipped semantic or
rendered-pixel assertion.

| Platform | Cases / assertions | Parser tests | Production coverage |
| --- | --- | --- | --- |
| GTK, GCC 13.3 | 15 / 227 | 7 pass | 184/187 lines, 41/41 functions, 154/292 raw branch outcomes |
| Cocoa, AppleClang 17 | 15 / 303 | 7 pass | 209/215 lines, 41/41 functions, 102/108 regions, 40/52 LLVM branches |
| MSW, GCC 16.2 | 15 / 228 | 7 pass | 184/187 lines, 41/41 functions, 162/308 raw branch outcomes |

The differences in assertion totals come from the native platform checks,
including Cocoa capture ownership, geometry and scale. All 15 behavior cases
pass on all three platforms. Compiler-specific coverage counts are retained as
reported and are not pooled or described as complete branch coverage.

## Source and execution identity

The published head is `001be49796345b46d343b160727670b708b9d768`; the actual
merge checkout is `7be038c5c3e92194cfcca99b9cd6c0551ed5a83e`. The saved
live Git API tree binding confirms both trees are
`412791bbf7b8822d942bfbc317acbb665dfc1fd5`.

All 11 production, fixture and runner input identities match across the three
results and remain unchanged through execution. The complete production CPP
SHA-256 is `31acf5c7762074f500cb1496af9999b3f2cacf09f43cb7919b6a677d3e098293`;
the fixture SHA-256 is
`3a3e7815283102c5586d53ef696f5f48a5e46b03d991bb72e7dda5bed37a225c`.
The exact SDK helper also matches each native SDK receipt. Actual binaries,
original artifact ZIP digests and every recorded raw profile/export digest
were independently verified before packaging.

Each actual transcript records an active native GUI loop, held and released
paste modifier, accepted value `aWXYb`, counter `5/5`, caret 4, and exactly one
public and one parent notification. The hint receives one genuine native
mouse-down and transfers focus to the editor. Real typing, bounded rollback,
Unicode and newline selection, visible wrapping, Tab navigation and owner
destruction with queued work pass without substituting direct event handlers.

## Retained evidence

`native-evidence.tar.gz` has 137 individually hashed entries plus its manifest.
It retains the exact fixture inputs, native executables, configuration and test
logs, raw GCOV and LLVM data, native screenshots, successful macOS/Windows SDK
probe evidence, workflow/helper context, and source-tree binding. Gzip filename
and timestamp are empty/zero; tar timestamps are zero and entries are ordered
lexicographically. Original result and log bytes, including Windows CRLF, are
preserved. Human-readable copies and the three actual narrow-hint images are
beside the archive.

Archive size: 2,296,380 bytes. SHA-256:
`d1fdee1375a55f58577d6ee22b63c9dca60ae2891df69312e6712d9d319a1e62`.
Git blob SHA-1: `2c680ae5a5d837f19e0da1cb208d6f36dfb670f8`.

This receipt does not replace the earlier failures or restored-source controls,
does not grant coverage to the frozen original source, and does not establish a
full application build, complete application interaction, native clipboard-open
failure, accessibility behavior, or every inherited wxTextCtrl method beyond
the explicitly forwarded API and audited callers. Those boundaries remain
separate from this completed focused native regression.
