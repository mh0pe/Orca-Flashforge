"""Exact uninstrumented semantic controls for the original FFUtils TU."""
from __future__ import annotations

CASES = [
    "preset_constructors", "printer_catalog", "capability_pid_domain", "public_preset_map_updates",
    "status_aliases_and_colors", "device_error_codes", "utf8_substring_byte_characterization",
    "truncation_byte_characterization", "wx_utf8_roundtrip", "dc_trim_boundaries",
    "window_elision_boundaries", "multiline_elision", "window_wrap_progressing_inputs",
    "dc_ascii_wrap_delimiters", "newline_counting", "contained_rectangles", "real_clock_timestamp",
    "real_curl_binary_url_decode", "http_selected_ascii_headers", "http_prefix_key_precedence",
    "http_preserves_existing_and_first_duplicate", "http_empty_key_characterization",
    "http_status_survives_body_callback_abort", "http_empty_selection",
    "http_connection_closed_without_response", "http_connection_refused", "http_real_response_timeout",
]

# Independently tallied from the literal fixture and its bounded iteration sets.
# Native output must report these actual deltas, including the single exhaustive
# PID case. This is an assertion census, not additional product coverage.
ASSERTIONS_PER_CASE = [4, 41, 262144, 6, 45, 23, 10, 7, 3, 5, 6, 6, 4, 6, 6, 12, 3, 7, 6, 3, 4, 3, 2, 2, 2, 2, 3]

VARIANTS = [
    {
        "name": "wrong_printer_model_identifier", "classification": "mapping_regression",
        "before": '"Flashforge-Adventurer-5M")', "after": '"Flashforge-Adventurer-5M-mutant")',
        "expected_assertion": "FFUtils::getPrinterModelId(item.pid)==item.model", "completed_cases": 1,
    },
    {
        "name": "wrong_ams_pid", "classification": "capability_regression",
        "before": "pid == AD5X || pid == GUIDER_4 || pid == GUIDER_4_PRO",
        "after": "pid == OTHER || pid == GUIDER_4 || pid == GUIDER_4_PRO",
        "expected_assertion": "FFUtils::isPrinterSupportAms(pid)==expected_ams", "completed_cases": 2,
    },
    {
        "name": "wrong_error_status_color", "classification": "status_regression",
        "before": 'color = wxColour("#FD4A29");', "after": 'color = wxColour("#000000");',
        "expected_assertion": "color==wxColour(item.color)", "completed_cases": 4,
    },
    {
        "name": "wrong_filament_error_message", "classification": "error_mapping_regression",
        "before": 'st = _L("No filament");', "after": 'st = _L("Filament present");',
        "expected_assertion": "FFUtils::converDeviceError(item.first)==wxString::FromUTF8(item.second)", "completed_cases": 5,
    },
    {
        "name": "discard_substring_start", "classification": "byte_substring_regression",
        "before": "return str.substr(start, i - start);", "after": "return str.substr(0, i - start);",
        "expected_assertion": 'FFUtils::utf8Substr("alphabet",2,3)=="pha"', "completed_cases": 6,
    },
    {
        "name": "empty_text_has_zero_lines", "classification": "line_count_regression",
        "before": "int lines = 1;", "after": "int lines = 0;",
        "expected_assertion": 'FFUtils::getStringLines("")==1', "completed_cases": 14,
    },
    {
        "name": "invert_containment_axis", "classification": "geometry_regression",
        "before": "containerSize.x * imgSize.y > imgSize.x * containerSize.y",
        "after": "containerSize.x * imgSize.y < imgSize.x * containerSize.y",
        "expected_assertion": "FFUtils::calcContainedRect(wxSize(100,80),wxSize(200,100),false)==wxRect(0,15,100,50)",
        "completed_cases": 15,
    },
    {
        "name": "drop_decoded_binary_length", "classification": "binary_decode_regression",
        "before": "return std::string(decodedStr, outLength);", "after": "return std::string(decodedStr);",
        "expected_assertion": 'FFUtils::urlUnescape("A%00B")==std::string("A\\0B",3)', "completed_cases": 17,
    },
    {
        "name": "case_sensitive_header_matching", "classification": "header_matching_regression",
        "before": "tolower(header[i]) != tolower(key[i])", "after": "header[i] != key[i]",
        "expected_assertion": 'headers["x-trace"]=="X-Trace: alpha\\r\\n"', "completed_cases": 18,
    },
    {
        "name": "overwrite_existing_header", "classification": "caller_state_regression",
        "before": "clientData.first.emplace(key, header);", "after": "clientData.first.insert_or_assign(key, header);",
        "expected_assertion": 'headers["x-keep"]=="caller-owned"', "completed_cases": 20,
    },
]


def mutated_source(original: str, variant: dict) -> str:
    if original.count(variant["before"]) != 1:
        raise ValueError("Mutation anchor is not unique: " + variant["name"])
    result = original.replace(variant["before"], variant["after"], 1)
    if result == original:
        raise ValueError("Mutation did not change the source")
    return result
