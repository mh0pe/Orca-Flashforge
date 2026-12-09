# Complete Linux application build at `001be497`

The complete `Orca-Flashforge` application target compiled and linked successfully in [GitHub Actions run 48207190150](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48207190150), job `147973950724`, attempt 1. The result is bound to commit `001be49796345b46d343b160727670b708b9d768`, tree `412791bbf7b8822d942bfbc317acbb665dfc1fd5`.

## Executed result

The retained build log ends with `[598/598] Linking CXX executable "src/Flash Studio"` and contains no Ninja `FAILED:` markers. The official job reports successful configure, compile/link, executable/dependency verification, source-state recording, and evidence upload. Compilation and linking took 2,584 seconds, from 01:44:38 to 02:27:42 UTC on 9 December 2026.

The workflow checked that `application-build/src/Flash Studio` was executable and was not a symlink. It computed the executable digest, recorded its ELF format, ran `ldd`, rejected any `not found` result, and required `git diff --exit-code` to succeed. Those checks passed. The subsequent artifact inspection did not launch the application.

| Identity | Value |
| --- | --- |
| Official artifact | `16239979392`, `flashforge-system-build-001be49796345b46d343b160727670b708b9d768` |
| Official ZIP bytes | 151,060,279 |
| Official ZIP SHA-256 | `46c1adeb56766e573f62c68f5b08df491eca598a7fd585873ea4ba981719419c` |
| Executable bytes | 602,475,424 |
| Executable SHA-256 | `4746a74997f25d21ea476d56e5d244135d88fdd0bed6f065ac7f526b9f369eac` |
| Executable format | Linux x86-64 ELF PIE, dynamically linked, with debug information, not stripped |

The downloaded ZIP matches both the official digest and byte count. All 23 member CRCs passed; each member was hashed through a bounded stream. The executable member digest equals the digest computed by the workflow.

## Dependency and source checks

The actual final link command contains the discovered `/usr/lib/x86_64-linux-gnu/libOSMesa.so`, `libwebkit2gtk-4.1.so`, and `libjavascriptcoregtk-4.1.so` paths. `readelf` independently confirms WebKit 4.1 in the executable's direct dependencies. The recorded runner `ldd` output resolves 221 named libraries through `=>` mappings and records the resolved `/lib64/ld-linux-x86-64.so.2` interpreter separately. It also contains the virtual vDSO entry. All 58 `DT_NEEDED` names have a corresponding resolved entry; no library is reported missing. JavaScriptCore 4.1 is present in the recorded dependency resolution.

The first post-download audit counted only `=>` lines and therefore rejected the already-resolved interpreter entry. The corrected audit accepts the explicit absolute interpreter path as well. The initial assertion and final successful audit receipts are retained. This was an audit-format correction; neither the executable nor the CI logs changed.

Both the post-build tracked diff and binary patch are empty. Before the build, only `application-results/` was untracked. After the build, `application-build/` and `application-results/` were untracked. The receipt distinguishes these generated directories from tracked-source modifications.

## Build configuration

The job used Ubuntu 24.04, GCC/G++ 13.3.0, CMake 3.31.10, Ninja, wxWidgets 3.2.4.0, GTK 3, and distribution dependencies. It configured Debug with `-O0 -g1`, `SLIC3R_STATIC=OFF`, `SLIC3R_PCH=ON`, and `SLIC3R_BUILD_TESTS=ON`, then built only the application target with three parallel workers. Enabling test configuration does not mean this job executed tests. Exact selected package versions and cache settings are in `results.json`; the full package inventory and CMake cache are retained in the raw evidence.

## Retained evidence and limits

- `results.json` records the source, official job outcomes, executable identity, dependencies, environment, and scope.
- `source-identity.json` hashes the pinned workflow and relevant production/CMake files directly from the immutable Git tree.
- `official-metadata.json` retains the official run, job, step, and artifact identities.
- `artifact-member-manifest.json` gives the size and SHA-256 of every official artifact member, including the executable.
- `raw-evidence.tar.gz` retains all 22 non-executable artifact members, the complete workflow log ZIP, and the independent ELF inspection/audit records. `raw-evidence-manifest.json` hashes this compact archive.

The complete official ZIP, including the executable, is retained separately; the executable is not added to Git. The GitHub artifact advertises expiry on 8 January 2027, so the complete raw artifact also has a separate durable checkpoint.

This proves the complete Linux Debug application build and recorded dynamic dependency resolution for this exact source and dependency set. It does not establish application startup, a functioning WebKit page or JavaScript execution, release packaging, complete macOS/Windows application builds, backend delivery, or a physical print. Compilation and linking add no original-source runtime coverage credit.
