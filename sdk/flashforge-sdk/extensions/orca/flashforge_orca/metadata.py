"""Bounded relocation of Orca's comment-only statistics/configuration trailer.

This preserves the fork's metadata layout without retaining the toolpath in
memory. It does not interpret or change executable G-code or verify firmware.
"""

from dataclasses import dataclass
import os
from pathlib import Path
import stat
import tempfile


MAX_LINE_BYTES = 1024 * 1024
MAX_TRAILER_BYTES = 8 * 1024 * 1024
COPY_BYTES = 64 * 1024
_STAT_PREFIXES = (b"; filament used [mm] = ", b"; filament used [cm3] = ",
                  b"; filament used [g] = ", b"; total filament used [g] = ")


class MetadataError(ValueError):
    pass


class MetadataCancelled(MetadataError):
    pass


@dataclass(frozen=True)
class MetadataPlan:
    size: int
    insertion: int
    trailer: int
    statistics: int
    already_positioned: bool


def _check_cancel(cancelled):
    if cancelled():
        raise MetadataCancelled("metadata preparation cancelled")


def inspect_metadata(stream, cancelled=lambda: False):
    """Return byte offsets after validating a recognized text export layout."""
    stream.seek(0)
    offset = 0
    insertion = executable_start = executable_end = trailer = statistics = None
    header_pending = False
    header_statistics = False
    config_start = config_end = None
    final_line_terminated = True
    marker_counts = {}
    for_marker = {b"; HEADER_BLOCK_END", b"; EXECUTABLE_BLOCK_START", b"; EXECUTABLE_BLOCK_END"}
    while True:
        _check_cancel(cancelled)
        line = stream.readline(MAX_LINE_BYTES + 1)
        if not line:
            break
        if len(line) > MAX_LINE_BYTES or b"\0" in line:
            raise MetadataError("export is not bounded text G-code")
        start = offset
        offset += len(line)
        final_line_terminated = line.endswith(b"\n")
        content = line.rstrip(b"\r\n")
        if content in for_marker:
            marker_counts[content] = marker_counts.get(content, 0) + 1
            if marker_counts[content] > 1:
                raise MetadataError("export has ambiguous block markers")
        if header_pending:
            if not content.strip():
                insertion = offset
            else:
                header_pending = False
        if content == b"; HEADER_BLOCK_END":
            insertion = offset
            header_pending = True
        elif content == b"; EXECUTABLE_BLOCK_START":
            executable_start = start
        elif content == b"; EXECUTABLE_BLOCK_END":
            executable_end = offset
        elif executable_end is not None:
            if content.strip() and not content.lstrip().startswith(b";"):
                raise MetadataError("executable content follows the export trailer boundary")
            if trailer is None and content.strip():
                trailer = start
            if trailer is not None and offset - trailer > MAX_TRAILER_BYTES:
                raise MetadataError("metadata trailer exceeds its configured limit")
            if content == b"; CONFIG_BLOCK_START":
                if config_start is not None:
                    raise MetadataError("export has multiple trailer configuration blocks")
                config_start = start
            elif content == b"; CONFIG_BLOCK_END":
                if config_start is None or config_end is not None:
                    raise MetadataError("export configuration markers are inconsistent")
                config_end = offset
            if statistics is None and content.startswith(_STAT_PREFIXES):
                statistics = start
        elif executable_start is None and content.startswith(_STAT_PREFIXES):
            header_statistics = True
    if (insertion is None or executable_start is None or executable_end is None
            or not insertion <= executable_start < executable_end <= offset):
        raise MetadataError("export does not have the recognized Orca block layout")
    if (config_start is None) != (config_end is None):
        raise MetadataError("export has an incomplete configuration block")
    if statistics is None:
        if header_statistics:
            return MetadataPlan(offset, insertion, trailer or offset, offset, True)
        raise MetadataError("export has no reported filament statistics")
    # Moving an unterminated final comment before another range would join two
    # lines. That can absorb a configuration marker or even executable G-code
    # into the comment. Preserve the input instead of inventing a newline.
    if not final_line_terminated:
        raise MetadataError("metadata trailer must end with a complete line")
    if header_statistics:
        raise MetadataError("export has statistics in both the header and trailer")
    if config_start is not None and config_start < statistics < config_end:
        raise MetadataError("filament statistics overlap the configuration block")
    return MetadataPlan(offset, insertion, trailer, statistics, False)


def _identity(value):
    return (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns)


def _opened_identity(value):
    # Windows CPython can report creation time through lstat().st_ctime_ns
    # and metadata-change time through fstat().st_ctime_ns for the same file.
    # Compare portable file/content identity across APIs, then retain each
    # API's complete snapshot for its own before/after modification check.
    return (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns)


def _copy_range(source, target, start, end, cancelled):
    source.seek(start)
    remaining = end - start
    while remaining:
        _check_cancel(cancelled)
        block = source.read(min(remaining, COPY_BYTES))
        if not block:
            raise MetadataError("export changed during metadata preparation")
        target.write(block)
        remaining -= len(block)


def reorder_metadata(path, cancelled=lambda: False):
    """Atomically rearrange comments in one host-owned G-code working copy.

    Opening, staging and replacing use ordinary audited Python filesystem APIs.
    The original survives cancellation, validation errors and replacement denial.
    """
    path = Path(path)
    original = path.lstat()
    if not stat.S_ISREG(original.st_mode):
        raise MetadataError("export must be a regular file, not a symlink")
    temporary = None
    try:
        with path.open("rb") as source:
            opened = os.fstat(source.fileno())
            if _opened_identity(opened) != _opened_identity(original):
                raise MetadataError("export changed before metadata preparation")
            plan = inspect_metadata(source, cancelled)
            if plan.already_positioned:
                return {"changed": False, "bytes": plan.size, "metadata_bytes": 0}
            descriptor, name = tempfile.mkstemp(prefix=".flashforge-metadata-", suffix=".tmp", dir=path.parent)
            temporary = Path(name)
            with os.fdopen(descriptor, "wb") as target:
                os.chmod(temporary, stat.S_IMODE(original.st_mode))
                # Current upstream writes config before statistics. The fork's
                # consumer layout places statistics first, followed by config.
                for start, end in [(0, plan.insertion), (plan.statistics, plan.size),
                                   (plan.trailer, plan.statistics), (plan.insertion, plan.trailer)]:
                    _copy_range(source, target, start, end, cancelled)
                target.flush()
                os.fsync(target.fileno())
            if (_identity(os.fstat(source.fileno())) != _identity(opened)
                    or _identity(path.lstat()) != _identity(original)):
                raise MetadataError("export changed during metadata preparation")
        _check_cancel(cancelled)
        os.replace(temporary, path)
        temporary = None
        return {"changed": True, "bytes": plan.size, "metadata_bytes": plan.size - plan.trailer}
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
