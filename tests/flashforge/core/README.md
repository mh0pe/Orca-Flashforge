# Original core coverage

This suite links the actual frozen core and CGAL archives. It does not substitute
implementations for production functions. It exercises application settings and
local bindings, G-code cache order and error handling, processor flow scaling,
version placeholders, vendor routing, model backup files, actual slicing and
G-code export, enabled support simplification, CGAL conversion, and pressure gap
boundaries.

The current recovery source has 40 cases. Successful compilation is not a
coverage result. Only fresh passing `RESULT.json` files plus their bound compiler
notes, counters, executable, logs and source hashes constitute execution evidence.

## Current Colab execution status

The corrected official Colab CLI job has passed dependency installation,
selection of the Python interpreter matching the installed venv package,
the frozen-source guard, original CGAL header installation and core CMake
configuration. It is compiling the original C++ translation units in
`build/colab-job-cli-run-002`. No native core case or native/model comparison
has passed in this run yet. The earlier Colab attempt failed before native
compilation because the kernel's Python 3.13 lacked the Python 3.12 package's
`ensurepip`; that failure and the successful corrected interpreter preflight
are preserved separately.

## Preserved local build before Colab

The local attempt is halted before native execution. It preserved 136 of the 191
main core objects and all five CGAL objects. The main core archive and inherited
test executable were not completed. None of the 40 cases has executed in the
recovered workspace, and neither the native mutation controls nor the native
cache/model comparisons has passed there.

The original `PrintObject.cpp` compiled successfully with a targeted GCC
collection retry. `Support/SupportSpotsGenerator.cpp` was subsequently killed in
the main build and in two recorded retries. A separate, smaller `Thread.cpp`
dependency attempt for the AppConfig fallback was also killed. The observed
diagnostic is `Killed signal terminated program cc1plus`; resource pressure is
suspected, but no kernel OOM record establishes the cause. No further compiler
retries are running.

`../full-build/observed-result.json` binds the actual failure records, source
identities and progress. The final full fixture SHA256 is
`9331110669780c04cd225af2ace388af80ad38079bce8d437d4249fac0c5590d`.
The seven Lean laws and independent 432-row binding oracle have separate fresh
proof/model-only prerun evidence. That evidence has no native coverage credit.
The `appconfig/` draft is a distinct, unexecuted 11-case fallback; it does not
establish any GCode, slicing or whole-core behavior.

## Build

Run from the repository root. Set the following paths to your restored toolchain
and real dependency prefix:

```sh
export ORCA_PYTHON=/absolute/path/coverage-env/bin/python
export ORCA_CMAKE=/absolute/path/coverage-env/bin/cmake
export ORCA_DEPS=/absolute/path/apt-local/root
export ORCA_CGAL=/absolute/path/toolchains/cgal-5.4

"$ORCA_PYTHON" tests/flashforge/full-build/install_cgal_headers.py \
  --cgal-source "$ORCA_CGAL" --deps-prefix "$ORCA_DEPS" \
  --manifest build/full-coverage/cgal-installed-headers.json

"$ORCA_PYTHON" tests/flashforge/full-build/probe.py configure \
  --deps-prefix "$ORCA_DEPS" --cmake "$ORCA_CMAKE" \
  --cgal-dir "$ORCA_CGAL" --gcc-low-memory
"$ORCA_PYTHON" tests/flashforge/full-build/probe.py build \
  --deps-prefix "$ORCA_DEPS" --cmake "$ORCA_CMAKE" --jobs 1
```

If a compiler memory kill leaves a source without its completed object, the
targeted retry reuses that source's generated command with more frequent GCC
collection. It preserves any incomplete notes in a separate evidence directory,
records the exact command change and resulting object hashes, and emits the
normal dependency file so the next incremental build reuses the completed TU.
For the observed `PrintObject.cpp` failure, the command was:

```sh
"$ORCA_PYTHON" tests/flashforge/full-build/probe.py compile-one \
  --deps-prefix "$ORCA_DEPS" --source src/libslic3r/PrintObject.cpp \
  --gcc-gc-min-expand 2 --gcc-gc-min-heapsize 8192
"$ORCA_PYTHON" tests/flashforge/full-build/probe.py build \
  --deps-prefix "$ORCA_DEPS" --cmake "$ORCA_CMAKE" --jobs 1
```

The original CMake files request split OCCT modules and `opencv_world`. Build the
original headless implementation support, then try the original module link:

```sh
"$ORCA_PYTHON" tests/flashforge/full-build/probe.py link-original \
  --deps-prefix "$ORCA_DEPS"
"$ORCA_PYTHON" tests/flashforge/full-build/probe.py build-link-support \
  --deps-prefix "$ORCA_DEPS"
"$ORCA_PYTHON" tests/flashforge/full-build/probe.py link-original \
  --deps-prefix "$ORCA_DEPS" --headless-support
```

If the retained original log reports missing modules, use the adaptive link below.
It preserves every installed original module. Only absent split STEP modules are
mapped to an installed `TKDESTEP`; only absent `opencv_world` is replaced by the
real installed OpenCV components. Every change and actual library hash is saved.
The local recovered OCCT 7.8/OpenCV 4.10 environment needs these substitutions;
another environment may preserve the original modules.

```sh
"$ORCA_PYTHON" tests/flashforge/full-build/probe.py link-system-modules \
  --deps-prefix "$ORCA_DEPS" --headless-support \
  --failed-build-log build/full-coverage/probe-link-original-0001.log
```

Headless support instantiates the repository's original NanoSVG implementation
and links real OpenSSL. The Linux build uses actual dependencies and does not
establish equivalence to pinned dependency versions, GUI behavior, Windows or
macOS. GCC is configured with `--coverage -O0 -g0`; frequent compiler garbage
collection reduces peak memory without changing the production source. GNU thin
archives retain the original compiled objects and hash every member. Do not move
or delete those objects while using the archives.

## Native and control runs

Each output directory must be empty. The complete suite must pass, with exactly
one result for each registered case, before controls or contract comparisons run.

```sh
"$ORCA_PYTHON" tests/flashforge/core/run.py \
  --core-build-dir build/full-coverage --deps-prefix "$ORCA_DEPS" \
  --build-dir build/core-coverage/run-0001 --cxx g++-14 --gcov gcov-14 --coverage gcov
"$ORCA_PYTHON" tests/flashforge/core/negative_controls.py \
  --positive-run build/core-coverage/run-0001 \
  --build-dir build/core-coverage/negative-controls-0001
"$ORCA_PYTHON" tests/flashforge/core/debug_pressure.py \
  --positive-run build/core-coverage/run-0001 \
  --build-dir build/core-coverage/debug-pressure-0001
```

The semantic controls invert the binding placement guard and remove the flow
multiplier from both processor paths. They must fail at the specified assertion;
an unrelated crash does not count as detection. The pressure check separately
compiles the unchanged original translation unit with assertions enabled. Its
control restores the removed assertion and must abort at that exact assertion.
Both variant binaries are retired only after their hashes and outcomes are saved.

The original core run selects 13 translation units, including `MeshBoolean.cpp`
from the separate CGAL archive. Aggregate only its `selected-profiles/` tree.
The runner also exports raw GCC JSON and binds those artifacts, compiler notes,
counters, executable, source files, and fixture snapshots by SHA-256.
Other profiles include diagnostic library activity and duplicate counters. The
assertion-enabled pressure configuration and all mutants remain separate from
the release coverage totals.

## TurboLean contracts

Use Lean 4.35.0 and the actual public TurboLean commit recorded in
`contracts/TOOLCHAIN_PIN.json`. Add the pinned Lean binaries to `PATH`.

```sh
"$ORCA_PYTHON" tests/flashforge/core/contracts/run.py \
  --positive-run build/core-coverage/run-0001 \
  --build-dir build/core-coverage/contracts-0001 \
  --turbo-lean /absolute/path/toolchains/bin/turbo-lean \
  --turbo-source /absolute/path/turbolean-upstream
"$ORCA_PYTHON" tests/flashforge/core/summarize.py \
  --positive-run build/core-coverage/run-0001 \
  --negative-controls build/core-coverage/negative-controls-0001 \
  --contracts build/core-coverage/contracts-0001
```

Seven independent Lean laws describe cache reordering and binding updates. Eight
native output files must match an independently executed Lean oracle byte for
byte. A further corpus compares 432 actual binding updates with the Lean model,
varying identity, old and new placement, name, PID and the placement-update flag.
The original C++ also checks idempotence for every binding input. A fresh source
axiom audit permits only standard Lean axioms; a false order theorem and a
deliberately admitted proof must both be rejected. These checks do not prove
universal C++ refinement. All emitted raw branches, including exception edges, remain in reports;
uninstrumented source and other configurations remain unfulfilled obligations.

`../full-build/isolate.py` discovers the actual inherited Catch registration and
runs each case separately. It records failures, expected failures, signals,
timeouts, and cases without assertions without crediting their profiles to this
custom suite.
