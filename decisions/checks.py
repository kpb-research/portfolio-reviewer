"""Validation and arithmetic shared by the four fictional case worksheets."""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import re

MAX_BYTES = 512 * 1024
MAX_VERSIONS = 32


def check(ok, why):
    if not ok:
        raise ValueError(why)


def fields(obj, keys, label="Record"):
    check(type(obj) is dict, f"{label} must be an object.")
    missing = sorted(set(keys.split()) - obj.keys())
    extra = sorted(obj.keys() - set(keys.split()))
    check(not missing, f"{label} needs {', '.join(missing)}.")
    check(not extra, f"{label} has unexpected fields ({', '.join(extra)}).")


def text(value, label, optional=False, limit=300):
    if value is None and optional:
        return
    check(type(value) is str and 0 < len(value.strip()) <= limit and len(value) <= limit
          and value.isprintable(), f"Enter {label} in 1–{limit} printable characters.")


def identifier(value):
    check(type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,47}", value),
          "Use a short ID starting with a letter or digit. Dashes, dots and underscores are allowed.")


def records(rows, label, count=20, least=1):
    check(type(rows) is list and least <= len(rows) <= count,
          f"Use {least}–{count} {label}.")
    found = set()
    for row in rows:
        check(type(row) is dict, f"Each row in {label} needs fields.")
        identifier(row.get("id"))
        key = row["id"].casefold()
        check(key not in found, f"Duplicate ID in {label}.")
        found.add(key)


def number(x, label, *, places=2, minimum=0, optional=False, maximum=999999999):
    if optional and x is None:
        return None
    check(type(x) in (float, int), f"Enter a number for {label}.")
    try:
        d = Decimal(str(x))
        check(d.is_finite() and minimum <= d <= maximum and d == d.quantize(Decimal(1).scaleb(-places)),
              f"Check {label}. Use {minimum} to {maximum} with at most {places} decimal places.")
    except InvalidOperation as error:
        raise ValueError(f"Invalid {label}.") from error
    return Fraction(d)


def positive(x, label, **kw):
    n = number(x, label, **kw)
    check(n is None or n > 0, f"{label} must be positive.")
    return n


def integer(x, label, limit=1000000):
    check(type(x) is int and 1 <= x <= limit, f"Enter 1–{limit} whole units for {label}.")
    return x


def day(x):
    check(type(x) is str and re.fullmatch(r"\d{4}-\d{2}-\d{2}", x), "Use YYYY-MM-DD dates.")
    date.fromisoformat(x)
    return x


def instant(x):
    check(type(x) is str and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}Z", x),
          "Use UTC minute timestamps such as 2027-04-12T09:30Z.")
    datetime.fromisoformat(x)
    return x


def fmt(value, places=2):
    """Round exact ratios to nearest for display. Decisions use the original ratios."""
    if value is None:
        return None
    scale = 10**places
    whole, fraction = divmod(round(abs(Fraction(value)) * scale), scale)
    return f"{'-' if value < 0 else ''}{whole}.{fraction:0{places}d}"


def result(f, decision, explanation, summary, rows, guide):
    check(f["currency"] in ("USD", "EUR", "GBP", "IDR"), "Choose one supported currency.")
    return dict(decision=decision, currency=f["currency"], explanation=explanation,
                summary=summary, rows=rows, guide=guide)
