from zoneinfo import ZoneInfo
from datetime import datetime, time, timezone


def utc_to_local_time(utc_dt, user_timezone):
    '''This function converts a UTC datetime to the user's local timezone.
    utc_dt: The UTC datetime to convert.
    user_timezone: The timezone string (e.g., 'Europe/Stockholm') for the user's local time.
    Returns the corresponding local datetime in the user's timezone.'''
    user_tz = ZoneInfo(user_timezone)
    return utc_dt.astimezone(user_tz)


def local_time_to_utc_range_now(user_timezone, return_now=False)->tuple:
    '''This function takes a user's timezone as input and returns the corresponding UTC start and end datetimes for the current local day in that timezone.
    user_timezone: The timezone string (e.g., 'Europe/Stockholm') for which to calculate the local day range.
    If None, it will fetch the timezone from the database based on the current user.
    return_now: If True, also returns the current local datetime in the user's timezone for additional context.
    Returns a tuple containing the UTC start datetime, UTC end datetime, and optionally the current local datetime if return_now is True.'''

    user_tz = ZoneInfo(user_timezone)
    now_local = datetime.now(user_tz)

    # 2. Calculate the exact Start and End of the local day
    # Start: 2026-04-02 00:00:00 Stockholm
    local_start = datetime.combine(now_local.date(), time.min).replace(tzinfo=user_tz)
    # End: 2026-04-02 23:59:59 Stockholm
    local_end = datetime.combine(now_local.date(), time.max).replace(tzinfo=user_tz)

    # 3. Convert those specific moments to UTC
    utc_start = local_start.astimezone(timezone.utc)
    utc_end = local_end.astimezone(timezone.utc)
    if return_now:
        return utc_start, utc_end, now_local
    return utc_start, utc_end