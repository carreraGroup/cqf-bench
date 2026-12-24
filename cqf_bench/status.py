"""Canonical benchmark result statuses.

The legacy ``passed`` and ``conformance`` fields remain for compatibility; new
records carry one of these explicit statuses so semantic correctness is not
confused with availability or operational failure.
"""

PASS = "PASS"
FAIL = "FAIL"
ERROR = "ERROR"
TIMEOUT = "TIMEOUT"
UNSUPPORTED = "UNSUPPORTED"
NOT_RUN = "NOT_RUN"
INVALID = "INVALID"
DISPUTED = "DISPUTED"

ALL = {PASS, FAIL, ERROR, TIMEOUT, UNSUPPORTED, NOT_RUN, INVALID, DISPUTED}


def conformance_status(bucket: str) -> str:
    return {
        "success": PASS,
        "unsupported": UNSUPPORTED,
        "warning": ERROR,
        "fail": ERROR,
        "unexpected": INVALID,
    }.get(bucket, INVALID)
