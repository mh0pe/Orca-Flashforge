# Android runtime qualification

`run_android_smoke.py` runs the real JNI shared library inside Android ART on an already booted x86_64 emulator. It compiles the existing Java wrapper and the two existing JNI smoke harnesses with `javac --release 8`, then uses Android D8 with minimum API 26 to create DEX. `app_process64` runs that DEX with CheckJNI enabled.

The qualification requires all 45 offline response records, including 32 concurrent dispatches, Unicode round trips, independent client lifecycles and close rejection. Its network phase requires 16 response records and exactly four HTTP requests against an ephemeral loopback fixture. It verifies plaintext policy, typed telemetry, Unicode JSON, cancellation while a response body is incomplete, prevention of token reuse, token removal and client close. The Java watchdog bounds each owned runtime process even if the invoking adb client disappears.

This proves JNI execution in Android's runtime. It does not install an APK, exercise Android app permissions or lifecycle callbacks, validate a mobile GUI, contact a printer or access a vendor backend. The runner refuses a physical Android device and records the emulator build fingerprint, runtime API, ABI, actual Dalvik/ART identity, library hash, DEX hash and source hashes. Missing tools, incompatible runtime, absent results and failed cleanup produce a failed receipt. CheckJNI diagnostics are retained from process output and the test process's own logcat entries.

## Build and run in CI

Use a dedicated Linux runner with a booted x86_64 Android emulator, API 26 or newer. API 35 is a suitable explicit CI matrix choice. Provision a JDK, Android platform tools, an Android platform `android.jar`, D8 build tools and an Android NDK. The script does not create or reuse an unspecified emulator; supply `--serial` if the adb server has more than one device.

```sh
rustup target add --toolchain 1.100.1 x86_64-linux-android
export CC_x86_64_linux_android="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/x86_64-linux-android26-clang"
export AR_x86_64_linux_android="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-ar"
export CARGO_TARGET_X86_64_LINUX_ANDROID_LINKER="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin/x86_64-linux-android26-clang"
export CARGO_TARGET_X86_64_LINUX_ANDROID_RUSTFLAGS="-C link-arg=-Wl,-z,max-page-size=16384 -C link-arg=-Wl,-z,common-page-size=16384"
cargo +1.100.1 build --locked --release -p flashforge-sdk-jni --target x86_64-linux-android
python bindings/android/tests/run_android_smoke.py \
  --library target/x86_64-linux-android/release/libflashforge_sdk_jni.so \
  --sdk-root "$ANDROID_SDK_ROOT" \
  --output dist/android-runtime.json
```

The existing arm64 AAR job remains the package-layout qualification. The emulator job builds a separate x86_64 library for actual runtime testing; passing on this ABI does not establish arm64 runtime behavior or 16 KiB emulator behavior. Both link flags above preserve the same intended native page alignment, while the existing arm64 packager separately checks actual ELF layout.

The runner allocates exactly one reverse port with `adb reverse --no-rebind tcp:0`, removes only that mapping, and uses a unique directory under `/data/local/tmp`. It does not reset adb, clear system logcat, replace other port forwards, change emulator settings or install an application. Its receipt and retained stdout, stderr, process logcat and DEX harness should be uploaded even when the job fails.

## Primary implementation references

- [Android D8 documentation](https://developer.android.com/tools/d8) specifies Java class/JAR inputs, DEX output, `--lib`, `--release` and `--min-api`.
- [Android adb manual](https://android.googlesource.com/platform/packages/modules/adb/+/HEAD/docs/user/adb.1.md) specifies `shell -T`, retained remote exit codes, automatic `tcp:0` reverse allocation and removal of a single mapping.
- [Android 15 app_process implementation](https://android.googlesource.com/platform/frameworks/base/+/refs/heads/android15-platform-release/cmds/app_process/app_main.cpp), blob `4e41f2c1ac35aeb7fca364daf496d4f675011a2d`, defines VM options before the command directory, the classpath-based main class and optional process name.

Providing or compiling this harness is not an Android runtime pass. Only a successful receipt emitted after execution establishes that result.
