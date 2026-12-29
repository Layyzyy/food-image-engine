"""Conservative identity keys. Alias knowledge remains in the master catalog."""

import re
import unicodedata


MAX_NAME_LENGTH = 200
_ABBREVIATIONS = {
    "spl": "special",
    "chkn": "chicken",
    "panner": "paneer",
    "msl": "masala",
}


def normalize_name(name: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Food name must be non-empty text")
    if len(name) > MAX_NAME_LENGTH:
        raise ValueError(f"Food name exceeds {MAX_NAME_LENGTH} characters")
    normalized = unicodedata.normalize("NFKC", name).casefold()
    # Keep letters, numbers, and combining marks in Kannada and other scripts.
    normalized = "".join(
        char if unicodedata.category(char)[0] in {"L", "N", "M"} else " "
        for char in normalized
    )
    tokens = [_ABBREVIATIONS.get(token, token) for token in normalized.split()]
    if not tokens:
        raise ValueError("Food name must contain a letter or number")
    key = " ".join(tokens)
    if len(key) > 300:
        raise ValueError("Normalized food name exceeds 300 characters")
    return key


def display_name(key: str) -> str:
    return re.sub(r"(^|\s)([a-z])", lambda match: match[1] + match[2].upper(), key)
