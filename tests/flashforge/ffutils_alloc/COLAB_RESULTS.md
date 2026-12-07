# FFUtils allocation001: accepted supplemental execution

The separate allocation profile contributes **three native cases, sixteen
assertions and three exact rejected controls**. The unchanged strict 25-report
assessment accepts its recorded Linux measurements alongside the existing
FFUtils002 report. It adds **three changed lines and five branch outcomes** in
the already measured original `FFUtils.cpp`. It adds no measured file, executed
aggregate function or formal theorem.

The complete Flashforge contribution remains incomplete and ineligible for
rebase. The original production commit is
`c45cc8216c184574c36873314ae7caea67c7a1ad`; the assessment preparation commit is
`b1a251e7215225c2ea205c1c696bf377d2e63350`. No production source or earlier
accepted FFUtils fixture was changed for this adoption.

## Exact evidence and assessment

| Retained artifact | Size / SHA-256 |
| --- | --- |
| Complete native export, 826 payloads | 8,233,964 bytes; `f86952caac447eda9bcc18d7d70c902f7ddd21df8050feb9f81c853ffe26421d` |
| Original component report | 1,455,913 bytes; `d83c6b96ab4be6a2a6048982954d3afac4de32584a81f55504dd5e2cea304fa2` |
| Independent native review, copied unchanged as [colab-review.json](colab-review.json) | 81,686 bytes; `8ab9acb1c4af7edc097eb1272821c20614ff1448cbbb39938f9905b802f28682` |
| Actual 25-report assessment | 1,872,179 bytes; `2cb0df754885793e18b5af8b9cd217e6b645873204c7bcf935f8691549fda83d` |
| Complete assessment export, eight payloads | 263,662 bytes; `9f5ef208b20b58ed56c7a38af73dcc0f93ff23651dbf8b3351fe27ff590cc6ea` |

The native export was independently checked across all payloads, 530 retained
binding occurrences and 3,761 external reference occurrences. Its 183 original
source/dependency identities match the frozen production commit. The exact
463-file assessment closure was relocated to
`build/ffutils-alloc-colab-final` without rewriting report paths or bytes.
System SDK identities remain external references, not a preserved operating
system or hermetic toolchain.

The unchanged assessor, SHA-256
`70dea6be98ad9fef436d08e5d6c3a4b2d946377f44371d0112c2c96f2f054ff9`,
ran on the connected Colab CPU runtime after exact evidence restoration at the
same absolute paths. It completed in 21.5 seconds and returned **exit 2** under
`--require-complete`, with zero invalid reports, fixture drift or proof-fixture
drift. The recorded peak child RSS was 1,890,528 KiB. The prior 24 report records
and all three formal records are unchanged.

The earlier local assessment was killed before producing an output. A first
Colab restoration failed during cloning because a partial source repository
lacked a promisor object. Both failures remain preserved. The successful
successor used the owned object database through a detached worktree and
verified that the source checkout stayed at the original commit.

[latest-runs.json](../latest-runs.json) binds the exact execution, source review,
relocation, complete-export saves, independent assessment review, actual delta
and preserved failure records. The native review itself retains its original
pre-adoption wording; this document records the later completed assessment.

## Defined failure paths and restoration

The complete original translation unit compiled against genuine wxGTK and
libcurl dependencies. The process installed all five valid allocation callbacks
with `curl_global_init_mem` before ordinary curl or wx initialization. The
callbacks delegate to the real C allocator and synchronize their trace state.
No target function, curl function or global C++ allocator was replaced.

| Native case | Assertions | Actual observation |
| --- | ---: | --- |
| `url_easy_allocation_failure_and_restoration` | 3 | Null easy-handle allocation preserves the encoded input; the disarmed call returns the four expected decoded bytes. |
| `url_decode_allocation_failure_and_restoration` | 3 | Null decoder-buffer allocation preserves the encoded input; restoration decodes the embedded NUL and slash correctly. |
| `http_easy_allocation_failure_and_restoration` | 10 | Null handle returns `-1`, preserves caller headers and leaves no pending connection; restoration receives HTTP 204 from the real loopback server and preserves the expected headers. |

The positive process records 1,174 callback events, 91 allocation identities,
three deliberate null returns and thirteen ordered phases. Global cleanup
completes with no callback error or outstanding allocation. The actual handle
probe starts with `calloc(1, 5400)`; the decoder probe allocates nine bytes for
the eight-byte input `A%00B%2F`. Free callbacks include `free(NULL)` and must not
be interpreted as counts of distinct live allocations.

The HTTP restoration makes exactly one real request to numeric `127.0.0.1`.
The request and exact HTTP 204 response are retained. No public network endpoint
is involved. The original method does not transmit the supplied `userAgent`
through its commented HTTPHEADER option, and this profile makes no such claim.

Probe checks are admission observations, not extra product assertions. Each
successful restoration is part of its named case. Unexpected callback ordering,
allocation ownership or cleanup is an admission failure and cannot be counted
as an intended product rejection. The observed fresh-handle cleanup performs no
new allocation; that is not asserted for every libcurl configuration.

## Exact controls and raw coverage

| Complete-source mutation | Intended rejection | Completed case prefix |
| --- | --- | ---: |
| `discard_url_input_when_handle_allocation_fails` | `init_failure_result == encoded` | 0 |
| `discard_url_input_when_decoder_allocation_fails` | `decode_failure_result == encoded` | 1 |
| `wrong_http_status_when_handle_allocation_fails` | `failed_status == -1` | 2 |

All three uninstrumented controls compile and link, then exit 1 at the exact
designated assertion. Their retained sources equal the whole original source
plus only the declared fallback-return edit. Their traces retain completed
cleanup and empty final ledgers. No control counters are merged into the
positive profile, and fifteen protected positive artifacts remain unchanged.

The actual GCC 13.3.0 records show one execution each at original return lines
479, 485 and 520. `urlUnescape` executes four times and `getHttpHeaders` twice.
Both notes/counter pairs and both raw JSON files are retained. All raw counters
checked by the independent review are nonnegative integers; none was clamped,
ignored or synthesized. Exception branches at the fallback returns remain.

| Scope | Executed lines / emitted lines | Covered branches / emitted branches | Executed functions / emitted functions |
| --- | ---: | ---: | ---: |
| Allocation profile: original `FFUtils.cpp` | 48 / 358 | 36 / 724 | 3 / 33 |
| Allocation profile: original `FFUtils.hpp` | 2 / 3 | 2 / 4 | 1 / 2 |
| Actual combined FFUtils assessment, retaining the original baseline | 289 / 361 | 402 / 728 | 28 / 35 |

The union adds only the three fallback lines and five previously uncovered
non-throw branch records at lines 478, 479, 484, 485 and 519. Header metrics
remain unchanged. Existing compiler-cohort identities avoid adding overlapping
counts twice. The original FFUtils002 report's 732 raw branch records remain
unchanged; its four duplicated header records merge to 728 unique identities
in the aggregate.

## Worker completion, interrupted wrapper and retained limits

The native worker completed all sixteen steps with exit 0, including the
component, final production guard and export. Its terminal timestamp is
`2026-12-07T04:52:06.976083+00:00`. The launcher separately records child exit 0
and `KeyboardInterrupt: ` at `2026-12-07T04:52:09.694469+00:00`.

The original interruption and truncated driver output remain unchanged.
Independent review establishes completed native execution from the saved
worker state, exact logs, traces, raw profiles and export. **Successful wrapper
completion is not claimed**, and the interruption's cause is not inferred.
No runtime shutdown or cleanup action is inferred by this adoption.

All 35 original body obligations remain: thirty out-of-line methods, three
nested lambdas and two inline constructors. The seven application-dependent
methods remain unexecuted: `getPid`, `flashforgeWebsite`, `privacyPolicy`,
`userAgreement`, `userRegister`, `passwordForget` and `CreateWebView`. Section
garbage collection does not discharge those obligations.

The complete [FFUtils baseline limits](../ffutils/COLAB_RESULTS.md) also remain,
including character-domain and malformed UTF-8 constraints, GUI/WebView and
device-state routes, other allocation failures, scheduling/configuration gaps,
TLS, redirects, public networking and Windows/macOS behavior. No source or
branch exclusion is introduced. Whole-component and whole-source completeness
remain false; no native test, parser or formal proof was rerun during adoption.
