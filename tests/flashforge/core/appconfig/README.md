# Bounded AppConfig fallback draft

This suite is **unexecuted**. Its original `Thread.cpp` dependency compilation was
killed before the fixture could be compiled or linked. There is no passing
native result, coverage profile, mutation result or native/model comparison for
this fallback.

The fixture contains eleven reviewed AppConfig cases copied from the frozen
40-case core fixture. They cover local binding insertion and updates, duplicate
identity behavior, erase matching, JSON persistence and errors, optional and
malformed internal fields, language/endpoints, printer preset persistence and
the main-thread save guard. The bounded binding corpus contains 432 inputs; it
would compare actual device updates with the independent Lean binding model.
Those outputs have not been emitted by a native execution.

The runner links whole, unchanged original AppConfig, Config and utility objects.
It contains no replacement production implementations. It requires the missing
original utility objects to be compiled first and is not a replacement for the
unfinished full archive. Its own `GCOV_PREFIX` directory keeps any future counters
separate from full-core execution. Only its selected original translation units
and bound headers are eligible for future coverage credit.

From the repository root, after the original dependency objects exist:

```sh
../coverage-env/bin/python tests/flashforge/core/appconfig/run.py \
  --core-build-dir build/full-coverage --deps-prefix ../apt-local/root \
  --build-dir build/appconfig-coverage/run-0001 \
  --cxx g++-14 --gcov gcov-14 --coverage gcov
```

`DERIVATION.json` identifies the parent fixture and exact copied case census.
`STATUS.json` records the current unexecuted state and blocking evidence. The
default Colab job runs the full 40-case core suite, not this draft. A future
successful AppConfig-only comparison could credit only the four binding laws
and 432 binding rows; the eight GCode cache files and three reordering laws
belong to the full-core path.
