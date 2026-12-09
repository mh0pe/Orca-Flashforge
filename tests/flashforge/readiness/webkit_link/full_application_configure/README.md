# Complete application configuration with the final WebKit helper

The actual complete application configures successfully with GCC 13, CMake
3.31.10, GTK3, shared system dependencies, Debug `-O0 -g1`, precompiled headers
enabled and application tests enabled. The [result](results.json) records the
exact command, all eight source overlays and unchanged source hashes after
configuration. The generated graph contains 629 compiler command records.

The actual final `Orca-Flashforge` link rule includes matching WebKit 4.1 and
JavaScriptCore 4.1 libraries. Its SHA-256 is
`e868ad2346bbb46cc8a667b8d1af0f68354b2926e8957bc5d4eb3e86bfb9c9aa`.
The final helper SHA-256 is
`28126af27946a97e307cabd384242ef0c8f79f592372d29339e9ff6701ae21c4`.

The runtime checkout is based on
`17bc6de1c7eb621c27383e53bf43d31682b6f1e7` with eight explicitly hashed source
overlays. These overlays match local integrated commit
`3a215893267af05e04cf4ac8d85f3abfcead6a32`. This receipt does not represent a
clean checkout at that newer commit: generated Git-version metadata still names
the runtime base. The separate complete CI build will use the published tree.

The [raw archive](complete-configure.tar.gz) is 165,533 bytes with SHA-256
`3d4f3efe4fb46ae1beff5dd8df3f71c3d292493bac09d0c68cbf724e3942f45d`.
It preserves 22 entries: the preliminary and final configure receipts, logs,
source transitions and actual link rules; the final CMake cache, compiler
commands, Ninja graph/rules and configure log; all eight source overlays; and
the [per-file manifest](source-manifest.json). Every entry is a regular file,
all 21 payload hashes were verified after download, and the eight production
overlays were compared against the integrated local tree.

This is configuration and generated-link-graph evidence. No complete application
compile, executable link, GUI launch or printer/backend operation ran in this
check. It grants no execution credit to the frozen original source. The focused
native link positive and restored-omission negative are documented separately in
the [parent report](../README.md).
