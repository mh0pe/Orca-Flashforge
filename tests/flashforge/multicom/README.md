# Original MultiComUtils characterization

`run.py` is an unchanged shared helper API used by other recovered suites.
The recovered utility suite's executable entry point is `run_suite.py`:

```sh
python3 tests/flashforge/multicom/run_suite.py \
  --deps-prefix /path/to/dependency-root
```

The complete original `MultiComUtils.cpp` is instrumented and linked without
dead-section removal. No target method is replaced. Typed network callbacks
and ordinary constructors/accessors of the actual declared network and manager
classes form the explicit external test boundary. Real Boost member objects,
wxWidgets UTF-8 conversion, and original wait/thread-pool support are used.
The assertion driver, collaborators, and support objects are uninstrumented.
An actual wx header is pre-included because the original utility declaration
depends on the application's include context for `wxString`.

The cases check missing network access, independent error-code expectations,
every wrapper's success/error output contract, exact arguments and timeouts,
all LAN fields, timestamp capture before a request, copied token/profile data,
integer-to-bool flags, append-only MQTT topics, empty/binary downloads, UTF-8
filenames, callback identity/cancellation, and borrowed material strings.

Controlled allocation failure exercises lazy manager construction, copying
returned payloads, cleanup during unwinding, and material-vector construction.
Failures are armed after the collaborator creates its result, so the target's
real copying and guard behavior is exercised. The injected failure disarms
itself before exception processing. Exceptions from the external C++ callable
boundary are also propagated through the original wrappers. The external
`time()` wrapper returns distinguishable values before and inside a request;
it does not replace the target's timestamp logic or claim real-clock coverage.

## Existing behaviors preserved

The tests intentionally expose, and do not repair, these original behaviors:

- Password, SMS-token, and SMS-code cleanup guards capture `nullptr` before
  the request fills the message pointer. The actual `freeString` callback is
  therefore invoked with null, while the returned message remains allocated.
- If password/SMS-token message assignment throws, the token guard has not
  been constructed yet, so that returned token also remains outstanding.
- MQTT common topics append to an existing output vector.
- Material mappings borrow source string storage without extending its lifetime.

The fixture verifies these outstanding allocations and then releases them
itself outside the target call. It does not silently count fixture cleanup as
production cleanup. Error-output tests use initialized caller sentinels and
do not establish safety for callers that leave token scalars uninitialized.

Five uninstrumented semantic mutants must fail assertions: lost LAN clearing,
wrong token field, lost download callback, wrong material slot, and incorrectly
cleared MQTT topics. Original profile hashes are verified after these runs.

The fresh Linux GCC run passed 85 cases and 494 assertions. It executed
179/179 emitted source lines, 154/165 raw branches, and 12/12 emitted functions.
The eleven unexecuted branches are compiler-marked exception edges and remain
in the denominator. They are not excluded or asserted unreachable.

`source-obligations.json` lists all twelve target definitions. Fresh results,
raw profiles, binary/log hashes, and mutation outcomes are kept in
`build/flashforge-multicom`. Missing branches remain visible without exclusions.
The suite does not claim proprietary protocol, hardware, GUI workflow,
Windows/macOS, arbitrary C++ equivalence, or full-fork coverage.
