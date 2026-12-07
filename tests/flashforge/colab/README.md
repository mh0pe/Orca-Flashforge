# Coverage with the official Colab CLI

This workflow uses Google's `google-colab-cli` package. The CLI installation
tested in this workspace is version 0.8.0. It prepares and uploads the exact test
overlay, runs the unchanged production fork on a CPU runtime, and downloads
hash-verified evidence. It does not create or require a browser notebook.

## Authentication

Authenticate at a terminal that you control and that will run the CLI. The
default OAuth flow opens Google's consent URL and asks for the returned
authorization code in that terminal. Complete that step directly; do not put
the authorization code or an access token into chat.

```sh
python3 -m venv colab-cli-env
colab-cli-env/bin/python -m pip install google-colab-cli==0.8.0
colab-cli-env/bin/colab --auth=oauth2 whoami
```

OAuth credentials are stored by the CLI using the operating system keyring.
Where that keyring is unavailable, use Google's Application Default Credentials
flow instead. The scopes below are the documented scopes required for Colab:

```sh
gcloud auth application-default login \
  --scopes=openid,https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/userinfo.email,https://www.googleapis.com/auth/colaboratory
colab-cli-env/bin/colab --auth=adc whoami
```

`colab auth` is a separate operation for credentials inside a running VM. It does
not resolve missing credentials for the CLI itself. This workflow neither
extracts credentials from other applications nor changes authentication rules.

## Prepare a job from the repository

Use Python 3.11 or newer. This step runs locally and does not allocate a runtime:

```sh
python tests/flashforge/colab/cli.py prepare \
  --output build/colab-job \
  --jobs 1 \
  --turbo-binary /absolute/path/toolchains/bin/turbo-lean
```

The optional `--components` flag also runs the smaller native, localization and
translation-conversion suites. With TurboLean, it also runs the five protocol
contracts and nine texture contracts with their native comparisons. The configured
compiler job count also applies to the conversion suite. The default focuses on the large
original-core build, its native cases and negative controls. Supplying the verified TurboLean executable adds
the seven core contracts and native-output comparisons. The uploaded Linux
executable requires glibc 2.39 or newer; an incompatible runtime is reported as a
failure. It is never substituted with a fake verifier or silently credited.

For the complete DeviceData suite, prepare a dedicated component job:

```sh
python tests/flashforge/colab/cli.py prepare \
  --output build/colab-device-data-job \
  --component-only device_data
```

This profile installs system GCC, wxWidgets and Boost, checks out the same frozen
production revision, and runs the original-source assertions plus all six
semantic mutation controls. It uses the same foreground CLI execution,
readiness deadline, exact input validation and verified export/cleanup flow.
The profile is explicitly recorded as `component_only`. It cannot be combined
with `--components` or `--turbo-binary`; the core and formal pipeline has its own
execution record. The fixed component names are `device_data`, `login_controls`,
`toggle_controls`, `button_controls`, `choice_controls`, `progress_controls` and
`ffutils` and `scroll_controls`.
Compiler and system-library identities are recorded as external dependencies
with their reconstruction limits. Source, test fixtures, executed binaries,
objects, compiler notes, runtime counters and raw coverage remain required
retained artifacts.

For the real wxGTK username, password and verification-code controls, use
`--component-only login_controls` with a fresh output directory. This profile
installs wxGTK, Boost headers, Eigen, Xvfb and xauth, then runs the complete native
suite under `xvfb-run -a` with a 1280 by 1024 display and TCP listening disabled.
It requires all three display executables before starting the suite. Their
identities are explicit external environment references; Xauthority cookies
are not collected. The original controls, source assertions, semantic controls
and raw GCC coverage use the same retained evidence and production guard rules.

For the real text and bitmap toggle controls, use `--component-only
toggle_controls` with a fresh output directory. It uses the same real wxGTK,
Xvfb and xauth profile. The whole original translation unit and its inline
destructors are measured by the suite; all 22 controls must fail their exact
declared assertions after the expected completed-scenario prefix. The strict
assessor requires retained control sources, binaries and execution logs, and
rejects skipped controls, missing verification flags and legacy boolean-only
rejection records for this suite. Preparing or selecting this profile grants no
native execution or coverage credit.

The button and choice profiles use their explicitly declared Linux subsets.
Their original full scenario and control definitions remain in the input,
and the result records which platform scenarios were not executed. They do not
establish full widget or cross-platform coverage. The progress profile uses
the original progress renderer and actual wxGTK drawing under the same display
wrapper; a failed native expectation remains uncredited until a separate,
reviewed run succeeds.

For the original scrolling button and its real base control, use
`--component-only scroll_controls` with a fresh output directory. This profile
uses the genuine wxGTK/Cairo display dependencies and installs the DejaVu font
used for the bounded native text-width admission. Actual timer deliveries,
painted pixels and all 32 exact controls must pass before the selected profile
is complete. The constructor state before the public label initialization,
unforced branches, base/icon paths and other platforms remain obligations.
Preparing this profile supplies no execution or whole-source coverage credit.

For the original FFUtils translation unit, prepare a fresh job with
`--component-only ffutils`. The bootstrap installs the source-derived initial
wxGTK, GTK, libcurl, OpenSSL, Boost, Eigen, TBB, cereal and font dependencies,
and passes the owned export root explicitly as `--job-work-root`. The runner
uses the retained, hash-pinned generated build header and the real application
PCH. Compilation and linking must establish the actual dependency closure.
No mutation-skip option or alternate generated header is supplied by this
profile. Its business, text and loopback HTTP cases are a limited Linux lane;
application-dependent methods, inactive platforms and unforced input paths
remain obligations even when section garbage collection leaves them unlinked.

The input archive contains only `tests/flashforge/` and six explicitly declared
inherited test compatibility repairs. The fourth repair, `tests/test_utils.hpp`,
passes the OBJ loader's actual `ObjInfo` and message output arguments. The final
two repairs disambiguate the inherited Clipper polygon insertion and use the
current raster pixel/resolution type names. Legacy three-repair archives and
previous explicit four-repair archives retain their original narrower path
allowances. No repair changes a production source file or a test assertion.
Every member has a byte count and SHA-256. Production
source changes, undeclared members and unsafe archive paths are rejected.
The remote checkout is pinned to
`c45cc8216c184574c36873314ae7caea67c7a1ad`.

The prepared folder is portable. It contains `cli.py`, `bundle.py`, `remote.py`,
the test archive and, when requested, the exact TurboLean binary. Copy the whole
folder to an authenticated terminal, then run its own `cli.py` with `--output`
pointing to that folder. The driver resolves local session state and uploads
from its current location; no path to the preparing machine is required.

```sh
python /path/to/copied-job/cli.py start \
  --output /path/to/copied-job \
  --colab /absolute/path/colab-cli-env/bin/colab --auth oauth2
```

## Start, inspect and collect

Use the same output directory for every command. Select `--auth adc` instead
where ADC is the configured authentication method.

```sh
python tests/flashforge/colab/cli.py start \
  --output build/colab-job \
  --colab /absolute/path/colab-cli-env/bin/colab --auth oauth2
```

The driver creates a uniquely named CPU session, uploads the prepared files and
runs the build through `colab exec --timeout 0`. The actual build remains an active kernel
execution and streams its progress. `--timeout 0` disables the CLI's default
30-second silence timeout; each build step still has its own recorded timeout.
Runtime availability and account entitlement are determined by Colab;
the driver does not purchase credits, change subscriptions or request a GPU.

After one allocation, the initial uploads share a 300-second readiness budget.
Temporary 502/503/504 responses, connection failures and timeouts retry the same
upload to the same runtime. Each attempt is limited to 60 seconds or the remaining
budget, whichever is smaller, with at most 10 seconds between attempts. The
original command, exit or timeout error, output log and log digest are retained
in `job.json` and `readiness-*.log`. Known credential fields, including runtime
proxy tokens in HTTP error URLs, are redacted before logs are written. HTTP status
and other diagnostics remain intact. Authentication and validation failures take
precedence over incidental retry-related text and are returned without repeated
requests. HTTP retries require a recognizable error or status context.

A readiness failure retains the runtime. Running `start` again resumes uploads
on that owned runtime without allocating another. Once kernel launch has been
attempted, use `status` and `collect` instead of starting again. A failed allocation
is recorded as uncertain and cannot be repeated automatically; inspect the
official CLI session list before resolving that state. Prepared folders made by
older driver versions retain their original behavior, so prepare a fresh folder
to use these changes.

CLI version 0.8.0 can return exit status zero after a kernel-side error. The
driver downloads the launcher's saved process result after `exec` and requires
a completed bootstrap with exit status zero. It records the CLI and bootstrap
exit statuses separately. Missing, failed, unfinished or mismatched launch
records leave the session available for inspection and evidence collection.
Other control and file-transfer subprocesses have a 30-minute timeout because the
installed CLI's transfer client does not bound HTTP requests. Initial uploads use
the shorter readiness budget above. Foreground `exec`
uses the bootstrap's per-step time limits; it is not cut off by that local
transfer timeout.

For automation that records the driver's live terminal output, use the exposed
`redact_sensitive(text)` helper on each stdout/stderr line before displaying or
saving it. The installed CLI can otherwise echo token-bearing HTTP error URLs
from status, download and execution operations. Readiness logs already apply
this redaction internally.

From a second terminal, inspect the recorded job state:

```sh
python tests/flashforge/colab/cli.py status \
  --output build/colab-job \
  --colab /absolute/path/colab-cli-env/bin/colab --auth oauth2
```

After the job finishes, including a failed build, collect its evidence:

```sh
python tests/flashforge/colab/cli.py collect \
  --output build/colab-job \
  --colab /absolute/path/colab-cli-env/bin/colab --auth oauth2
```

For a host with limited free disk, collect the validated ZIP without extracting
the original objects and other evidence:

```sh
python tests/flashforge/colab/cli.py collect --archive-only \
  --output build/colab-job \
  --colab /absolute/path/colab-cli-env/bin/colab --auth adc
```

Collection writes a fresh `collection-*` directory, checks available disk against
the declared archive size, and verifies the downloaded archive and every member's
recorded digest. The archive manifest and payloads are streamed and validated even
with `--archive-only`. Normal collection additionally checks free disk against all
uncompressed members before extraction. Both space checks retain a 16 MiB reserve.
Only a complete, verified export permits releasing the session created by this
job. Collection does not stop unrelated sessions. If the remote job is still running, collection refuses
to treat it as a completed result. Preserve the failure artifacts when a build
fails. An explicit cancellation can release this job's session with the `stop`
action. Missing exports, export-integrity errors, failed downloads or extraction,
and insufficient local disk leave the runtime available for recovery. Failures
before the bootstrap can create an export retain the launch exit record and driver
log, but remain incomplete and never stop the runtime implicitly. A failed build
with a complete verified export is collected successfully as failed evidence and
can release its runtime. Archive-only collection records that extraction was not
requested.
Status uses the CLI's session-status and file-download operations, without
queueing another kernel execution behind the active build.

## What the remote run records

The remote runner records OS and Python identity, actual package versions,
compiler and gcov identity, the original CMake build result, original link
attempts, any real dependency-module substitutions, unchanged-source checks,
test results, mutation controls and proof results. CGAL 5.4 and Lean 4.35.0
downloads are verified against fixed SHA-256 values. The original CGAL 5.4
package headers are installed using the source-bound helper before configuration;
the installation manifest is retained. Lean occupies the exact canonical
`ELAN_HOME/toolchains/leanprover--lean4---v4.35.0` directory required by the
tested TurboLean toolchain resolver.

Colab's default Python can differ from the distribution interpreter supported by
the installed `python3-venv` package. The runner reads that package's actual
`dpkg-query -W -f=${Depends} python3-venv` output, requires exactly one well-formed
`python3.X-venv` dependency, and selects the corresponding versioned executable
under `/usr/bin`. It verifies the executable's reported Python version and usable
`ensurepip` in an isolated probe, then creates the virtual environment with that
executable. Dependency output, probe output, executable and `ensurepip` hashes
are retained in `logs/venv-interpreter-selection.json` and the environment
record. The default Python symlink is not changed. Missing, ambiguous or
inconsistent interpreter evidence remains a recorded bootstrap failure.

Coverage evidence includes original compiler notes, runtime counters, raw GCC
branch JSON, test sources, object files, archives, executed suite binaries and
logs. Report-declared artifacts are included regardless of file extension,
including `fixture-source.cpp` and `runner-source.py`. Missing or changed bound
artifacts turn the export into a failed result. External dependencies are
identified separately with their checked hashes. Negative-control binaries
explicitly retired by their runner remain identified as retired.
Failed compilation
or proof checks remain failed results. Preparing a bundle or merely compiling
an archive does not establish test coverage.

The job is one Linux configuration. Windows, macOS, native GUI behavior, other
unmeasured source and unexecuted exception paths remain separate obligations.
Use the repository's `assess.py` to validate and aggregate downloaded evidence.
Do not report a full-scope percentage from only the emitted functions in these
suites.

## Local transport checks

```sh
python tests/flashforge/colab/test_contracts.py
```

These checks exercise malformed manifests, ZIP aliases and symlinks, destination
symlinks, artifact corruption, interrupted commands, incomplete compilation,
portable prepared folders and owned-session cleanup. They use local temporary
fixtures and subprocesses. They neither authenticate nor allocate a Colab
runtime and do not establish remote build success.
Readiness checks inject transient and permanent failures, a shared deadline,
uncertain allocation and same-session resumption. Collection checks exercise
archive-only payload verification, missing or corrupt exports, low disk space
and extraction failures while checking that evidence and owned runtimes remain
available when collection cannot finish.
