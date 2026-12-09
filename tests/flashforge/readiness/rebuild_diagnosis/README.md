# Read-only diagnosis of the run 6 application rebuild

**The broad rebuild is explained by the generated build-time header.**
`src/libslic3r/CMakeLists.txt` unconditionally computes `SLIC3R_BUILD_TIME`
with `string(TIMESTAMP)` and configures `libslic3r_version.h`. The OSMesa
configure refreshed that header at `2026-12-09T00:25:36.583282Z`, with
`SLIC3R_BUILD_TIME` equal to `20261209-002536`.

## Evidence chain

1. Run 6 `compile_commands.json` is byte-identical to the preserved run 3
   file: 629 entries, SHA-256
   `1c46e72dc527472298b783ce2760906f0ca2192cf8489890540308dac1270b6e`.
   Compiler-command drift does not explain this rebuild.
2. The recorded Ninja dependencies include the generated header in both
   main precompiled headers, all four CGAL source targets, `libnest2d`, and
   the application entry point.
3. The retained Ninja log contains old and rebuilt records for both PCHs,
   `IntersectionPoints.cpp.o`, and `libnest2d.cpp.o`. Each pair has the same
   command hash. The generated header's timestamp lies between each old
   output and its rebuilt output.
4. The generated build graph has 191 object edges depending on the core
   PCH and 332 on the GUI PCH. Refreshing both PCHs therefore explains a
   broad object rebuild.

The 540 scheduled targets also include unfinished work from earlier interrupted
builds. This report does not label all 540 targets as previously completed or
redundant. The 32 direct header consumers observed in the dependency snapshot
are not a whole-application coverage denominator.

## Scheduling observation

Two owned compiler workers were active at approximately 93% CPU each on a
two-CPU runtime. About 9.1 GB of memory was available. No competing compiler
or memory pressure was visible in that snapshot. The last recorded progress
was `38/540`, compiling `ExtrusionSimulator.cpp.o`. These observations were
taken while the build continued; they do not establish its eventual outcome.

## Provenance and scope

`results.json` binds the observations to run 6, its base commit and source
overlay receipt, the exact CMake source hash, generated-header hash, and
retained old/new Ninja records. `source-cmake-excerpt.txt` preserves the
relevant original source lines. `raw-monitor-observations.json.gz` preserves
the four monitor execution receipts and their raw dependency, header, log,
and process excerpts. The core CMake source SHA-256 is
`f5f579ff0abb8a3209d407284a017bf5ebe14d6db2c0a6bc3dea66d3dd635a74`.

The monitor used its own kernel, which was closed afterward. It did not invoke
Ninja or CMake, signal a build process, or change source files, build files,
flags, or modification times. This evidence-only record makes no change or
proposal concerning build-time semantics and adds no execution coverage.
