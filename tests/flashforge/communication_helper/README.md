# Original communication helper coverage

This suite compiles and instruments the unchanged `MultiComHelper.cpp` at the
frozen FlashForge commit. It links the original thread pool, scoped-token,
utility and event implementations, with genuine wx event delivery and
Boost.Log. Typed network callbacks and the application-manager constructor and
accessor are test collaborators; their bodies are not included in the measured
coverage.

```sh
python3 tests/flashforge/communication_helper/run.py \
  --deps-prefix /path/to/development-package-root \
  --build-dir build/flashforge-communication-helper \
  --coverage gcov --cxx g++ --gcov gcov
```

The fresh execution passes **184 cases and 1,654 assertions**, executes
**446/446** emitted physical lines and **38/38** GCC functions, and covers
**392/686** raw branches. All **29** independently inventoried explicit named
bodies have executing candidates: 28 match their exact symbols and the
constructor matches an ABI variant within its original source span. The GCC
function count also includes nine asynchronous lambdas.

The assertions cover:

- All 17 synchronous account, upload and AI job operations, including missing
  network interfaces, success, error, unauthorized and aborted results. Every
  returned field is checked, with distinct values that expose incorrect field
  mappings, and caller outputs retain their sentinels on error.
- All six asynchronous request methods, copied input lifetimes, request IDs,
  response codes and text, null responses, correct event types and receiver
  ownership. An accepted batch verifies IDs 0, 1 and 2; a rejected request
  consumes no ID. A failed argument capture consumes its original request ID,
  and retrying the same helper produces ID 1.
- User click counts and individual, asynchronous batch and synchronous batch
  tracking. Every common and event field is compared with its supplied value,
  including empty batches and missing-network paths.
- Real worker shutdown before fixture state is reused, exact response ownership,
  original RAII cleanup during output-allocation failure, and allocation failure
  while copying caller inputs for all ten asynchronous or batch capture paths.

Four independent semantic mutations are rejected by assertions: copying a
points field from the wrong source, sending an authentication token on the
system request, incrementing a request ID at the wrong point, and copying model
URLs from model types. Mutant builds are uninstrumented and cannot contribute
to the original profiles.

All **294** uncovered raw branch alternatives remain in the report, including
**233** marked as exception edges by GCC and 61 unmarked alternatives at
asynchronous capture, submission and event-allocation sites. No branch or
source exclusions are used. The suite does not establish every possible
allocation failure, arbitrary concurrent callers, token-refresh behavior or
other platform configurations. Error collaborators deliberately provide
defined ABI output values rather than uninitialized memory.

The independent inventory uses Clang to parse the original file with genuine
dependency and compiler-resource headers. Regenerate it with:

```sh
python3 tests/flashforge/communication_helper/inventory.py \
  --deps-prefix /path/to/development-package-root \
  --resource-dir /path/to/clang/resource-directory \
  --profile communication_helper
```

`evidence-summary.json` binds the fresh result to the original source, exact
fixture snapshot, source inventory, binary and raw profile hashes. This is
Linux component evidence. Full application instrumentation and rebase
eligibility remain false.
