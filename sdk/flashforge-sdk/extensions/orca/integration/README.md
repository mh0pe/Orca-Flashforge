# Actual Orca host qualification

`test_flashforge_orca_loader.cpp` runs inside upstream's existing `slic3rutils_tests` executable. It uses the real plugin metadata reader, installer, permission request, embedded CPython module, Python-to-C++ trampoline and agent registry. It also constructs the installed Rust native module and calls its offline API. A missing embedded interpreter or wheel fails the test; neither condition is skipped.

This is distinct from the Python unit tests, which use a host contract double, and the Python native loopback suite, which uses the actual Rust module with that contract double. None of these tests contacts a printer or vendor backend.

The fixture also sends saved-device preview/apply messages through the actual
Pages trampoline, receives the asynchronous host responses, and reloads a new
`PluginConfig` instance from the host's configuration file. It checks that a
preview makes no persistent change, explicit apply writes only the four metadata
fields, account and device credentials are discarded, selection stays unchanged,
and used or cancelled preview tokens cannot be applied. These are compiled host
test requirements; their presence in source is not an execution result.

The target revision is `40c05129f566f3aef354ef4f9a6b3761fc678365` (OrcaSlicer v2.5.3). In a checkout of that revision, include the opt-in hook after `add_executable` in `tests/slic3rutils/CMakeLists.txt`:

```cmake
include("${CMAKE_SOURCE_DIR}/sdk/flashforge-sdk/extensions/orca/integration/HostTests.cmake")
```

`FLASHFORGE_ORCA_HOST_TESTS` defaults to `OFF`, so normal upstream builds do not discover a test that needs an external wheel. Enable it only for the integration qualification. Linux and macOS build scripts accept `-- -DFLASHFORGE_ORCA_HOST_TESTS=ON`; Windows accepts `ORCA_SLICER_CMAKE_ARGS=-DFLASHFORGE_ORCA_HOST_TESTS=ON` or `--slicer-args`. An opted-in test requires its wheel and does not skip missing dependencies.

Build the normal upstream dependencies and `slic3rutils_tests` target with bundled Python enabled. Use a self-contained platform wheel built from this source and the matching native SDK wheel:

```sh
FLASHFORGE_ORCA_WHEEL=/absolute/path/flashforge_orca-0.1.0-cp312-abi3-manylinux_2_34_x86_64.whl \
  build/tests/slic3rutils/slic3rutils_tests '[FlashforgeOrcaHost]'
```

On Windows, set the same environment variable and run the `.exe` target. Select the matching native wheel for the runner. The fixture itself contains no platform-specific subprocess or console encoding assumptions.

The test approval callback is upstream's existing test seam for the dialog response. It does not modify production permission storage, disable the audit hook or grant full access. Production installation presents the normal permission requests to the user.

Record the exact upstream and SDK commits, wheel hash, actual test result and bundled interpreter version with the CI receipt. Merely compiling or providing this fixture is not proof that the wheel was loaded in Orca. Desktop GUI behavior and physical-printer qualification remain separate checks.

For CI, use the qualification runner instead of invoking only the fixture:

```sh
python sdk/flashforge-sdk/extensions/orca/integration/run_host_tests.py \
  --test-dir build/tests --wheels downloaded-native-artifact \
  --output qualification/actual-orca-host.json
```

The runner selects exactly one compatible `flashforge_orca` CPython 3.12 stable-ABI platform wheel, checks that it contains the native module and needs no registry dependencies, and sets the absolute wheel path for the real host. It verifies the fixture in CTest discovery, runs upstream's complete `scripts/run_unit_tests.sh` Release suite, and requires the fixture to pass in a fresh JUnit report. It records the checkout commit, wheel hash, executable hash, discovery and JUnit output. Missing, skipped, disabled, failed or stale fixture results fail qualification. The receipt is also written on failures. Use `--repository` when the checkout cannot be found from the working directory or script ancestors.
