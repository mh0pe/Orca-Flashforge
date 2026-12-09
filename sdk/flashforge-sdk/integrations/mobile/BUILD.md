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
