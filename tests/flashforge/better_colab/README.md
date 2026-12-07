# Better Colab continuation

This continuation used the connected Better Colab account slot 01 for fresh
native and formal execution. The resulting accepted evidence is linked from
[the current status](../STATUS.md), [StaticBox](../static_box/COLAB_RESULTS.md),
[MultiComMgr](../multicom_manager/COLAB_RESULTS.md) and
[DeviceFilter](../device_filter/COLAB_RESULTS.md).

Production remains pinned to `c45cc8216c184574c36873314ae7caea67c7a1ad`.
The previous coverage work is preserved, and the strict assessor and inventory
are unchanged. The historical 25 reports were restored locally and revalidated;
they were not rerun or uploaded to the new runtime by this continuation.

## Reproduce a native run

Use an initialized CPU runtime with the actual dependency versions recorded in
the component's complete archive. Install the original source and the exact
fixture checkpoint, verify all source and input hashes, and use a new absent
output directory. Do not reuse profiles from a previous or failed run.

The captured command records are authoritative. The main entry points are:

```sh
xvfb-run -a python3 tests/flashforge/static_box/run.py \
  --job-work-root /absolute/job-root \
  --build-dir /absolute/job-root/new-static-box-run

xvfb-run -a python3 tests/flashforge/multicom_manager/run.py \
  --build-dir /absolute/new-manager-run

python3 tests/flashforge/device_filter/launch.py \
  --job-work-root /absolute/job-root \
  --build-dir /absolute/job-root/new-device-filter-run \
  --launcher-dir /absolute/job-root/new-device-launcher-run
```

The DeviceFilter launcher owns its display and window manager. Its admitted
environment requires Xvfb, Openbox and `xprop` from `x11-utils`; it checks the
real EWMH manager identity and preserves its process logs. StaticBox uses actual
native painting and Cairo references. The manager uses actual wx event dispatch
and Boost worker threads, with a simulator only at the external network ABI.

Run all controls. Skipping mutations, compiling a binary, observing a partial
case prefix or retaining only a console summary does not establish an accepted
suite. Preserve the result, all artifact bindings, complete source snapshots,
commands, binary, raw gcov notes and counters, images and negative-control logs.

## Reproduce DeviceFilter formal verification

Use the exact toolchain from `device_filter/contracts/TOOLCHAIN_PIN.json`:

- Lean 4.35.0, compiler commit `eb6cafb7290e8bd5f2937522d8d804f58f02bafc`.
- TurboLean commit `cf2b536909b0c2ef1ee006dcea66e55e3e287d3a`.
- Actual TurboLean executable SHA-256
  `09448f8b0733a90c5ce59971af2e44bff93d9854787af948b21705ed101dd9a5`.

TurboLean's pinned untrusted-project resolver requires a canonical compiler
installation under an exact toolchain directory. A compiler merely on `PATH`
does not satisfy that gate, and an external symlink canonicalizes outside it.
The accepted setup uses a real directory at
`ELAN_HOME/toolchains/leanprover--lean4---v4.35.0`. Its files are hardlinks to the
unchanged official installation, retaining the original distribution and tool
hashes. Neither the version check nor the canonical-path check was bypassed.

```sh
python3 tests/flashforge/device_filter/contracts/run.py \
  --positive-run /absolute/accepted-device-filter-run \
  --build-dir /absolute/new-formal-run \
  --turbo-lean /absolute/pinned-turbo-lean \
  --turbo-source /absolute/clean-pinned-turbo-source \
  --lean /absolute/canonical-toolchain/bin/lean \
  --lake /absolute/canonical-toolchain/bin/lake
```

Set `ELAN_HOME` and `PATH` to that actual installation before invoking the
runner. The accepted command and setup receipt are retained in the DeviceFilter
archive. The runner first verifies the exact positive native census and hashes,
then performs a fresh standard-kernel axiom audit, checks all eight named laws,
compares 21 native/model rows and requires both negative proof controls.

## Aggregate and review

The combined assessment was executed locally after downloading and checking the
new native exports. Its actual command and receipt are retained alongside
[continuation.json](continuation.json). The assessor resolves relocated evidence
through the existing hash-bound source and binary paths. No resolver change was
needed. All 28 native/Python reports and four completed formal reports validate;
the strict completion check exits **2**, because coverage remains incomplete.

An independent reviewer checked each new native positive run, exact mutation
deltas and failure sites, command and artifact hashes, original compiler
dependencies, image observations and raw counters. DeviceFilter's formal result
was reviewed separately against the exact native report and observations.
Failed preparation, native, compiler-discovery and proof attempts are retained
under explicit excluded subtrees and do not enter the assessment.

The shared runtime is not a retained build artifact or a hermetic SDK. Completed
owned sessions can be closed after collection; the shared runtime and unrelated
sessions remain available to their owners. Connection tokens, runtime proxy
credentials and account secrets are not part of any export or repository file.
