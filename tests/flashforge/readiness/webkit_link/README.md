# Direct WebKit dependency repair and native link proof

CI run **48197433139**, source `57f82d2cae27986e619e1264a6e7e6731ea906ae`,
completed source compilation and reached the final executable link at step
**598/598**. OSMesa was present. Linking then failed because `WebView.cpp.o`
directly references `webkit_web_view_run_javascript_finish`, while the link
command did not directly include its WebKit library. The linker reported
`libwebkit2gtk-4.1.so.0: DSO missing from command line`.

## Repair

Production commit `6eec7046f8c68867c07eb5b66be7421f16c23512` adds the direct
WebKit dependency through `PkgConfig::SLIC3R_WEBKIT`. It selects the ABI named
by the already selected wx link flags or the selected wx webview library's
`DT_NEEDED` metadata. It does not choose an arbitrary installed WebKit version
or inspect a different system wx SDK.

Known contradictory ABI evidence and an override that conflicts with known
evidence fail during configuration. An opaque SDK can specify its exact module
with `SLIC3R_WEBKIT_PKG_CONFIG=webkit2gtk-3.0`, `webkit2gtk-4.0`, or
`webkit2gtk-4.1`. The imported
target carries the matching JavaScriptCore dependency and required flags.
`WebView.cpp` itself has no direct JavaScriptCore call.

The existing plain `target_link_libraries` signature is preserved, allowing
the dependency to propagate through the static GUI library. Flatpak retains
its separate X11 requirement and uses the same WebKit discovery. The CMake
minimum remains 3.13.

The [historical ABI compatibility follow-up](compatibility_3_0/README.md)
adds module 3.0 to the original allowance based on primary WebKitGTK release
sources. It preserves the original 4.1 execution receipt below and records
a separate real 4.1 positive run against the corrected helper hash.

## Actual isolated execution

The probe copies the three Linux WebKit declarations verbatim from production
`WebView.cpp`, whose SHA-256 is
`e451d6e9f47da4471e9666e57b0930ed6290164a3a445e1eb3b4c6cdb096acba`.
It retains references to those functions and a real wx webview symbol inside
a static library, then links an executable against that library.

The actual SDK was GTK3, wxWidgets 3.2.4, and `webkit2gtk-4.1` version 2.52.6.

| Case | Observed result |
| --- | --- |
| Actual selected shared wx SDK, repaired helper | Configure, static archive, executable link, and pointer-only run all returned 0. |
| Same SDK and probe, direct WebKit dependency omitted | Compilation succeeded; final link failed with the same missing WebKit symbol and DSO diagnostic as the application. |
| Explicit 4.0 override against detected 4.1 SDK | Configure rejected the ABI mismatch. |
| Explicit matching 4.1 link metadata | Configure selected 4.1 successfully. |
| Conflicting 4.0 link metadata and detected 4.1 DSO | Configure rejected the contradictory SDK evidence. |
| Opaque metadata without an override | Configure rejected the unresolved ABI with an actionable message. |
| Opaque metadata with an explicit 4.1 override | Configure, link, and pointer-only run returned 0 using the same installed SDK. |

The pointer-only executable does not create a browser or call JavaScript.
The metadata cases are not claims of executing separate static or custom
SDKs. No native WebKit 4.0 SDK execution is claimed.

## Reproduce the primary pair

Run from the repository root on a GTK3 wx SDK with WebKit development packages:

```sh
cmake -S tests/flashforge/readiness/webkit_link -B /tmp/orca-webkit-positive \
  -DORCA_WEBKIT_MODULE="$PWD/cmake/modules/WxWebKit.cmake"
cmake --build /tmp/orca-webkit-positive
/tmp/orca-webkit-positive/webkit_link_probe

cmake -S tests/flashforge/readiness/webkit_link -B /tmp/orca-webkit-negative \
  -DRESTORE_MISSING_DIRECT_LINK=ON
cmake --build /tmp/orca-webkit-negative
```

The final negative command is expected to fail. It reproduces the original
missing direct dependency without modifying production files.

## Preserved evidence and limits

- `ci-artifact.zip` is the unchanged 15-member application CI artifact,
  independently verified against SHA-256
  `f21bb4d26baf92660b5749d13743ddcca2351867d9ef37c49fdf90511e7788e3`.
- `link-proof.tar.gz` preserves all 12 command receipts and raw logs, tool
  identities, exact positive/negative link rules, public source bundle,
  configure caches, and the actual successful small probe executable.
- `source-manifest.json` binds the executed helper, integration file,
  production declarations, and fixture sources to their exact bytes.
- `results.json` includes member hashes, integrity checks, commands,
  recorded return codes, source correspondence, and scope limitations.

This verifies the production dependency helper and the direct symbol-link
failure. It does not establish a successful full application link, browser
behavior, application startup, or original-source runtime coverage. The
isolated proof did not modify the shared application source or build tree.
