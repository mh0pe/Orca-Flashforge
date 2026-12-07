"""Three exact uninstrumented changes to the whole original FFUtils TU."""
from __future__ import annotations

CASES = [
    "url_easy_allocation_failure_and_restoration",
    "url_decode_allocation_failure_and_restoration",
    "http_easy_allocation_failure_and_restoration",
]
ASSERTIONS_PER_CASE = [3, 3, 10]
VARIANTS = [
    {
        "name": "discard_url_input_when_handle_allocation_fails",
        "classification": "allocation_failure_fallback_regression",
        "before": "    if (curl == nullptr) {\n        return str;\n    }",
        "after": "    if (curl == nullptr) {\n        return std::string();\n    }",
        "expected_assertion": "init_failure_result == encoded",
        "completed_cases": 0,
        "failure_phase": "url_handle_failure",
    },
    {
        "name": "discard_url_input_when_decoder_allocation_fails",
        "classification": "allocation_failure_fallback_regression",
        "before": "    if (decodedStr == nullptr) {\n        return str;\n    }",
        "after": "    if (decodedStr == nullptr) {\n        return std::string();\n    }",
        "expected_assertion": "decode_failure_result == encoded",
        "completed_cases": 1,
        "failure_phase": "url_decode_failure",
    },
    {
        "name": "wrong_http_status_when_handle_allocation_fails",
        "classification": "allocation_failure_fallback_regression",
        "before": "    if (curl == nullptr) {\n        return -1;\n    }",
        "after": "    if (curl == nullptr) {\n        return 0;\n    }",
        "expected_assertion": "failed_status == -1",
        "completed_cases": 2,
        "failure_phase": "http_handle_failure",
    },
]


def mutated_source(original: str, variant: dict) -> str:
    if original.count(variant["before"]) != 1:
        raise ValueError("Mutation anchor is not unique: " + variant["name"])
    result = original.replace(variant["before"], variant["after"], 1)
    if result == original:
        raise ValueError("Mutation did not change the source")
    return result
