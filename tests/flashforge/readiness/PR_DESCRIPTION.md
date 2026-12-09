## Why this change is needed

The fork had reproducible importer, text-control, localization, profile-resource
and application-build failures that prevented meaningful rebase validation.
This PR repairs those failures and adds source-bound native regressions. The
upstream rebase remains subject to the original-source acceptance requirements.

## What changes

- Repair OBJ index/material handling and GLB sampler defaults, wrapping, strips,
  texture identity and failed-load cleanup.
- Implement FFTextCtrl with legal native composite ownership, bounded editing,
  synchronized counters/caret/history, rendered hints and one final public text
  event. Fix the native fixture's input preconditions and active event loop.
- Repair profile references and packaging; validate actual inheritance/default
  semantics and the guide page. Use the APK reversing work's exact public-origin
  correspondence for 702 JSON payloads and 578 complete inheritance chains.
- Preserve missing-cell policy, long-word progress and exact carriage returns
  in localization exports while retaining normal XLSX ZIP headers/permissions.
- Repair libnoise/OpenCV discovery, CGAL iteration, required direct includes,
  the Choice overload, OSMesa discovery and direct WebKit linking against the
  ABI selected by the wx SDK.
- Add real Linux/macOS/Windows regression jobs with assertion-enabled native
  wx SDKs, retained raw profiles and defect controls, plus a complete Linux
  application-build workflow.

## Verification

Verified code head: `001be49796345b46d343b160727670b708b9d768`.
Exact tree: `412791bbf7b8822d942bfbc317acbb665dfc1fd5`.
The native PR merge checkout `7be038c5c3e92194cfcca99b9cd6c0551ed5a83e`
has the identical tree.

The [native matrix](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48207199690)
passes on Ubuntu 24.04, macOS 15 and Windows 2022:

| Suite | Actual result |
| --- | --- |
| OBJ | 1,667 cases / 5,918 assertions on each OS |
| GLB | 62 cases / 327 assertions on each OS |
| Native profile metadata | 166 cases / 4,027 assertions on each OS |
| Actual guide page in JSDOM | 33 cases / 237 assertions on each OS |
| Localization, each XML backend | 45 cases; 621/621 statements and 280/280 arcs on each OS |
| FFTextCtrl | 15 cases on each OS: GTK 227 assertions, Cocoa 303, MSW 228; seven parser tests per OS |

All six raw localization coverage databases reproduce their reports, and all
312 retained original-control source copies match their recorded identities.
GUI binary/profile/screenshot identities are verified; compiler-specific
coverage denominators remain separate.

The [complete Linux application build](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48207190150)
passes all 598 steps, including the actual `Flash Studio` executable link.
The produced x86-64 ELF digest matches the retained artifact; all 58 direct
dependencies resolve and the tracked source remains unchanged. The complete
official artifact digest and its 23 member CRCs/hashes are verified.
This is a Linux Debug build with shared system dependencies. Application GUI
launch, native release packaging and physical printing are outside these checks.

The [final status and evidence](https://github.com/mh0pe/Orca-Flashforge/blob/evidence/rebase-readiness-20261208/tests/flashforge/readiness/REPAIR_STATUS.md)
are recorded on an evidence branch bound to the verified code head. That branch
adds receipts and documentation without changing production, execution-fixture
or workflow inputs.

## Original-source gate and remaining migration work

The frozen baseline, scope, assessor and accepted coverage assessment remain
unchanged, with `eligible_for_rebase: false`. Three required original paths are
unreachable under defined execution; the missing original body/instantiation
inventory and uncovered original paths also remain outstanding. Repaired-source
execution is not credited to the original source.

The explicit decision catalog retains 119 unresolved default references.
The immutable-tree map retains all 7,382 migration obligations, including 5,869
deletions; the read-only merge preflight has 5,334 unmerged paths. No product
choice, conflict resolution, upstream rebase or merge is implied by these repair
results.
