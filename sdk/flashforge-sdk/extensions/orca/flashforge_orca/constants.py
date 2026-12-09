"""Values pinned to OrcaSlicer v2.5.3, commit 40c05129f566f3aef354ef4f9a6b3761fc678365.

Sources: IPrinterAgent.hpp and bambu_networking.hpp. These are the existing
host status codes, not the Rust SDK's string error codes.
"""

VERSION = "0.1.0"
AGENT_ID = "io.github.mh0pe.flashforge"
UPSTREAM_COMMIT = "40c05129f566f3aef354ef4f9a6b3761fc678365"
SUCCESS = 0
INVALID_HANDLE = -1
CONNECT_FAILED = -2
DISCONNECT_FAILED = -3
SEND_FAILED = -4
FILE_NOT_EXIST = -14
FILE_OVER_SIZE = -15
TIMEOUT = -17
CANCELLED = -18
INVALID_RESULT = -19
OPEN_FILE_FAILED = -22
NOT_SUPPORTED = -7010
NOT_AVAILABLE = -7020
CREATE, UPLOAD, WAITING, SENDING, RECORD, WAIT_PRINTER, FINISHED, ERROR = range(8)
CONNECTED, CONNECTION_FAILED, CONNECTION_LOST = range(3)


class AgentError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def error_status(error: Exception, fallback: int = SEND_FAILED) -> int:
    if isinstance(error, AgentError):
        return error.code
    if isinstance(error, PermissionError):
        return NOT_AVAILABLE
    if isinstance(error, FileNotFoundError):
        return FILE_NOT_EXIST
    if isinstance(error, (ValueError, TypeError, KeyError)):
        return INVALID_RESULT
    return fallback
