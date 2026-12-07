# Login-controls Colab result

**The component passed nine scenarios, 152 assertions and all 12 exact semantic
controls on Colab.** It does not establish complete application, branch or
platform coverage. Original production source remains unchanged, and the
result does not permit the rebase gate to pass.

## Exact evidence

| Item | Identity |
| --- | --- |
| Production commit | `c45cc8216c184574c36873314ae7caea67c7a1ad` |
| Report | `build/login-controls-colab-final/results.json` |
| Report SHA-256 | `f30c2566b9284c25ef6f53374a4ad0453ef2e1a2402ec230ad323aa4b399b96f` |
| Recovery review | [colab-review.json](colab-review.json) |
| Recovery review SHA-256 | `7f276bd1ed380a78a0e1c9786cc8187c46ecb2cca2d8062640fcf86a3c9b409e` |
| Complete export SHA-256 | `d7ab07c53f484f279953eed169a3786113606282fbae349c09e9130bf7ae4d63` |
| Complete export bytes | 4,597,010 |

The official Colab CLI ran the CPU component job. The complete export contains
406 payloads and 163 report bindings. Recovery rechecked those payloads and
bindings, 139 component artifacts, 13 original Git dependencies and 11 frozen
inputs. The unchanged report was admitted by the strict 17-run native/Python
assessment. The owned runtime had been stopped only after its complete export
was collected and verified.

The recovery review joins the retained independent source inventory to raw
counters. It did not perform a new Clang parse or native execution. All 350
explicit SDK/display references match the original runtime's verified export
manifest; their external file bytes were not rehashed on the recovery host.
They remain reference-only environment identities, with no retained-payload
or application-coverage credit.

## What executed

The complete original `UserNameCtrl.cpp`, `PasswordCtrl.cpp` and
`VerifyCodeCtrl.cpp` compile from their original paths with actual repository
headers. The only production collaborator is the existing
`create_scaled_bitmap` boundary, which records requests and returns real opaque
`wxBitmap` objects. It does not test application icon loading or image assets.
There is no target-body replacement, private-access alteration or direct call
to private paint/click methods.

The retained native probe reports wxWidgets 3.2.4, an X11 display of 1,280 by
1,024 pixels and depth 24. GCC and gcov are Ubuntu 13.3.0. Real wxGTK controls,
public child inspection, shown-frame paint dispatch, the bound mouse-release
handler and parent/child destruction run under Xvfb. The native scenarios cover
constructor behavior, icon requests, paint positioning, hint modes, Unicode
round trips, radius-triggered redraw, reveal/remask synchronization, eye-layout
repair, `ShowEncrypt`, clearing and destruction.

## Measurements and gaps

| Original file | Covered / emitted lines | Covered / raw branch outcomes | Executed / emitted functions | Explicit bodies observed |
| --- | ---: | ---: | ---: | ---: |
| `UserNameCtrl.cpp` | 53 / 53 | 59 / 120 | 7 / 7 | 6 |
| `UserNameCtrl.hpp` | 2 / 2 | 0 / 0 | 2 / 2 | 2 |
| `PasswordCtrl.cpp` | 102 / 102 | 102 / 208 | 12 / 12 | 11 |
| `VerifyCodeCtrl.cpp` | 45 / 45 | 47 / 102 | 6 / 6 | 5 |
| `VerifyCodeCtrl.hpp` | 2 / 2 | 0 / 0 | 2 / 2 | 2 |
| Total measured | **204 / 204** | **208 / 430** | **29 / 29** | **26** |

The inline-header rows emit no branch records; their `0 / 0` entries are raw
counts, not branch-completeness claims. `PasswordCtrl.hpp` has no emitted method
or line denominator and is not a measured-file success. The 26 explicit body
observations comprise 19 exact-symbol matches and seven source-span candidates.
Multiple ABI forms account for some differences between source bodies and
emitted function counts.

All raw exception alternatives remain included. The 222 uncovered alternatives
comprise 182 throw edges and 40 other edges. No null ownership state or invalid
native widget state was fabricated to obtain additional counts.

## Semantic controls and preserved findings

Twelve separate whole-source variants were rebuilt and run without
instrumentation. Each failed at its exact required assertion after the exact
required prefix of completed scenarios. The strict assessor rejects unrelated
early failures, missing binaries/logs, skipped controls, incorrect scenario
prefixes and changed assertion text.

Ten variants inject faults into hints, icon requests, paint, text transfer,
getter selection, clearing or eye-position repair. Two variants change policy:
one restores the constructor's supplied username value, and one preserves
masked text in `ShowEncrypt`. Their rejection establishes characterization
sensitivity, not that the alternative policy is defective. Original positive
profiles remain separate and unchanged.

The unchanged baseline ignores supplied constructor text, style, validator and
name. `ShowEncrypt` clears masked text, retains the hidden plain value, and
overwrites that retained value on the next reveal. The original malformed
`#else ifdef __APPLE__` directives remain in the source and compiler warnings.

This component does not establish browser/full-application login integration,
network authentication, pixel correctness, physical pointer delivery, input
methods, external translation catalogs, Windows behavior or macOS behavior.
The profile is not hermetic: omitted system headers, fonts, GTK theme and the
complete operating system/SDK are not retained. A new environment needs a fresh
verified execution before receiving execution credit.
