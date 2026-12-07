#!/usr/bin/env python3
"""Prepare, run and collect an isolated foreground job with google-colab-cli."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid
import zipfile

from bundle import create, sha256, verify
from remote import FROZEN, TURBO_SHA256, ISOLATED_COMPONENTS, require, strict_json, validate_archive

HERE = Path(__file__).resolve().parent
CLI_CONTROL_TIMEOUT_SECONDS = 1800
CLI_READINESS_TIMEOUT_SECONDS = 300
CLI_READINESS_ATTEMPT_TIMEOUT_SECONDS = 60
CLI_READINESS_POLL_SECONDS = 10
DISK_RESERVE_BYTES = 16 * 1024**2


def write(path, value):
    temporary = path.with_suffix(".tmp.json")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


def redact_sensitive(value):
    """Remove credential values from CLI diagnostics while retaining errors."""
    names = (r"colab-runtime-proxy-token|x-colab-runtime-proxy-token|access[_-]token|"
             r"refresh[_-]token|id[_-]token|oauth[_-]token|client[_-]secret|"
             r"code[_-]verifier|authorization[_-]code|auth[_-]code|token")
    value = re.sub(r"([?&](?:" + names + r"|code)=)[^&\s\"'<>#]+", r"\1[REDACTED]", value, flags=re.IGNORECASE)
    value = re.sub(r"(\bauthorization[\"']?\s*[:=]\s*[\"']?)(?:Bearer|Basic)\s+[^\s\"',}]+",
                   r"\1[REDACTED]", value, flags=re.IGNORECASE)
    value = re.sub(r"(\b(?:" + names + r")[\"']?\s*[:=]\s*[\"']?)[^\s\"',}&]+",
                   r"\1[REDACTED]", value, flags=re.IGNORECASE)
    value = re.sub(r"(?im)^((?:cookie|set-cookie)\s*:\s*)[^\r\n]*", r"\1[REDACTED]", value)
    return value


def checked(argv, *, timeout=None, log_path=None):
    print("COLAB " + " ".join(map(str, argv[1:])), flush=True)
    # The installed 0.8.0 transfer client has no requests timeout. Keep kernel
    # execution foreground and unbounded here, but bound local control/transfer
    # processes. Their TimeoutExpired failures retain the owned session.
    operation = str(argv[4]) if len(argv) > 4 else None
    if timeout is None:
        timeout = None if operation == "exec" else CLI_CONTROL_TIMEOUT_SECONDS
    if log_path is not None:
        # The installed CLI echoes HTTPError URLs containing runtime proxy
        # tokens. Keep raw output only in memory, then persist sanitized text.
        try:
            result = subprocess.run(list(map(str, argv)), check=True, timeout=timeout,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            output = error.output or b""
            sanitized = redact_sensitive(output.decode(errors="replace") if isinstance(output, bytes) else output)
            Path(log_path).write_text(sanitized)
            error.output = sanitized.encode()
            if error.stderr:
                stderr = error.stderr.decode(errors="replace") if isinstance(error.stderr, bytes) else error.stderr
                error.stderr = redact_sensitive(stderr).encode()
            raise
        Path(log_path).write_text(redact_sensitive(result.stdout.decode(errors="replace")))
        return result.returncode
    return subprocess.run(list(map(str, argv)), check=True, timeout=timeout).returncode


def transient_readiness_error(error, log):
    message = log + "\n" + str(error)
    statuses = re.findall(r"\b(?:HTTP(?:Error)?(?:/\d(?:\.\d)?)?|status(?:_code|\s+code)?|response(?:\s+status)?)"
                          r"[\s:=\"'(\[]*([1-5]\d\d)\b", message, re.IGNORECASE)
    statuses += re.findall(r"\b([1-5]\d\d)\s+(?:Client Error|Server Error|Bad Gateway|Service Unavailable|"
                           r"Gateway Timeout|Unauthorized|Forbidden|Bad Request|Not Found|Too Many Requests)\b",
                           message, re.IGNORECASE)
    if any(status.startswith("4") for status in statuses) or re.search(
            r"\b(?:DefaultCredentialsError|RefreshError|InvalidGrantError|invalid_grant|invalid_client|"
            r"Unauthorized|Forbidden|PermissionError|ValidationError|ValueError|TypeError|"
            r"FileNotFoundError|IsADirectoryError|NotADirectoryError)\b|"
            r"authentication failed|permission denied|invalid upload path", message, re.IGNORECASE):
        return False
    if isinstance(error, subprocess.TimeoutExpired) or any(status in {"502", "503", "504"} for status in statuses):
        return True
    return bool(re.search(
        r"\b(?:ConnectionError|ConnectionResetError|ConnectionRefusedError|ConnectTimeout|ReadTimeout|"
        r"ConnectTimeoutError|ReadTimeoutError|RemoteDisconnected)\s*[:(]|"
        r"\bconnection (?:timed out|reset by peer|refused|aborted)\b|read timed out|"
        r"failed to establish a new connection|network is unreachable|no route to host",
        message, re.IGNORECASE))


def upload_when_ready(base, session, uploads, output, metadata, path):
    """Retry idempotent uploads within one deadline, never allocate or execute."""
    deadline = time.monotonic() + CLI_READINESS_TIMEOUT_SECONDS
    metadata["readiness_status"] = "waiting"
    write(path, metadata)
    for source, target in uploads:
        while True:
            remaining = deadline - time.monotonic()
            require(remaining > 0, "Colab readiness budget exhausted; runtime retained. Retry start to resume uploads")
            timeout = min(CLI_READINESS_ATTEMPT_TIMEOUT_SECONDS, remaining)
            attempts = metadata.setdefault("readiness_attempts", [])
            log = output / ("readiness-" + str(len(attempts) + 1).zfill(4) + ".log")
            log.touch(exist_ok=False)
            command = [*base, "upload", *session, source, target]
            record = {"command": list(map(str, command)), "timeout_seconds": timeout,
                      "log": log.name, "exit_code": None}
            started = time.monotonic()
            failure = None
            try:
                checked(command, timeout=timeout, log_path=log)
                record["exit_code"] = 0
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
                failure = error
                record.update(error=type(error).__name__ + ": " + redact_sensitive(str(error)),
                              exit_code=getattr(error, "returncode", None),
                              timed_out=isinstance(error, subprocess.TimeoutExpired),
                              transient=transient_readiness_error(error, log.read_text(errors="replace")))
            finally:
                record.update(seconds=round(time.monotonic() - started, 3), log_sha256=sha256(log))
                attempts.append(record)
                write(path, metadata)
            if failure is None:
                break
            if not record["transient"]:
                raise failure
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RuntimeError("Colab readiness budget exhausted; runtime retained. Retry start to resume uploads") from failure
            print("Colab is not ready; retrying the same upload. Details: " + str(log), flush=True)
            time.sleep(min(CLI_READINESS_POLL_SECONDS, remaining))
    metadata["readiness_status"] = "ready"
    write(path, metadata)


def require_disk_space(destination, payload_bytes, operation):
    require(type(payload_bytes) is int and payload_bytes >= 0, "Invalid " + operation + " byte count")
    free = shutil.disk_usage(destination).free
    needed = payload_bytes + DISK_RESERVE_BYTES
    require(free >= needed, operation + " needs " + str(needed) + " free bytes including the 16 MiB reserve; "
            + str(free) + " available. Runtime retained")


def launcher(metadata):
    """The exec cell stays busy until the actual build exits; no detached worker."""
    component = metadata.get("component_only")
    require(component is None or component in ISOLATED_COMPONENTS, "Unsupported isolated component")
    require(not component or not (metadata["components"] or metadata.get("turbo_binary")),
            "Isolated component execution cannot also request the core component/formal pipeline")
    argv = [metadata["remote_bootstrap"], "--bundle", metadata["remote_bundle"],
            "--bundle-sha256", metadata["bundle"]["sha256"], "--work", metadata["remote_work"],
            "--jobs", str(metadata["jobs"])]
    if metadata.get("turbo_binary"):
        argv += ["--turbo-binary", metadata["remote_turbo"]]
    if metadata["components"]:
        argv += ["--components"]
    if component:
        argv += ["--component-only", component]
    return """import datetime, json, pathlib, subprocess, sys
launch = pathlib.Path(LAUNCH_PATH)
command = [sys.executable, '-u', *BOOTSTRAP_ARGS]
record = {'status': 'running', 'exit_code': None, 'work': WORK_PATH,
          'started_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'command': command}
with launch.open('x') as stream:
    json.dump(record, stream)
def save():
    temporary = launch.with_suffix('.tmp.json')
    temporary.write_text(json.dumps(record, indent=2) + '\\n')
    temporary.replace(launch)
process = None
try:
    with open(LOG_PATH, 'w') as log:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   stdin=subprocess.DEVNULL, text=True, errors='replace', bufsize=1)
        record['pid'] = process.pid
        save()
        for line in process.stdout:
            log.write(line)
            log.flush()
            print(line, end='', flush=True)
        record['exit_code'] = process.wait()
except BaseException as error:
    record['error'] = type(error).__name__ + ': ' + str(error)
    if process is not None and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
    if process is not None:
        record['exit_code'] = process.returncode
finally:
    record['status'] = 'finished'
    record['finished_utc'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    save()
print(json.dumps(record, indent=2), flush=True)
if record['exit_code'] != 0 or record.get('error'):
    raise RuntimeError('Coverage bootstrap failed; collect the retained logs and failure evidence')
""".replace("LAUNCH_PATH", repr(metadata["remote_launch_record"])).replace("BOOTSTRAP_ARGS", repr(argv)).replace(
        "WORK_PATH", repr(metadata["remote_work"])).replace("LOG_PATH", repr(metadata["remote_driver_log"]))


def prepare(args):
    output = args.output.resolve()
    require(not output.exists() or not any(output.iterdir()), "Use a fresh --output directory; existing files are retained")
    require(1 <= args.jobs <= 4, "Use one to four compiler jobs")
    component = getattr(args, "component_only", None)
    require(component is None or component in ISOLATED_COMPONENTS, "Unsupported isolated component")
    require(not component or not (args.components or args.turbo_binary),
            "Isolated component execution cannot also request the core component/formal pipeline")
    output.mkdir(parents=True, exist_ok=True)
    name = "orca-coverage-" + uuid.uuid4().hex
    remote = "/content/" + name
    descriptor = create(output / "coverage-input.zip")
    descriptor["path"] = "coverage-input.zip"
    metadata = {"schema_version": 1, "session": name, "session_created_by_driver": False,
                "remote_work": remote, "remote_bundle": remote + "-input.zip",
                "remote_bootstrap": remote + "-bootstrap.py", "remote_turbo": remote + "-turbo-lean",
                "remote_driver_log": remote + "-driver.log", "remote_launch_record": remote + "-launch.json",
                "state_path": "cli-state/sessions.json", "jobs": args.jobs, "components": args.components,
                "component_only": component,
                "fork_commit": FROZEN, "bundle": descriptor, "production_changes": [],
                "whole_custom_scope_coverage_claimed": False, "eligible_for_rebase": False}
    (output / "cli-state").mkdir()
    for filename in ["remote.py", "bundle.py", "cli.py"]:
        shutil.copy2(HERE / filename, output / filename)
    metadata["bootstrap_sha256"] = sha256(output / "remote.py")
    if args.turbo_binary:
        turbo = args.turbo_binary.resolve()
        require(sha256(turbo) == TURBO_SHA256, "TurboLean differs from the previously verified executable")
        shutil.copy2(turbo, output / "turbo-lean")
        (output / "turbo-lean").chmod(0o700)
        metadata["turbo_binary"] = "turbo-lean"
        metadata["turbo_binary_sha256"] = sha256(output / "turbo-lean")
    (output / "start.py").write_text(launcher(metadata))
    metadata["launcher_sources_sha256"] = {name: sha256(output / name) for name in ["cli.py", "bundle.py", "remote.py", "start.py"]}
    write(output / "job.json", metadata)
    print(json.dumps(metadata, indent=2))
    return metadata


def load_metadata(output):
    metadata = strict_json((output / "job.json").read_bytes())
    require(metadata.get("schema_version") == 1 and metadata.get("fork_commit") == FROZEN, "Wrong prepared job schema or baseline")
    name = metadata.get("session")
    require(isinstance(name, str) and re.fullmatch(r"orca-coverage-[0-9a-f]{32}", name), "Invalid unique session name")
    remote = "/content/" + name
    suffixes = {"remote_work": "", "remote_bundle": "-input.zip", "remote_bootstrap": "-bootstrap.py",
                "remote_turbo": "-turbo-lean", "remote_driver_log": "-driver.log", "remote_launch_record": "-launch.json"}
    require(all(metadata.get(key) == remote + suffix for key, suffix in suffixes.items()), "Prepared remote paths differ from the job identity")
    require(metadata.get("state_path") == "cli-state/sessions.json", "Session state must be relative to --output")
    component = metadata.get("component_only")
    require(component is None or component in ISOLATED_COMPONENTS, "Unsupported isolated component")
    require(not component or not (metadata.get("components") or metadata.get("turbo_binary")),
            "Isolated component execution cannot also request the core component/formal pipeline")
    require(metadata.get("production_changes") == [] and metadata.get("whole_custom_scope_coverage_claimed") is False,
            "Unexpected prepared scope")
    require(not (output / "cli-state").is_symlink(), "Local session-state directory must not be a symlink")
    (output / "cli-state").mkdir(exist_ok=True)
    return metadata


def validate_prepared(output, metadata, turbo_override=None):
    require(metadata["bundle"].get("path") == "coverage-input.zip", "Prepared bundle must be portable")
    require(sha256(output / "coverage-input.zip") == metadata["bundle"]["sha256"], "Prepared bundle changed")
    verify(output / "coverage-input.zip")
    sources = metadata.get("launcher_sources_sha256", {})
    require(set(sources) == {"cli.py", "bundle.py", "remote.py", "start.py"}, "Incomplete launcher inventory")
    for name, expected in sources.items():
        require(not (output / name).is_symlink() and sha256(output / name) == expected, "Prepared launcher changed: " + name)
    require(sources["remote.py"] == metadata.get("bootstrap_sha256"), "Bootstrap hashes disagree")
    require((output / "start.py").read_text() == launcher(metadata), "Prepared launcher arguments changed")
    if metadata.get("turbo_binary"):
        require(metadata["turbo_binary"] == "turbo-lean" and metadata.get("turbo_binary_sha256") == TURBO_SHA256,
                "Prepared TurboLean identity differs")
        turbo = turbo_override.resolve() if turbo_override else output / "turbo-lean"
        require(sha256(turbo) == TURBO_SHA256, "Prepared TurboLean bytes changed")
        return turbo
    require(turbo_override is None, "Prepare a new formal job before supplying TurboLean")
    return None


def validate_export(path, expected_sha256, *, expected_job=None):
    require(sha256(path) == expected_sha256, "Downloaded evidence archive digest differs")
    with zipfile.ZipFile(path) as archive:
        manifest, _ = validate_archive(archive, "EVIDENCE_MANIFEST.json")
        require(manifest.get("remote_job_status") in {"passed", "failed"}, "Evidence job has no terminal status")
        if expected_job:
            for key in ["work_root", "source_root", "bundle_sha256"]:
                require(manifest.get(key) == expected_job.get(key), "Evidence belongs to another job: " + key)
            require(manifest["remote_job_status"] == expected_job["status"], "Evidence status differs from the remote result")
        for name, expected in manifest.get("report_artifact_bindings", {}).items():
            require(name in manifest["files"] and manifest["files"][name]["sha256"] == expected, "Report artifact was not exported: " + name)
        require(not manifest.get("integrity_errors") or manifest["remote_job_status"] == "failed", "Passed evidence contains integrity errors")
        return manifest


def stop_created(base, session, metadata, path):
    require(metadata.get("session_created_by_driver") is True, "Refusing to stop a session not created by this job")
    if metadata.get("session_stopped"):
        return
    try:
        checked([*base, "stop", *session])
    except BaseException as error:
        metadata["stop_error"] = type(error).__name__ + ": " + redact_sensitive(str(error))
        write(path, metadata)
        raise
    metadata["session_stopped"] = True
    metadata.pop("stop_error", None)
    write(path, metadata)


def download_optional(base, session, source, target):
    try:
        checked([*base, "download", *session, source, target])
        return target.is_file()
    except subprocess.CalledProcessError:
        return False


def collect(base, session, output, metadata, path, *, archive_only=False):
    require(metadata.get("session_created_by_driver") is True and not metadata.get("session_stopped"), "No live session owned by this job")
    destination = output / ("collection-" + uuid.uuid4().hex[:12])
    destination.mkdir()
    metadata.setdefault("collection_attempts", []).append(destination.name)
    write(path, metadata)
    launch_file, job_file = destination / "launch.json", destination / "remote-job.json"
    launch_ok = download_optional(base, session, metadata["remote_launch_record"], launch_file)
    job_ok = download_optional(base, session, metadata["remote_work"] + "/job.json", job_file)
    log_ok = download_optional(base, session, metadata["remote_driver_log"], destination / "driver.log")
    require(launch_ok, "Launch record unavailable; runtime retained for inspection")
    launch = strict_json(launch_file.read_bytes())
    require(launch.get("work") == metadata["remote_work"], "Launch record belongs to another job")
    require(launch.get("status") == "finished", "The foreground job is still running; collect after it finishes")
    require(log_ok, "Driver log unavailable; runtime retained for failure evidence")
    metadata["collected_evidence"] = {"directory": destination.name, "archive": None, "status": "failed",
                                      "bootstrap_exit_code": launch.get("exit_code"), "complete_export": False,
                                      "archive_only": archive_only, "extracted": False}
    write(path, metadata)
    result = strict_json(job_file.read_bytes()) if job_ok else None
    require(isinstance(result, dict), "Remote result unavailable; logs saved and runtime retained until a complete export exists")
    require(result.get("fork_commit") == FROZEN and result.get("work_root") == metadata["remote_work"] and
            result.get("source_root") == metadata["remote_work"] + "/Orca-Flashforge" and
            result.get("bundle_sha256") == metadata["bundle"]["sha256"], "Remote result identity differs")
    require(result.get("status") in {"passed", "failed"}, "Evidence belongs to an unfinished result; runtime retained")
    descriptor = result.get("evidence")
    require(isinstance(descriptor, dict) and not result.get("export_error"),
            "Missing or incomplete evidence export; logs saved and runtime retained")
    require(descriptor.get("path") == metadata["remote_work"] + "/coverage-evidence.zip", "Unexpected remote export path")
    require(type(descriptor.get("bytes")) is int and descriptor["bytes"] > 0 and
            type(descriptor.get("files")) is int and descriptor["files"] > 0 and
            isinstance(descriptor.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", descriptor["sha256"]),
            "Invalid evidence export descriptor; runtime retained")
    evidence = destination / "coverage-evidence.zip"
    require_disk_space(destination, descriptor["bytes"], "Evidence download")
    checked([*base, "download", *session, descriptor["path"], evidence])
    require(evidence.is_file() and evidence.stat().st_size == descriptor["bytes"],
            "Downloaded evidence size differs; runtime retained")
    manifest = validate_export(evidence, descriptor["sha256"], expected_job=result)
    require(len(manifest["files"]) == descriptor["files"], "Evidence file count differs; runtime retained")
    write(destination / "evidence-manifest.json", manifest)
    metadata["collected_evidence"].update(
        archive={"path": evidence.relative_to(output).as_posix(), "sha256": descriptor["sha256"], "bytes": descriptor["bytes"]},
        archive_verified=True)
    write(path, metadata)
    require(not manifest.get("integrity_errors"), "Incomplete exported artifacts; verified archive saved and runtime retained")
    if not archive_only:
        with zipfile.ZipFile(evidence) as archive:
            require_disk_space(destination, sum(info.file_size for info in archive.infolist()), "Evidence extraction")
            archive.extractall(destination / "evidence")
        metadata["collected_evidence"]["extracted"] = True
    status = result["status"] if type(launch.get("exit_code")) is int and launch["exit_code"] == 0 and not launch.get("error") else "failed"
    metadata["collected_evidence"].update(status=status, complete_export=True)
    write(path, metadata)
    stop_created(base, session, metadata, path)
    print(json.dumps(metadata["collected_evidence"], indent=2))
    return 0 if status == "passed" else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "start", "status", "collect", "stop"])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--colab", default="colab")
    parser.add_argument("--auth", choices=["adc", "oauth2"], default="oauth2")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--turbo-binary", type=Path)
    parser.add_argument("--components", action="store_true")
    parser.add_argument("--component-only", choices=ISOLATED_COMPONENTS,
                        help="Run one named native component on its own CPU runtime, without rebuilding the core")
    parser.add_argument("--archive-only", action="store_true", help="Validate collected evidence without extracting it locally")
    args = parser.parse_args(argv)
    require(not args.archive_only or args.action == "collect", "--archive-only applies only to collect")
    if args.action == "prepare":
        prepare(args)
        return 0
    output = args.output.resolve()
    path = output / "job.json"
    metadata = load_metadata(output)
    base = [args.colab, "--auth=" + args.auth, "--config", output / "cli-state/sessions.json"]
    session = ["-s", metadata["session"]]
    if args.action == "start":
        require(not metadata.get("session_stopped"), "Session already stopped. Prepare a fresh job")
        require(not metadata.get("launch_attempted"), "Launch already attempted. Use status or collect")
        turbo = validate_prepared(output, metadata, args.turbo_binary)
        if not metadata["session_created_by_driver"]:
            require(not metadata.get("allocation_attempted"),
                    "Previous allocation is uncertain. Inspect official CLI sessions before any further allocation")
            metadata["allocation_attempted"] = True
            write(path, metadata)
            try:
                checked([*base, "new", *session])
            except BaseException as error:
                metadata["allocation_error"] = type(error).__name__ + ": " + redact_sensitive(str(error))
                write(path, metadata)
                raise
            metadata["session_created_by_driver"] = True
            write(path, metadata)
        try:
            uploads = [(output / "coverage-input.zip", metadata["remote_bundle"]),
                       (output / "remote.py", metadata["remote_bootstrap"])]
            if turbo:
                uploads.append((turbo, metadata["remote_turbo"]))
            upload_when_ready(base, session, uploads, output, metadata, path)
            metadata.pop("start_error", None)
            metadata["launch_attempted"] = True
            write(path, metadata)
            checked([*base, "exec", *session, "--timeout", "0", "-f", output / "start.py"])
            metadata["foreground_cli_exit_code"] = 0
            write(path, metadata)
            # CLI 0.8.0 can return zero after a kernel execution error. The saved
            # bootstrap process result is authoritative for completion.
            launch_file = output / ("foreground-" + uuid.uuid4().hex[:12] + ".json")
            require(download_optional(base, session, metadata["remote_launch_record"], launch_file),
                    "Foreground launch record unavailable; use status or collect")
            launch = strict_json(launch_file.read_bytes())
            require(launch.get("work") == metadata["remote_work"], "Launch record belongs to another job")
            metadata["foreground_launch_record"] = {"path": launch_file.name, "sha256": sha256(launch_file)}
            metadata["bootstrap_exit_code"] = launch.get("exit_code")
            metadata["bootstrap_status"] = launch.get("status")
            write(path, metadata)
            require(launch.get("status") == "finished", "The foreground job is still running; use status or collect")
            require(type(launch.get("exit_code")) is int and launch["exit_code"] == 0 and not launch.get("error"),
                    "Remote bootstrap failed; collect the retained failure evidence")
        except BaseException as error:
            metadata["start_error"] = type(error).__name__ + ": " + redact_sensitive(str(error))
            metadata.setdefault("foreground_cli_exit_code", getattr(error, "returncode", None))
            write(path, metadata)
            if not metadata.get("launch_attempted"):
                print("Runtime retained. Retry start to resume uploads on this same session, or inspect status.", file=sys.stderr)
            else:
                print("Runtime retained. Run collect to download failure evidence before stopping it.", file=sys.stderr)
            raise
    elif args.action == "status":
        require(metadata.get("session_created_by_driver") is True, "No session created by this job")
        checked([*base, "status", *session])
        destination = output / ("status-" + uuid.uuid4().hex[:12] + ".json")
        if download_optional(base, session, metadata["remote_work"] + "/job.json", destination):
            state = strict_json(destination.read_bytes())
            print(json.dumps({key: state.get(key) for key in ["status", "phase", "error", "evidence"]}, indent=2))
    elif args.action == "collect":
        return collect(base, session, output, metadata, path, archive_only=args.archive_only)
    elif args.action == "stop":
        stop_created(base, session, metadata, path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
