# Printer-port Choice overload compile proof

The one-line production repair is commit
`4ca5a0e3c41c09b6b6cad6cfebf5a14f75b6573c`. It explicitly constructs
`std::vector<std::string>` for the configured `printhost_port` value in
`src/slic3r/GUI/PhysicalPrinterDialog.cpp`.

The two existing `Choice::set_values` overloads are not behavior-equivalent.
The vector overload adds an empty selectable item before the supplied strings;
the `wxArrayString` overload does not. The explicit vector retains the string
configuration path and its empty-item behavior. The two other calls in this
dialog already pass declared `wxArrayString` variables. A multiline search of
the C/C++ sources under `src` found no other bare-braced `set_values` call.

## Actual translation-unit compilation

Full application CI run `48184827779`, job `147896973125`, reported the
ambiguous call at line 377 after reaching compilation step 428/598. This
separate check copied the actual original and repaired translation unit into
`/content/orca-choice-overload-20261208`, then used the application's generated
compiler command and GUI precompiled header. It changed the source, object and
dependency output paths and added the original GUI directory as a quoted-include
search path to preserve relative include resolution after relocation.

| Input | SHA-256 | Result |
| --- | --- | --- |
| Original translation unit | `1537c42f43e0159ef8a48101ff21fe4be741739226a7dead4f9a1043ed4f6987` | Exit 1; exact ambiguous-overload diagnostic |
| Repaired translation unit | `137c4f32e6724ef3805b29fba2fcd48095cca3c884464bdf5235a48732e1919e` | Exit 0; object produced |

The compiler was Ubuntu GCC 13.3.0 (`13.3.0-6ubuntu2~24.04.1`), with wxWidgets
3.2.4. The runtime checkout reported commit
`17bc6de1c7eb621c27383e53bf43d31682b6f1e7`; it was the configured application
working tree, not a claim that every runtime file matched that clean commit.
The receipt records the complete compiler argument lists, exact translation-unit
hashes, and metadata for the selected shared headers, generated compilation
database and precompiled-header inputs. The original source bytes and selected
shared input size/mtime metadata were unchanged throughout this check. All
compiler outputs were isolated from the running application's source/build
directories.

The repaired object is 9,163,352 bytes with SHA-256
`33ceaa166cb3be24a789ae9f1af7b2bc255723798e88cbc479b2620c40a98f66`.
The binary remains in the runtime evidence directory and is not committed.

## Retained interruption and final result

The original compile completed with exit 1 after 301.288 seconds while the
low-priority compiler competed with the application build. The first repaired
attempt left an empty log and no captured result. Two Colab MCP request
timeouts and a subsequent existing-directory guard prevented treating that
attempt as successful or launching a duplicate paired run. The exact
interruption cause is not inferred.

After confirming that no compiler process remained and the build owner freed
the CPU, only the repaired translation unit was compiled again. It completed
with exit 0 in 58.632 seconds. The final compiler invocation used process-group
timeout cleanup and did not time out. The dedicated session was closed after
collecting its completed result.

- `results.json` retains the final paired original/repaired evidence and exact
  commands, versions and hashes.
- `attempt1.json` retains the incomplete attempt and its limitations.
- `original.log` contains the actual original compiler diagnostic and existing
  unrelated warnings.
- `repaired-retry.log` contains the final compiler output, with the same
  unrelated warnings and no compilation errors.

This is compilation evidence for one actual production translation unit. It
does not claim GUI execution, linking, complete application-build success,
original-source execution coverage, or completion of the upstream rebase.
Frozen coverage reports are unchanged.
