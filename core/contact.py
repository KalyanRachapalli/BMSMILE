"""Validation for commuter contact information."""

import re


def normalize_phone(value: str) -> str:
    """Normalize an international phone number to E.164-like digits and +."""
    if not isinstance(value, str):
        raise ValueError("Enter an international phone number, for example +919876543210.")
    compact = re.sub(r"[\s().-]", "", value)
    if not re.fullmatch(r"\+[1-9][0-9]{7,14}", compact):
        raise ValueError("Enter an international phone number, for example +919876543210.")
    return compact
