# Original DeviceData characterization

This suite executes the complete, unchanged `src/slic3r/GUI/FlashForge/DeviceData.cpp` and the actual `DeviceData.hpp` from fork commit `c45cc8216c184574c36873314ae7caea67c7a1ad`. It measures device state and operator behavior before an upstream rebase. Production sources, headers, private access controls and ownership rules are unchanged.

## Execution and boundaries

The target translation unit is compiled directly from its original path, with GCC coverage and no dead-section removal. Its local `MultiComMgr.hpp` include is the real original header, with the actual class layout. No FlashForge header or function body is copied into an implementation surrogate.

The include overlay contains exactly three external GUI boundary headers: `slic3r/GUI/GUI_App.hpp`, `ConnectPrinter.hpp` and `MainFrame.hpp`. The adapters supply a recording in-memory AppConfig, a controlled dialog result, monitor navigation observers, and a log sink. The real GUI, persistent configuration files, dialog widgets and application startup are outside this component profile.

`MultiComMgr` keeps its actual declaration and wx base class. Only its constructor and the target's network-facing `addLanDev`, `removeLanDev`, `unbindWanDev` and `devData` calls are supplied as explicit link-time collaborators. `MultiComUtils::getLanDevList` supplies controlled scan responses. The manager's constructor starts no workers and initializes no network interface. No printer, account, Colab or other runtime network operation occurs.

Real wxWidgets implements the console application, event binding, handler lifetime tracking, synchronous connection-event dispatch and pending notification dispatch. The original target event `Clone` methods run. A virtual-destruction scenario checks that deleting the operator clears pending notifications and disconnects its event bindings. Original `MultiComEvent.cpp`, `WaitEvent.cpp`, `ComThreadPool.cpp` and `FlashNetworkIntfc.cpp` are linked as uninstrumented support. Their coverage is not claimed by this suite.

`prelude.hpp` supplies standard and wx string includes normally provided transitively by application headers. It does not define target methods, change access control or replace allocation. Standard allocation, real clocks and real wx event storage remain in use.

## Behavioral checks

Seventeen named scenarios check constructor defaults; deep LAN/WAN data copies and refresh; product-id precedence; bind snapshots; exact printing status strings; active/online transitions; cached and persisted access codes; original event clone fields; local configuration deduplication; scan filtering, reuse and duplicates; selection connection ids and failures; device renames and persistence arguments; WAN ready/update/unbind/exit; LAN ready and rejected access; dialog cancellation/acceptance; local/cloud list and event precedence; retained objects; and destruction with pending events.

Assertions intentionally describe the existing source, including these surprising behaviors:

- A LAN-ready event without an earlier selection inserts `COM_CONNECT_WAN` into the LAN connection map. With no matching WAN object, a subsequent exit leaves that local device online. A prior selection instead retains its LAN mode and connection id because the later insertion uses `emplace`.
- Both target `Clone` methods reconstruct an event from their own fields and drop wx base metadata, including `EventObject`. Queued notifications therefore have a null event object even though the source sets one before posting.
- An empty access code becomes a single-space cached sentinel and leaves any persisted value intact. Selection treats the sentinel as nonempty. A local entry without persisted access can mask an eligible scan entry in `get_selected_machine`.
- `get_selected_machine` prefers an existing WAN object even when it is offline. `get_my_machine_list` instead returns the local object for an offline WAN object marked `DT_BOTH`.
- `set_selected_machine` returns true when a device is missing and when `addLanDev` returns the invalid id. A supplied scan response is processed even if the scan collaborator returns an error.

`reset_update_time` executes the real clock but has no public timestamp observer. Its stored value has execution evidence only. These findings are characterization, not recommendations to preserve defects indefinitely.

## Run through the Colab CLI

The local positive execution passed all seventeen scenarios, but the third mutation compilation was killed by the host. The complete mutation sequence therefore has no passing local result. The next complete run is prepared for the official Colab CLI, operated by the parent task. This suite performs no authentication or runtime allocation itself.

On an Ubuntu Colab CPU runtime, use an existing repository checkout whose production sources match the pinned fork commit. The upload package contains only test inputs and helpers, with an exact input manifest; it does not replace production source. The development packages needed for this component are:

```sh
apt-get install -y --no-install-recommends python3 git g++ binutils \
  libwxgtk3.2-dev libboost-thread-dev libboost-chrono-dev
```

The active core runtime already installs these dependency families. From its repository root, after validating and extracting the frozen input package, the exact execution command is:

```sh
python3 tests/flashforge/device_data/run.py \
  --cxx g++ --gcov gcov --build-dir build/colab-device-data
```

Omitting `--deps-prefix` uses the runtime's real `wx-config` and system libraries. All paths are resolved from the uploaded runner's repository location; the command has no host-specific include, library or compiler path. The output retains the source/fixture snapshots, compiled binaries and objects, coverage notes/counters, raw GCC JSON, original/mutant logs and final `results.json`. The operator must collect and validate this complete output before releasing the runtime. A compile failure, skipped mutation or missing output is not a completed suite.

## Inventory generation and local diagnostic command

From the repository root, regenerate the independent explicit-body inventory using the installed Python/libclang environment:

```sh
/workspace/scratch/2643395b34b0/coverage-env/bin/python tests/flashforge/device_data/inventory.py \
  --deps-prefix /workspace/scratch/2643395b34b0/apt-local/root \
  --resource-dir /workspace/scratch/2643395b34b0/apt-local/root/usr/lib/llvm-18/lib/clang/18
```

The earlier local diagnostic command used the workspace's actual dependency prefix:

```sh
python tests/flashforge/device_data/run.py \
  --deps-prefix /workspace/scratch/2643395b34b0/apt-local/root
```

The default output is `build/device-data-characterization`. No local retry was launched after the compiler kill. Compilation is sequential. The prepared portable runner uses GCC garbage-collection thresholds `ggc-min-expand=10` and `ggc-min-heapsize=16384` to reduce peak compiler memory. They change compiler memory scheduling and do not change the AST inventory's preprocessing configuration. The earlier failed attempt is retained in `attempts/initial-compiler-killed.zip` and grants no mutation credit. `--build-dir`, `--cxx` and `--gcov` can select compatible GCC tools/paths. `--skip-mutations` is available only for development and marks `verification_complete` false.

## Evidence and denominator limits

`source-obligations.json` independently inventories 68 explicit bodies in the original `.cpp` and 11 in the original header for this Linux/C++17 configuration. The inventory uses actual preprocessing with the documented GUI adapters. It does not infer bodies from emitted coverage records, claim inactive platform branches, or grant uninstantiated header bodies coverage credit. A source-span constructor/destructor match is labeled separately from an exact symbol match.

`results.json` binds original sources and dependencies, fixture files, compile/link commands, source inventory, binary, test output, all `.gcno`/`.gcda` files and raw gzip gcov JSON. Original source and fixture snapshots accompany the report. These artifacts, including every executed mutant binary and object, remain mandatory retained payloads.

The separate `external_environment_dependencies` section records the absolute path, SHA-256, byte length and role of compiler/gcov executables, compiler backend, static coverage runtime, loaded shared libraries and third-party headers exposed as compiler dependencies. Each explicitly declares `artifact_retained:false` and `coverage_credit:false`. These identities support comparison with a later environment; they do not establish a hermetic reconstruction. System headers omitted by `-MMD`, the operating system and the complete SDK are not preserved. Reproduction requires compatible dependencies and a new verified execution.

The test translation unit is instrumented so inline methods from the original header receive their actual counters. Only exact original target paths receive target credit. Raw branch records from both instrumented objects are retained, including separate inline/ODR emissions and exception paths. No branch exclusions or denominator reductions are applied.

The public workflow inserts nonnull objects into its private maps. The null scan-entry paths at original `.cpp` lines 717 and 776 remain uncovered; this fixture does not fabricate invalid private state to hit them. Raw branch gaps also include allocation/exception paths and guarded ownership states. Executing every explicit body or every emitted header line does not establish 100% branch coverage, complete application coverage or readiness to rebase.

Six separate, uninstrumented whole-source mutants alter `PREPARE` recognition, offline active-state reset, offline-cloud/local list preference, the original LAN-ready mode entry, bound-cloud scan filtering and offline-WAN notification preference. Each must compile, exit with an assertion failure and match its specific expected assertion. The copies, binaries, complete outputs and hashes are retained. Original counter and gcov JSON hashes are checked again after all mutation runs to prevent contamination.
