from datetime import datetime
from zoneinfo import ZoneInfo

BEIJING_TIME_ZONE = "Etc/GMT-8"
BEIJING_ZONE = ZoneInfo(BEIJING_TIME_ZONE)


def beijing_day(instant: datetime):
    """The canonical date for an offset-aware instant."""
    if instant.utcoffset() is None:
        raise ValueError("Beijing day requires an offset-aware instant")
    return instant.astimezone(BEIJING_ZONE).date()
