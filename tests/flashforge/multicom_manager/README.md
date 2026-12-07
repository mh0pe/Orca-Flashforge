# Native MultiComMgr integration profile

This suite executes the complete unchanged `MultiComMgr.cpp` at production pin
`c45cc8216c184574c36873314ae7caea67c7a1ad`. It links fourteen original communication
translation units, including the actual dynamic network loader, connection and
queue implementations, token manager, WAN workers, event definitions, thread
pool and wait primitive. The manager compiles with the original application PCH
and genuine `GUI_App.hpp` and `MainFrame.hpp`; no target body, GUI application
declaration or manager method is replaced.

The external proprietary network library is the explicit simulation boundary.
The fixture builds a shared library from the actual C ABI declarations, exports
every required loader symbol and supplies deterministic LAN payloads and selected
failure responses. Any unplanned external call aborts. Allocated products,
details and G-code lists have independently synchronized ownership ledgers.
There is no connection to a printer or public network service.

## Required native behavior

The runner requires sixteen named cases. Assertions cover the invalid-device
sentinel, public uninitialized guards, ownership of rejected commands, missing
and failing library rollback, log settings and user-agent propagation, duplicate
initialization, two actual LAN workers, ready-device identity and order, detail
and G-code-list replacement, accepted command destruction, abort-ID policy,
unauthorized and exhausted WAN-profile retries, independent device removal,
joined worker shutdown, debug-marker policy and idle send cancellation.

The event observations use genuine wx queued dispatch. Each explicit detail or
G-code-list request is matched to its actual device ID and command ID. An
unrelated automatic poll cannot satisfy those request-specific observations.
The native event-loop wait is bounded. A framework assertion, missing event,
timeout or unexpected proprietary ABI call cannot count as a semantic pass.

Eight separate uninstrumented source mutants must fail at their exact designated
assertions and expected completed-case prefixes. They cover invalid-ID validity,
rejected-command ownership, duplicate initialization, device-ID assignment,
ready-list identity, G-code-list destination, unauthorized retry and shutdown
reset. Each mutation changes one unique source fragment. The runner records
actual commands, exits, logs, binaries, positive profiles and source hashes.
The ordinary aggregate assessor recognizes its generic mutation status; the
additional exact mutation review must remain a separate explicit receipt.

## Running

Run in a complete checkout with the existing wxGTK, Boost, OpenSSL, TBB and
application header dependencies installed. The output directory must be absent.

```sh
xvfb-run -a -s '-screen 0 1280x1024x24' \
  python3 tests/flashforge/multicom_manager/run.py \
  --build-dir /content/owned-manager-job/native
```

The runner copies the existing retained genuine generated version header into
the owned output directory. The manager uses the actual application PCH; the
other original communication units use the genuine prerequisite header context
already used by the command and worker suites. `--skip-mutations` is diagnostic
only and explicitly prevents `verification_complete` from becoming true.

## Scope and retained gaps

Only the manager translation unit is instrumented. Its complete original GCC
records retain every emitted line, function, zero-count branch and exception
alternative. Function sections and linker garbage collection are explicit.
The header's empty GCC source record is not evidence of measured executable
code. This profile does not narrow the full-fork source denominator.

Successful WAN login and MQTT behavior, WAN device-list reconciliation, timers
and delayed updates, active WAN sends, all event interleavings, allocation
failures, integer boundaries and Windows/macOS configurations remain separate
obligations. The ownership checks cover the supplied valid payload lifetimes,
not malformed, foreign or dangling pointers. Passing selected cases does not
establish complete application coverage or permit the upstream rebase.

The initial exploratory build was stopped before native execution after review
found a request-observation ambiguity. Its artifacts remain separate. Only the
successor with command-specific observations can become accepted evidence.
