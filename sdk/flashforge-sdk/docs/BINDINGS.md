# Native Python and Android bindings

The Python extension and JNI library execute the same Rust SDK through `flashforge-sdk-bridge`. They contain native ownership and language conversion code; protocol codecs, HTTP, MQTT, discovery, and job interpretation remain in Rust. The separate package under `extensions/orca` implements the pinned OrcaSlicer Python printer-agent and Pages contracts over this native boundary.

The additional typed cloud/account/storage/preset operations and their exact
arguments are documented in [CLOUD.md](CLOUD.md). `sdk.info` returns the actual
operation inventory for the installed module. Native ABI compatibility does
not imply that an older installed SDK contains newly added operations.

## Packages and platform scope

| Package | Output | Supported contract |
| --- | --- | --- |
| `flashforge-sdk-bridge` | Rust library | Version 1 JSON requests and responses; independently owned clients |
| `flashforge-sdk-python` | `flashforge_sdk_native` CPython extension and wheel | PyO3 0.30.1, CPython stable ABI starting at 3.12, ordinary GIL-enabled CPython |
| `flashforge-sdk-jni` | `libflashforge_sdk_jni.so` | JNI 0.22.4; Java wrapper usable from Java or Kotlin |
| Android package script | `flashforge-sdk-arm64-v8a.aar` | ARM64 native library, Java 8 wrapper bytecode, Android API 26 minimum, consumer keep rules |

Python and JNI enable their `network` Cargo feature by default. This enables the core `http`, `mqtt`, and `discovery` features. Building either native crate with `--no-default-features` retains codecs and lifecycle APIs without the network handler. Passing `offline=True` in Python or `new FlashforgeSdk(true)` in Java also creates an offline client in a network-capable binary.

The stable Python ABI does not make one wheel portable across operating systems or CPU architectures. Build and validate separate wheels for each desired platform. Free-threaded Python, iOS, desktop C/C++ linkage, and Android ABIs other than `arm64-v8a` are not established by this implementation.

## One versioned operation contract

Both languages pass a UTF-8 JSON document to `dispatch` and receive a JSON document back. Native adapters never require Rust memory addresses or host-managed response buffers.

```json
{
  "api_version": 1,
  "request_id": "detail-42",
  "operation": "codec.decode_device_detail",
  "args": {
    "dialect": "lan_http",
    "payload": {"printProgress": 0.5, "printDuration": 0}
  }
}
```

Successful responses contain `api_version`, optional echoed `request_id`, `ok: true`, and `result`. Failed operations contain `ok: false` and an `error` with stable `code` and diagnostic `message`. Invalid JSON, unsupported API versions, codec rejection, closed clients, and unknown operations use the same response envelope. Native construction or shutdown failures raise Python `RuntimeError` or Java `RuntimeException`, because these methods do not return dispatch documents.

Ordinary request and response documents are limited to 2 MiB. `codec.plan_saved_device_import` alone accepts a request envelope up to 4 MiB, allowing the one-MiB source JSON to expand when quoted alongside existing bounded device metadata. `sdk.info` exposes both request limits. The import codec still enforces its one-MiB source and 256-device limits. The Java wrapper uses the absolute four-MiB preflight character limit; Rust applies the operation-specific UTF-8 byte limits. An operation name has 1 through 128 UTF-8 bytes; an optional request ID has at most 256 bytes. `args` must be an object. Unknown envelope fields are rejected. The HTTP response body limit is separately bounded to 1 MiB through this bridge. Applications should inspect error codes and treat messages as diagnostics, without parsing message text into business logic.

Call `sdk.info` with `{}` to discover the actual binary's operation list, bridge version, network availability, and document limits. Capability discovery is preferable to assuming that a wheel or AAR includes a particular optional feature.

### Codec and lifecycle operations

| Operations | Arguments and behavior |
| --- | --- |
| `sdk.info` | Empty object; returns this client's capabilities |
| `codec.decode_device_detail`, `codec.decode_extended_device_detail` | `{dialect, payload}`; dialect is `lan_http`, `cloud_http`, or `connection` |
| `codec.decode_connection_status_event`, `codec.decode_extended_connection_status_event` | `{payload}`; decodes the proven connection event envelope |
| `codec.decode_local_job_response`, `codec.decode_job_event` | `{payload}`; returns typed acknowledgment/event fields |
| `codec.encode_material_mappings` | `{dialect, mappings}`; dialect is `lan` or `wan`, mappings use core `MaterialMapping` fields |
| `codec.encode_cloud_local_file_job`, `codec.encode_cloud_file_job` | Core cloud job fields; validates and returns the encoded wire object |
| `codec.encode_connection_local_file_job`, `codec.encode_connection_cloud_file_job` | Serialized core `ConnectionLocalFileJob` or `ConnectionCloudFileJob` |
| `codec.encode_connection_command` | Serialized core `DeviceCommand`, using its `kind` and optional `parameters` fields |
| `codec.encode_lan_control` | `{serial_number, check_code, command}` |
| `codec.encode_lan_print_job` | `{serial_number, check_code, job}`; job uses core `LanPrintJob` |
| `codec.encode_lan_thumbnail_request` | `{serial_number, check_code, file_name}` |
| `codec.encode_discovery_probe` | `{reply_to, trailing_bytes}`; exact IPv4 socket address and two explicitly supplied trailing bytes |
| `codec.decode_discovery_response` | `{bytes, sender}`; response byte array and sender IPv4 address |
| `session.start`, `session.state` | Empty object |
| `session.connected`, `session.request_stop`, `session.mark_quiescent`, `session.close` | `{generation}`; transitions are generation checked |
| `job.create`, `job.get`, `job.remove` | `{generation, job_id}` |
| `job.apply` | Core `CorrelatedJobEvent`: `{generation, job_id, observation}` |

Codec output is data. Encoding a command does not submit it. Session and job operations record host observations. `session.mark_quiescent` is the host's assertion that its workers stopped; it does not join a transport worker. A completed upload is distinct from job admission and print execution. Local cancellation leaves the remote outcome unknown unless the host has an authoritative remote observation.

Each bridge retains up to 1,024 tracked jobs, keyed by session generation and job ID. Remove records explicitly when no longer needed. Starting another session does not rewrite prior job results, and stale events cannot mutate the current session.

### Network operations

| Operations | Main arguments |
| --- | --- |
| `operation.create`, `operation.cancel`, `operation.status`, `operation.remove` | `{id}` |
| `http.open` | `{id, base_url, options?, headers?}` |
| `http.close` | `{id}` |
| `http.set_bearer` | `{client_id, token}` |
| `http.get_json` | `{client_id, operation_id, route}` |
| `http.post_json` | `{client_id, operation_id, route, body}` |
| `http.upload_multipart` | `{client_id, operation_id, route, file, fields?}` |
| `http.upload_cloud_pair` | `{operation_id, gcode, thumbnail}`; each part supplies `client_id`, `route`, `file`, and optional `fields` |
| `http.download_file` | `{client_id, operation_id, route, destination, max_bytes}` |
| `http.lan_product`, `http.lan_detail`, `http.lan_gcode_list` | `{client_id, operation_id, serial_number, check_code}` |
| `http.lan_upload_gcode` | LAN arguments plus core `LanUpload` as `upload` |
| `http.lan_control` | LAN arguments plus core `DeviceCommand` as `command` |
| `http.lan_print_gcode` | LAN arguments plus core `LanPrintJob` as `job` |
| `http.lan_gcode_thumbnail` | LAN arguments plus `file_name` |
| `discovery.discover` | `{operation_id, config}`; config uses core `DiscoveryConfig` with explicit targets and trailing probe bytes |
| `mqtt.open` | `{id, host, port, client_id, tls?, ca_pem?, credentials?, subscriptions?, ...}` |
| `mqtt.close`, `mqtt.status` | `{id}` |
| `mqtt.events` | `{client_id, max_events?}`; drains bounded queued observations |
| `mqtt.wait_connected` | `{client_id, operation_id, timeout_ms}` |
| `mqtt.publish` | `{client_id, operation_id, topic, payload}`; payload is JSON |
| `mqtt.subscribe` | `{client_id, operation_id, subscription}` |
| `mqtt.unsubscribe` | `{client_id, operation_id, filter}` |

Create an operation ID before each blocking network call. Tokens are single use: `created` changes to `running`, then `finished`, including failed and cancelled calls. Cancellation sets that operation's token. A finished or cancelled token cannot be used for another request. `operation.remove` rejects a running token; await its dispatch result before removing it.

`http.open.options` accepts `connect_timeout_ms`, `request_timeout_ms`, `read_timeout_ms`, `max_response_bytes`, `allow_plaintext`, and an `additional_ca_pem` string. TLS verification stays enabled. Plain HTTP requires explicit `allow_plaintext: true`, including for local fixtures. Each client's headers are independently owned; no vendor credentials are embedded. Multipart `file` arguments contain `path`, `file_name`, and `field_name`. Host paths must point to app-accessible files; these APIs do not resolve Android content URIs.

`mqtt.open` defaults `tls` to true. Credentials, when supplied, contain `username` and `password`. Subscriptions contain `filter` and optional numeric `qos` in 0 through 2. Additional configuration fields are `event_capacity`, `request_capacity`, `max_packet_bytes`, `command_timeout_ms`, `connection_timeout_ms`, `shutdown_timeout_ms`, `keep_alive_secs`, `reconnect_initial_ms`, `reconnect_maximum_ms`, and `reconnect_maximum_attempts`. Queue acceptance is reported separately from broker/device observations. Network-client registries allow 16 HTTP clients, 16 MQTT clients, and 128 operation records per bridge. Native MQTT payloads are bounded to 256 KiB; event drains accept 1 through 64 events and remain within the bridge response budget.

## Python use

```python
import json
import flashforge_sdk_native as sdk

def call(client, operation, **args):
    response = json.loads(client.dispatch(json.dumps({
        "api_version": sdk.API_VERSION,
        "operation": operation,
        "args": args,
    })))
    if not response["ok"]:
        raise RuntimeError(response["error"])
    return response["result"]

with sdk.Client(offline=True) as client:
    telemetry = call(
        client,
        "codec.decode_extended_device_detail",
        dialect="lan_http",
        payload={"printProgress": 0.5, "nozzleCnt": 2},
    )
    print(telemetry["snapshot"]["print_progress"])
```

`Client.dispatch`, construction, and `close` release the Python GIL while executing Rust. Calls are synchronous from the caller's perspective. For an async or UI host, run blocking calls through `asyncio.to_thread`, an executor, or the application's worker system. Another thread can call `operation.cancel` while a request is in progress. The native network tests hold a loopback HTTP response open and verify this exact path through the Python extension.

Use `Client()` for a network-capable client and call `http.open` with the host-selected endpoint. Creating a client does not authenticate to any backend or contact a printer. The bridge creates its own Tokio runtime; the Python application does not need to supply one.

## Java and Kotlin use

The AAR provides `io.github.mh0pe.flashforge.FlashforgeSdk`. The wrapper loads `flashforge_sdk_jni` and implements `AutoCloseable`. Kotlin can use the Java class directly:

```kotlin
import io.github.mh0pe.flashforge.FlashforgeSdk
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject

suspend fun readOfflineCapabilities(): JSONObject = withContext(Dispatchers.IO) {
    FlashforgeSdk(true).use { client ->
        val request = JSONObject()
            .put("api_version", FlashforgeSdk.API_VERSION)
            .put("operation", "sdk.info")
            .put("args", JSONObject())
        JSONObject(client.dispatch(request.toString()))
    }
}
```

For an application session, keep one client in the owning service or lifecycle component, dispatch blocking work off the UI thread, and close it explicitly when ownership ends. Use a separate worker to cancel an in-flight operation, then await that operation's response. The JNI registry stores `Arc<Bridge>` behind monotonic integer handles, limits open native clients to 256, and releases its lock before dispatch or shutdown. An already admitted call retains its Rust ownership while another thread closes the Java wrapper. Handles are not native pointers and are not reused.

The Java dispatch method is not synchronized. Only `close` uses a Java monitor, so independent dispatch and cancellation are not serialized behind network I/O. Repeated/concurrent shutdown calls receive the same completed native shutdown result. A native shutdown exception is retained and rethrown by later Java `close` calls. Calls after closure are rejected by the wrapper.

Both language wrappers report their `closed`/`isClosed()` flag once admission stops. The flag alone does not prove an in-flight request returned. `close()` waits for the shared backend shutdown result; the host must still await outstanding dispatch calls and consume their cancellation or unknown-outcome responses. This distinction also applies when the backend reports a shutdown error.

## Building and validating

Run commands from the SDK root with a Rust toolchain meeting the declared MSRV, a working native linker, and an appropriate Python or JDK installation. Keep build output outside small source volumes if needed with `CARGO_TARGET_DIR`.

### Python wheel

```sh
python -m venv .venv-native
.venv-native/bin/python -m pip install maturin==1.16.0
.venv-native/bin/maturin build --release --locked \
  --manifest-path bindings/python/Cargo.toml --out dist
.venv-native/bin/python -m pip install --no-deps dist/<platform-wheel>.whl
.venv-native/bin/python bindings/python/tests/native_smoke.py --expect-network
.venv-native/bin/python bindings/python/tests/network_smoke.py
```

The smoke test accepts `--module /absolute/path/libflashforge_sdk_native.so` when testing an uninstalled native library. Installed-wheel testing imports the actual extension backend even when the wheel includes a package `__init__.py`.

### Host JNI verification

```sh
cargo build --release --locked -p flashforge-sdk-jni
python bindings/android/tests/run_jvm_smoke.py \
  --library target/release/libflashforge_sdk_jni.so --expect-network
python bindings/android/tests/run_jvm_network_smoke.py \
  --library target/release/libflashforge_sdk_jni.so
```

The runners accept `--javac` and `--java` when the JDK is not on `PATH`. They compile the real Java wrapper, load the real native library, enable `-Xcheck:jni`, and check returned JSON. Host JVM success establishes the JNI language boundary on that host; it does not establish Android runtime behavior.

### ARM64 Android library and AAR

Use an installed Android NDK and its API 26 linker. The CI workflow supplies the NDK rather than downloading another large local SDK.

```sh
rustup target add aarch64-linux-android
export SDK_NDK_BIN="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin"
export CC_aarch64_linux_android="$SDK_NDK_BIN/aarch64-linux-android26-clang"
export AR_aarch64_linux_android="$SDK_NDK_BIN/llvm-ar"
export CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER="$SDK_NDK_BIN/aarch64-linux-android26-clang"
export CARGO_TARGET_AARCH64_LINUX_ANDROID_RUSTFLAGS="-C link-arg=-Wl,-z,max-page-size=16384 -C link-arg=-Wl,-z,common-page-size=16384"
cargo build --locked --release -p flashforge-sdk-jni --target aarch64-linux-android
python bindings/android/build_aar.py \
  --library target/aarch64-linux-android/release/libflashforge_sdk_jni.so \
  --output dist/flashforge-sdk-arm64-v8a.aar
```

The packager rejects non-AArch64/non-shared ELF input and any `PT_LOAD` segment alignment below 16 KiB. It verifies segment ranges and offset congruence, checks that `GNU_RELRO` cannot make subsequent writable data share a protected 16 KiB page, and records the minimum load alignment. It compiles the Java wrapper and writes the library, `classes.jar`, manifest, keep rules, required `LICENSE.txt`, and a SHA-256 metadata receipt into the AAR. The host Android build remains responsible for final APK packaging and alignment. Linking and inspecting this artifact are separate from running an Android app on a device or emulator. That runtime integration requires a host application and remains a separate validation step. The checks and linker options follow Android's [16 KiB page-size guidance](https://developer.android.com/guide/practices/page-sizes).

### Validation evidence

Recorded local results are under `docs/validation/`. The release wheel was built, installed into an isolated CPython 3.12 environment, and imported as an actual native extension. The wheel has the `cp312-abi3-manylinux_2_34_x86_64` tag and includes a byte-verified copy of the project's license. The installed wheel passed all nine ABI/lifecycle smoke cases, plus 12 network response records covering loopback HTTP GET/POST, LAN detail decoding, plaintext rejection, operation reuse rejection, and cancellation during an incomplete response body. The host JNI library passed 45 basic response records, including 32 concurrent requests, and 16 network response records with actual concurrent cancellation under JNI checking. The bridge passed nine unit tests and eight network-contract tests, including shutdown failure retention, panic conversion, and MQTT dispatch to a loopback broker.

`docs/validation/native-artifacts-final.json` binds the final native artifact hashes to their source snapshot and executed smoke-test receipts. Eight synthetic ELF-header tests separately exercise the Android packager's alignment and RELRO checks, including writable data in an adjacent load segment sharing a protected page. Those validator tests do not establish Android linking or execution. Android target packaging has its own CI result. No live printer, cloud credential, or production backend was used for these native tests.

## Primary implementation references

- [PyO3 0.30.1 build and distribution guidance](https://pyo3.rs/v0.30.1/building-and-distribution.html)
- [PyO3 Python::detach API](https://docs.rs/pyo3/0.30.1/pyo3/marker/struct.Python.html#method.detach)
- [jni 0.22.4 documentation](https://docs.rs/jni/0.22.4/jni/)
- [jni JString conversions](https://docs.rs/jni/0.22.4/jni/objects/struct.JString.html)
- [Maturin 1.16.0 release](https://pypi.org/project/maturin/1.16.0/)
- [Android ELF and package page-size requirements](https://developer.android.com/guide/practices/page-sizes)
