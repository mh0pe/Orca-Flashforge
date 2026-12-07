# Original command coverage

This suite compiles the unchanged production `ComCommand.hpp` and
`ComCommand.cpp`. The driver instantiates all 69 independently inventoried
explicit header bodies. Typed network callbacks and actual-class manager/WAN
collaborators are uninstrumented. Original utility, event, wait and thread-pool
support is linked unchanged.

```sh
python3 tests/flashforge/commands/run.py \
  --deps-prefix /path/to/development-package-root \
  --build-dir build/flashforge-commands --coverage gcov --cxx g++ --gcov gcov
```

The reconstructed suite was freshly compiled and executed after the host reset.
Its current run passes **1,063 cases and 8,219 assertions**, executes **382/382**
emitted header lines, and covers **137/142** raw compiler branches. All **69**
explicit source bodies have executing GCC candidates: 41 exact symbols and 28
source-span ABI candidates. Source-span matches are not equivalence proofs.
The abstract base deleting-destructor ABI record remains unexecuted, while its
ordinary destructor body executes through real derived-object destruction.

Contracts cover copied input ownership, all command field mappings and error
routes, binary/empty thumbnails, list and video result ownership, cloud job
cleanup, cancellation, progress boundaries, real wx pending delivery, every
constructor's ordinary allocation failures, and explicit collaborator/event
exceptions. Four uninstrumented mutants are rejected: inclusive progress
threshold, the wrong leveling flag, the wrong video limit, and progress state
advanced before event delivery. Mutant executions cannot contribute original
coverage counts.

No branch is excluded. The five retained alternatives are two error-mapper
exception edges and three event-construction/cleanup alternatives. The real
mapper is not replaced to manufacture exceptions. This is a component profile
for Linux, not complete application instrumentation or permission to rebase.

`source-obligations.json` was regenerated from the original source with Clang
18.1.1 and genuine headers. `evidence-summary.json` binds the fresh source,
fixture, binary, inventory and raw profile hashes. The referenced fixture ZIP
captures the exact test source used by the run, independently of later edits.
Historical pre-reset results are not reused as current evidence.
