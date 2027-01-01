"""Offline NYSE core-hours ceilings. Never a real-time open/permission signal."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
SG = ZoneInfo("Asia/Singapore")
SOURCE = "https://ir.theice.com/press/news-details/2025/NYSE-Group-Announces-2026-2027-and-2028-Holiday-and-Early-Closings-Calendar/default.aspx"
VERSION = "NYSE-2026-2028/v1"
CLOSED = {
    2026: "0101 0119 0216 0403 0525 0619 0703 0907 1126 1225".split(),
    2027: "0101 0118 0215 0326 0531 0618 0705 0906 1125 1224".split(),
    2028: "0117 0221 0414 0529 0619 0704 0904 1123 1225".split(),
}
EARLY = {"2026-11-27","2026-12-24","2027-11-26","2028-07-03","2028-11-24"}


def limit(day):
    if day.year not in CLOSED:
        return None
    if day.weekday() >= 5 or day.strftime("%m%d") in CLOSED[day.year]:
        return 0
    return 780 if day.isoformat() in EARLY else 960


def window(day, close):
    def local(minute):
        return datetime(day.year, day.month, day.day, minute//60, minute%60, tzinfo=NY)
    start, end = local(570), local(close)
    def show(zone):
        return start.astimezone(zone).strftime("%m-%d %H:%M") + " → " + end.astimezone(zone).strftime("%m-%d %H:%M")
    return {"ny":show(NY), "sg":show(SG)}


def check(config, now):
    dt = datetime.fromtimestamp(now,NY)
    day = dt.date()
    key = day.isoformat()
    cap = limit(day)
    manual = config.get("verified_sessions",{})
    auto = config.get("use_nyse_calendar") is True
    result = dict(version=VERSION, source=SOURCE, day=key, early=cap==780,
                  scheduled_close=cap, effective_close=None, automatic=auto)
    if cap is None:
        return dict(result,status="CALENDAR_UNVERIFIED")
    for offset in range(9):
        target = day + timedelta(days=offset)
        close = limit(target)
        if close and (offset or dt.hour*60+dt.minute < close):
            result["scheduled"] = window(target,close)
            break
    if not cap:
        return dict(result,status="MARKET_CLOSED")
    if not isinstance(manual,dict):
        return dict(result,status="CALENDAR_INVALID")
    if key in manual:
        requested = manual[key]
        if type(requested) is not int or not 570 < requested <= 960:
            return dict(result,status="CALENDAR_INVALID")
        close = min(requested,cap)
    elif auto:
        close = cap
    else:
        return dict(result,status="CALENDAR_UNVERIFIED")
    result.update(effective_close=close, effective=window(day,close))
    return dict(result,status="OPEN" if 570<=dt.hour*60+dt.minute<close else "MARKET_CLOSED")
