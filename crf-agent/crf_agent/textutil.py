"""Text normalization and fuzzy comparison for Azerbaijani/English/Russian/Turkish.

Deterministic helpers (no LLM). Handles the Ə/E and İ/I equivalences required
by check Y1 and the register naming rule for column J.
"""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

_EQUIV = {
    "ə": "e", "Ə": "e",
    "ı": "i", "I": "i", "İ": "i", "i̇": "i",
    "ё": "е", "Ё": "Е",
}

_WS = re.compile(r"\s+")
_LEGAL = re.compile(r"[^\w\s]", re.UNICODE)


def normalize(text: str) -> str:
    """Fold case, Azerbaijani letter variants, punctuation and whitespace."""
    if text is None:
        return ""
    s = str(text)
    for src, dst in _EQUIV.items():
        s = s.replace(src, dst)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.casefold()
    s = _LEGAL.sub(" ", s)
    s = _WS.sub(" ", s).strip()
    return s


def similarity(a: str, b: str) -> float:
    na, nb = normalize(a), normalize(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    return SequenceMatcher(None, na, nb).ratio()


def fuzzy_equal(a: str, b: str, threshold: float = 0.85) -> bool:
    return similarity(a, b) >= threshold


_DATE_PATTERNS = [
    ("%d/%m/%Y", r"^\d{1,2}/\d{1,2}/\d{4}$"),
    ("%d.%m.%Y", r"^\d{1,2}\.\d{1,2}\.\d{4}$"),
    ("%d-%m-%Y", r"^\d{1,2}-\d{1,2}-\d{4}$"),
    ("%d/%m/%y", r"^\d{1,2}/\d{1,2}/\d{2}$"),
    ("%d.%m.%y", r"^\d{1,2}\.\d{1,2}\.\d{2}$"),
]


def parse_date(value):
    """Return (datetime|None, was_text: bool). Accepts dates, text dates, junk.

    Returns (None, True) for unparseable values such as '11/18/206' so the
    caller can raise a date-format warning.
    """
    import datetime as dt

    if value is None or (isinstance(value, str) and not value.strip()):
        return None, False
    if isinstance(value, dt.datetime):
        return value, False
    if isinstance(value, dt.date):
        return dt.datetime(value.year, value.month, value.day), False
    s = str(value).strip()
    for fmt, pattern in _DATE_PATTERNS:
        if re.match(pattern, s):
            try:
                return dt.datetime.strptime(s, fmt), True
            except ValueError:
                continue
    return None, True


def parse_amount(value):
    """Parse a number from '1 560,00', '1560.00', 1560, etc. None if not numeric."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    s = re.sub(r"[^\d,.\-]", "", s)
    if not s or not re.search(r"\d", s):
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def fmt_amount(value, currency: str = "") -> str:
    if value is None:
        return "—"
    s = f"{value:,.2f}".replace(",", " ").replace(".", ",")
    return f"{s} {currency}".strip()


def fmt_date(value) -> str:
    import datetime as dt
    if isinstance(value, dt.datetime):
        return value.strftime("%d.%m.%Y")
    if isinstance(value, dt.date):
        return value.strftime("%d.%m.%Y")
    return str(value) if value else "—"
