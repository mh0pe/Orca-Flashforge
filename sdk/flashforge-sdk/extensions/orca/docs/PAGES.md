# Flashforge Devices page

The extension registers Flashforge Devices through the pinned OrcaSlicer v2.5.3
Pages capability. The page supplements the printer-agent capability. It uses
the same installed Rust SDK binding for transport, request encoding and response
decoding. No protocol implementation, provider credential or copied token is
embedded in its HTML.

## Implemented workflows

| Workflow | Behavior and boundary |
| --- | --- |
| Local connection | Explicit host, port, serial number and pairing code; verified TLS by default. Plain HTTP requires an explicit option. A reported different device identity rejects the connection. |
| Local file browser | Typed filename, duration, filament weight, tool metadata and thumbnail. Existing-file printing requires a listed filename, fresh ready state and an explicit tool count. |
| Material station | Uses reported slot identities rather than assuming numbered array positions. Configure, load and unload are typed SDK operations. Station printing maps every reported G-code tool exactly once to a reported slot. |
| Independent material | Configure, load and unload require reported independent-material state. |
| Device controls | Pause/resume/cancel, enabled lights and filters, reported clear fan, complete bed/nozzle targets and complete print-adjustment snapshots. Missing capabilities or values remain unavailable. |
| Cloud account | Explicit provider origins and application identifiers; password sign-in, manual refresh, profile and account relationship. Tokens stay in the capability session. Local sign-out clears them and does not claim remote token revocation. |
| Cloud devices | One explicitly selected page of at most 100 devices. Detail, file listing, binding and unbinding use the Rust service plans and selected provider origin. |
| Timelapse | At most 100 listed videos, selected-video deletion and bounded download to an explicit absolute path. No video is loaded automatically. Existing files are preserved. |

The current page does not implement embedded camera/video playback, standalone
calibration UI, LAN file deletion, generic AMS semantics, vendor model-generation
screens or a complete historical cloud print-history browser. LAN file deletion
has no established route in the retained evidence and is not exposed.

For heater and print-adjustment commands, a lost acknowledgement keeps the
pending target. A change to a different field waits until fresh telemetry
reports that target. This prevents a complete command payload from silently
restoring a previous unobserved value. Acknowledged commands remain separate
from observed physical execution.

## Host and message contract

The implementation follows the actual stable host source:
src/slic3r/plugin/pluginTypes/pages/PagesPluginCapability.hpp,
PagesPluginCapability.cpp, PagesPluginCapabilityTrampoline.hpp and
host/PluginPages.cpp. The host passes a parsed JSON value to on_message and
queues post_message output onto the web view.

Every message has version, session nonce, increasing request ID, a named
operation and a typed argument object. The capability accepts only its
operation allowlist. Messages are bounded at 64 KiB, results at 1.5 MB and pending
work at 32 requests. Duplicate request IDs cannot replay a mutation.

Network work runs on an owned worker, with per-operation Rust cancellation
tokens. Queue admission and close are serialized under one lock. Cancellation
also advances an epoch, so a request dequeued immediately before cancellation
cannot enter I/O afterward. Unload stops admission, cancels active work, closes
native clients, joins the worker and clears retained session and telemetry
records. A shutdown failure is reported rather than silently abandoning a
worker.

The page reports remote outcome unknown after an interrupted mutation may have
entered transport. It does not automatically resend print, control, bind or
delete requests. A user must inspect current state before choosing another
mutation.

## Permissions and credentials

The extension requests the actual host threading permission. Each native
network operation emits the standard Python network audit event for its
configured origin and path. Query credentials and signed query strings are
withheld from these audit labels. The Rust client separately rejects redirects
and cross-origin routes. Each native download emits an explicit write-file
audit event before Rust opens a temporary destination.

Account services have separate configured authentication, device, profile and
binding origins. A selected timelapse download gets a fresh native context with
no account headers. The signed-download API preserves the exact URL query and
requires the URL to match that context's configured origin.

Password and pairing-code input boxes are cleared after submitting their
message. Tokens, broker transport metadata, signed image/video URLs and
credential-bearing exception messages are not included in page responses.
Printer file labels and other remote text are rendered as text nodes. The
HTML has no external scripts, fonts or direct network requests; its content
policy blocks arbitrary navigation, form submission and browser-side network
access.

The current implementation keeps credentials in memory for the capability
session. It does not claim encrypted persistent credential storage or migration
of historical desktop tokens.

## Verification

Three distinct layers are retained:

1. Python unit/contract tests exercise bounded admission, cancellation races,
   lifecycle, device identity, full-target commands, material mappings,
   response redaction and explicit audit calls using a native contract double.
2. pages_native_smoke.py imports the installed extension and installed Rust
   module. Its local HTTP fixtures cover actual typed LAN and cloud request
   encoding, material/file jobs, independent origins, cancellation after the
   fixture receives a mutation, business failures, signed downloads, partial
   cleanup, existing-file preservation and real write-audit denial. Its Orca
   capability base remains a contract double.
3. pages_browser_smoke.mjs runs the packaged HTML in Chromium with a declared
   host-message double. It checks form messages, telemetry rendering,
   filename-as-text behavior, actual tool/slot IDs, unknown-outcome feedback,
   secret-field clearing, account selection, teardown display and a narrow
   viewport. It asserts that the page makes no external web requests.

The companion C++ host fixture checks actual capability registration and UI
retrieval when built and executed in the pinned Orca host. Browser fixture
execution is not equivalent to testing every platform's actual embedded web
view. None of these fixtures demonstrates physical-printer behavior,
vendor-backend acceptance or the original 7,382 source-obligation coverage gate.

The local installed-native Pages receipt is
validation/pages-native-02.json: all nine cases pass. It records the installed
Python source hashes and native-library hash; both Pages sources matched the
editable source at that qualification point. A subsequent browser-only fix
correlates late responses with the current printer/account/file selection;
its UI qualification is assigned to the CI browser fixture. The native backend
is unchanged by that correction. The combined Python suite has 76 passing tests
after registration of the printer agent, Pages and metadata slicing hook.
Local Chromium execution is still unqualified: the available system launcher
lacks its browser binary and the official headless-browser download was
unavailable. The browser fixture is prepared for the CI browser lane rather
than counted as a local passing test.

Run the native fixture only after installing the combined extension wheel, with
the tests directory on PYTHONPATH and without adding the extension source
directory. This ensures the packaged module is exercised. Pass an installed
pages_ui.py path to the browser fixture's --ui-module option to bind its receipt
to the exact packaged HTML source.
