# Homepage customization characterization

This suite executes the complete frozen homepage with its original Vue, Vue-I18n, Element Plus, jQuery, Swiper, helper scripts and CSS. It tests contributed commands, mounted state changes, native-message handling and the original request factory. It does not replace Vue state, computed behavior or template execution with a model.

**Status:** final execution passed; independent evidence review is pending. Development and superseded attempts are uncredited. The frozen report is `build/homepage-characterization/RESULT.json`, SHA-256 `bc75b412035fb4ff24d48204abdd6ad6ebe37020f18e8588d90f26f1990fb5d5`. `evidence-summary.json` binds the result, inputs and limits.

| Final execution evidence | Result |
| --- | ---: |
| Original-source cases / phases / actions | 50 / 131 / 177 |
| Passing assertions | 1,992 |
| Behavior assertions / integrity assertions | 1,511 / 481 |
| Exact changed/new function bodies executed | 34 |
| Positive observed V8 ranges / observed ranges | 116 / 117 |
| Defect-injecting mutants rejected by semantic assertions | 13 |
| Restoration controls passed | 3 |
| Finite paired phase comparisons | 6 |
| Bound artifacts / executed fixture inputs | 1,428 / 14 |
| Subprocesses / retained output streams | 19 / 38 |

There are zero unexpected assertion or execution failures. Passing characterization includes explicit expected failures in the application, including the named missing-query locale error, and is not evidence that those defects are fixed. Eighteen cases mark current failure behavior; they are not eighteen distinct confirmed product issues.

## Exact implementation scope

The source pin is `c45cc8216c184574c36873314ae7caea67c7a1ad`; the content reference is `70931e5321fa66966a5bfb251efca0e82307d427`.

| Target | Explicit changed or new bodies |
| --- | ---: |
| `home.js`: changed `OnInit`, `HandleStudio`, `GotoMenu`, `SetLoginInfo`, `ShowStaffPick` | 5 |
| `home.js`: five added native-command wrappers | 5 |
| `text.js`: `TranslatePageMyPoint` | 1 |
| First complete inline script: request factory, actual Vue setup, getters, host callbacks, lifecycle callbacks, actions and formatters | 23 |
| Total static inventory | 34 |

The other 23 top-level functions in `home.js` are structurally identical to the content reference after removing AST positions and literal raw spelling. The second keyboard/mousewheel inline script is inherited. The original `SetLoginPanelVisibility` function and a legacy dispatcher branch were deleted; those remain a separate deletion/integration obligation. The old dispatcher branch referred to a free `data` identifier, so reinstating it cannot be assumed equivalent to correctly dispatching the incoming argument.

The HTML is a modified existing page. Its first Vue application script and `text.js` are additions. Top-level translation data, initialization, added event attributes and Vue-generated template handlers are not part of the 34 explicit-function denominator. Loading a translation object does not establish correctness or completeness of every translated value.

## What actually executes

The DOM parses the complete original HTML. The runner evaluates its 18 external scripts and both complete inline script bodies in document order. Every inline body is bound to a unique substring, hash and UTF-16/byte interval in the original HTML. The original body `onload` code is delivered explicitly. Original scripts are neither reduced to copied functions nor rewritten for instrumentation.

The pinned runtime is Node v24.22.3 with V8 13.6.233.17-node.63, running in UTC. DOM behavior comes from jsdom 26.1.0 with 39 locked packages. The evidence verifies 1,233 installed package members against the retained npm archives. Vue 3.5.17, Vue-I18n 9.14.5, Element Plus 2.10.2 and the original jQuery 2.1.1 payload run as actual page dependencies.

The suite obtains the real mounted public proxy through the pinned Vue internal path `app._container._vnode.component.proxy`. This is an observation and invocation boundary, not a replacement implementation. Host messages, original global helpers, real Vue-bound DOM clicks and returned component methods reach the original code. Helper tests invoke the original lexical `createRequestHandler` factory and use actual `Vue.ref` objects. The mounted application's getters do not use that factory, so those helper tests are identified separately.

Two small DOM fixtures provide valid inputs for original helpers whose corresponding elements are absent from the current page:

- `legacy-panels.html` supplies the staff-pick/Swiper, mall and plugin-tip elements.
- `translation-probes.html` supplies matched, unknown and missing translation IDs. The current page renders points translations through Vue and has no corresponding points-key `tid` nodes.

These fixtures do not represent current-page UI integration. Staff tests execute the real original renderer and Swiper, including actual instance-identity preservation for duplicate host responses.

## Explicit boundaries

The suite records WX native-message attempts and can inject a native failure or synchronous native reply. It preserves both serialized message strings and parsed envelopes. Every injected host delivery is retained. It does not invoke the slicer's C++ receiver, contact shop endpoints or claim that those endpoints accept every emitted payload.

Time is fixed except for an explicit advancing-clock case. Long/string timeouts and intervals are recorded rather than allowed to run indefinitely. Short function timers and actual Vue scheduling remain active. Original local CSS is served from retained bytes; other resource I/O is blocked and recorded. ResizeObserver is an inactive boundary with no fabricated layout events. `window.open` is recorded. jsdom does not provide browser layout or a platform webview.

## Behavioral corpus

The declarative corpus contains 50 cases, 131 phases and 177 actions. Its expected values were authored from the frozen source and a separate read-only source oracle. The final missing-query case also uses a retained exploratory failure, inspection of the actual original vendor code and a minimal repair comparison to establish its explicit diagnostic oracle. Cases cover:

- Original initialization order, the five added native envelopes, sequence rounding, Unicode data, undefined serialization, cyclic-data failure and the real slicer user-agent gate.
- Actual login/menu refreshes, default/same/new avatars, text insertion, feature-hidden refresh, malformed host messages and logout.
- Successful, failed, null, malformed, unmatched, stale and duplicate network responses; actual rendered totals, cards and history rows; pagination and loading transitions.
- Actual benefits/channel DOM clicks, referral payloads, invalid-benefit guards, multipass queues, out-of-order replies and native-failure ordering.
- Query/storage translation fallback and the distinct API locale map.
- A real mounted login without any locale query: all five English-fallback requests, exactly the original Vue-I18n `Error` with message `23`, and the resulting loss of the rendered menu/username/points nodes.
- The actual request factory's success, failure, missing loading ref, malformed JSON, concurrent requests, duplicate IDs, synchronous-response race and behavior across real unmount.
- Original staff rendering, absent title attributes, real Swiper preservation/replacement, empty/malformed lists and legacy host dispatch.

Nonfinite values and `undefined` are represented explicitly. In particular, `NaN` is not silently serialized as `null`. Pending promises are observed after bounded real event-loop work and are never awaited indefinitely. The runner checks that every observed unhandled rejection is accounted for by an explicit phase expectation.

## Characterized failures and policy behavior

The suite preserves current behavior without changing production code. Distinct failure cases include mismatched recorded/emitted site IDs, FIFO URL/token associations under out-of-order responses, navigation with missing tokens, `NaN` history totals, discarded concurrent helper callbacks and points listeners surviving unmount. It also records a pending URL opening after logout and the missing-query locale rendering failure.

For the missing-query case, the original event assigns `null` to the actual I18n locale while independently using `en_US` for the API language-map fallback. The unchanged production Vue-I18n resolver rejects that locale type with error code 23. Actual Vue handles the render exception by replacing the component subtree with a comment. The case requires the exact named diagnostic, five unchanged request envelopes, retained component state, and absent menu/username/points DOM nodes. It does not treat an unexpected runtime error as a pass. Other unexpected error or warning diagnostics fail assertions; the deliberately injected native-helper failure has its own exact expected diagnostic.

Hidden-feature refresh, page retention across tab/size changes and API locale-map values are described as observed behavior. Their intended product policy or remote API acceptance has not been established by this suite.

## Mutations and restoration controls

Thirteen defect-injecting variants alter commands, payload shape, event delivery, avatar handling, staff title/instance behavior, response matching, loading cleanup, helper restoration, benefit guards, message ordering or translation fallback. Each must fail an identified semantic assertion without an execution/setup failure. Variant execution earns no additional coverage credit for original bytes.

Three separate restoration controls have their own declarative expectations:

1. `stable_site_id` reuses the recorded site ID. Under the advancing clock the outgoing ID then matches the pending ID. A `T+1` reply remains unmatched in both variants; a subsequent `T` reply removes the pending ID and opens the queued URL. The final reply corresponds to an actually emitted ID in the control, while the original accepts a stored ID it never emitted. The report compares the exact same declared and concrete host inputs and records the intentional outgoing-envelope difference.
2. `finite_total` applies a finite-value check. The missing-total result changes from typed `NaN` to zero. Its comparisons are restricted to the declared finite case.
3. `default_i18n_locale` uses `en` when the query locale is absent. The same login and concrete host inputs now produce no diagnostic, two real menu buttons, the username and the points board. All five API envelopes remain identical. The actual original Vue and Vue-I18n dependencies execute in both variants.

These repairs are not counted as rejected fault mutations, and neither is applied to production files. Finite comparisons do not prove JavaScript equivalence or a TurboLean refinement theorem.

## Evidence and interpretation

The final evidence binds original Git blobs, complete HTML/CSS/scripts, test fixtures, executable and parser identities, locked dependency archives and installed members, primary vendor metadata/tarballs, every subprocess stream, exact modified variant bytes and the original raw V8 profile.

Acorn 8.18.0 is obtained from the pinned Node executable's bundled source through an undocumented runtime exposure. Its source is retained and hashed. The inventory records both Acorn's function-value extent and complete method-property extent for `App.setup`; V8 joins must match an exact syntactic extent. No nearest-offset matching is used.

Observed V8 ranges are runtime observations. They are not a complete CFG, branch, statement or line denominator. Exact joins and positive body counts establish execution of all 34 explicit surviving changed/new bodies in this corpus. They do not establish that all possible paths, locale values, generated handlers or application integrations have been verified. This suite does not establish whole-custom-source 100% coverage or permission to rebase.

The `?? 0` suffix after `Number(data?.total)` remains visibly unexecuted. With the native `Number` function unchanged, the call returns a number, including `NaN`, rather than a nullish value. This explains the observed gap without claiming a formal infeasibility proof. The suite does not replace `Number` to manufacture a positive range count.

The evidence layout is:

- `RESULT.json`: final status, source/runtime pins, counts, process identities and artifact digest map.
- `runs/fork.json`: every original assertion, action, expected outcome and observed state/message/DOM result.
- `v8-precise-raw.json.gz`, `inventory.json`, `parser-source.cjs`, `coverage-observations.json`: raw runtime evidence and exact original-source joins.
- `mutation-controls.json`, `restoration-controls.json`, `finite-comparisons.json`: separately classified behavioral sensitivity checks.
- `dependency-provenance.json` and `vendor-verification.json`: reproducible retained-source identity checks, with no coverage credit from provenance alone.
- `development/` and `preparation/`: explicitly uncredited earlier work.

## Reproduction and offline verification

From a checkout retaining the frozen Git objects and completed evidence, use a fresh output directory:

```sh
python tests/flashforge/homepage/run.py \
  --build-dir build/homepage-rerun \
  --node build/homepage-characterization/node-runtime \
  --reuse-evidence build/homepage-characterization
```

The command reuses verified local files through hardlinks where possible, performs no dependency downloads and refuses to overwrite prior execution evidence.

To check all retained artifact hashes without rerunning the tests:

```sh
python - <<'PY'
from pathlib import Path
import hashlib, json
b = Path('build/homepage-characterization')
r = json.loads((b / 'RESULT.json').read_text())
assert r['status'] == 'passed'
for name, expected in r['artifact_sha256'].items():
    assert hashlib.sha256((b / name).read_bytes()).hexdigest() == expected, name
print('Verified', len(r['artifact_sha256']), 'retained artifact hashes')
PY
```

This detects drift against the report. It does not authenticate a report whose own digest has not been checked against the independent review receipt, and it is not a substitute for independent semantic review.
