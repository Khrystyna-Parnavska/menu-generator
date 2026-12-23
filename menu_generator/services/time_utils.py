from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from datetime import datetime, time, timezone, date
from flask import request
from menu_generator.database.tables import users_model


def utc_to_local_time(utc_dt, user_timezone):
    '''This function converts a UTC datetime to the user's local timezone.
    utc_dt: The UTC datetime to convert.
    user_timezone: The timezone string (e.g., 'Europe/Stockholm') for the user's local time.
    Returns the corresponding local datetime in the user's timezone.'''
    if utc_dt.tzinfo is None:
        utc_dt = utc_dt.replace(tzinfo=timezone.utc) 
    return utc_dt.astimezone(ZoneInfo(user_timezone))


def local_datetime(user_timezone):
    user_tz = ZoneInfo(user_timezone)
    now_local = datetime.now(user_tz)
    return now_local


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


def hh_mm_ss_to_hh_mm(time_db, default_time:str='00:00'):
    if time_db and hasattr(time_db, 'total_seconds'):
        ts = int(time_db.total_seconds())
        time_formatted = f"{ts//3600:02}:{(ts%3600)//60:02}"
    elif not time_db:
        time_formatted = default_time # Default if none set
    return time_formatted


def get_users_time_request(user_id, request):
    """Return the user's current local time.
    Timezone priority: request -> timezone saved in DB -> UTC.
    """

    tz_name = request.cookies.get("tz")
    print(f"tz name from form: {tz_name}")

    if not tz_name:
        user = users_model.select_by_id(user_id)
        tz_name = user.get('timezone') if user else None

    try:
        tz = ZoneInfo(tz_name) if tz_name else ZoneInfo('UTC')
    except (ZoneInfoNotFoundError, ValueError):
        tz = ZoneInfo('UTC')
    return datetime.now(tz)


def parse_date(value:str)->date|None:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None