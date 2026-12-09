"""Mask everything that is not a word to spell-check, before spell-checking.

Two reasons: standard codes, amounts and identifiers are not words (fewer false
alarms), and the masked text is all a language model ever sees as context, so names,
e-mail addresses and amounts never leave the system (data minimisation, ADR-0004).
"""

import re

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("URL", re.compile(r"\bhttps?://\S+|\bwww\.\S+", re.IGNORECASE)),
    ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}\b")),
    # Standard codes such as NEN-EN-ISO 9001:2015, DIN EN 13445-3, ISO/IEC 17025, VDE 0100.
    (
        "NORM",
        re.compile(
            r"\b(?:NEN|NPR|NTA|EN|ISO|IEC|DIN|VDE|ASTM|BS|CEN|IEEE|BRL)"
            r"(?:[\s/-]+(?:NEN|EN|ISO|IEC|DIN|VDE|TS))*[\s/-]*\d[\w.:-]*"
        ),
    ),
    # Tokens containing a digit, and runs of them joined by . , : / - : amounts (1.210,00),
    # dates (28-11-2026), codes (M12x1,5, PO-2026-00042 -> PO-<NUM>). A word attached to a
    # number by punctuation stays a word ("Kallibratie-2" -> "Kallibratie-<NUM>"), so a typo
    # in it is still checked.
    ("NUM", re.compile(r"\w*\d\w*(?:[.,:/-]\w*\d\w*)*")),
]


def mask(text: str, names: list[str]) -> str:
    """Replace names and non-word tokens with <PLACEHOLDER>s."""
    for name in sorted({n for n in names if n.strip()}, key=len, reverse=True):
        # Whole words only: a short name must not blank out part of a longer word (and
        # hide a typo in it). Lookarounds, not \b, because names can end in "B.V.".
        pattern = rf"(?<!\w){re.escape(name)}(?!\w)"
        text = re.sub(pattern, "<NAME>", text, flags=re.IGNORECASE)
    for label, pattern in _PATTERNS:
        text = pattern.sub(f"<{label}>", text)
    return text
