# Original WAN connection coverage

Only the unchanged `ComWanConn.cpp` is instrumented. The original thread pool,
wait primitive, scoped token, utility and event code is linked unchanged, with
typed network/application-manager collaborators. Atomic GCC counters support
the actual concurrent worker callbacks. Callback events use genuine wx queuing
and delivery, including explicit receiver ownership of payloads.

```sh
python3 tests/flashforge/wan_connection/run.py \
  --deps-prefix /path/to/development-package-root \
  --build-dir build/flashforge-wan-connection --coverage gcov --cxx g++ --gcov gcov
```

The fresh post-reset execution passes **37 cases and 545 assertions**, executes
**285/286** emitted lines and **34/34** GCC functions, and covers **220/338** raw
branches. All **30** independently inventoried named bodies have executing
candidates; the GCC count also includes four asynchronous lambdas. One
constructor match uses its source span across ABI constructor records.

Contracts cover creation and all direct control messages, per-device cloud job
payloads, failed-index merging, result cleanup during insertion failure, copied
asynchronous inputs, subscription retries and exhaustion, empty-topic behavior,
real wx callbacks, and shutdown while five callbacks remain active. Four
semantic mutants are rejected: wrong temperature message type, every device
using the first identifier, wrong login QoS and only two subscription attempts.

All 118 uncovered raw alternatives remain visible, including 111 marked as
exception edges. The single uncovered executable line is the `return 1` after
`updateCallback` checks `clientId`, having already assigned through `*clientId`.
The test characterizes null `allocString` output being reported as success.
It does not pass an invalid output parameter to manufacture coverage through
undefined behavior. Production source remains unchanged.

Disconnected asynchronous calls receive a brief scheduling opportunity because
the public API has no disconnected drain. Raw profiles establish what ran in
this execution, not completeness across possible schedules. The actual pool
destructor joins worker lifetimes before state is inspected or reused.

`evidence-summary.json` binds the fresh result to exact source, fixture snapshot,
inventory, binary and raw profile hashes. This is Linux component evidence,
not full application instrumentation or rebase eligibility.
