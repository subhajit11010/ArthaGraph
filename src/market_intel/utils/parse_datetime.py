from datetime import datetime, timezone
from email.utils import parsedate_to_datetime


def str_to_datetime(value: str | None) -> datetime | None:
    if not value or not value.strip():
        return None
    value = value.strip()
    dt = None
    # Try RFC 2822 format (e.g., "Fri, 13 Nov 2026 10:30:00 GMT")
    try:
        dt = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        pass

    # Fallback to ISO 8601 format (e.g., "2026-11-13" or "2026-11-13T10:30:00Z")
    if dt is None:
        try:
            dt = datetime.fromisoformat(value)
        except ValueError:
            return None

    # Ensuring timezone-aware UTC output
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)
