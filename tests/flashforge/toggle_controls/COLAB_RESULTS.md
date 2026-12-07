# Toggle-controls Colab result

**The component passed ten real-widget scenarios, 218 assertions and all 22
exact semantic controls on Colab.** It measures the original toggle-control
translation unit and two inline destructor bodies in this Linux configuration.
It does not establish complete application, branch or platform coverage, and
the rebase gate remains incomplete.

## Exact evidence

| Item | Identity |
| --- | --- |
| Production commit | `c45cc8216c184574c36873314ae7caea67c7a1ad` |
| Accepted report | `build/toggle-controls-colab-final/results.json` |
| Report SHA-256 | `8f2e4241529dfe56e2b6657e6cd432818273bd16e9959b6e06391031f20e7857` |
| Independent execution review | [colab-review.json](colab-review.json) |
| Execution review SHA-256 | `e02b327bb72dff8f722ba74b065b44b5a3949207cb5c502d4994af0a02f63153` |
| Independent source preparation review | [independent-review.json](independent-review.json) |
| Source preparation review SHA-256 | `022600bb841ba9adb8cba9cf78a9f553a7963bf27366e36768ebf3f5d54717a9` |
| Complete export SHA-256 | `335f9799f77693e50c00afc5b13b9267a26c1212e76e44c9c8f8e110624c38d6` |
| Complete export bytes | 4,762,849 |

The official Colab CLI ran the dedicated CPU component job. Independent review
verified all 441 exported payloads, 174 export report bindings, 163 component
artifacts, two original Git dependencies and nine frozen fixture inputs. The
owned runtime was stopped after the complete export was collected and verified.

Adoption copied all 164 files in the original component result directory,
including the report, without changing their bytes or permissions. The report
retains its original absolute runtime paths. The strict assessor resolves the
relocated evidence through its exact recorded paths and hashes. All nine
fixture hashes still match the current source, including the original
`README.md`; this result document is separate from those frozen inputs.

The execution reviewer joined the previously reviewed source inventory to the
actual raw counters. It performed no new AST parse or native execution. Its
source inventory and execution review are distinct evidence. All 231 explicit
compiler, runtime, display and library references match the original runtime's
verified export. Their external SDK bytes are not retained or claimed to have
been rehashed locally.

## What executed

The positive build compiles the complete unchanged `FFToggleButton.cpp` and
actual repository header against real wxGTK. It uses no production
collaborator, target-body replacement, GUI model, include overlay or private
member modification. The retained environment reports wxWidgets 3.2.4, GCC and
gcov 13.3.0, and an Xvfb screen of 1,280 by 1,024 pixels at depth 24.

The scenarios cover constructor forwarding, Unicode labels, geometry,
borderless styles, copied backgrounds, all six deferred color setters and all
six deferred bitmap setters. They exercise both values of `SetValue`, every
bound mouse and toggle handler, press/hover priorities, parent propagation,
bitmap selection and actual parent/child destruction with weak-reference
expiry.

The fixture dispatches constructed real wx events through the native controls.
Parent observations check the original handlers' propagation behavior. Toggle
event payloads deliberately differ from the actual native value, verifying
that refresh reads `GetValue()`. Public bitmap checks inspect actual selected
opaque bitmaps. These observations do not establish physical pointer input or
the final pixels rendered by the GTK theme.

## Measured coverage and explicit limits

| Source | Covered / emitted physical lines | Covered / emitted raw branches | Executed / emitted functions | Inventoried explicit bodies observed |
| --- | ---: | ---: | ---: | ---: |
| `FFToggleButton.cpp` | 94 / 94 | 60 / 100 | 28 / 28 | 28 / 28 |
| `FFToggleButton.hpp` | 2 / 2 | 0 / 0 | 4 / 4 | 2 / 2 |
| Total | 96 / 96 | 60 / 100 | 32 / 32 | 30 / 30 |

The header's empty branch denominator supplies no branch-coverage percentage.
Its four emitted functions include ABI destructor variants for two explicit
source bodies. Across both files, sixteen explicit bodies have exact-symbol
execution joins and fourteen have executed source-span candidates. Candidate
joins remain distinct from exact symbol identification and from a complete
function-body inventory for the fork.

All forty uncovered branch outcomes remain in the denominator: 38 compiler
exception alternatives and two false null-parent alternatives in the original
constructors. Native child controls require valid parents here. No invalid
null-parent state or branch exclusion was used to manufacture coverage.

The strict aggregate now accepts eighteen native/Python reports with zero
invalid reports and zero current fixture or proof-fixture drift. It measures
58 of 264 native candidate files, 5,104 / 5,122 emitted changed lines,
4,354 / 6,664 emitted changed branch outcomes and 592 / 594 emitted functions.
The completeness check exits with status 2. Whole-source percentages remain
unset, and neither the still-unaccepted core run nor this adoption grants
additional coverage credit beyond the accepted component.

## Exact controls and preserved policy

Twenty-one controls inject faults into constructor refresh, deferred setters,
state updates, event propagation or bitmap/color selection. Each complete
source variant was independently rebuilt without coverage instrumentation and
failed at its required exact assertion after the required positive-scenario
prefix. The original positive profiles remained unchanged. Framework failures,
crashes, compilation failures and unrelated early assertions do not count as
successful semantic rejections.

The remaining control, `use_configured_selected_press_bitmap`, changes policy.
The original fork stores `m_selectPressBitmap` but displays `m_selectBitmap`
when selected and pressed. Rejection of the alternative characterizes the
existing choice; it does not establish that using the configured press bitmap
would be defective. Production behavior remains unchanged.

This component does not establish keyboard or IME input, physical input-device
delivery, final theme pixels, Windows/macOS behavior, complete application
startup or all custom source in the fork. Source preparation and the retained
runtime identities also do not constitute a hermetic SDK or a new execution
on another host.
