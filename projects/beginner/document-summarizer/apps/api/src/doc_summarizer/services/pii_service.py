"""PII detection service.

Architecture decision D10: detect-and-warn only. Detection never blocks ingestion;
the flag is surfaced to the user in the DocumentOut response.

Uses fast regex patterns — no external API calls, so no additional cost or latency.
"""

from __future__ import annotations

import re

_PATTERNS: dict[str, re.Pattern[str]] = {
    "email": re.compile(
        r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"
    ),
    "phone_us": re.compile(
        r"\b(?:\+1[\s\-.]?)?\(?\d{3}\)?[\s\-\.]\d{3}[\s\-\.]\d{4}\b"
    ),
    "ssn": re.compile(
        r"\b(?!000|666|9\d{2})\d{3}-(?!00)\d{2}-(?!0{4})\d{4}\b"
    ),
    "credit_card": re.compile(
        r"\b(?:4\d{3}|5[1-5]\d{2}|6011|3[47]\d{2})[\s\-]?\d{4}[\s\-]?\d{4}[\s\-]?\d{4}\b"
    ),
    "ip_address": re.compile(
        r"\b(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\b"
    ),
}


def detect_pii(text: str) -> tuple[bool, list[str]]:
    """Return (detected, list_of_pii_type_names).

    Scans *text* for each pattern and accumulates the names of all matched types.
    Safe to call with an empty string.
    """
    if not text:
        return False, []
    detected: list[str] = [name for name, pat in _PATTERNS.items() if pat.search(text)]
    return bool(detected), detected
