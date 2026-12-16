"""Indian Standard Time (IST) date and expiry utilities."""

from datetime import date, datetime
import re
from zoneinfo import ZoneInfo

from pricing_engine.exceptions import InvalidDateError

__all__ = [
    "IST",
    "now_ist",
    "today_ist",
    "format_date_in",
    "parse_date_in",
    "is_expired",
]

IST = ZoneInfo("Asia/Kolkata")
_DATE_PATTERN = re.compile(r"^\d{2}/\d{2}/\d{4}$")


def _ensure_aware_ist(dt: datetime) -> datetime:
    """Validate that a datetime is timezone-aware and convert it to IST."""
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise InvalidDateError("Datetime must be timezone-aware.")
    return dt.astimezone(IST)


def now_ist() -> datetime:
    """Return the current timezone-aware datetime in IST."""
    return datetime.now(IST)


def today_ist() -> date:
    """Return the current calendar date in IST."""
    return now_ist().date()


def format_date_in(value: date | datetime) -> str:
    """Format a date or timezone-aware datetime as ``DD/MM/YYYY``.

    Args:
        value: A ``date`` or timezone-aware ``datetime``.

    Returns:
        Date formatted as ``DD/MM/YYYY`` in IST.

    Raises:
        InvalidDateError: If ``value`` is a naive ``datetime`` or not a date.
    """
    if isinstance(value, datetime):
        target_date = _ensure_aware_ist(value).date()
    elif isinstance(value, date):
        target_date = value
    else:
        raise InvalidDateError(
            f"Expected date or timezone-aware datetime, got {type(value).__name__!r}."
        )
    return target_date.strftime("%d/%m/%Y")


def parse_date_in(text: str) -> date:
    """Strictly parse a ``DD/MM/YYYY`` date string.

    Args:
        text: Date string in exact ``DD/MM/YYYY`` format.

    Returns:
        Parsed ``date`` object.

    Raises:
        InvalidDateError: If ``text`` does not match ``DD/MM/YYYY`` or
            represents an invalid calendar date (such as ``31/02/2026``).
    """
    if not isinstance(text, str) or not _DATE_PATTERN.fullmatch(text):
        raise InvalidDateError(
            f"Date must be in strict DD/MM/YYYY format, got {text!r}."
        )

    day_str, month_str, year_str = text.split("/")
    try:
        return date(int(year_str), int(month_str), int(day_str))
    except ValueError as exc:
        raise InvalidDateError(f"Invalid calendar date: {text!r}.") from exc


def is_expired(expiry_date: date, *, now: datetime | None = None) -> bool:
    """Check whether a coupon has expired relative to IST.

    Coupons are valid through the entire ``expiry_date`` (until 23:59:59 IST).
    Expiration occurs only when the current IST date is strictly after
    ``expiry_date``.

    Args:
        expiry_date: Inclusive last valid calendar date.
        now: Optional timezone-aware ``datetime`` for deterministic testing.
            Defaults to :func:`now_ist`.

    Returns:
        ``True`` if expired, ``False`` otherwise.

    Raises:
        InvalidDateError: If ``expiry_date`` is not a ``date`` or ``now`` is
            a naive ``datetime``.
    """
    if isinstance(expiry_date, datetime) or not isinstance(expiry_date, date):
        raise InvalidDateError(
            f"expiry_date must be a date, got {type(expiry_date).__name__!r}."
        )

    if now is None:
        current_ist = now_ist()
    elif isinstance(now, datetime):
        current_ist = _ensure_aware_ist(now)
    else:
        raise InvalidDateError(
            f"now must be a timezone-aware datetime, got {type(now).__name__!r}."
        )

    return current_ist.date() > expiry_date
