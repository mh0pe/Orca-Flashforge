# Flashforge source destinations on Orca 2.5.3

The new target is the official stable commit
40c05129f566f3aef354ef4f9a6b3761fc678365. The frozen original-source gate still
compares Flashforge c45cc8216c184574c36873314ae7caea67c7a1ad against content
reference 70931e5321fa66966a5bfb251efca0e82307d427 and old target
cb660ecfa5cd3913dcda7a73f892801bf3359d31. Those identities and thresholds are
unchanged.

## What the ledger establishes

**path-decisions.json.gz** has exactly one row for each of the original 7,382
paths: 1,165 additions, 348 modifications and 5,869 deletions. All 1,513
surviving paths remain represented, including all 271 native survivors.
It preserves original Git blob, mode and kind identities, old preflight
flags, original namespace/correspondence hints, and separate new stable
identities. The 82 old preflight context paths remain outside the denominator.

Every path is assigned to one or more of the 42 named contracts in
**feature-contracts.json**. A mixed file such as GCode.cpp, Plater.cpp or
GUI_App.cpp retains multiple behavior contracts. Unknown native paths are
errors in the generator, rather than falling into a blanket retirement rule.
The ledger contains no original execution credit and no full-parity claim.
An implemented contract may still need a Release build and platform tests.

The path relationships against the new stable tree are:

| Exact same-path relationship | Paths |
|---|---:|
| Already identical to original fork | 1 |
| Both absent | 1,098 |
| Divergent modification | 252 |
| Fork deleted, target modified | 4,497 |
| Fork modified, target deleted | 61 |
| New-path collision | 501 |
| Target unchanged from reference | 972 |

These are identity classifications, not merge results or rename proofs. The
old 5,334-path conflict result describes the old target. This ledger does not
claim a new merge preflight was executed.

Of the 5,869 deleted paths, 5,807 are profiles. Keeping the upstream printer
distribution is a deliberate migration decision. It does not instruct the
rebase to delete newer upstream profiles. Flashforge preset identity and
normalized tuning compatibility remain a distinct contract beyond the 119
default-reference repairs described in README.md.

## Native behavior decisions

| Behavior | Actual source comparison | Decision and qualification |
|---|---|---|
| Historical G-code headers | The fork recognizes its app name and Flash Studio; the target recognized OrcaSlicer but omitted both historical names. | Add both names to ConfigBase::load_from_gcode_file and the processor producer table. Three new Catch2 cases cover full configuration extraction, unrelated producer rejection and preview configuration. Native execution is pending the rebuilt host. |
| Preview filament volume | Target GCode::_extrude applies filament_flow_ratio to the emitted extrusion amount. The processor derives volume from that E movement and filament cross-section. The fork multiplied the result by the ratio again. | Retain target arithmetic. A new Catch2 case checks the physical volume of identical E motion under configured ratios 0.5, 1 and 1.5. The old multiplier would fail the non-unit cases. |
| Support-path simplification | Target PrintObject::simplify_extrusion_path already invokes simplify_support_extrusion_path and cancellation checks. | Keep upstream implementation and native support regression suite. Do not replay the old preprocessor toggle. |
| Klipper object exclusion | Target G-code supplies EXCLUDE_OBJECT_DEFINE, EXCLUDE_OBJECT_START and EXCLUDE_OBJECT_END for the profile's Klipper flavor. | Use the real profile flavor and existing code. Qualify output for migrated profiles without marking Flashforge as a Bambu printer. |
| Cutting/retraction placeholders | Target supplies retraction_distance_when_cut and long_retraction_when_cut on current extruder paths. | Keep upstream implementation; qualify relevant single- and multiple-extruder output. |
| Negative object selection | Target ObjectList::get_mesh_errors_info(int, ...) rejects a negative object index before accessing model objects. | Keep the current guard. Actual GUI selection qualification remains required. |
| Textured color import | Target has AssimpImport, TexturePainting, TextureToColor, a host import dialog and five existing texture regression cases. OBJ tests cover separate parsing edge cases. | Select this maintained pipeline. Its presence is not proof of equivalence to the repaired original GLB/OBJ corpus. Fixture migration remains open. |
| Filament-statistics ordering | The fork producer contract and source hashes are pinned in the extension's GCODE_METADATA.md. It places comment-only statistics/configuration before executable content. | A selected-agent slicing hook now performs bounded, atomic and idempotent relocation with identical executable bytes. Eight file regressions pass. Full Release-host hook execution and applicable firmware/header-consumer qualification remain separate. |
| Pressure equalizer | The fork comments out an assertion; the target retains the invariant. | Keep target behavior pending a concrete valid triggering input and regression. No blanket assertion removal. |
| Bitmap-cache lifetime | The fork changes a global cache destructor from deletion to clear; the target retains ownership/destruction. | Keep an explicit ownership qualification item. Do not replay a potential leak without a failing lifetime case. |
| SVG classes | Fork NanoSVG adds a local stylesheet/class parser; the target dependency is at deps_src/nanosvg. | Normalize retained extension artwork to supported presentation attributes and qualify rendering instead of porting the ad-hoc parser. |
| Windows minidumps | Original src/BaseException.cpp adds a minidump producer. Target source moved to src/dev-utils/BaseException.cpp. | Native crash reporting remains a host-level qualification item; SDK redacted diagnostics do not claim this behavior. |

The retained core patch is deliberately small, but the ledger does not infer
that all other native changes are unnecessary. Many original GUI deltas
belong in the extension's printer-agent or Pages capabilities and still need
an implementation or an actual host workflow test.

## Desktop feature destinations

The shared SDK lives at sdk/flashforge-sdk; its Orca extension lives at
sdk/flashforge-sdk/extensions/orca. The current printer agent provides
configured LAN selection, explicit discovery, mapped telemetry, qualified
controls, upload, start and cancellation outcomes. Flashforge Devices Pages
adds a printer file browser, reported-slot and independent-material editors,
exact file-tool mapping, enabled controls, account workflows and bounded
timelapse list/download/delete. Nine installed-native loopback cases pass
for these Pages workflows, with an Orca capability double. The actual
embedded web view and physical devices are separate qualification stages.
A camera URL does not establish playback, and one printer's job does not
establish fleet fanout.

Remaining contracts separately name account credential storage/history,
cloud event sessions and fleet jobs, rich device filtering, saved-device
import, model-qualified station synchronization, additional standalone
controls, camera/video playback, model generation and sharing, model
downloads, diagnostics, remaining vendor screens and localization.
Machine-readable state is a conservative snapshot of the migration audit,
not a live claim that concurrently developed modules are finished.

Application title, icons, entry points, language removals and unrelated
profile deletions are intentional upstream-host retention decisions.
Required custom functionality receives a capability rather than a global
rewrite of host identity, package registrations or update URL.

## Reproduce and check

    python3 tests/flashforge/migration_v253/migration_ledger.py
    python3 tests/flashforge/migration_v253/profile_defaults.py
    python3 -m unittest discover -s tests/flashforge/migration_v253 -p 'test_*.py' -v

Both scripts require the pinned stable commit in the Git object database.
The four original inputs are checked against SHA-256 of their exact
decompressed bytes. The output gzip has no wall-clock metadata. Verification
compares canonical decompressed JSON so differing zlib encodings do not
cause a platform-dependent failure. The --write-ledger option regenerates
each script's own outputs without changing inputs.

All 32 Python migration tests pass: 16 default/profile cases and 16 path-ledger
cases. The validation/migration-tests.log file retains actual test output. The
full profile validator result is recorded separately. The four added C++
cases require actual native compilation and execution in the Release host
gate; Python checks do not provide that credit.

## Original gate remains blocked

The frozen assessment is incomplete and eligible_for_rebase=false. Its
original requirement is 100% changed-line and changed-branch coverage on
Linux, Windows and macOS, with complete function-body inventory and
integration/deletion obligations. Original code has recorded unreachable
branches, and the old assessor has no discharge inputs for some of those
obligations. Replacement code, source identity, new tests or a successful
native profile validator cannot make original execution complete.

This migration creates a new explicit destination and qualification record.
It does not rewrite the old baseline, reinterpret the required percentage or
silently equate successful new-host behavior with original-source coverage.
