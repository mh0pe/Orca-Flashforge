# Public reference conversion coverage

This suite compiles the complete, unchanged `CMLoadObj.cpp`, `CMLoadGlb.cpp`,
`ConvertModelUtils.cpp`, `objparser.cpp`, and `LocalesUtils.cpp` translation units
from the frozen Flashforge commit. It calls the original OBJ file and stream
parsers, original MTL parser, and original OBJ/GLB conversion loaders. The original
bundled tinygltf implementation is compiled without coverage instrumentation.
No production or pre-existing fixture file is modified.

## Inputs and assertions

Inputs are selected from the hash-pinned manifest in
`tests/flashforge/reference_corpus/manifest.json`. Every admitted Assimp and
Khronos file, including material/image companions and notices, is copied into the
evidence directory and checked against its original SHA256 and byte count before
execution.

| Group | Cases | Independent checks |
|---|---:|---|
| Original Assimp OBJ entry points | 15 | Positions and vertex colors, UVs, normals, every face reference, material names, and agreement of file/stream/loader parsing with the source text |
| Original Khronos GLB entry points | 9 | Material compatibility; for accepted files, binary accessor values, transformed triangle corners, UV references, image dimensions, image sharing, material spans, and public layout fields |
| Original Assimp MTL files | 10 | Material names and all scalar/vector fields read directly from original text |
| Spider with explicit Linux filename aliases | 1 | Continued rejection because the unterminated final MTL image record is dropped |
| Spider with aliases and a generated terminated MTL | 1 | Successful import of 1,368 triangles, shared textures and material ranges; the generated MTL differs by exactly one appended LF byte |
| Safe in-memory Spider boundaries | 1 | Final triangle without a delimiter, open final material range, and each of the two index-buffer reservation failures |
| Original BoxTextured post-parse allocation sweep | 1 | Every ordinary C++ allocation in the original decoded-model traversal/material/geometry path, exact injection receipts, propagated `std::bad_alloc` or false return, and identical successful restoration after each fault |

The Python oracle uses only the standard library. It reads OBJ/MTL records and
GLB JSON/accessor/image-header bytes directly. It does not use the production
parser, tinygltf, or an observation file to construct expected geometry. Float
comparisons account for the production float32 storage and matrix arithmetic.

The native harness retains observations; the oracle evaluates the assertions.
Each invocation runs in a separate native process, except for the deliberately
bounded allocation sweep and its restorations. A failed process or assertion
leaves `failed-run.json` and is not emitted as a passed report.

## Baseline limitations remain visible

This suite characterizes the frozen conversion path. It is not a claim of general
OBJ/glTF standards conformance or compatibility of every Orca import path.

* Four GLB references import successfully: BoxTextured,
  BoxTexturedNonPowerOfTwo, MultiUVTest, and Avocado. Five are rejected when an
  encountered primitive lacks a base-color texture.
* The original OBJ parser silently drops an unterminated final line, ignores
  malformed numeric records, and ignores three-component UV records. The oracle
  labels these baseline behaviors explicitly.
* The original Spider MTL uses literal Windows backslashes in image paths. The
  unchanged Linux loader rejects that original directory layout. A separate
  compatibility case copies the same bytes and adds five relative filename
  aliases. That case still fails because the final MTL `map_Kd` record has no
  terminator and is dropped. A third case generates a copied MTL with exactly
  one appended LF byte. `derived/alias-manifest.json` records the aliases and
  target hashes; `derived/mtl-terminator-derivation.json` records both MTL
  hashes, lengths, and the one-byte change. Original corpus files are never
  renamed or edited.
* Some original MTL names contain Latin-1 bytes. The harness maps each byte to the
  same Unicode codepoint for lossless JSON transport. The oracle uses the same
  byte representation when reading the source. This changes observation encoding,
  not any reference file.
* `empty_mat.mtl` contains a scalar `Ks 0` record. The original parser requires
  three values and ignores that record, preserving its zero vector. This is
  characterized separately from a claim of complete MTL conformance.
* The frozen GLB sampler guard returns before assigning valid wrap modes, and
  conversion uses `TEXCOORD_0`. These behaviors are asserted as limitations.
  Unreachable wrap-setting code is not forced through an invalid sampler index.
* A broad public-import allocation diagnostic reached a vendor/noexcept
  termination. Its failed attempt and profiles remain separate and receive no
  coverage credit. The admitted allocation case decodes the real reference
  without injection, then injects only during the unchanged original `addNode`
  and `postProcess` path. A normal execution of this path must equal public import
  exactly. Each fault has a fresh restored execution, and public import is checked
  again after the complete sweep. The census is bounded at 256 allocations.

## Coverage and negative controls

All five production translation units use the historical conversion flags,
including `-O0 -g0 -fno-inline --coverage -fprofile-update=atomic`. Only the fixture
uses `-fno-access-control`, for the two safe helper boundaries. Raw `.gcno`,
`.gcda`, and JSON gcov records are retained unchanged. No branch is excluded.

Two full-source negative controls alter the OBJ vertex stride and GLB triangle
count independently. Each is required to fail its designated public-layout
assertion. Mutant execution uses separate profile directories. Original profiles
must remain byte-identical before and after controls. Control source, binary,
command logs, observations and assertion failures are retained and hash-bound;
mutant coverage records are excluded from the positive artifact inventory.

The runner binds fixture hashes before compilation, retains snapshots, and
verifies those same hashes at the end. Every final build compiles fresh objects.
It also retains original source hashes/snapshots, compiler flags, compiler/gcov
identities, package versions, linked libraries, exact executed binaries, all
reference inputs and all observations. A run with `--skip-mutations` is explicitly
incomplete and cannot supply a passed evidence report.

Use GCC 14.2.0 and gcov JSON format 2 when comparing with the historical conversion
lane. Matching version strings alone are insufficient: independently compare
the original source function/line/branch graph records before merging branch
identities. `objparser.cpp` and `LocalesUtils.cpp` are supporting execution
evidence outside the frozen changed-source scope. Their coverage must not inflate
that scope's numerator.

## Run

```sh
python tests/flashforge/reference_conversion/run.py \
  --build-dir /absolute/fresh/evidence-directory \
  --corpus /absolute/Orca-Flashforge-Reference-Corpus \
  --compiler /absolute/gcc14/usr/bin/x86_64-linux-gnu-g++-14 \
  --gcov /absolute/gcc14/usr/bin/x86_64-linux-gnu-gcov-14 \
  --compiler-prefix /absolute/gcc14
```

The existing corpus downloader and verifier document acquisition and provenance.
`results.json` is the positive evidence entry point. Its metrics describe this
suite's emitted code. The unchanged common assessor and independent graph audit
determine any cumulative coverage gain. This suite grants no rebase eligibility.
