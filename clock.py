"""What day it is for the family.

On a home server the computer's own clock is already set to the family's time
zone, so ZONE stays None and these are plain date.today() and local time.
Cloudflare's computers run on UTC, where a chore done at 7 pm in Chicago would
count for tomorrow, so the Worker sets ZONE from HABIT_HERO_TZ (see docs/CLOUDFLARE.md).
"""

from datetime import date, datetime

ZONE = None


def today() -> date:
    return date.today() if ZONE is None else datetime.now(ZONE).date()


def local(when: datetime) -> datetime:
    """An aware datetime in the family's time zone."""
    return when.astimezone(ZONE)  # astimezone(None) means the system's local time
