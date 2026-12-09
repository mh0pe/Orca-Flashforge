"""Audited access to the installed Rust binding. No wire protocol lives here."""

import itertools
import json
import os
import sys
import threading

from .config import socket_address
from .constants import AgentError, CANCELLED, INVALID_RESULT, NOT_AVAILABLE, SEND_FAILED, TIMEOUT


def _native_client():
    import flashforge_sdk_native

    # Tokio creates native workers, which do not automatically raise CPython
    # audit events. Emit the corresponding standard event before construction.
    sys.audit("_thread.start_new_thread", flashforge_sdk_native.Client, (), {})
    client = flashforge_sdk_native.Client()
    return client


class NativeContext:
    """One owned Rust client, with bounded host workers and single-use tokens."""

    def __init__(self, client_factory=None):
        self._client = (client_factory or _native_client)()
        self._lock = threading.RLock()
        self._sequence = itertools.count(1)
        self._tokens = set()
        self._closed = False
        self._base_url = None
        try:
            info = self.call("sdk.info")
        except BaseException:
            self.close()
            raise
        if info.get("api_version") != 1 or not info.get("network_enabled"):
            self.close()
            raise AgentError(NOT_AVAILABLE, "installed native SDK lacks network API version 1")

    def call(self, operation, **arguments):
        request = {"api_version": 1, "operation": operation, "args": arguments}
        response = json.loads(self._client.dispatch(json.dumps(request, ensure_ascii=False, allow_nan=False)))
        if response.get("api_version") != 1:
            raise AgentError(INVALID_RESULT, "native SDK response version mismatch")
        if not response.get("ok"):
            error = response.get("error", {})
            code = error.get("code", "native_error")
            status = {"cancelled": CANCELLED, "client_closed": CANCELLED,
                      "invalid_arguments": INVALID_RESULT, "timeout": TIMEOUT,
                      "plaintext_disabled": NOT_AVAILABLE}.get(code, SEND_FAILED)
            # Do not copy the native message, URL, credentials or payload into a
            # host-visible exception. The stable string code is sufficient here.
            raise AgentError(status, f"native SDK operation failed ({code})")
        return response.get("result")

    def open_http(self, base_url, settings, ca_pem=""):
        settings.permit_endpoint(base_url)
        self.call("http.open", id="lan", base_url=base_url, options={
            "allow_plaintext": settings["allow_plaintext"],
            "connect_timeout_ms": min(settings["request_timeout_ms"], 5000),
            "request_timeout_ms": settings["request_timeout_ms"],
            "read_timeout_ms": settings["request_timeout_ms"],
            "additional_ca_pem": ca_pem,
        })
        self._base_url = base_url

    def reserve(self):
        with self._lock:
            if self._closed:
                raise AgentError(CANCELLED, "native context is closed")
            token = f"orca-{next(self._sequence)}"
            self.call("operation.create", id=token)
            self._tokens.add(token)
            return token

    def cancel(self):
        with self._lock:
            tokens = tuple(self._tokens)
        for token in tokens:
            try:
                self.call("operation.cancel", id=token)
            except AgentError:
                # A concurrent completed operation or close has already removed
                # admission. Joining the owning workers remains the agent's job.
                pass

    def _release(self, token):
        try:
            self.call("operation.remove", id=token)
        except AgentError:
            # Closing the client clears its registry. No token is reused.
            pass
        finally:
            with self._lock:
                self._tokens.discard(token)

    def run(self, operation, arguments, *, route=None, read_path=None,
            cancelled=None, progress=None):
        with self._lock:
            if self._closed:
                raise AgentError(CANCELLED, "native context is closed")
        if route is not None:
            if self._base_url is None or not route.startswith("/") or route.startswith("//"):
                raise AgentError(INVALID_RESULT, "native HTTP route is not registered")
            # Matches PluginAuditManager's urllib.Request target at argument 0.
            # The Rust client rejects cross-origin routes and redirects.
            sys.audit("urllib.Request", self._base_url + route, None, {}, "POST")
        if read_path is not None:
            # Matches native file I/O in stable host/PluginHostApp.cpp.
            sys.audit("open", os.fspath(read_path), "r", os.O_RDONLY)
        token = self.reserve()
        if route is not None:
            arguments = dict(arguments, client_id="lan")
        arguments = dict(arguments, operation_id=token)
        if cancelled is None and progress is None:
            try:
                return self.call(operation, **arguments)
            finally:
                self._release(token)

        result = {}
        done = threading.Event()

        def dispatch():
            try:
                result["value"] = self.call(operation, **arguments)
            except BaseException as error:
                result["error"] = error
            finally:
                done.set()

        worker = threading.Thread(target=dispatch, name="flashforge-operation", daemon=False)
        callback_error = None
        try:
            # Check before worker admission as well as during the operation.
            if cancelled and cancelled():
                self.call("operation.cancel", id=token)
                raise AgentError(CANCELLED, "operation cancelled before dispatch")
            worker.start()
            previous = None
            while not done.wait(0.05):
                try:
                    if cancelled and cancelled():
                        self.call("operation.cancel", id=token)
                    if progress:
                        status = self.call("operation.status", id=token)
                        transfer = status.get("transfer", {})
                        total, complete = transfer.get("total_bytes"), transfer.get("processed_bytes", 0)
                        percent = min(99, int(complete * 100 / total)) if total else 0
                        if percent != previous:
                            progress(percent)
                            previous = percent
                except BaseException as error:
                    if callback_error is None:
                        callback_error = error
                    self.cancel()
            worker.join()
            if callback_error is not None:
                raise callback_error
            if "error" in result:
                raise result["error"]
            return result["value"]
        finally:
            # Never remove a live token. Cancellation requests and joins are
            # distinct; a callback exception cannot abandon native file I/O.
            if worker.ident is not None and worker.is_alive():
                self.cancel()
                worker.join()
            self._release(token)

    def discover(self, config):
        # The standard audit shapes put addresses at argument 1. Emit every
        # explicitly chosen destination before Rust opens its UDP socket.
        sys.audit("socket.bind", None, socket_address(config["bind_address"], allow_zero=True))
        for target in config["targets"]:
            sys.audit("socket.sendto", None, socket_address(target))
        return self.run("discovery.discover", {"config": config})

    def close(self):
        with self._lock:
            self._closed = True
        self.cancel()
        self._client.close()
