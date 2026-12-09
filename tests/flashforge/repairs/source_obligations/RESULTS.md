# Source-obligation repair results, December 8, 2026

The repaired production code passed fresh native and Python execution. The
original frozen-source gate and its historical coverage counters are unchanged.

| Run | Result |
| --- | --- |
| GLB native production suite | 62 cases, 327 assertions passed |
| GLB regression controls | All 6 rejected at their nominated assertions |
| Native CMake build and CTest | Built and passed on Linux |
| Repaired localization suite | 38 cases passed; both original-defect controls rejected |
| Repaired localization statements | 587 / 587, no exclusions |
| Repaired localization branch arcs | 272 / 272, no exclusions |
| Paired original localization run | 34 cases; 586 / 587 statements; 272 / 274 arcs |

The native run used GCC 13.3.0, wxGTK 3.2.4, standard-library assertions and the
undefined-behavior sanitizer. Both the `getWrapType` wrapper and conversion
lambda have every observed body line executed, 25 / 25 combined. Raw compiler
branches, including logging and exception edges, remain in the report and are
not claimed complete.

The paired Python runs used Python 3.12.16 and the retained coverage.py 7.6.1,
openpyxl 3.1.5 and polib 1.2.0 dependency pins. The exact original source still
shows the known missing statement at `convertXlsxToMultiPo.py:20` and missing
arcs `19 -> 20` and `AutoMergeXlsx.py:50 -> 39`. Both source changes remove the
underlying defects rather than awarding coverage to unreachable original code.
An earlier coverage.py 7.10.7 run also passed, with 270 reported branch arcs.
That version-specific denominator is not combined with the pinned run.

## Evidence

- [Final native report](evidence/native-results.json), [execution log](evidence/native-tests.log),
  and [raw GCC coverage](evidence/CMLoadGlb.gcov.json.gz).
- [Repaired Python report](evidence/localization-results.json),
  [coverage](evidence/localization-coverage.json), and [test log](evidence/localization-tests.log).
- [Paired original Python report](evidence/original-localization-results.json)
  and [coverage](evidence/original-localization-coverage.json).
- [CMake build](evidence/cmake-build.log), [CTest](evidence/cmake-ctest.log),
  and [native package versions](evidence/colab-packages.tsv).
- [Independent source/fixture review](evidence/source-review.json).
- [Full native archive identity](evidence/native-archive.json): 79,166,069 bytes,
  SHA-256 `515022119320b47ed070a9b76f703eaf787beb81699641aab4dedf037449b290`.

The full archive includes exact binaries, object files, profiles, fixtures,
compiler commands, mutation source copies, and the source snapshots needed to
review the run. It retains the first run marked failed because the strip
regression control hit an earlier count assertion, the subsequent accepted
60-case run, and the final 62-case run with shared-image and retry coverage.
The fixture was changed to check the explicit winding oracle before counts;
the assertion expectation was not weakened. A transport-timeout retry was
stopped by the existing fresh-directory guard and did not overwrite evidence.

Windows and macOS execution are not established by these Linux results. The
standalone CMake target and portable fixture watchdog are prepared for those
native CI runs. Other native functions, platforms, application integration and
unrelated characterized localization defects remain separate obligations.

## First native CI fixture findings and correction

The first GitHub CI run at `17bc6de1c7eb621c27383e53bf43d31682b6f1e7`
reported full localization line/arc execution but correctly failed its
behavioral gate on all three operating systems. The retained reports below
contain the actual assertion failures. The optional XML writer was an
unrecorded fixture dependency: openpyxl's stdlib writer saved a literal CR,
which XML input normalization changed to LF before production read the cell.
A direct reproduction with openpyxl 3.1.5 establishes the difference between
the stdlib writer and lxml 6.1.1. The Windows run also exposed the platform's
`PermissionError` for opening a directory as a file, where the inherited test
expected POSIX `IsADirectoryError`.

The derived fixture now encodes CR character references in input worksheet XML
and checks the exact native directory-open exception. The production CR
escaping assertion and destination-preservation checks remain intact. The
original test file, production source, baseline reports and first CI failures
are unchanged. The runner now prints failures/errors and records its XML
backend and relevant dependency versions.

Fresh Linux runs with each writer passed **39 cases**, **587 / 587 statements**,
**272 / 272 branch arcs**, and both original-defect controls. The extra case
verifies the fixture's raw XML and exact CR/CRLF workbook round trip. These
local runs do not establish that the corrected fixture has executed on native
Windows or macOS; the follow-up CI run must supply those results.

- [XML writer reproduction](evidence/localization_portability/backend-reproduction.json).
- [First Linux CI failure](evidence/localization_portability/first-ubuntu-results.json),
  [first macOS CI failure](evidence/localization_portability/first-macos-results.json),
  and [first Windows CI failure](evidence/localization_portability/first-windows-results.json).
- [Corrected stdlib-writer run](evidence/localization_portability/etxml-results.json)
  and [corrected lxml-writer run](evidence/localization_portability/lxml-results.json).

## Windows transport-newline follow-up

The next native run, [48181794495](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48181794495),
tested head `7824949f9a6744f8a258a33b3c34827c62fb1833` through PR merge commit
`bb086c7213322dde094621a61980a3698abd8438`. The 39-case localization suite passed
on Linux and macOS. Windows correctly failed three assertions: the stdlib
writer's text-mode LF-to-CRLF conversion added transport CR characters, and
the prior fixture normalization encoded those as data. The new exact
CR/CRLF/LFCR oracle exposed the error. Both original production-defect controls
continued to reject their restored source defects.

The [unchanged Windows report](evidence/localization_transport/windows-ci-results.json)
records `et_xmlfile.xmlfile`, lxml disabled, et-xmlfile 2.0.0, and the exact
expected/actual values. The [transport reproduction](evidence/localization_transport/transport-reproduction.json)
uses the real et-xmlfile serializer with explicit LF and CRLF text streams. Its
CRLF result under the old fixture transformation matches the Windows artifact
exactly. This is a controlled local reproduction of the transport difference,
not a new native Windows run.

The derived fixture now restores multiline input cells from their original
row values before byte serialization. It preserves data CR using XML character
references and does not depend on identifying the writer or host platform.
The earlier exact oracles remain unchanged; a separate test varies the XML
transport newline encoding. Fresh local runs with each XML writer pass
**40 cases**, **587 / 587 statements**, **272 / 272 branch arcs**, and both
original-defect controls. At that checkpoint, the fixed fixture still required
a follow-up native Windows run.

- [Fresh stdlib-writer result](evidence/localization_transport/etxml-results.json)
  and [fresh lxml-writer result](evidence/localization_transport/lxml-results.json).
- [Independent fixture review](evidence/localization_transport/source-review.json).

## Production XLSX carriage-return preservation

Native run [48184836772](https://github.com/mh0pe/Orca-Flashforge/actions/runs/48184836772)
subsequently confirmed the 40-case input-fixture correction on Linux, macOS and
Windows, each with 587 / 587 statements, 272 / 272 arcs and both controls
rejected. Those runs preceded the production exporter change below.

Direct production probes then established a separate defect in both XLSX
exporters: the stdlib XML writer changed data CR and CRLF during export.
The same original functions preserved them when lxml was installed. The shared
`XlsxWriter.py` adapter now supplies binary worksheet serialization and CR
character references while retaining openpyxl's existing cell/type/formula and
package writers. It closes the XML generator and archive when serialization
fails and refuses unsupported workbook modes before touching a destination.

| Fresh repaired run | Cases | Statements | Branch arcs | Original-defect controls |
| --- | ---: | ---: | ---: | --- |
| stdlib XML backend | 45 passed | 618 / 618 | 278 / 278 | All 4 rejected |
| lxml XML backend | 45 passed | 618 / 618 | 278 / 278 | All 4 rejected |

These are local Python 3.12.16 measurements of **thirteen** source files.
The extra source file and two import statements change the denominator; the
results do not replace or add coverage credit to the accepted 587 / 272
twelve-file snapshots. Native Windows/macOS validation of this new production
writer remains a follow-up CI obligation.

The five new regressions cover both actual exporters, mixed control characters
and ordinary rows, exact unrelated ZIP members and ordinary worksheet bytes,
numeric/boolean/date/string/formula types, charts, comments, hyperlinks, mode
guards and a real timezone-aware-cell failure. Save timestamps are explicitly
normalized only for the independent package-content comparison. The two new
original-source controls force and verify `et_xmlfile.xmlfile`, including when
the positive run uses lxml.

- [stdlib results](evidence/localization_export/etxml-results.json),
  [lxml results](evidence/localization_export/lxml-results.json), and
  [independent source/test review](evidence/localization_export/source-review.json).
- [Paired original/fixed probe manifest](evidence/localization_export/paired-probes.json)
  and its four raw result files retain exact source hashes, input/output hashes,
  cell values/types and the ordinary-row checks. Original/std-lib probes expose
  the loss; original/lxml and both repaired probes preserve all expected cells.
- Raw positive coverage JSON is retained as `etxml-coverage.json.gz` and
  `lxml-coverage.json.gz`; complete databases, fixtures and control sources are
  retained in the accompanying execution archive.

The adapter is verified against openpyxl 3.1.5's internal writer interfaces.
Its compatibility and preservation tests are part of the dependency contract.

## Worksheet ZIP-format compatibility follow-up

The first production adapter streamed worksheets directly to ZIP entries with
ZIP64 forced because their final sizes were unknown. A subsequent format check
observed extraction version 45 and local ZIP64 extra fields for small sheets,
where the standard openpyxl writer emitted version 20 with no ZIP64 fields.
The [primary XlsxWriter documentation](https://xlsxwriter.readthedocs.io/workbook.html#workbook-use-zip64)
describes possible Excel repair prompts for Python ZIP64 output. This is a
documented compatibility risk; Excel application behavior was not measured.

The adapter now writes the same CR-preserving binary XML into a named temporary
file, closes it, and uses the original `ZipFile.write` route. This restores the
existing known-size ZIP64 selection and file-permission policy. Temporary
directories and files close and clean up on serialization errors, and failed
worksheet serialization does not add a partial worksheet entry to the archive.

The strengthened regression compares ZIP extraction/create versions, platform,
permissions, compression, flags and extra fields for every package member.
For the ordinary worksheet it also compares the complete local header, file
name, sizes, CRC and extra bytes, excluding only the native save timestamp.
Both actual XML backends match the standard writer exactly. Restoring the
prior forced-ZIP64 adapter fails the new container-policy assertion on both
backends while worksheet content hashes remain identical.

Fresh local runs still pass **45 cases**, now measuring **621 / 621 statements**
and **280 / 280 branch arcs** across the thirteen source files. All four original
defect controls remain rejected. These measurements are separate from the
retained 618 / 278 and 587 / 272 snapshots. The new tempfile variant requires
its own native Windows/macOS CI verification. Large-sheet behavior delegates
to the original known-size archive writer; no multi-gigabyte execution is
claimed here.

- [Observed original/prior/fixed ZIP headers](evidence/localization_zip/comparison.json).
- [stdlib results](evidence/localization_zip/etxml-results.json),
  [lxml results](evidence/localization_zip/lxml-results.json), and
  [independent review](evidence/localization_zip/source-review.json).
- The two forced-ZIP64 control logs and compressed raw coverage JSON remain in
  the same evidence directory; the complete execution archive includes every
  generated workbook and exact compared writer source.

## Native run 48189270926 and converter linkage correction

The run tested public head `dd37056e22c07c765f5eb0b1c90d796ebde43a0d`
through merge checkout `016281b6191d9be89ef5d904c8927386f6db0e5a`.
Both localization XML backends passed all **45 cases**, **618 / 618 statements**
and **278 / 278 branch arcs** on Linux, macOS and Windows. All four original
defect controls were rejected in each run. These receipts describe the first
export adapter, before the separate binary-tempfile compatibility follow-up.
The profile helper passed **166 cases / 4,027 assertions** and the guide passed
**33 cases / 237 assertions** on all three platforms.

Linux and macOS also passed the native OBJ **1,667 cases / 5,918 assertions**
and GLB **62 cases / 327 assertions**. Windows compiled the converter sources,
then failed linking Boost.Log. No Windows converter behavioral pass is credited
for this run. [The native component receipt](evidence/native_ci_48189270926/component-summary.json)
retains the exact source, reports and failure hashes.

Both standalone converter targets had forced `BOOST_LOG_DYN_LINK` even though
the Windows package selected static archives. Read-only inspection of the
official MSYS2 1.92.0-4 archive, checked against its published SHA256, confirms
that the linked `.a` exports the static `v2s_mt_nt62` ABI; the separate `.dll.a`
exports the requested dynamic `v2_mt_nt62` imports. Its CMake targets already
propagate the appropriate static or dynamic definitions. The fixture targets
now inherit those definitions without overriding them. No Windows API target
version or production converter source was changed.

Real Linux Boost.Log link-and-execution probes pass with either static or shared
imported targets; restoring the forced dynamic macro against the static target
fails linking as expected. [The diagnosis and probe record](evidence/native_ci_48189270926/linkage-diagnosis.json)
binds the exact package, archive symbols, imported-target definitions, native
failure logs and probe commands. Windows execution of the corrected fixtures
requires the next native run.

## Native verification of the ZIP and Boost fixes: run 48193392761

This run tested public head `4b26d4c6d333a33a99ccc4cb230d63351a2da462`,
tree `752d08a3ed86314aeb8b0964a19ac97263e7d315`, through merge checkout
`36c0994c42221f0fe4037988564dbfa98fe46f48`. All components below passed
on native Linux, macOS and Windows with the same repaired production source.

| Component | Result on each platform |
|---|---|
| OBJ production units | 1,667 cases / 5,918 assertions |
| GLB production units | 62 cases / 327 assertions |
| Profile metadata | 166 cases / 4,027 assertions |
| Actual guide page | 33 cases / 237 assertions |
| Localization with et_xmlfile | 45 cases; 621 / 621 statements; 280 / 280 branch arcs |
| Localization with lxml | 45 cases; 621 / 621 statements; 280 / 280 branch arcs |

Every localization run rejected all four exact original-defect controls. The
two original exporter controls selected and verified et_xmlfile even when the
positive run used lxml. All six production source-hash maps agree with the
committed binary-tempfile implementation. Its package-preservation regression,
including ordinary ZIP headers, permissions, formulas/types, unrelated members,
CR/LF values and error cleanup, now passes on all three platforms.

Windows converter binaries now link and execute with the selected static Boost
logging targets. This resolves the demonstrated static/DLL configuration
conflict. The verification concerns these CONFIG imported targets; older
FindBoost module-only configurations were not tested.

[The final component receipt](evidence/native_ci_48193392761/component-summary.json)
records the native binary hashes, source/test hashes, counts, backend identities,
original controls, raw-report hashes and official artifact digests. Compressed
copies preserve the raw component reports and logs without changing their bytes.
The complete native artifacts retain exported coverage JSON, compiled binaries,
original-control logs and exact source hashes. Their extension allowlist omitted
the Python control-source copies and hidden coverage databases, and the test
lifecycle removed its temporary workbooks after the assertions. The separate
paired-export and ZIP-probe execution archives retain the complete control-source
copies and generated workbook specimens used in those source-bound probes.

The overall workflow still failed the separately owned FFTextCtrl integration
step on macOS and Windows. This receipt does not claim complete application
execution, full custom-source coverage or final rebase eligibility. It preserves
the earlier 618 / 278 and 587 / 272 measurements as separate historical evidence.

## Exact-source verification with retained databases: run 48197440048

Public head `57f82d2cae27986e619e1264a6e7e6731ea906ae`, tree
`2056fee42a1e3316a1717d99bd90dba8edcaff33`, was tested through merge checkout
`f71c28246389c4b6cc54d89907fcbf3b4246747f`. The production components in this
receipt were unchanged. All three native platforms again passed OBJ
**1,667 / 5,918**, GLB **62 / 327**, profile metadata **166 / 4,027** and guide
**33 / 237** cases/assertions. Each localization backend passed **45 cases**,
**621 / 621 statements** and **280 / 280 branch arcs**, rejecting all four
original-defect controls.

The revised artifact allowance retained all **six Python coverage databases**
and **312 Python control-source copies**, alongside the reports and logs.
Read-only verification checked every database against its recorded SHA256,
then re-analyzed it using pinned coverage 7.6.1 and the exact production source
hashes. The resulting executed/missing lines, executed/missing branch arcs,
excluded lines and totals match every exported report. The original database
bytes remained unchanged. Coverage's parser handles multiline-statement arc
normalization, so the verifier does not confuse raw physical arcs with exported
logical arcs.

For each backend, all 52 copied control files match the repaired source map
with exactly the nominated file restored from the immutable original commit.
The corresponding original-control logs also match their recorded hashes.
These checks validate retained evidence; they do not rerun the production tests
or add coverage credit to the original source.

[The component and retention receipt](evidence/native_ci_48197440048/component-summary.json)
includes per-platform hashes and counts. The directory retains compressed
database bytes, raw reports/logs, six verification receipts and the
reproducible read-only verifier. Complete native artifacts contain the verified
control-source copies. Temporary workbook cleanup remains unchanged.

The workflow still failed the separately owned text-control step on macOS and
Windows. A [read-only Cocoa modifier review](evidence/native_ci_48197440048/cocoa-modifier-source-review.json)
binds the exact wxWidgets 3.2.12 primary-source URLs and hashes, distinguishes
the observed ordinary-`v` input from the inferred modifier-timing cause, and
records the bounded native gesture and cleanup recommendation. That review
does not claim the proposed gesture has passed a native rerun.

## Native component verification after the text-input repair: run 48202003750

Public head `24dd0a1046083e6b5639f2970fd0473dd51f2521`, tree
`677a4cf4def4860b0a4583bd64b6ab8996c80064`, was tested through merge checkout
`db94e52c1cc152bc21d51a827dfbc2d8d0c2ba0f`. The converter, profile, guide and
localization production sources in this receipt remained unchanged. All three
native platforms passed OBJ **1,667 / 5,918**, GLB **62 / 327**, profile metadata
**166 / 4,027** and guide **33 / 237** cases/assertions. Both localization XML
backends passed **45 cases**, **621 / 621 statements** and **280 / 280 branch
arcs** on each platform. All four original-defect controls were rejected in
every backend run.

All **six retained coverage databases** re-analyzed against their exact source
hashes with coverage 7.6.1, reproducing every file's executed/missing/excluded
lines, executed/missing arcs and summary. All **312 retained control-source
copies** matched the current source map with exactly the nominated original
file restored. These are read-only artifact checks; no historical execution
credit is inferred from the repaired-source results.

[The source-bound component receipt](evidence/native_ci_48202003750/component-summary.json)
records native binary and raw-report hashes, the three official artifact
digests, backend identities, exact checkout and the six retention receipts.
Compressed raw logs, reports and database bytes are retained beside it.

The Ubuntu and macOS jobs completed successfully. Windows passed all components
covered by this receipt but failed its separately owned text-control step.
Its new native diagnostics observed Control held and then released, while the
paste left the editor unchanged and emitted no text events. The earlier
[pinned Windows API review](evidence/native_ci_48197440048/msw-input-source-review.json)
explains why wx's boolean injection result alone cannot establish delivery.
This receipt does not identify the remaining Windows failure's cause, claim
full application execution, or change the original custom-source coverage gate.

## All three native jobs pass: run 48207199690

Public head `001be49796345b46d343b160727670b708b9d768` and native merge checkout
`7be038c5c3e92194cfcca99b9cd6c0551ed5a83e` have the same complete Git tree,
`412791bbf7b8822d942bfbc317acbb665dfc1fd5`. The retained Git API binding records
both identities and the merge parents. This receipt preserves actual outputs
from that tested tree; it makes no source, fixture or workflow changes.

| Component | Ubuntu | macOS | Windows |
| --- | ---: | ---: | ---: |
| OBJ cases / assertions | 1,667 / 5,918 | 1,667 / 5,918 | 1,667 / 5,918 |
| GLB cases / assertions | 62 / 327 | 62 / 327 | 62 / 327 |
| Profile cases / assertions | 166 / 4,027 | 166 / 4,027 | 166 / 4,027 |
| Guide cases / assertions | 33 / 237 | 33 / 237 | 33 / 237 |
| Localization, et_xmlfile | 45 passed | 45 passed | 45 passed |
| Localization, lxml | 45 passed | 45 passed | 45 passed |

Each localization backend covered **621 / 621 statements** and **280 / 280
branch arcs**, with no missing or excluded lines or arcs. All four original
defect controls were rejected in each backend run. All **six retained coverage
databases** independently reproduced the per-file and total coverage reports,
and all **312 retained control-source copies** matched their exact source maps.
The verification used coverage 7.6.1 and left the database bytes unchanged.

The localization source/test hashes and guide HTML, CSS, JavaScript and package
lock hashes match the published tree. The receipt also records 48 selected
production/fixture Git blob identities, native binary hashes, raw report hashes
and the official SHA-256 digest of each complete native artifact. The selected
blob list is a source-tree binding, not a recovered compiler-input snapshot or
a claim to cover every dependency.

[The final component receipt](evidence/native_ci_48207199690/component-summary.json)
retains the exact results, source bindings and artifact identities. Its adjacent
files include compressed raw logs, reports, database bytes and all six
read-only verification receipts. The original Ubuntu, macOS and Windows ZIPs
are separately preserved for complete raw-artifact recovery.

All three native jobs, including the separately reviewed GUI integration step,
completed successfully. The repaired Windows fixture now establishes an active
event loop and delivers the real keyboard paste with the expected final value,
caret and single public/parent notifications. This native component result
does not claim full application execution or complete original custom-source
coverage, and it preserves the frozen historical denominators and reports.
