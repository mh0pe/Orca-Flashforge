# Recovered localization tool coverage

All twelve unchanged original Python tools execute from their exact frozen Git
bytes with real polib and openpyxl PO/XLSX fixtures. The suite was recovered after
scratch-workspace loss. Most tests came from retained source excerpts and
patches; the conversion-command and automatic PO input fixtures were
reconstructed. No pre-reset raw coverage data was reused.

## Fresh run

```sh
python -m pip install -r tests/flashforge/localization/requirements.txt
python tests/flashforge/localization/run.py --build-dir build/token-localization-recovered
```

The new run passes **34 cases**, covering **586/587 statements** and **272/274
branch outcomes** with **30/30 named function bodies entered**. Twenty-eight
function regions have complete statement and branch coverage. There are no
exclusions. Four uninstrumented semantic mutants fail the intended assertions.

The missing statement and two branch outcomes remain visible:

* Multi-language conversion's helper returns a string or raises, making its
  later `msgid is None` guard unreachable with the original helper.
* The wrapping loop always breaks by index zero, so normal iterator exhaustion
  is unreachable. Its distinct no-progress bug is tested under a real timer.

Tests cover parser contexts, plural fields, continuation lines, vanished entries,
comments, invalid and duplicate fields, exact formatting, missing files,
spreadsheet styling, fuzzy filtering, escaping, repeated merges, context-aware
updates, duplicate rejection, failed-write invariants, and every command entry
point. All automatic language loops execute. The only replaced external action
is the fixed Windows `pause` command; no original program function is mocked.

Command entry points compile the original bytes with their original filename.
Only `__file__` metadata is relocated to the equivalent temporary tree position,
so generated files cannot overwrite real translations.

## Existing defects characterized

1. Long unbroken words can make space-based wrapping loop without progress.
2. Multi-language conversion fails on blank/numeric source cells before its
   null guard and rejects literal non-ASCII source text.
3. Plural replacement drops the indexed translations without a replacement.
4. Appending translations ignores invalid records in the base file.
5. Fully translated plural records can be exported as unfinished.
6. Bare PO keywords and empty field-helper values raise `IndexError`.
7. Clearing fuzzy plural text leaves the cached plural value unchanged.
8. Spreadsheet merge discards metadata headers.
9. Numeric merge cells raise `AttributeError` before destination writes.

These are characterizations of existing behavior, not endorsements of its
correctness. The result remains ineligible for the whole-source rebase gate.
`evidence-summary.json` contains the newly generated result; raw `.coverage`,
coverage JSON/text, test output, and mutation logs are in
`build/token-localization-recovered`.
