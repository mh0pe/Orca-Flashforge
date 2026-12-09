# Pinned OrcaStudio mobile integration build

The mobile source baseline is `BaIanced/OrcaStudio-Android` commit `4a0dfa370cc2fd2275e377be3f37c260a0450048`. Its original Orca submodule is `f8dd56053c52c729eab3acf871f1b75451eaeabb`. This integration targets the same v2.5.3 core as the desktop, `40c05129f566f3aef354ef4f9a6b3761fc678365`, with explicit Android source patches. Application compilation and runtime qualification are separate recorded gates.

## Start the dependency build independently

Use Ubuntu 24.04, NDK `28.2.13676358`, CMake, Ninja, autoconf, automake, libtool, m4, pkg-config, Perl and Python. The toolchain expects the NDK at `$HOME/Android/Sdk/ndk/28.2.13676358`; provision that path or a task-owned symlink to the installed SDK location. The build root used by the existing recipes is `$HOME/build/orca-android`.

```sh
python sdk/flashforge-sdk/integrations/mobile/prepare_sources.py \
  --directory "$RUNNER_TEMP/orcastudio" --prepare-only \
  --receipt mobile-preparation.json
cmake -G Ninja -S "$RUNNER_TEMP/orcastudio/android/deps" \
  -B "$HOME/build/orca-android/deps" \
  -DCMAKE_TOOLCHAIN_FILE="$RUNNER_TEMP/orcastudio/android/android-toolchain.cmake" \
  -DCMAKE_BUILD_TYPE=Release
cmake --build "$HOME/build/orca-android/deps" --target deps -- -j4
```

Use the receipt's `deps_cache_key` as the exact cache key. Preparation first verifies and applies `dependency_overlay/manifest.json`, including required recipe changes for the new core. Only then does it hash the target core's dependency and CMake-module tree objects, every resulting Android dependency recipe, the Android toolchain content and NDK version. Cache `$HOME/build/orca-android/deps/OrcaSlicer_dep`. The installed prefix is its `usr/local` child. This job does not need the full host overlay, but it must use the same verified dependency overlay as the later application build.

The upstream workflow assigns 240 minutes to a cold dependency build and 340 minutes to its complete APK job. Its source comment estimates approximately 20 minutes for a native core rebuild after dependencies are available. Those are upstream planning values, not measured timings for this rebase. Preserve dependency logs and the preparation receipt on failure.

## Application build requirements

The pinned app uses JDK 21, Android Gradle Plugin `9.4.1`, Kotlin Compose plugin `2.4.20`, compile SDK 37 minor API 2, target SDK 36 and minimum SDK 29. Its native engine and staged CPython are arm64-v8a. Core configuration also reads the pinned upstream profiles and settings extraction sources. A desktop CPython module or the separate x86_64 JNI emulator library does not satisfy the mobile extension dependency.

After the reviewed overlay manifest is present, omit `--prepare-only` in a fresh source directory. Preparation verifies every overlay hash and applies each core patch with `git apply --check` before applying it. It never treats an unapplied or failed patch as compatible. Kotlin qualification uses `./gradlew :app:compileDebugKotlin :app:testDebugUnitTest` from `android/`. The native/application build is `android/scripts/build.sh debug` after staging the offline Python runtime and Android native SDK extension.

```sh
rustup target add --toolchain 1.100.1 aarch64-linux-android
python "$RUNNER_TEMP/orcastudio/android/scripts/stage_python.py" "$HOME/build/orca-android"
python sdk/flashforge-sdk/integrations/mobile/build_extension.py \
  --build-root "$HOME/build/orca-android" --ndk "$ANDROID_NDK_HOME" \
  --output "$RUNNER_TEMP/mobile-dist"
CMAKE_BUILD_PARALLEL_LEVEL=2 ORCA_BUILD_ROOT="$HOME/build/orca-android" \
  bash "$RUNNER_TEMP/orcastudio/android/scripts/build.sh" debug
# From the prepared checkout's android/ directory:
./gradlew --console=plain :app:testDebugUnitTest :app:assembleDebugAndroidTest
```

`build_extension.py` uses a reviewed PyO3 configuration that explicitly links the staged `libpython3.12.so`. Android requires that link even for an ABI3 module. It verifies the target ELF and its 16 KiB segment layout before producing `cp312-abi3-android_29_arm64_v8a` wheels. The outer wheel contains the same Python capabilities as desktop and vendors the actual Android native module. The build places that wheel and its hash manifest in the APK assets. Installation remains an explicit action in **Local extensions**. The Python runtime archives are also bundled and verified; local extension startup has no download fallback. See [PyO3 0.30.1 cross-compilation guidance](https://pyo3.rs/v0.30.1/building-and-distribution).

Default outputs follow the upstream build layout:

| Output | Path below `$HOME/build/orca-android` |
| --- | --- |
| Dependency prefix | `deps/OrcaSlicer_dep/usr/local` |
| Native build | `core/liborca_jni.so` |
| Packaged native engine | `jniLibs/arm64-v8a/liborca_jni.so` |
| Python prefix | `python/prefix` |
| Python asset bundle | `python-assets/python/` |
| Review APK | `gradle/app/outputs/apk/debug/*.apk` |
| JVM unit test reports | `gradle/app/reports/tests/testDebugUnitTest/` |

Build a debug/review APK. Do not call the upstream release publication steps, require production signing secrets, or claim device installation from an APK compile result. The original OpenSCAD build is a separate dependency; if excluded from a review build, its builder UI remains an explicit unqualified feature and must not be described as complete application parity.

## Qualification receipt

The final mobile receipt must identify both upstream commits, the overlay manifest hash, applied core patches, SDK/native wheel hash, embedded Python version, permissions tests, Kotlin tests, native link result and APK hash. Loading the same extension through the Android host must be exercised separately from the standalone SDK JNI ART smoke. No physical printer or vendor backend is required for these gates.

## Actual mobile host runtime gate

Use a separate, fresh Android 11/API 30 **Google APIs x86_64** emulator. Android documents that this image includes the ARM64 ABI through its native bridge, so the actual arm64 APK can be tested without relabeling its native libraries or substituting a mock host. [Official release notes](https://developer.android.com/studio/releases/emulator#30-0-0) and the [Android team explanation](https://android-developers.googleblog.com/2020/03/run-arm-apps-on-android-emulator.html) describe this supported translation path.

```sh
python sdk/flashforge-sdk/integrations/mobile/run_host_runtime.py \
  --apk path/to/app-debug.apk --test-apk path/to/app-debug-androidTest.apk \
  --sdk-root "$ANDROID_HOME" --output mobile-host-runtime.json
```

The runner refuses physical devices, other API levels, missing ARM64 translation, ambiguous emulators, existing review packages, and APKs without the actual arm64 Orca core. It installs both review APKs with the ARM64 ABI and invokes `app.orcaandroid.LocalExtensionHostTest.localWheelPermissionsTelemetryCancellationAndIndependentLeases`. That test initializes the real core and embedded CPython from APK assets, verifies denied and granted permissions through the production decision route, loads the combined extension, reaches Rust loopback HTTP through the real printer agent, and exercises telemetry and upload. It closes one caller during a held upload response while a second caller keeps the shared connection, then cancels a held polling response during final close and unload. It also verifies the actual Android Keystore pairing-code round trip and rejection under a different device scope. Its permission decisions are confined to the synthetic instrumentation test. Production test-prompt overrides remain unavailable.

The runtime receipt records the system image properties, native bridge, both APK hashes, instrumentation output and logcat. It requires a completed passing record for that exact test method, not an aggregate count alone. Match the runner and test APK from the same source snapshot. A pass proves this Android execution path under ARM64 translation. It does not establish native ARM hardware performance, printer firmware behavior, or completion of the separate original application's entire engine test matrix. If translation prerequisites or loading fail, the runner records failure. A separately compiled x86_64 mobile core is then the alternative test route.

## Explicit host limits

The mobile port retains the selected upstream audit hook and persistence policy. Its asynchronous UI asks through bounded dialogs; a missing handler, dismissal or timeout denies access. Worker audit events keep upstream's deny-current-event behavior, with any grant applying to a later attempt. Each printer caller receives a distinct lease on the shared connection. Closing a lease cancels its reserved transfer and its owned permission prompt, then joins that lease's active calls. The final lease also disconnects and joins session callbacks. A failed close retains its result. Ordinary file and network access through the native SDK emits the same host audits as desktop; WebView resources use explicit native host grants and do not forward redirects or account headers.

The stable preset read API is available. New desktop preset editing transactions depend on desktop selection, validation and unsaved-change UI; the Android binding reports those methods as unsupported before modifying anything. The mobile application's existing settings engine remains separate. The export path captures the selected printer-agent identity before suspending, verifies a nonempty ID against the loaded agent list, and supplies it only in an export-owned configuration copy. Absent and other routes do not activate the Flashforge metadata hook. The explicit `slicing_pipeline_plugin` selection remains authoritative; installing the extension does not add that selection or mutate a preset.
