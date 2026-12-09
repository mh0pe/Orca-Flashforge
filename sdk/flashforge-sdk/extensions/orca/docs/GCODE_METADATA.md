# Flashforge metadata layout

The extension uses the stable `SlicingPipelineCapabilityBase` at
`psGCodePostProcess`. It runs only when the resolved `printer_agent` is
`io.github.mh0pe.flashforge`. Other slicing stages and other selected agents
are skipped. The host provides a working G-code copy and scopes filesystem
permission to its directory for this callback.

## Recovered producer contract

The original fork at `c45cc8216c184574c36873314ae7caea67c7a1ad` changed
`GCodeOutputStream` to buffer all output. It recorded an insertion position
after `HEADER_BLOCK_END`, recorded the start of the trailing filament
statistics, and wrote the complete trailing statistics/configuration section
before the executable body. The extension preserves that comment placement
with bounded file processing. It does not copy the whole-file string cache.

| Source | Git blob | SHA-256 |
| --- | --- | --- |
| Fork GCode.cpp | `bd1a414e5593587d979f06e73dd7d4eb9db1121a` | `da99f2e74c6b3dd365c47152ddc382a07b69b0efc9c46fabe52308d21bdef736` |
| Fork GCode.hpp | `940a269b48df438a3a3985a682cbb55e424cad84` | `144010417e13da06b6504d13d5c239a67d215a514f57f6e8d1d2220fcdcc15a8` |
| v2.5.3 GCode.cpp | `f819b13e440014ec50409488dde7c90448c9f4b9` | `6b3d5b059d1021b2e935cf8d5f507fffa34e6e357f11ff57fa55eca61a9d06d5` |

The exact v2.5.3 source is
`40c05129f566f3aef354ef4f9a6b3761fc678365`. Its non-Bambu export writes
configuration before statistics at the end, explicitly to accommodate other
firmware consumers. The Flashforge hook therefore places statistics before
configuration and retains the executable bytes exactly. The hook is not
enabled globally for other printer agents.

## File behavior

Inspection requires unique, ordered Orca header/executable markers and a
comment-only trailer containing reported filament statistics. It rejects binary
G-code, incomplete configuration blocks, duplicated statistics, executable text
after the trailer boundary, lines over 1 MiB and trailers over 8 MiB.
An unterminated final trailer line is rejected before creating staging: moving
that comment would join it to the following range and could consume a body
command or a metadata delimiter. The extension never guesses an extra newline.
Copying uses 64 KiB chunks. Original line endings and bytes are preserved;
only the order of the validated comment segments changes.

The replacement is staged in the same directory, flushed, checked against the
original file identity and atomically replaced. Cancellation, a concurrent
source change or denied replacement preserves the source and removes staging.
Symlink inputs are refused. A second pass recognizes the already-positioned
statistics and makes no change. Ordinary Python file calls remain subject to
the host's audit enforcement.

This establishes an explicit source compatibility behavior. It does not prove
which firmware scans which byte range, camera thumbnails, on-device preview,
or physical printing. Export-time post-processing also does not alter Orca's
already-generated preview, as documented by the stable host's hook.

## Windows file identity correction

The first full Windows extension CI run exposed a cross-API timestamp mismatch
while checking a file opened for metadata relocation. CPython can return
creation time from `lstat().st_ctime_ns` and metadata-change time from
`fstat().st_ctime_ns` for the same file. This is documented in the
[CPython issue](https://github.com/python/cpython/issues/157671) and the
[Windows timestamp transition](https://docs.python.org/3.12/library/os.html#os.stat_result).

The extension now compares device, inode, size and modification time when
matching the opened descriptor to the path. It retains separate complete
path and descriptor snapshots, including each API's change time, for the
before/after checks. A regression simulates different initial timestamp
meanings and independently verifies that a descriptor change during copying
still rejects replacement. The original concurrent-write test remains.
The 12 metadata cases pass locally; exact Windows CI remains the qualification
for the affected runtime.
