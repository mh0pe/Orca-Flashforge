"""Bounded, selected-plate preparation using ordinary audited Python file I/O."""

from contextlib import contextmanager
from pathlib import Path
import tempfile
import zipfile

from .constants import AgentError, CANCELLED, FILE_OVER_SIZE, INVALID_RESULT, NOT_SUPPORTED


def upload_name(value):
    name = Path(value.replace("\\", "/")).name
    for suffix in (".3mf", ".gcode"):
        if name.lower().endswith(suffix):
            name = name[:-len(suffix)]
    name = "".join("_" if ord(char) < 32 or char in '/\\\";#*' else char for char in name)
    name = name.lstrip(". ") or "print"
    while len(name.encode("utf-8")) > 240:
        name = name[:-1]
    return name + ".gcode"


@contextmanager
def prepared_gcode(params, storage, maximum, cancelled):
    source = Path(params.get("dst_file") or params.get("filename") or "")
    if not source.is_file():
        raise FileNotFoundError("G-code source is unavailable")
    if source.stat().st_size > maximum:
        raise AgentError(FILE_OVER_SIZE, "source file exceeds the configured upload limit")
    if cancelled():
        raise AgentError(CANCELLED, "file preparation cancelled")
    if source.suffix.lower() == ".gcode":
        yield source
        return
    if source.suffix.lower() != ".3mf":
        raise AgentError(NOT_SUPPORTED, "only G-code or a selected-plate 3MF is supported")
    plate = params.get("plate_index")
    if isinstance(plate, bool) or not isinstance(plate, int) or plate < 1:
        raise AgentError(INVALID_RESULT, "3MF print requires a one-based plate_index")
    entry_name = f"Metadata/plate_{plate}.gcode"
    # storage() is supplied by Orca, never inferred from a global application
    # configuration path. All creation/removal is ordinary Python audited I/O.
    storage = Path(storage)
    storage.mkdir(parents=True, exist_ok=True)
    destination = None
    try:
        with zipfile.ZipFile(source) as archive:
            entries = archive.infolist()
            matches = [entry for entry in entries if entry.filename == entry_name]
            if len(entries) > 10000 or len(matches) != 1:
                raise AgentError(INVALID_RESULT, "selected 3MF plate is missing or ambiguous")
            entry = matches[0]
            if entry.file_size > maximum:
                raise AgentError(FILE_OVER_SIZE, "selected plate exceeds the configured upload limit")
            with tempfile.NamedTemporaryFile(mode="wb", prefix="flashforge-", suffix=".gcode", dir=storage, delete=False) as output:
                destination = Path(output.name)
                consumed = 0
                with archive.open(entry) as input_file:
                    while chunk := input_file.read(65536):
                        if cancelled():
                            raise AgentError(CANCELLED, "plate extraction cancelled")
                        consumed += len(chunk)
                        if consumed > maximum:
                            raise AgentError(FILE_OVER_SIZE, "selected plate exceeds the configured upload limit")
                        output.write(chunk)
        yield destination
    finally:
        if destination is not None:
            destination.unlink(missing_ok=True)
