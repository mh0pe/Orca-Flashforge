# Native notification and keyboard API review

The source materializations and their individual hashes are in
`wx-source-review.tar.gz`. `SOURCE_URLS.json` identifies public upstream files;
the Cocoa and MSW keyboard subdirectories retain the independent review's URL
and hash receipts. These review bytes do not replace the SDK's separately
verified official release digest or any actual runtime result.

## Public API and balanced lifetime

`ForwardEnableTextChangedEvents(bool)` is public in official wxWidgets 3.0.0
and 3.0.5.1 `include/wx/textentry.h`. Both retained files have SHA-256
`740d0025f67e94b7016a3048f400ea41160f0603890ff57f98aad743131d5a40`.
The API explicitly supports forwarding from a composite to a wxTextCtrl and
calls the common suppression/resume counter. It remains available in the
retained 3.1.0, 3.2.4 and 3.2.12 headers. This establishes API availability,
not runtime validation of all older wx versions.

The guard is constructed after `wxEventBlocker` in both WriteText and AppendText.
Reverse destruction restores native delivery while the wx blocker remains
installed. Both scopes end before FinishNativeEdit and any public callbacks.
The guard is noncopyable and balances disable/enable on normal return and stack
unwinding. No sticky suppression flag, deferred application callback or native
selection/value rewrite was introduced.

## Backend notification behavior

- GTK 3.2.4 and 3.2.12 block/unblock `wx_gtk_text_changed_callback` on
  `GetTextObject()`, which is the text buffer for a multiline control. Blocking
  prevents its keypress-deferred pending flag from being set. Unblocking emits
  no event and does not flush a pending flag. The existing wx event blocker is
  retained because an empty native WriteText can explicitly send a wx event.
- Cocoa's backend toggle is a no-op, but the common nesting counter suppresses
  WriteText's synchronous `SendTextUpdatedEventIfAllowed` after its own inner
  EventsSuppressor returns. Restoring the outer counter does not send an event.
- MSW's toggle sets the native update count to -2. Its UpdatesCountFilter accepts
  this state during the native operation, then resets the count at native return.
  Restoring native delivery emits nothing. The wx blocker remains installed
  throughout that restoration to cover explicit and port-specific sends.

The calls still perform their native selection, caret and undo operations.
Accepted values are not rewritten in FinishNativeEdit, preserving native undo
history. Direct writes, rejected writes, callback values and subsequent native
typing remain covered by the actual GTK fixture.

## Native keyboard diagnostics and limits

Pinned wxWidgets 3.2.12 common `Char` calls key down/up without pumping and
returns true without propagating their results. Cocoa DoKey ignores the passed
modifier mask, creates and posts a CG keyboard event, and does not attach an
explicit Command flag to V. This supports separating the modifier and character
phases, but does not prove that timing alone explains the original native
failure. The next actual Cocoa paste assertion remains decisive.

The fixture uses WXK_CONTROL, which maps to Command on Cocoa and Control on MSW
and GTK. Cocoa wxGetKeyState reads combined-session native key state. MSW maps
the same key to VK_CONTROL and checks the GetAsyncKeyState high bit. A positive
held observation is required before the V events. MSW DoKey itself invokes the
void keybd_event API and always returns true, so its bool return does not report
an operating-system injection failure. A false up-state observation alone also
cannot distinguish release from inaccessible state.

The cleanup guard remains armed until the corresponding native release check
passes. It attempts both applicable releases even if one attempt throws, never
throws from destruction and does not invoke a test assertion while unwinding.
The fixture retains the real native gesture and all final value, counter, caret,
event identity and propagation assertions. No direct production handler is
invoked in place of keyboard input.

Independent review of the actual production guard found no blocking issue at
SHA-256 `31acf5c7762074f500cb1496af9999b3f2cacf09f43cb7919b6a677d3e098293`.
Actual GTK positive and restored-boundary runs are recorded separately. The
new guard and phased keyboard fixture have not yet executed on native MSW or
Cocoa in this receipt.
