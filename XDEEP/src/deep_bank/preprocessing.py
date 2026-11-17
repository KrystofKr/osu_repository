"""Deterministic technical redaction, not a claim of complete anonymisation.

Names require an explicit, privately reviewed list. No pattern is learnt from
labels, and no amount/date field is passed through the text patterns.
"""
from dataclasses import replace
import re

from .contracts import ModelInputs, TEXT_FIELDS

# A short account number needs an explicit account context: 11/2026 is a date.
PATTERNS = {
    "context_account": re.compile(
        r"\b(?:účet|účtu|číslo účtu)\s*[:=]?\s*(?:\d{1,6}-)?\d{1,10}/\d{4}(?!\d)", re.I
    ),
    "account": re.compile(r"(?<!\w)(?:\d{1,6}-)?\d{5,10}/\d{4}(?!\d)"),
    "cz_iban": re.compile(r"\bCZ\d{2}(?: ?\d){20}\b", re.I),
    "masked_card": re.compile(r"\b\d{4}[ -]?\d{2}[*Xx]{2}[ -]*[*Xx]{4}[ -]*\d{4}\b"),
    "email": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "cz_phone": re.compile(r"(?<!\w)\+420[ ]?\d{3}[ ]?\d{3}[ ]?\d{3}(?!\d)"),
    "payment_id": re.compile(
        r"\b(?:VS|KS|SS|variabilní symbol|reference(?: platby)?|číslo faktury)\s*[:#=]?\s*"
        r"(?=[A-Za-z0-9/_-]*\d)[A-Za-z0-9/_-]+", re.I
    ),
}


def redact_text(value, *, rule_names, private_names=()):
    if any(not isinstance(name, str) or not name.strip() for name in private_names):
        raise ValueError("private names must be nonempty strings")
    for name in sorted(set(private_names), key=lambda item: (-len(item), item)):
        value = re.sub(r"(?<!\w)" + re.escape(name) + r"(?!\w)", " ", value, flags=re.I)
    for name in rule_names:
        value = PATTERNS[name].sub(" ", value)
    # Remove punctuation left by a removed trailing identifier, not sentence content.
    value = re.sub(r"\s+", " ", value).strip()
    return value.rstrip(" ,;")


def clean_inputs(inputs: ModelInputs, config, *, private_names=()):
    if config.get("mode") != "remove":
        raise ValueError("this development version supports removal, not synthetic replacement")
    names = config.get("rules")
    if not isinstance(names, list) or any(name not in PATTERNS for name in names):
        raise ValueError("unknown redaction rule")
    changed = {field: redact_text(getattr(inputs, field), rule_names=names, private_names=private_names)
               for field in TEXT_FIELDS}
    return replace(inputs, **changed)
