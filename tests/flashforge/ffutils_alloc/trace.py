"""Read actual allocator events and independently check their full ledger/sequence.

No native execution occurs on import. Synthetic preflight traces are explicitly
labeled by their caller and cannot become production coverage reports.
"""
from __future__ import annotations
import json
from pathlib import Path

KINDS = {"malloc", "free", "realloc", "strdup", "calloc"}
PHASES = ["global_init", "version_profile", "probe_create", "probe_decode", "probe_free_decoded", "probe_cleanup",
          "url_handle_failure", "url_handle_restored", "url_decode_failure", "url_decode_restored",
          "http_handle_failure", "http_handle_restored", "global_cleanup"]
RESTORATIONS = ["url_handle_restored", "url_decode_restored", "http_handle_restored"]
CAPACITIES = {"event_capacity": 65536, "allocation_capacity": 8192}


def need(condition, message):
    if not condition:
        raise RuntimeError("Allocator admission: " + message)


def integer(value, label):
    need(type(value) is int and value >= 0, label + " is not a nonnegative integer")
    return value


def no_duplicate_keys(pairs):
    data = {}
    for key, value in pairs:
        need(key not in data, "duplicate JSON key: " + key)
        data[key] = value
    return data


def normalized(parts, events):
    base = parts[0]["allocation_base"]
    output = []
    for phase in parts:
        for event in events[phase["begin"]:phase["end"]]:
            item = {key: event[key] for key in ("kind", "n", "size", "old_id", "new_id", "injected")}
            for key in ("old_id", "new_id"):
                need(item[key] == 0 or item[key] > base, "operation changed a preexisting allocation")
                if item[key]:
                    item[key] -= base
            output.append(item)
    return output


def validate_data(data, *, completed_cases, variant=None):
    """Reconstruct all callback ownership, including initialization and cleanup."""
    need(data.get("schema_version") == 1 and data.get("suite") == "ffutils_alloc", "wrong trace schema/suite")
    need(data.get("status") == ("semantic_failure" if variant else "passed"), "trace status is not admitted")
    need(not data.get("callback_error"), "callback recorded an unsupported sequence")
    need(data.get("curl_version_number") == 0x080500 and data.get("curl_version") == "8.5.0", "unreviewed libcurl profile")
    need(data.get("wx_initialization") == "none", "wx initialization is outside this lane")
    need(data.get("global_initialized") is True and data.get("global_cleanup_completed") is True, "global lifecycle incomplete")
    need(all(data.get(k) == v for k, v in CAPACITIES.items()), "callback memory bound changed")
    events, phases = data["events"], data["phases"]
    need(isinstance(events, list) and 0 < len(events) <= CAPACITIES["event_capacity"], "empty or excessive event count")
    need(isinstance(phases, list), "missing phases")
    names = [phase["name"] for phase in phases]
    if variant:
        end = PHASES.index(variant["failure_phase"]) + 1
        expected = PHASES[:end] + ["global_cleanup"]
    else:
        expected = PHASES
    need(names == expected, "missing, extra or reordered execution phase")
    live, last_id, next_event, failures = set(), 0, 0, 0
    by_name = {}
    for index, phase in enumerate(phases, 1):
        need(phase["aborted"] is False, "aborted callback phase")
        begin, end = integer(phase["begin"], "phase begin"), integer(phase["end"], "phase end")
        need(begin == next_event and begin <= end <= len(events), "noncontiguous event phases")
        need(phase["allocation_base"] == last_id and phase["live_before"] == sorted(live), "phase starting ledger differs")
        for event in events[begin:end]:
            need(event["kind"] in KINDS and event["phase"] == index, "invalid allocator kind/phase")
            for field in ("n", "size", "old_id", "new_id"):
                integer(event[field], "event " + field)
            need(type(event["injected"]) is bool, "invalid injected flag")
            kind, old, new = event["kind"], event["old_id"], event["new_id"]
            if kind == "free":
                need(event["n"] == 0 and event["size"] == 0 and new == 0 and not event["injected"], "malformed free")
                need(old == 0 or old in live, "unknown or repeated free")
                if old:
                    live.remove(old)
            else:
                need(event["n"] == 1 if kind != "calloc" else event["n"] > 0, "unsupported allocation arity")
                need(event["size"] > 0, "zero-sized allocation is outside this profile")
                need(old == 0 or kind == "realloc" and old in live, "unknown realloc/source allocation")
                if event["injected"]:
                    need(new == 0 and kind in {"malloc", "calloc"}, "wrong injected result")
                    failures += 1
                else:
                    need(new == last_id + 1 and new not in live, "allocation IDs are not fresh and contiguous")
                    last_id = new
                    if old:
                        live.remove(old)
                    live.add(new)
            need(len(live) <= CAPACITIES["allocation_capacity"], "live allocation bound exceeded")
        need(phase["live_after"] == sorted(live), "phase ending ledger differs")
        next_event = end
        by_name[phase["name"]] = phase
    need(next_event == len(events) and not live, "unbound trailing events or allocation leak after cleanup")
    need(data["cases"] == completed_cases, "native case count differs from admitted prefix")
    need(failures == data["injected_failures"] == (variant["completed_cases"] + 1 if variant else 3), "incorrect failure count")

    create, decode, released, cleanup = [by_name[name] for name in ("probe_create", "probe_decode", "probe_free_decoded", "probe_cleanup")]
    prefix = normalized([create], events)
    need(prefix and prefix[0]["kind"] == "calloc" and prefix[0]["n"] == 1 and prefix[0]["size"] > 0,
         "real handle probe did not begin with the reviewed calloc")
    decode_rows = events[decode["begin"]:decode["end"]]
    need(len(decode_rows) == 1 and decode_rows[0]["kind"] == "malloc" and decode_rows[0]["n"] == 1 and
         decode_rows[0]["size"] == 9 and decode_rows[0]["new_id"] > 0, "real decoder allocation is not the expected 9-byte buffer")
    need(create["live_before"] == cleanup["live_after"], "probe leaked callback allocations")
    success = normalized([create, decode, released, cleanup], events)
    need(all(not item["injected"] for item in success), "probe was not disarmed")
    handle_failure = [dict(prefix[0], new_id=0, injected=True)]
    decoder_failure = normalized([create, decode, cleanup], events)
    decoder_failure[len(prefix)] = dict(decoder_failure[len(prefix)], new_id=0, injected=True)
    matches = []
    for name, expected_sequence in (("url_handle_failure", handle_failure), ("url_handle_restored", success),
                                     ("url_decode_failure", decoder_failure), ("url_decode_restored", success),
                                     ("http_handle_failure", handle_failure)):
        if name not in by_name:
            continue
        phase = by_name[name]
        need(normalized([phase], events) == expected_sequence, "failure/restoration sequence changed: " + name)
        need(phase["live_before"] == phase["live_after"], "target did not restore callback ownership: " + name)
        matches.append(name)
    restorations = [name for name in RESTORATIONS if name in by_name]
    if "http_handle_failure" in by_name:
        need(data["http_no_pending_connection"] is True, "handle failure left a loopback connection")
    if "http_handle_restored" in by_name:
        http = by_name["http_handle_restored"]
        need(http["end"] > http["begin"] and http["live_before"] == http["live_after"], "HTTP restoration callback activity/cleanup absent")
        need(not any(event["injected"] for event in events[http["begin"]:http["end"]]), "HTTP restoration remained armed")
        need(data["http_requests"] == 1, "missing or extra restoration request")
    else:
        need(data["http_requests"] == 0, "unexpected HTTP request before restoration")
    return {"status": "passed", "events_replayed": len(events), "allocation_identities": last_id,
            "injected_failures": failures, "exact_sequence_matches": matches,
            "successful_restoration_phases": restorations, "global_callback_ledger_empty": True,
            "coverage_credit": False}


def validate_file(path, *, completed_cases, variant=None):
    path = Path(path)
    need(path.is_file() and 0 < path.stat().st_size <= 32 * 1024 * 1024, "trace missing or exceeds 32 MiB bound")
    data = json.loads(path.read_text(), object_pairs_hook=no_duplicate_keys)
    return validate_data(data, completed_cases=completed_cases, variant=variant)
