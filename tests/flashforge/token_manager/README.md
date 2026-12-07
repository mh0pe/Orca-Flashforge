# Reconstructed token manager coverage

This fixture was reconstructed after scratch-workspace loss from retained code
fragments and behavior descriptions. It is not claimed byte-identical to the
earlier fixture. The result below is from a new compilation and execution of the
unchanged original `WanDevTokenMgr.cpp` from commit
`c45cc8216c184574c36873314ae7caea67c7a1ad`.

## Fresh result

The recovered suite passes **25 cases and 179 assertions**. Original C++ coverage
is **41/41 executable lines, 27/34 raw branch outcomes, and 7/7 function entries**.
The emitted header subset covers **11/11 lines, 1/2 branches, and 3/3 emitted
methods**. Header emission is not a complete header-definition inventory.
There are no exclusions. All four separate semantic mutants fail assertions.

```sh
python tests/flashforge/token_manager/run.py \
  --deps-prefix /path/to/extracted/dependencies \
  --build-dir build/token-manager-recovered --coverage gcov
```

The Linux runner uses genuine wxWidgets and Boost thread/chrono dependencies.
The complete original manager is instrumented; original `WaitEvent.cpp` and
`MultiComEvent.cpp`, the fixture, and its collaborators are not. Mutation copies
are uninstrumented, and the original artifact hashes must remain unchanged.

## Tested behavior

Tests exercise initialization, binary/empty tokens, successful and defined
failure refresh results, queued event ownership, repeated refresh-token
forwarding, held shared guards, exception recovery, and actual `bad_alloc`
failures in scoped copying, thread creation, cache assignment, event creation,
and token reacquisition. They check partial cache changes and queued events that
remain visible after a later allocation failure.

Workers execute the exact 300-second boundary, expired and negative lifetimes,
a backward clock sample, a real three-second timeout, refresh during the final
exit wakeup iteration, and restart after joining. Controlled libc time samples
set expiry conditions. The timed-wait observer forwards unchanged pointers and
deadlines to the real pthread function.

The derived fixture only forwards `QueueEvent` to the real wx implementation
while pausing allocation injection inside the framework queue. Allocation
failure within wx itself is not claimed safe. Tests use real token guards,
shared mutexes, worker threads, and wx pending-event dispatch.

## Remaining limitations

The refresh double explicitly initializes every output member on errors. The
real helper can leave scalar output members uninitialized, after which the
original manager copies them into an event. That real failure path is not
represented as safe or covered by these initialized fixture replies.

The original scoped-token constructor copies a token before acquiring its
shared lock. The worker also reads lifetime metadata without the token mutex.
Fixtures avoid concurrent token copying/replacement and do not establish
general race freedom. Seven raw branch outcomes remain uncovered, including
three compiler `throw` edges; none is excluded to manufacture completeness.

`evidence-summary.json` is the fresh result copied from
`build/token-manager-recovered/results.json`. The build directory retains raw
profiles, GCC JSON, compiler commands, binary, and mutation logs. The suite keeps
`eligible_for_rebase: false`.
