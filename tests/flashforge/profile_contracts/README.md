# Public profile and packaging contracts

This suite audits the actual bundled bytes and executes narrowly selected
production packaging fragments. It does **not** claim native application
execution, native PresetBundle coverage, print quality, backend delivery, or
physical printing.

## Scope and source correspondence

The frozen source scope in `tests/flashforge/scope.json` contains **747 surviving
custom printer-profile paths**: 738 JSON documents and nine image/model assets.
The full dependency context contains **888 bundled files**: 857 JSON documents,
20 PNG images, nine STL models, one SVG, and one Python helper. Every file is read
and hashed. PNG CRCs, inflated scanline sizes and filters, finite STL coordinates
and triangle framing, SVG XML, and the Python helper's syntax are checked.

Three vendor manifests declare 813 documents: 700 Flashforge, 65 Custom, and 48
OrcaFilamentLibrary entries. Thirteen are machine models; the other 800 are
processed in their actual manifest order, with local parents preceding the
already-loaded global filament library. File existence alone cannot establish
that a preset is loaded. The audit retains and classifies all **40 dormant
JSON documents** without adding them to a manifest. Their dependency chains are
also checked independently.

The loader contracts are read from these public source locations:

- `PresetBundle::load_vendor_configs_from_json` in
  `src/libslic3r/PresetBundle.cpp`: manifest order, parent config maps,
  global-library fallback, exact string instantiation flags, machine model and
  variant matching, and inheritance of filament IDs.
- `ConfigBase::load_from_json` and `unescape_strings_cstyle` in
  `src/libslic3r/Config.cpp`: metadata types and the semicolon/quoted-string
  grammar used by model defaults and variants.
- `PresetCollection::find_preset` and `PresetUtils` in
  `src/libslic3r/Preset.cpp`: exact loaded-preset lookup and model asset paths.
- `GuideFrame::LoadProfileFamily` in `src/slic3r/GUI/WebGuideDialog.cpp`: manifest
  names used for machine/filament lookup and direct compatibility fields.

This auditor does not implement all ConfigDef deserialization, legacy option
substitutions, numerical constraints, compatibility expressions, or slicing.
An offline reference pass is not evidence for those other obligations.

## Repairs and original-source controls

`verify_repairs.py` reads the complete original profile tree through Git blob
identities at `c45cc8216c184574c36873314ae7caea67c7a1ad`, then audits the repaired
working tree with the same assertions. It verifies **16 named reference
regressions** fail on the original bytes and are absent after repair:

- Six model asset references now match the exact bundled filename case. Four
  AD5M-series hotend references used `.STL` for a `.stl` asset. The AD3 bed had
  the same mismatch, and the G3U bed used `.stl` for an `.STL` asset. The asset
  bytes are unchanged.
- The Flashforge manifest's AD5X 0.25 nozzle name now matches the JSON/native
  preset name exactly. The AD3 template entry now names its own template rather
  than duplicating `fdm_flashforge_common`.
- Six Custom process manifest labels now match their existing JSON names.
  Their filenames and process settings are unchanged.
- The AD3 0.6 nozzle default now names the existing compatible
  `0.30mm Standard @Flashforge AD3 0.6 Nozzle` preset. Its old default named an
  absent 0.20 mm preset. This is an explicit maintainer choice of the sole
  manifest-listed compatible standard process, not recovered author intent.
  The selected existing preset uses a **0.3 mm layer height**. Its bytes and all
  underlying print parameters are unchanged.

At this checkpoint the full original bundle has 91 structural findings and the
repaired bundle has 75, of which 72 concern custom paths and three concern
upstream/context paths. The remaining findings are retained in full rather than
converted to successes:

| Finding after these reference repairs | Count |
| --- | ---: |
| Machine filament defaults name templates that are not instantiated | 32 |
| Existing default processes do not list the selected machine as compatible | 22 |
| G2s 0.4 default process is a non-instantiable template | 1 |
| Instantiated model material defaults support no printer of the named model | 19 |
| Dormant upstream AliZ PETG-CF template inherits absent `AliZ PETG @base` | 1 |
| Model material defaults name non-instantiable templates, requiring native review | 45 |
| Filament compatibility is inherited, requiring setup-GUI execution evidence | 61 |

The 45 model/template references have 202 compatible instantiated descendant
references. **23 model/template pairs have no compatible instantiated
descendant.** A blanket ancestor-to-descendant fallback cannot make those
declarations valid. The audit emits exact model/template/candidate tuples for
the native setup work and does not select arbitrary filament settings.

The initial parent-checker review also identified two native-contract gaps:
explicit empty `inherits` must fail, and instantiation metadata must be the
exact strings `"true"` or `"false"`. The source inserts JSON metadata into
`map<string, string>`; compiling that conversion with this repository's
`src/nlohmann/json.hpp` rejects JSON boolean `true` with type error 302.

## APK reversing reuse

`compare_apk_public_inputs.py` reads the reviewed
`FlashStudio-Orca-Source-Closure-20261207.zip` artifact, identified by SHA-256
`af3ddde18f62c063cf33dcf12785f213a36ac57cc1dc453b22600688b3da73ae`.
It opens only the reconstruction recipe and `public-input-blobs` members.
It neither opens the target profile archive nor applies mobile recipe policies,
target-derived overrides, or normalization projections to desktop settings.

For this repaired tree, **702 current JSON payloads** match recovered public
input blobs byte for byte, including **678 custom-scope paths**. Of 635 matching
leaf-profile paths, **578 complete ordered public inheritance chains** also
match, accounting for 732 recipe instances. A leaf match alone is not counted
as a matching inherited configuration. The checked-in correspondence file lists
every exact public origin commit/path/hash; it contains no APK profile payloads
or proprietary native code. Earlier main/release and native-build differences
remain relevant wherever these equality checks do not succeed.

## Packaging repairs and execution

The real Linux post-build alias command formerly replaced the produced
`Flash Studio` executable with a dangling symlink to nonexistent `FlashStudio`,
while CMake returned success. The repaired aliases target the actual binary.

The Linux package and AppImage scripts now agree on `flash studio` and quote the
filename. The generated wrapper computes its own directory without splitting
spaces. The installed desktop launcher names `"Flash Studio" %F`, consistent
with the executable target. The quoting rule is specified by the
[freedesktop Exec-key specification](https://specifications.freedesktop.org/desktop-entry/1.4/exec-variables.html).

The macOS script copies the generated `Flash Studio.app` into its existing
packaging destination and supplies `Contents/MacOS/Flash Studio` to the universal
merge. The existing outer package names are preserved.

`verify_packaging.py` compiles a small public C executable that prints its
arguments, then executes original-source packaging fragments in disposable
directories, including paths with spaces. The complete eight-group positive run
passed with GCC 13.3 and CMake 3.31.10 on Linux:

1. Both Linux aliases retain the real executable and preserve arguments.
2. The Linux package contains the original executable and all 888 profile files.
3. AppImage staging produces an executable AppRun and preserves arguments and
   all profile bytes.
4. macOS release layout copies the generated app and materializes all resources.
5. macOS Debug/configuration-subdirectory layout does the same.
6. Universal staging resolves both generated executable paths.
7. The desktop command names a produced executable and retains `%F`.
8. The original CMake resource-install fragment preserves every profile byte
   under Windows, FHS, and portable selector values. Its macOS selector is
   intentionally empty because the separate macOS copy step packages resources.

Seven defective original groups fail; the unchanged original resource-install
group passes. Three additional isolated controls reject the original AppImage
command name, its unquoted spaced filename, and the old wrapper directory
calculation. The desktop file also passed the actual local
`desktop-file-validate` utility.

The Windows/FHS/portable selectors are CMake evaluations on Linux, **not native
Windows/macOS application tests**. The macOS sentinel file is a layout fixture;
the universal-input assertion does not execute `lipo` or create a Mach-O binary.
The AppImage download and appimagetool steps are not executed. These limits are
also encoded in the result files.

## Running the checks

The Python audit and its 25 adversarial unit tests use the standard library.
The paired reference run also needs the pinned original Git objects. The POSIX
packaging fixture needs Bash, a C compiler (`CC`), CMake (`CMAKE`), and standard
file tools. Set the output directory outside the source tree.

```sh
python tests/flashforge/profile_contracts/test_audit.py
python tests/flashforge/profile_contracts/audit.py --output /tmp/orca-profiles.json
python tests/flashforge/profile_contracts/verify_repairs.py --output /tmp/orca-profile-repairs
python tests/flashforge/profile_contracts/verify_packaging.py \
  --output /tmp/orca-packaging --negative-controls
```

`audit.py` exits nonzero while structural findings remain. `verify_repairs.py`
passes only its named repair witnesses and preserves both complete audits,
including unresolved findings. Its success is not a blanket profile-health
gate. The optional APK cross-check requires the separately recovered evidence
artifact and is not required for ordinary public-repository CI:

```sh
python tests/flashforge/profile_contracts/compare_apk_public_inputs.py \
  --archive /path/to/FlashStudio-Orca-Source-Closure-20261207.zip \
  --output /tmp/orca-public-profile-correspondence.json
```
