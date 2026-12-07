# Original native utility characterization

This recovered suite compiles the actual frozen sources and real Boost and
wxWidgets dependencies. It has been rerun after the workspace reset; previous
execution records are not treated as current evidence.

The two executables exercise:

- `ComThreadPool.cpp`: FIFO work, bounded concurrency, active-work waiting,
  pending-work clearing, worker reuse and expiry, shutdown, and zero capacity.
- `WaitEvent.cpp`: false/true states, repeated updates, an actual timeout, and
  a real condition-variable notification.
- `ComCommandQue.cpp`: stable ascending priorities, duplicate promotion,
  retained object identity, lookup/pop/clear, actual producer wakeup, and
  shared ownership. `get()` is tested while the queue is otherwise quiescent
  because the original method does not lock.
- The base of `ComCommand.hpp`: distinct IDs for sequentially constructed commands, dynamic-type duplication,
  virtual destruction, and the actual `std::bad_typeid` null-argument path.
- `FreeInDestructor.h`: copied pointer/extra arguments, null callback arguments,
  exact cleanup, and stack unwinding.
- `Singleton.hpp`: concurrent construction identity. The test frees its fixture
  instance after all calls finish; it does not claim a production cleanup API.
- `ScopedWanDevToken`: copied string values and correct shared-lock transfer
  through move construction, move assignment, and explicit unlock.
- `MultiComEvent.hpp/.cpp`: every explicit event constructor/clone body,
  distinct event types, IDs, errors, progress, borrowed pointers, independent
  strings/maps, and moved binary thumbnail storage.

The wait observer marks entry and forwards the exact original pthread
condition variable, mutex, and absolute deadline. It never manufactures a
wakeup or timeout. Thread tests use actual workers with bounded handshakes.
They do not establish correctness for every scheduling interleaving or general
data-race freedom.

```sh
python3 tests/flashforge/native/run.py --deps-prefix /path/to/dependency-root
```

The recovered GCC run passed 26 cases and 179 assertions. The emitted source
records contain 307/307 physical line locations, 147/264 raw branches, and
74/75 emitted functions. Unexecuted compiler exception/unwind alternatives
remain in the denominator. The abstract-base deleting destructor is not
executed. This is not complete branch or function coverage.

In particular, the measured `ComCommand.hpp` scope is its base class. Other
command bodies are the responsibility of the separate commands suite; absent
header emission is not coverage. `source-obligations.json` lists this lane's
70 explicit body definitions, with source hashes and lexical source ranges.
It is a declared scope inventory, not a global inventory or equivalence proof.

Four source mutants independently check priority ordering, wait results,
singleton identity, and event codes. Each variant compiles all relevant
translation units against one consistent altered header tree, without
instrumentation, and must fail a semantic assertion. Original compiler
profile hashes are checked afterward.

Fresh command logs, binaries, raw compiler records and `results.json` are in
`build/flashforge-native`. The result includes production and fixture hashes.
There are no production-source changes and no cross-platform coverage claim.
