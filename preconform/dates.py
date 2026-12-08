"""HTTP-date parsing for RFC 9110 section 5.6.7.

The section defines one preferred format and two obsolete formats that every
recipient must still accept::

    Sun, 06 Nov 1994 08:49:37 GMT    ; IMF-fixdate
    Sunday, 06-Nov-94 08:49:37 GMT   ; obsolete RFC 850 format
    Sun Nov  6 08:49:37 1994         ; ANSI C's asctime() format

The two-digit year in rfc850-date has a rule that most language libraries get
wrong for some inputs, so the resolution lives here rather than in
``email.utils``:

    Recipients of a timestamp value in rfc850-date format, which uses a
    two-digit year, MUST interpret a timestamp that appears to be more than 50
    years in the future as representing the most recent year in the past that
    had the same last two digits.

Parsing is deliberately strict about the grammar (fixed widths, exact
capitalisation, exact ``GMT``) because that is what makes the corpus able to
distinguish implementations. Where the grammar is satisfied but the calendar is
not (31 February, hour 24), the value is rejected as invalid.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Optional

UTC = timezone.utc

MONTHS = {
    "Jan": 1,
    "Feb": 2,
    "Mar": 3,
    "Apr": 4,
    "May": 5,
    "Jun": 6,
    "Jul": 7,
    "Aug": 8,
    "Sep": 9,
    "Oct": 10,
    "Nov": 11,
    "Dec": 12,
}

SHORT_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
LONG_DAYS = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)

_MONTH_ALT = "|".join(MONTHS)
_SHORT_DAY_ALT = "|".join(SHORT_DAYS)
_LONG_DAY_ALT = "|".join(LONG_DAYS)

# The grammar is hand-written rather than composed from format strings so that
# a wrong-width field cannot be accepted by accident.
_IMF_FIXDATE = re.compile(
    r"^(?:%s), (\d{2}) (%s) (\d{4}) (\d{2}):(\d{2}):(\d{2}) GMT$"
    % (_SHORT_DAY_ALT, _MONTH_ALT)
)
_RFC850_DATE = re.compile(
    r"^(?:%s), (\d{2})-(%s)-(\d{2}) (\d{2}):(\d{2}):(\d{2}) GMT$"
    % (_LONG_DAY_ALT, _MONTH_ALT)
)
_ASCTIME_DATE = re.compile(
    r"^(?:%s) (%s) ( \d|\d{2}) (\d{2}):(\d{2}):(\d{2}) (\d{4})$"
    % (_SHORT_DAY_ALT, _MONTH_ALT)
)


def _build(
    year: int,
    month: int,
    day: int,
    hour: int,
    minute: int,
    second: int,
) -> Optional[datetime]:
    """Return a UTC datetime, or None when the fields are not a real instant."""

    if not (0 <= hour <= 23):
        return None
    if not (0 <= minute <= 59):
        return None
    if not (0 <= second <= 59):
        # RFC 9110 allows second 60 in the grammar for leap seconds but gives
        # no rule for resolving it to an instant, so it is not a parseable
        # timestamp here. SOURCE_OF_DISCRETION records the ambiguity.
        return None
    try:
        return datetime(year, month, day, hour, minute, second, tzinfo=UTC)
    except ValueError:
        return None


def resolve_two_digit_year(two_digits: int, now_year: int) -> int:
    """Apply the RFC 9110 rfc850 two-digit year rule.

    A timestamp more than 50 years in the future is read as the most recent
    past year with the same last two digits.
    """

    year = (now_year // 100) * 100 + two_digits
    if year > now_year + 50:
        year -= 100
    return year


def parse_http_date(value: str, now: Optional[datetime] = None) -> Optional[datetime]:
    """Parse any of the three HTTP-date formats.

    ``now`` only affects rfc850-date values, whose interpretation is defined
    relative to the recipient's clock. Supplying it explicitly makes the corpus
    deterministic.
    """

    if not isinstance(value, str):
        return None
    text = value.strip(" \t")
    if not text:
        return None

    match = _IMF_FIXDATE.match(text)
    if match:
        day, month, year, hour, minute, second = match.groups()
        return _build(int(year), MONTHS[month], int(day), int(hour), int(minute), int(second))

    match = _RFC850_DATE.match(text)
    if match:
        day, month, two_digit_year, hour, minute, second = match.groups()
        reference = now if now is not None else datetime.now(UTC)
        year = resolve_two_digit_year(int(two_digit_year), reference.year)
        return _build(year, MONTHS[month], int(day), int(hour), int(minute), int(second))

    match = _ASCTIME_DATE.match(text)
    if match:
        month, day, hour, minute, second, year = match.groups()
        return _build(int(year), MONTHS[month], int(day.strip()), int(hour), int(minute), int(second))

    return None


def format_http_date(moment: datetime) -> str:
    """Render an instant in the preferred IMF-fixdate format."""

    if moment.tzinfo is None:
        raise ValueError("format_http_date requires an aware datetime")
    utc = moment.astimezone(UTC)
    return "%s, %02d %s %04d %02d:%02d:%02d GMT" % (
        SHORT_DAYS[utc.weekday()],
        utc.day,
        tuple(MONTHS)[utc.month - 1],
        utc.year,
        utc.hour,
        utc.minute,
        utc.second,
    )
