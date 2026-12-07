# StaticBox: accepted Better Colab execution

The prepared V4 native profile completed on December 7, 2026 through Better
Colab. It passed **9 cases, 264 assertions and all 19 exact semantic controls**.
Independent review accepted its complete evidence. The frozen preparation
README and inputs remain unchanged; this supplement records the subsequent
execution.

## What executed

The complete original `StaticBox.cpp`, `StateHandler.cpp` and `StateColor.cpp`
translation units and their genuine headers were compiled from production
commit `c45cc8216c184574c36873314ae7caea67c7a1ad`. The profile used genuine
wxGTK 3.2.4, Cairo, an Xvfb display, the original application PCH and retained
generated version header. No target implementation was substituted, and linker
section garbage collection was disabled.

The cases exercised both public construction routes, parent and background
selection, flat fills, square and rounded borders, positive odd and even border
widths, mixed and reversed gradients, a one-pixel extent, hover/press/release
and focus states, enable notifications, dark-map restoration and native lifetime.

All 26 native screen captures followed observed original paint events. The
three gradient references use independently calculated row colors with genuine
SDK line rasterization. The complete RGB comparisons include the left endpoint
and the one-pixel case. This resolved the previous fixture's incorrect flat-row
endpoint assumption without changing production rendering.

## Measured scope

| Observation | Executed / emitted |
| --- | ---: |
| Changed StaticBox lines in the selected Linux configuration | 4 / 4 |
| Raw changed branch outcomes | 10 / 16 |
| Changed emitted functions | 2 / 2 |
| Whole StaticBox translation-unit lines | 108 / 116 |
| Whole StaticBox raw branch outcomes | 92 / 150 |
| Whole StaticBox emitted functions | 15 / 17 |

Only `StaticBox.cpp` is a custom-source candidate in this component. Its header
and the state-handler/color dependencies add no extra custom-file credit.
The six uncovered changed branch outcomes at lines 102 through 104 are recorded
compiler exception alternatives. They remain included and are not declared
unreachable by this result.

The unchanged strict assessor accepted the historical 25 native/Python reports,
this new report and all three historical formal reports. That 26-report cutoff
measures 73 of 264 candidate files, 5,948 of 6,105 changed emitted lines and
5,330 of 8,389 raw changed branch outcomes. It has no invalid evidence or fixture
drift and still exits 2 for incomplete overall coverage. Later accepted runs may
supersede this intermediate cutoff.

## Independent verification

The [independent review](colab-review.json) checked all 487 exported payloads,
45 original production source dependencies, 14 frozen fixture inputs and 83
actual command records. All 19 controls are exact one-edit mutations of complete
original source files. Each failed at its designated assertion with the expected
case, capture and reference prefix. Framework failures, timeouts and mutations
do not contribute positive coverage.

The reviewer independently decoded all 26 positive PNGs, verified the 18 flat
rasters and declared geometry points, and compared every gradient target pixel
with its retained reference. Control images matched their positive counterparts
before the designated failing capture. All raw counter records were nonnegative.
The runner's final source, fixture, environment and positive-artifact guards
reported no drift.

## Evidence identities

| Item | SHA-256 |
| --- | --- |
| Native result | `45a857073c065082858632530f0f0c5ff33461d91fa8981046d2af5771fed02a` |
| Complete 8,003,038-byte archive | `fd34e5837e3988ee6a9cda972314d74f1b00af87fbfbb9f4868fad19d3f09703` |
| Independent review receipt | `70b6ad4deb19eea5a956cd6743be59db980d672ffcdabdbe9ab74be6b2e088cc` |
| Intermediate 26-report assessment | `648c928611fd540b5ecd4fbfdaa1ceeb73653191600de02d75970a3efbea17ae` |

[Complete execution evidence](https://chatgpt.com/library?file_id=libfile_fde3_f-6b4234c414d081918687fe48904185de_c44702440d7481919f3597ef8fe106b6&account_id=personal)
contains the executable, original source and fixture snapshots, actual commands,
raw profiles, positive and control images, logs, result and export manifest.

This selected Linux result does not establish Windows/macOS rendering, physical
input-device behavior, unbound erase-handler reachability, allocation failures,
non-unit DPI, every support-library body or full-application operation. All
original source and platform obligations remain. It does not authorize rebase.
