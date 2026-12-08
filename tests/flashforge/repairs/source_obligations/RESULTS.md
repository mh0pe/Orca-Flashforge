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
