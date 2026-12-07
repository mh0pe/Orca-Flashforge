# PO/XLSX translation conversion

This suite imports and executes the unchanged original
`tools/convertionTrasnlate/convertion.py`, using real polib and openpyxl files in
isolated temporary directories.

The fresh run in `build/translation-conversion-final/results.json` passes ten
cases and measures **52/52 statements and 26/26 branch outcomes**, with no
exclusions. Four semantic mutations are rejected by behavioral assertions:
inverting obsolete-line filtering, changing the blank-translation default,
skipping the first data row, and replacing comments with translations.

Cases cover obsolete prefixes and indentation, empty files and catalogs,
Unicode and escaped strings, column widths and alignment, missing IDs and
values, supported round trips, duplicate IDs, metadata loss, the fixed temporary
filename, and execution of the original main entry point.

The observed converter retains only message ID, translation and comment.
Context, flags and catalog metadata are dropped on a round trip. The fixed
`temp.po` file is overwritten and left present. These are characterized baseline
behaviors, not claims of full gettext semantic preservation.

```sh
python -m pip install -r tests/flashforge/localization/requirements.txt
python tests/flashforge/translation_conversion/run.py \
  --build-dir build/translation-conversion-run-0001
```

Use a new directory for every run. Source identity, test identity, raw coverage
data, coverage JSON, logs and mutant outcomes are bound by hashes. This complete
file-level measurement does not imply complete coverage of the fork.
