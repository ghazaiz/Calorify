"""Application-local date helpers.

Meal dates are calendar dates, so they must be derived in the same timezone
everywhere the application reads or writes them.  ``CALORIFY_TIMEZONE`` is
optional and accepts an IANA timezone such as ``Europe/Paris``.  When it is
not set, the host's local timezone is used.
"""

from datetime import date, datetime
import os
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def today_local() -> date:
    timezone_name = os.getenv("CALORIFY_TIMEZONE")
    if timezone_name:
        try:
            return datetime.now(ZoneInfo(timezone_name)).date()
        except ZoneInfoNotFoundError:
            # A bad optional setting should not make meal logging unusable.
            pass
    return datetime.now().astimezone().date()
