# Original FlashNetworkIntfc loader tests

This suite was reconstructed after the workspace reset from the frozen source
and retained behavior notes. Its profiles and mutation results are new runs.
Historical test counts or artifact hashes are not reused.

The actual, unchanged `FlashNetworkIntfc.cpp` is compiled with GCC coverage.
The fixture compiles genuine ELF shared libraries with declarations from the
original `FlashNetwork.h`. One complete library and one library omitting each
required symbol exercise the real `dlopen` and `dlsym` calls. The original
loader's required member inventory is checked against its public header.

The cases cover absent/invalid library files, all 108 individual missing
symbols, exact pointer bindings, initialization failure and short-circuiting,
version acceptance/rejection, nullable settings arguments, a UTF-8 library
path, and successful-only shutdown. The test inspects only function-pointer
members the failed original constructor has actually assigned. It does not
read the uninitialized later members.

Only the original target translation unit is instrumented. Fake libraries and
the assertion driver are not. Four separate uninstrumented source mutants
must fail actual assertions: wrong version acceptance, a missing requirement,
omitted shutdown, and dropped server settings. Original profile hashes are
checked afterward to reject contamination.

```sh
python3 tests/flashforge/network/run.py
```

The Linux GCC run reports 120 cases, 7,609 assertions, 131/131 emitted source
lines, 230/230 raw branches, and 4/4 emitted functions in the target `.cpp`.
These are Linux loader results. The Windows `LoadLibraryW`/UTF-16 path remains
untested, and the fake ABI libraries do not establish proprietary plugin or
printer behavior. No full-fork or cross-platform coverage claim is made.

`build/flashforge-network/results.json` binds source, fixtures, compiler
profiles, binary, generated libraries, logs, and mutation outcomes by SHA256.
The raw gcov report retains every compiler branch. The standalone compile
pre-includes actual standard `cstring`/`cstdio` headers normally available
through application include context; it changes no production file.
