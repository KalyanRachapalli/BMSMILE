"""Normalize and validate campus identifiers without proving membership."""

import re

USN_PATTERN = re.compile(r"1(?:BY|TD|TEAI|TE)[0-9]{2}[A-Z]{2}[0-9]{3}", re.ASCII | re.IGNORECASE)
LEGACY_EMPLOYEE_PATTERN = re.compile(r"[A-Z0-9][A-Z0-9_-]{2,31}", re.ASCII | re.IGNORECASE)
USN_LIKE_PATTERN = re.compile(r"[0-9][A-Z]{2,4}[0-9]", re.ASCII | re.IGNORECASE)


def normalize_identity(value: str) -> str:
    """Trim outer whitespace and uppercase ASCII letters; retain digits/zeroes."""
    if not isinstance(value, str):
        return ""
    value = value.strip()
    return value.upper() if value.isascii() else value


def valid_usn(value: str) -> bool:
    return USN_PATTERN.fullmatch(normalize_identity(value)) is not None


def valid_identity(value: str, category: str | None, *, synthetic: bool = False) -> bool:
    """Validate the identifier format according to the roster category.

    Synthetic fixture identifiers remain usable only in synthetic databases.
    Faculty/staff can retain the legacy employee identifier format.
    """
    normalized = normalize_identity(value)
    if USN_PATTERN.fullmatch(normalized):
        return True
    if synthetic and normalized.startswith("SYNTHETIC"):
        return bool(re.fullmatch(r"SYNTHETIC[0-9]+", normalized, re.ASCII))
    if category == "student" or USN_LIKE_PATTERN.match(normalized):
        return False
    return category in {None, "faculty", "staff"} and LEGACY_EMPLOYEE_PATTERN.fullmatch(normalized) is not None
