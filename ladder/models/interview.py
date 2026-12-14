"""Scheduled interview data and calendar time zone helpers."""
from datetime import datetime, timedelta, timezone

from .database import Database


# Keep the first release focused on common fixed-offset zones so it works on
# Windows installations that do not have a system IANA time zone database.
TIMEZONES = {
    "UTC": (0, "UTC (UTC+00:00)"),
    "Asia/Karachi": (300, "Pakistan Standard Time (UTC+05:00)"),
    "Asia/Dubai": (240, "Gulf Standard Time (UTC+04:00)"),
    "Asia/Kolkata": (330, "India Standard Time (UTC+05:30)"),
}


def parse_local_datetime(value, zone_name):
    """Convert a datetime-local form value to an aware UTC datetime."""
    if zone_name not in TIMEZONES:
        raise ValueError("Choose a supported time zone.")
    try:
        local = datetime.strptime(value, "%Y-%m-%dT%H:%M")
    except (TypeError, ValueError):
        raise ValueError("Enter a valid interview date and time.")
    offset_minutes = TIMEZONES[zone_name][0]
    local = local.replace(tzinfo=timezone(timedelta(minutes=offset_minutes)))
    return local.astimezone(timezone.utc)


def display_datetime(utc_value, zone_name):
    """Format a stored UTC timestamp for its selected interview time zone."""
    offset_minutes = TIMEZONES.get(zone_name, (0, "UTC"))[0]
    value = datetime.fromisoformat(utc_value).astimezone(
        timezone(timedelta(minutes=offset_minutes)))
    return value.strftime("%a, %d %b %Y at %I:%M %p")


def local_input_value(utc_value, zone_name):
    offset_minutes = TIMEZONES.get(zone_name, (0, "UTC"))[0]
    value = datetime.fromisoformat(utc_value).astimezone(
        timezone(timedelta(minutes=offset_minutes)))
    return value.strftime("%Y-%m-%dT%H:%M")


class InterviewModel:
    @staticmethod
    def for_application(application_id):
        row = Database.instance().one(
            "SELECT * FROM interviews WHERE application_id=?", (application_id,))
        return dict(row) if row else None

    @staticmethod
    def get(interview_id):
        row = Database.instance().one("SELECT * FROM interviews WHERE id=?", (interview_id,))
        return dict(row) if row else None

    @staticmethod
    def schedule(application_id, starts_at_utc, ends_at_utc, zone_name, location, notes):
        db = Database.instance()
        db.execute(
            "INSERT INTO interviews (application_id, starts_at_utc, ends_at_utc, timezone, location, notes) "
            "VALUES (?,?,?,?,?,?) ON CONFLICT(application_id) DO UPDATE SET "
            "starts_at_utc=excluded.starts_at_utc, ends_at_utc=excluded.ends_at_utc, "
            "timezone=excluded.timezone, location=excluded.location, notes=excluded.notes, "
            "updated_at=datetime('now')",
            (application_id, starts_at_utc, ends_at_utc, zone_name, location, notes))
        return InterviewModel.for_application(application_id)
