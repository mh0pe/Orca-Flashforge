# Setup profile metadata and exact defaults

These regressions cover the repaired profile metadata helper and the actual
filament page JavaScript. They are separate from the retained reference-source
characterization reports and do not change the full-source acceptance gate.

## Production behavior

`src/libslic3r/ProfileMetadata.hpp` resolves the JSON metadata needed by the
setup guide. It uses runtime profile names, applies each child's explicitly
present fields over its ancestors, and preserves explicit empty arrays. A
parent is looked up in the vendor first, then in the Orca filament library.
After traversal enters the library, subsequent parents stay in that library.
Missing parents, cycles, non-string parents and explicit empty parent names are
rejected. This matches the native loader's distinction between an absent
`inherits` key and an invalid `inherits: ""` reference.

`GuideFrame` loads each declared profile document once. It resolves printer and
filament metadata before building the guide, and waits until every vendor's
machines are available before mapping `compatible_printers` to model/nozzle
tokens. An unknown explicit printer list is rejected instead of becoming the
empty string that the page interprets as global compatibility. An explicitly
empty list remains global. A condition without an explicit list is evaluated
through the already loaded native preset and printer compatibility predicate;
the guide omits a conditional profile if that native evaluation cannot be
performed for any loaded machine.

The default resolver accepts the exact named instantiated system preset only
when the caller's native compatibility predicate accepts it. `PresetBundle`
uses it when installing model defaults and when applying a newly selected
printer's preferred process and filament defaults. Invalid references produce
diagnostics. They do not trigger a search for a descendant, alias, nearest
profile, or replacement print settings. Existing later compatibility selection
behavior remains in place.

The guide filters its model default list against instantiated compatible
filaments. Page 22 compares each full semicolon-delimited `filalist` member to
that validated list. Its initial filament filter also matches the complete
`[model++variant]` token. A `0.4` variant no longer matches `0.4HF` by prefix.

No JSON print parameter values are modified by this change. Invalid resource
defaults remain recorded as unresolved configuration declarations. The
resource audit and this runtime rejection policy serve different purposes.

## Native regression

The fixture compiles the production header directly with the repository's
vendored nlohmann JSON implementation. It exercises vendor/library shadowing,
nearest child overrides, explicit empty arrays, malformed ancestry, exact
identity, instantiated/template/missing/incompatible defaults, and rejection by
the caller's native compatibility callback. Generated chains vary depth and
override positions with an independent nearest-value oracle.

The public corpus stage reads the three vendor manifests and all 800 declared
machine, process and filament documents. It checks the 61 instantiated sparse
filaments whose printer lists are inherited and verifies that their effective
lists map to real model/nozzle tokens. An explicit AD5M sparse-profile oracle
names both expected printers. Model defaults and machine defaults are audited
by exact identity, with every unresolved reference retained in the result.
Conditional default expressions would be reported as requiring native
evaluation; the measured corpus contains none of those defaults.

The fixture does not link the full `GuideFrame`, `PresetBundle`, wxWebView or
slicing pipeline. The production adapters are reviewed separately, and a full
application build is an additional gate. The corpus stage is not a validation
of every print parameter or dormant profile.

### Portable CMake target

This target needs a C++17 compiler and CMake. It uses no external C++ packages.
It supports GCC, Clang and MSVC.

```sh
cmake -S tests/flashforge/repairs/profile_metadata -B build-profile-metadata
cmake --build build-profile-metadata --config Release
ctest --test-dir build-profile-metadata -C Release --output-on-failure
```

The three profile families and vendored `src/nlohmann` directory must be present
in the checkout. CTest writes `native-results.json` in its build directory.

## DOM regression

The Node fixture follows the retained guide harness's offline JSDOM workflow.
It loads the original page 22 HTML, every original page script, bundled jQuery
3.6.0 and the original CSS bytes. It delivers a synthetic native profile message
to production `HandleStudio`, then exercises production `SortUI` and
`ChooseDefaultFilament`. It records native messages without sending any, and
records interval scheduling without running background timers.

Oracles cover exact first and later list members, distinct vendors sharing a
short name, missing and suppressed defaults, Unicode, selected model scope,
clearing previous selections, and standard/HF variants for 0.4, 0.6 and 0.8.
The test does not replace the production default-selection or filtering
functions. It writes raw V8 target coverage as evidence without claiming
complete JavaScript coverage.

The fixture's `package.json` and `package-lock.json` are the exact minimal
manifest and dependency lock used for the accepted JSDOM 26.1.0 run. Install
them in this fixture directory or copy both to an isolated directory, then use
`npm ci --ignore-scripts --no-audit --no-fund`. The lock is also retained in
`evidence/dom-package-lock.json`.

```sh
node tests/flashforge/repairs/profile_metadata/test_guide_defaults.cjs \
  /absolute/path/to/repository /absolute/path/to/dom-install \
  /absolute/path/to/fresh-dom-results
```

The final argument must not already exist. For a direct negative comparison,
an optional fourth argument provides an alternative complete `22.js` file.

## Complete production translation-unit check

`compile_production_tus.py` provides a separate Linux compilation check after a
full application CMake configuration has emitted `compile_commands.json`. It
uses the emitted commands for `WebGuideDialog.cpp`, `PresetBundle.cpp`,
`FFTextCtrl.cpp` and `ModelApiDialog.cpp` against an isolated checkout containing
the repaired source and caller headers. It copies generated headers, redirects
all outputs into a fresh directory, and records the full commands, object
digests and consumed project/generated header digests. Dependency tracking verifies that no
parent source files were accidentally used. At most two compiler jobs run.

```sh
python tests/flashforge/repairs/profile_metadata/compile_production_tus.py \
  --compdb /path/to/configured-application/compile_commands.json \
  --original-source /path/to/original-source \
  --source /path/to/isolated-repaired-source \
  --out /path/to/fresh-production-object-results
```

This checks actual complete production translation units. It does not link the
application or execute the GUI, and does not substitute for native platform CI.

## Detailed Linux evidence runner

`run.py` uses GCC, gcov, UBSan, checked standard-library access, Node and an
existing isolated JSDOM install. Every run requires a new evidence directory.

```sh
python tests/flashforge/repairs/profile_metadata/run.py \
  --repo /absolute/path/to/repository \
  --build /absolute/path/to/fresh-results \
  --dom-install /absolute/path/to/dom-install
```

The runner compiles and runs seven isolated source mutations. They discard
inherited fields, allow a vendor to shadow a library ancestor, ignore an empty
child override, accept an empty parent, convert unknown explicit printers to
global compatibility, accept a template default, and accept an incompatible
default. Each must fail at its nominated behavioral assertion. A restored
original page 22 script from commit
`c45cc8216c184574c36873314ae7caea67c7a1ad` must fail the later exact-member case.
A separate mutation restores substring model/variant matching and must fail the
standard/HF display oracle. Controls are kept out of the positive coverage
directory, whose profile digests are checked after the controls run.

The accepted evidence contains source and binary digests, compiler commands,
all consumed public profile digests, full positive assertions, unresolved
defaults, seven native controls, two JavaScript controls, and raw coverage.
The pre-review run is retained separately. Review found and corrected its
empty-parent semantic discrepancy and identified the existing variant-prefix
filter defect before this repair was committed.
