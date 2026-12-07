# Original login controls under real wx/GTK

This prepared component profile targets the complete original `UserNameCtrl.cpp/.hpp`, `PasswordCtrl.cpp/.hpp` and `VerifyCodeCtrl.cpp/.hpp` from fork commit `c45cc8216c184574c36873314ae7caea67c7a1ad`. The source package is ready for execution through the official Colab CLI. Local validation consists of source review, Python syntax checks and Clang parsing only. Native compilation, GUI execution, coverage totals and mutation success must come from the retained Colab run.

## Native implementation and the one boundary

The three original translation units compile directly from their original source paths. The target headers, `wxExtensions.hpp`, `BitmapCache.hpp`, `Widgets/PopupWindow.hpp`, `Widgets/TextCtrl.h`, `Widgets/Label.hpp`, `Color.hpp` and `I18N.hpp` are actual repository files. There is no include overlay. The original application's Unicode and `WXINTL_NO_GETTEXT_MACRO` definitions preserve its inline I18N translation helpers and actual `wxGetTranslation` behavior.

`icons.cpp` supplies the sole production collaborator: the existing global `create_scaled_bitmap` signature from the original `wxExtensions.hpp`, including all nine arguments. It records the resource name, owner, requested size and options, then returns a valid opaque 24-bit `wxBitmap` made with real `wxImage`. Distinct solid pixel colors identify each requested icon through the real `wxStaticBitmap::GetBitmap`/`ConvertToImage` APIs. Application image loading, actual SVG/PNG assets and its scaling policy are outside this boundary.

Every control, child window, text buffer, bitmap widget, sizer, event handler and window lifetime is implemented by the real wx/GTK libraries. The fixture locates children through public `GetChildren` and dynamic casts. It does not expose private/protected fields or replace target bodies. Paint runs on shown windows through the actual event loop, `Refresh` and `Update`; observers call `Skip` so the original private paint handlers execute. Password release events pass through the bitmap's real bound event handler. The fixture does not call the private click or paint methods.

## Scenarios and existing behavior

Nine named scenarios are specified:

1. Constructor arguments and real child structure. Supplied text, style, validator and name currently have no effect. The fixture verifies ids, editable child fields, hints, password styles, five exact icon requests and actual bitmap contents.
2. A shown native frame and bound paint handlers position the three child panels and preserve declared minimum sizes.
3. Username hint modes 0, 1 and 2, with negative/out-of-range values retaining the prior hint; Unicode, combining characters and emoji in username/code fields; repeated clearing.
4. Radius setters request actual paint, and resizing moves the child panels according to their current sizes. Curve pixels are not independently asserted.
5. A real eye release reveals the masked Unicode value, copies its geometry to the plain control, changes the icon and flips actual child visibility.
6. Real sizer layout relocates the eye after the masked item is hidden. Both `RefreshEyePicPosition` and the bound paint handler restore its saved position. Editing plain text then toggling back copies it into the masked field; the getter reads the active field.
7. `ShowEncrypt` clears the masked value while retaining the now-hidden plain value. A later reveal overwrites that retained value from the empty masked field. Calling `ShowEncrypt` while already masked also clears the masked text.
8. `ClearTxt` clears both actual text controls in either mode without changing the mode or requesting new icon resources.
9. Native parent destruction releases the target controls and their child windows, verified through real destruction events and wx weak references after queued paint requests.

The username/password render functions contain `#else ifdef __APPLE__`. On Linux, the compiler treats this as an `#else` branch with extra tokens and emits a warning. The source and warning are preserved. Inactive Windows/macOS branches are not established by this Linux profile.

The fixture has an actual `wxApp` and event loop. Native framework assertions fail with exit code 3, preventing modal assertion dialogs or mistaken mutation credit. A compile/link error, display initialization failure, GTK critical diagnostic or wrong assertion is also a failed run.

## Colab execution

Use a Colab Ubuntu CPU runtime and a repository checkout whose production sources match the frozen fork commit. The frozen upload package carries only tests/helpers and its input manifest. The fixed parent profile installs:

```sh
apt-get install -y --no-install-recommends build-essential pkg-config git python3-venv \
  libwxgtk3.2-dev libeigen3-dev libboost-dev xvfb xauth
```

From the repository root, after validating and extracting the inputs, run:

```sh
xvfb-run -a --server-args='-screen 0 1280x1024x24 -nolisten tcp' \
  python3 tests/flashforge/login_controls/run.py \
  --cxx g++ --gcov gcov --build-dir build/colab-login-controls
```

The Python executable from the parent Colab profile's environment is also supported. Omitting `--deps-prefix` uses actual system `wx-config` and libraries. Paths resolve from the runner's repository location. Compilation is sequential, with GCC garbage-collection parameters `ggc-min-expand=10` and `ggc-min-heapsize=16384` to limit peak compiler memory. The GUI processes use `LC_ALL=C.UTF-8`, `GDK_BACKEND=x11`, `GDK_SCALE=1` and `GDK_DPI_SCALE=1`.

The wrapper must surround the whole runner so the original binary and every mutation binary execute on a real display. The fixture records native wx version, display name, screen size and depth. It requires a 24-bit display large enough for its shown frame. It records executable identities for `Xvfb`, `xvfb-run` and `xauth`; it does not read or collect authentication-cookie files.

`--skip-mutations` is a development option and marks `verification_complete:false`. The full output directory must be collected and verified before the owning Colab runtime is released.

## Exact semantic controls

Twelve controls compile separate, uninstrumented copies of an entire original translation unit with one unique textual edit. Unchanged target translation units and the fixture are rebuilt uninstrumented for these controls. Each run must exit with its specific assertion, after the specified prefix of completed scenarios. An unrelated early failure cannot satisfy a control.

| Classification | Edit | Required observation |
|---|---|---|
| Policy restoration | Honor the supplied username constructor value | The current empty-value constructor assertion rejects it. |
| Injected fault | Replace the email hint with the phone hint | Hint mode 2 reports the wrong actual hint. |
| Injected fault | Request the username icon for the code control | The recorded code icon request differs. |
| Injected fault | Skip the code control's render call | The actual child panel remains at the wrong location after paint. |
| Injected fault | Drop masked text while revealing | Plain text does not receive the original value. |
| Injected fault | Drop plain text while masking | The masked field and getter lose the edit. |
| Injected fault | Read stale masked text in plain mode | The getter returns the wrong value after a plain edit. |
| Policy change | Preserve masked text in `ShowEncrypt` | The current clearing assertion rejects the alternative policy. |
| Injected fault | Leave the plain field uncleared | `ClearTxt` leaves actual text behind. |
| Injected fault | Keep the masked-eye bitmap while revealing | The actual bitmap pixels identify the wrong icon. |
| Injected fault | Disable explicit eye-position repair | The real sizer's relocation remains visible. |
| Injected fault | Disable paint-time eye-position repair | The eye stays displaced after actual paint. |

Policy controls demonstrate characterization sensitivity. They do not claim that honoring constructor input or preserving a password is inherently defective. The logs, complete modified sources, executed binaries and object files are retained. Original counter/JSON hashes are rechecked after all controls.

## Independent inventory and evidence

`source-obligations.json` is generated by parsing the complete original translation units independently of compiler coverage. It inventories 26 active explicit bodies: six in username `.cpp`, two in its header, eleven in password `.cpp` including its click lambda, zero explicit method bodies in its header, five in code `.cpp` and two in its header. Constructors/destructors can have multiple emitted ABI forms. Source-span matches are recorded separately from exact symbol matches.

The fixture translation unit is instrumented to record actual calls to original inline header methods. A declaration-only header with no compiler record has an unavailable line denominator, not a fabricated 0/0 coverage success. Uninstantiated bodies remain unobserved. Every raw GCC branch, including exception paths and separate inline emissions, remains in the evidence without exclusions. Normal ownership checks that never take their null branches are not manipulated to inflate coverage.

`results.json` binds original target/dependency sources, fixture files, source inventory, compile/link commands, every executed binary, object, `.gcno`, `.gcda`, raw gzip gcov JSON and log. Original source and fixture snapshots accompany it. `external_environment_dependencies` uses exact absolute path, SHA-256, byte length and role, with `artifact_retained:false` and `coverage_credit:false`. The three display roles are `display_server`, `display_launcher` and `display_auth_tool`; compiler/runtime/header roles match the DeviceData schema.

This is a nonhermetic component profile. The operating system, omitted system headers, fonts, GTK theme and complete SDK are not snapshotted. Input methods, hardware pointer delivery and external translation catalogs are not tested. Execution of every active body would not establish complete application coverage, all-platform coverage or permission to rebase.

For an allowed source-only inventory refresh in the local workspace:

```sh
/workspace/scratch/2643395b34b0/coverage-env/bin/python tests/flashforge/login_controls/inventory.py \
  --deps-prefix /workspace/scratch/2643395b34b0/apt-local/root \
  --resource-dir /workspace/scratch/2643395b34b0/apt-local/root/usr/lib/llvm-18/lib/clang/18 \
  --syntax-check-fixture
```

This command parses source and checks syntax; it performs no native compilation or execution.
