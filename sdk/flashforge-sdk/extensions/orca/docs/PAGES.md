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
| Cloud event sessions | Explicit broker address and selected devices, account-scoped credentials, bounded subscriptions and current-connection-epoch event correlation. Session synchronization and status publications are explicit actions; publication acceptance does not prove login or print execution. |
| Existing-file fleet jobs | Up to eight selected devices and two submission workers. Each target gets fresh detail, independent acknowledgement/failure/cancellation and a retained outcome. Download/unzip events require its acknowledged job ID and selected device. |
| Saved device metadata | Explicit file selection, preview and save. The offline Rust import preserves existing conflicts, discards credentials/addresses and uses a single-use preview token. Imported records do not connect or select a printer. |
| Timelapse | At most 100 listed videos, selected-video deletion and bounded download to an explicit absolute path. No video is loaded automatically. Existing files are preserved. |

The current page does not implement embedded camera/video playback, standalone
calibration UI, LAN file deletion, generic AMS semantics, vendor model-generation
screens, uploaded-object/multi-plate fleet scheduling or a complete historical
cloud print-history browser. LAN file deletion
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
operation allowlist. Ordinary messages are bounded at 64 KiB, results at
1,500,000 bytes and pending work at 32 requests. The saved-import preview alone
allows a JSON envelope of 2 MiB plus 4 KiB for an explicitly selected source of
at most 1 MiB, including JSON string escaping. The native bridge separately
retains its ordinary 2 MiB request limit and a 4 MiB import-only envelope limit
for source plus bounded existing metadata. Duplicate request IDs cannot replay
a mutation.

Network work runs on an owned worker, with per-operation Rust cancellation
tokens. Queue admission and close are serialized under one lock. Cancellation
also advances an epoch, so a request dequeued immediately before cancellation
cannot enter I/O afterward. Unload stops admission, cancels active work, closes
native clients, joins the worker and clears retained session and telemetry
records. A shutdown failure is reported rather than silently abandoning a
worker.

Fleet submission owns at most two additional workers and joins both before
returning or unloading. Status and per-target local submission cancellation
remain available while that work runs. Cancellation does not claim that an
already accepted remote print stopped. No target is automatically retried.

The browser correlates responses with the current printer, account, event,
fleet and import generations. Changing selection, closing a session or
cancelling work invalidates older responses; a late thumbnail or telemetry
reply cannot restore a cleared view. Event and fleet polling permit at most one
outstanding request of each kind.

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

## Cloud events and fleet boundaries

The broker address must match the authenticated connection configuration.
TLS verification is the default; plaintext requires explicit configuration.
The page subscribes to the account topic, at most eight chosen device topics
and, only when requested, bounded common topics. Topic-filter matching and
connection-event decoding remain in Rust, including Unicode names and the
leading-dollar topic rule. Polling returns at most 32 events; raw unknown
messages, signed media URLs and broker credentials are not rendered.

Reconnect restores subscriptions, while high-level publications and jobs are
not replayed. Only events from the current connection epoch, matching the
selected device and its configured topic, can update its retained telemetry.
A job's download or unzip event also needs its acknowledged job identifier.
Those transport stages do not establish physical print execution. Explicit
session synchronization is coordination and does not replace account
authentication.

Fleet jobs currently select a previously listed file independently for each
device. Each worker refreshes readiness and identity, validates the exact
reported tool/slot mapping and uses the Rust cloud-local-job plan. Partial
failure remains a per-device result. Uploaded-object fleets, multi-plate
scheduling and generic cloud printer-agent routing remain separate work.

## Saved-device import

The retained historical AppConfig producer stores only device identity, name,
placement and product number. A preview imports at most 256 such records and
does not infer an address, pairing credential or active selection. Unrelated
source fields are discarded. Existing metadata wins conflicts; a repeated
import is idempotent. A recognized legacy checksum trailer is reported as
present, without claiming checksum verification.

Preview performs no host write. Save consumes the preview token once and
requires the host configuration to match the preview's starting state. A
false host persistence result is an error, without retry or rollback. Changing
the selected import file, cancelling or unloading invalidates the preview.
Neither the raw source configuration nor its preview token is rendered.

## Verification

Three distinct layers are retained:

1. Python unit/contract tests exercise bounded admission, cancellation races,
   lifecycle, device identity, full-target commands, material mappings,
   response redaction and explicit audit calls using a native contract double.
2. The installed-native fixtures import the packaged extension and Rust
   module. pages_native_smoke.py covers actual typed LAN and cloud requests,
   material/file jobs, independent origins, cancellation after receipt,
   business failures, signed downloads, partial cleanup, existing-file
   preservation and real write-audit denial. pages_cloud_native_smoke.py uses
   local MQTT and HTTP fixtures for broker credentials/subscriptions, explicit
   publications, reconnect, correlated events, independent fleet outcomes and
   joined teardown. pages_saved_native_smoke.py exercises the real Rust import
   codec, escaped 1 MiB source plus 256 existing records, conflict/idempotence
   and persistence failure. Their Orca capability base/save callback remains
   a contract double.
3. pages_browser_smoke.mjs runs the packaged HTML in Chromium with a declared
   host-message double. It checks form messages, telemetry rendering,
   filename-as-text behavior, actual tool/slot IDs, unknown-outcome feedback,
   secret-field clearing, account selection, fleet/event session state,
   explicit saved-import preview/save, stale-response invalidation, teardown
   display and a narrow viewport. It asserts that the page makes no external
   web requests and writes a failure receipt when setup or an assertion fails.

The companion C++ host fixture checks actual capability registration and UI
retrieval when built and executed in the pinned Orca host. Browser fixture
execution is not equivalent to testing every platform's actual embedded web
view. None of these fixtures demonstrates physical-printer behavior,
vendor-backend acceptance or the original 7,382 source-obligation coverage gate.

Receipts bind the installed Python files, native library and fixture to their
SHA-256 hashes. Earlier receipts remain historical evidence for their recorded
sources. The combined Python suite has 100 passing tests in
validation/pages-saved-unit-01.log. Final installed-native qualification passes
all 19 cases: nine in validation/pages-native-04.json, seven in
validation/pages-cloud-native-04.json and three in
validation/pages-saved-native-01.json. These receipts share native-library
SHA-256 ba015f989e2a4f4fb8caf94bec018e1f3832b4eb5fc3e6076f3fd659039b0f5e
and the installed Pages source hashes match the frozen follow-up source.

The initial real Chromium CI run exposed a visibility bug: the preview image's
author display rule overrode the browser's default hidden-element rule. The
page now explicitly enforces hidden elements, and all prior visibility and
stale-response assertions remain. The local system launcher lacks its browser
binary, so local syntax checks and failure-receipt checks are not counted as a
passing browser run. Actual UI qualification belongs to the CI browser lane
for the exact packaged source.

Run the native fixture only after installing the combined extension wheel, with
the tests directory on PYTHONPATH and without adding the extension source
directory. This ensures the packaged module is exercised. Pass an installed
pages_ui.py path to the browser fixture's --ui-module option to bind its receipt
to the exact packaged HTML source.
