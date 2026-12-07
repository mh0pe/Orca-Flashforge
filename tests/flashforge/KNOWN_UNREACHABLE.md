# Source obligations that cannot receive ordinary execution coverage

This register records three specific gaps that cannot be exercised through the
unchanged production paths under the assumptions below. It also links a separate
backend-specific constructor failure. It adds **no execution coverage, source
exclusions, accepted reports or rebase eligibility**. The strict scope and gate
remain unchanged.

The reviewed test checkpoint is `77f60fc50cb2f80ef106e681602a94d21898b484`.
All five production files cited below were byte-compared with frozen production
commit `c45cc8216c184574c36873314ae7caea67c7a1ad`. The observations refer to that
source, not a later fix. The machine-readable counterpart is
[known-unreachable.json](known-unreachable.json).

The historical assessment snapshot is [coverage-assessment.json at the published
checkpoint](https://github.com/mh0pe/Orca-Flashforge/blob/34db0571b2edc0e2918b8d8047d2e0a04f3ab834/tests/flashforge/coverage-assessment.json),
SHA-256 `2cb0df754885793e18b5af8b9cd217e6b645873204c7bcf935f8691549fda83d`.
If the current assessment changes, retrieve this exact version from the reviewed
checkpoint when checking the recorded gaps. No assessment was rerun to create
this source review.

## GLB-SAMPLER-GUARD-001: valid sampler indices bypass the conversion body

Source: [CMLoadGlb.cpp](../../src/slic3r/GUI/ConvertModel/CMLoadGlb.cpp),
`CMLoadGlb::getWrapType`, lines 257 through 277.

SHA-256: `9e437d47c5dc408dd9adf3c967b664b1a4034e3487009b69c210019f43551956`.

The original guard at lines 272 through 277 is:

```cpp
int samperIdx = model.textures[textureIdx].sampler;
if (samperIdx < 0 || samperIdx < model.samplers.size()) {
    return TEX_WRAP_REPEAT;
}
return setWrap(model.samplers[samperIdx].wrapS, wrap[0])
    && setWrap(model.samplers[samperIdx].wrapT, wrap[1]);
```

Assume ordinary `std::vector` semantics, a valid `textureIdx`, live input/output
objects, no concurrent mutation, and defined C++ execution. A negative sampler
index returns through the first disjunct. Every nonnegative index inside the
sampler vector returns through the second disjunct. Reaching line 276 therefore
requires a nonnegative index at least as large as the vector's size. That line
then reads an element outside the vector before entering `setWrap`.

Consequently, the local lambda's conversion body cannot be reached through this
caller with defined vector access. Spare vector capacity does not make an index
outside its size valid. Deliberately performing this out-of-bounds read would
not supply a safe original-program coverage witness. Extracting the lambda or
changing the guard would exercise a different program.

The snapshot records uncovered changed emitted lines 259, 260, 261, 262, 263,
264, 265, 267, 268, 270, 276 and 277 in this region. Line 259 is a compiler source
attribution at the lambda declaration; this register does not claim that
evaluating the textual closure declaration itself is impossible. The separate
missing line 249 and the remaining branch records in this file are not
classified here.

This is a source-derived input-domain argument, not a kernel-checked C++
refinement proof. Retain the defect and raw gaps. Any repair to the guard and
its return/output behavior needs a separately reviewed source change with
explicit expected behavior.

## PY-MSGID-NONE-001: the original helper never returns None

Source: [convertXlsxToMultiPo.py](../../localization/tools/convertXlsxToMultiPo.py),
helper lines 8 through 12 and caller lines 14 through 23.

SHA-256: `bd5de6daf1cc2404e4e79593832d5acdc56719b6442737d180a2fb17e6a39306`.

`_getSrcMsgid` initializes `toStr` to the empty string. Each successful loop
iteration concatenates the string produced by
`bytes(...).decode("unicode_escape")`. Its only normal return is `toStr`.
The result is always a string, including an empty string. Invalid inputs or
decoding failures can raise before returning; they do not produce `None`.

The caller assigns that result to `msgid` at line 17, then tests
`msgid is None` at line 19. With the original helper and normal Python builtins,
the true arm and its `continue` at line 20 are unreachable. This conclusion
assumes no debugger, trace hook or concurrent intervention that rewrites
locals/globals. Replacing the helper with a stub returning `None` would
manufacture the missing outcome rather than execute the original path.

The snapshot's missing statement is **line 20** and its missing arc is
**19 to 20**. The [localization suite description](localization/README.md)
already retains the blank/numeric-cell failure behavior. Any intended blank-cell
policy belongs in a separate source fix; this register does not supply it.

## PY-WRAP-EXHAUSTION-001: the inner range always exits by break

Source: [AutoMergeXlsx.py](../../localization/tools/AutoMergeXlsx.py),
`_appendMsgStrLines`, lines 33 through 60.

SHA-256: `17d8f596d57080e774f2e4a792b3d87ae54810f5a41438202d78705cc4e68673`.

The local `maxLineLen` is set to 79. The inner loop at line 50 uses
`range(maxLineLen, -1, -1)`, so its ordinary sequence is 79 down through zero.
An earlier matching space or hyphen executes the break at line 57. Otherwise,
the iteration with `i == 0` executes the break at line 53. An exception can
leave the function before a break, but it cannot create normal exhaustion.

Under the unchanged function, normal `range`, and no rewriting of frame locals
or globals, the iterator cannot exhaust normally. The snapshot's missing
**50 to 39** arc represents that exhaustion edge. Returning to the outer
`while` after a break is a distinct path and does not cover this arc.

This argument does **not** claim that the outer loop terminates. When no split
point exists, the index-zero case appends text without consuming `msgStr`, which
is the separate no-progress defect characterized by the existing timed test.
Replacing `range` with a sequence that omits zero or removing a break would
alter the program and cannot earn original-program coverage credit.

## WXGTK-FFTEXTCTRL-001: a bounded backend observation

This is **not** a universal unreachability classification. The collected
[FFTextCtrl constructor diagnostic](diagnostics/fftextctrl_constructor/COLAB_RESULTS.md)
records a failure on one genuine stock wxGTK profile.

The original [FFTextCtrl.cpp](../../src/slic3r/GUI/FlashForge/FFTextCtrl.cpp)
constructor, lines 6 through 23, creates `new Label(this, "0/150")` at line 12.
SHA-256: `22f138c41e74f62e7bc8d6722127b83faa3d15f571b7c87d51fc08632c765bc0`.
The original [Label.cpp](../../src/slic3r/GUI/Widgets/Label.cpp), lines 257
through 260, delegates to `wxStaticText`.
SHA-256: `31a6878dae440f170e24b0b5b6046d94ce8f4a380dfab8bca51ed1cc503e0d4d`.

On wxGTK 3.2.4, package `3.2.4+dfsg-4build1`, GTK 3.24.41,
`wxDEBUG_LEVEL=1` and `NDEBUG=1`, the paired ordinary panel/Label process exited
zero. The original FFTextCtrl construction reached `AddChildGTK` with the failed
condition `m_wxwindow`. Its diagnostic handler exited 86 before the constructor
returned. No later null dereference, SIGSEGV, editing or hint rendering was
observed or is inferred as an executed result here.

The linked result document has SHA-256
`eec64bb4a9187efe24cb39e4fe76df15d67824dbd894d3f3d3d99024cf3c6896`.
It binds native-result SHA-256
`b9267cdc6365d3b4d40cabe2d28beb78d248d2dbced8a9f9fd541fbc9db7a907` and
complete-archive SHA-256
`b0f39a366ece413af67386e675f7603f62e01a63bde9820fb8003cd205a22692`.
Those are prior collected observations; this register adds no new execution.

The original build names an unpinned wx fork and defaults to GTK2/debug0. The
historical SDK identity and other backend behavior remain unresolved in this
record. A separate genuine-backend investigation may establish new behavior;
it must not retroactively change this bounded observation or convert it to
positive coverage.

## Gate consequences and retained work

The two Python obligations explain the complete recorded gap of one statement
and two arcs in those original tools. The GLB obligation identifies a specific
unsafe path in an otherwise measured native file. These facts make literal
100% execution of all current raw records unattainable under the stated
unchanged-source and defined-execution assumptions.

That does not authorize a new completion policy. A later decision can review
explicit unreachable obligations or separately fixed source, but this change
does not alter `baseline.json`, `scope.json`, `assess.py`, the accepted
assessment, or any production file. Rebase eligibility stays false.

The snapshot also contains **2,553 missing branch records marked `throw:true`**.
None is declared unreachable by this register. Individual allocation failures
and dependency faults can have valid witnesses and require separate analysis.
The 500 remaining nonthrow records are likewise not collectively classified.
Missing native body inventories, Windows/macOS execution, application paths,
JavaScript denominators, packaging and deletion obligations remain open.
