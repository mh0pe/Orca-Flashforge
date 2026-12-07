# Original FFDownloadTool coverage

This suite compiles the complete original `FFDownloadTool.cpp` unchanged from
FlashForge commit `c45cc8216c184574c36873314ae7caea67c7a1ad`. It was added after
workspace recovery and has fresh compiler evidence.

## Result and execution

The suite passes **13 cases and 230 assertions**. GCC reports **75/76 executable
lines, 42/84 raw branch outcomes, and 13/13 function entries**. All four separate
uninstrumented semantic mutants fail assertions. No source exclusions, extracted
method bodies, modified branch conditions, or section removal are used.

```sh
python tests/flashforge/download_tool/run.py \
  --deps-prefix /path/to/extracted/dependencies \
  --build-dir build/token-download-tool
```

The Linux runner needs GCC, wxWidgets 3.2, and Boost thread/chrono. It uses the
shared execution helpers and uninstrumented allocation injector from the other
FlashForge suites. The entire original `MultiComUtils`, `ComThreadPool`, and
`WaitEvent` support units are linked without instrumentation. Their coverage is
not claimed here.

Actual SDK and manager classes have explicit local collaborators. The SDK
boundary returns typed owned byte buffers or writes actual temporary disk files;
no network endpoint is contacted. Real standard threads, the original task pool,
wx event queues, Unicode paths, and file reads/writes execute. Memory results are
checked byte-for-byte, including embedded null and non-ASCII bytes, and their
allocations must be released.

## What is exercised

Tests check memory success, empty payloads, SDK errors, disk success/failure,
Unicode destination filenames, both timeout arguments, active and queued aborts,
repeated abort calls, completed task removal, waits with and without cancellation,
queued-task removal, destructor waiting, and zero worker capacity. Four producer
threads submit twenty downloads and assert unique consecutive identifiers,
independent completion records, exact payloads, and ownership cleanup.

Real main-thread allocation failures interrupt lambda capture before a task is
posted. The consumed identifier, absence of execution/event, and successful
subsequent request are checked. Allocation failures inside worker code or wx
event delivery are not injected.

The four mutations reverse memory success, alter a memory completion identifier,
invert the abort callback result, and retain a completed task's abort flag. Only
executable assertion failures count as rejections. Mutants have no compiler
instrumentation; original artifact hashes are checked afterward.

## Remaining source gaps and behavior

The only uncovered executable line is the task-identifier reset at line 76.
The counter starts at zero and uses signed `int` post-increment. Reaching the
negative sentinel through repeated positive increments requires signed overflow,
which is undefined before that guard can help. Tests do not force an artificial
negative internal state to claim this path.

The remaining raw outcomes include 29 GCC throw edges, twelve compiler
alternatives on lambda/event-construction lines, and that sentinel branch.
They remain visible without coverage exclusions.

Other original behavior is characterized explicitly:

* A queued task has no abort-map entry until it starts, so aborting it returns
  false while another task occupies the only worker.
* `wait(true)` drops queued tasks without sending completion events for them.
* A zero worker limit accepts tasks but executes none; a pending non-aborting
  wait returns only after the queue is cleared.
* A lambda-capture allocation failure consumes an ID before scheduling work.

`evidence-summary.json` is the fresh result from
`build/token-download-tool/results.json`. Raw `.gcda`, `.gcno`, GCC JSON,
compiler commands, logs, mutation evidence, and the binary remain in that build
directory. Whole-source rebase eligibility remains false.
