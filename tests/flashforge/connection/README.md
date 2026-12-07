# Original connection worker coverage

The suite uses original `ComConnection.cpp`, `ComCommandQue.cpp`, commands,
scoped WAN token implementation, wait primitive and real Boost worker threads.
The typed command fixtures supply external network/application boundaries.
The virtual `QueueEvent` recipient owns and immediately consumes transferred
payloads. This recipient is a public event boundary, not a replacement target
method or fabricated class lifetime.

```sh
python3 tests/flashforge/connection/run.py \
  --deps-prefix /path/to/development-package-root \
  --build-dir build/flashforge-connection --coverage gcov --cxx g++ --gcov gcov
```

The fresh post-reset execution passes **54 cases and 1,030 assertions**.

| Target | Emitted lines | Raw branches | Executing explicit body candidates |
| --- | ---: | ---: | ---: |
| `ComConnection.cpp` | 175 / 175 | 167 / 272 | 11 / 11 |
| `ComConnection.hpp` | 11 / 11 | 0 / 0 | 7 / 7 |
| `ComCommandQue.cpp` | 44 / 49 | 38 / 56 | 5 / 6 |

Tests cover copied connection context, allocation failures, real startup and
shutdown, LAN failure, WAN retries, unauthorized/cancelled startup, sixth-error
policy and resets, queue duplicate priority, every completion event route,
payload ownership, queued/active cancellation and the real three-second polling
interval. Three semantic mutants are rejected: early fifth-error termination,
wrong ready-event connection identity and ineffective send cancellation.

The source inventory contains all 24 explicit bodies. All have emitted
candidates; queue `clear()` is not executed by this integration suite. No raw
branch is excluded. The connection implementation retains 105 uncovered
alternatives, including 60 exception edges. Other queue-only alternatives also
remain visible. These counts do not establish whole-application completeness.

The tests characterize an existing defect: after successful LAN product
retrieval, failed detail retrieval leaves that product unowned. The test
observes the outstanding allocation and explicitly reclaims it afterward.
Production source is unchanged.

`evidence-summary.json` refers to the fresh raw result, exact fixture snapshot,
source-body inventory, binary and profiles by SHA-256. This profile does not
claim asynchronous wx dispatch, other platforms or arbitrary worker schedules,
and it does not make the rebase eligible.
