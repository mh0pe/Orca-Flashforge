# Recovered original WAN worker coverage

The C++ fixture was recovered from complete retained creation/update patches
after scratch-workspace loss. Its runner was adapted to the restored shared
helper interface. Previous binaries and compiler profiles were lost; all results
below come from a new compilation and run against frozen commit
`c45cc8216c184574c36873314ae7caea67c7a1ad`.

## Fresh result

The recovered suite passes **36 cases and 521 assertions**. Four uninstrumented
semantic mutants fail their intended assertions, and the original artifact
hashes remain unchanged afterward.

| Complete original translation unit | Executable lines | Raw branch outcomes | Function entries |
| --- | ---: | ---: | ---: |
| WanDevMaintainThd.cpp | 129/129 | 120/174 | 12/12 |
| WanDevSendGcodeThd.cpp | 176/176 | 136/217 | 10/10 |

```sh
python tests/flashforge/wan_workers/run.py \
  --deps-prefix /path/to/extracted/dependencies \
  --build-dir build/token-workers-recovered
```

The Linux GCC runner needs real wxWidgets 3.2, Boost thread/chrono/filesystem/log,
and OpenSSL development packages. It checks frozen source, rebuilds the entire
target units, deletes old profiles, and keeps all raw coverage without exclusions.

The maintainer retains 44 missing GCC throw edges, nine other event-allocation
alternatives, and the failed real token-refresh condition. The sender retains
75 throw edges and six other event-allocation alternatives. These outcomes
remain uncovered in the report. Whole-source/rebase eligibility stays false.

## Execution and assertions

Original worker constructors, loops, and lifetimes run with real Boost threads,
shared locks, wx event dispatch, filesystem operations, and OpenSSL hashing.
Original `MultiComUtils`, `WanDevTokenMgr`, `MultiComEvent`, `WaitEvent`, and
`ComThreadPool` support units are linked uninstrumented. Their coverage is not
claimed by this suite.

Explicit local collaborators instantiate the actual SDK/manager/connection
classes, return typed owned responses, and record requests without contacting a
service. Counters verify result ownership and release. A pthread observer
forwards real wait pointers/deadlines; tests observe a genuine five-second idle
timeout and real one-/three-second retry delays. A single MD5 initialization
failure is injected at the external crypto boundary; normal hashes use OpenSSL.

Explicit-instantiation member access calls original private hash/error and
already-exited update helpers and observes exit/readiness for deterministic
coordination. Class definitions, access specifiers, layouts, and production
branch conditions are unchanged.

Maintenance cases cover relogin priority, concurrent header snapshots, deferred
updates, renewed tokens, repeated unauthorized responses, error/retry policy,
cancellation at three request stages, in-flight exits, stopped/exited guards,
and idle timeout behavior. Send cases cover busy rejection, abort, progress
boundaries, flags and materials, metadata, file size and MD5, serial/topic/job
routing, reordered results, malformed count/identifiers, all declared error
codes plus unknown values, connection failures, and batches within 65 devices.
They also cover empty submissions, repeated requests, in-flight exit, missing
file hashing, crypto failure, and 4096/4097-byte hash boundaries.

Mutations change an app header, make the progress threshold inclusive, skip a
device between batches, and source a leveling flag from the wrong field. A
crash, compile error, or arbitrary nonzero result cannot count as a rejection.

## Existing behavior and limits

* `stop()` clears pending flags but permits an in-flight maintenance update to
  publish its result. `exit()` suppresses it and releases its list.
* Abort relies on a later upload callback. Without that callback, an SDK success
  still starts cloud jobs. This is an explicit characterization.
* The abort field is a plain shared integer. Fixture barriers establish ordering
  for tested calls but do not prove general race freedom.
* Upload cleanup uses a pointer not initialized before the SDK call. Fixture
  failure replies write null; untouched failure output is not claimed safe.
* Parallel device/serial/topic arrays lack length validation. Fixtures use valid
  matching lengths and do not exercise undefined indexing.
* Request-header scalar fields require initialization before scheduling work.
* Real token-refresh failure leaves scalars uninitialized before event copying.
  That path and unsafe concurrent token copying remain outside defined tests.

`evidence-summary.json` is copied from the new
`build/token-workers-recovered/results.json`. Raw compiler profiles, complete
GCC JSON, logs, compiler commands, binary, and mutation logs remain in that build
directory. No old pre-reset result files were used.
