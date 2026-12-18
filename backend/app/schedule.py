"""Pure scheduling logic: no database, easy to test.

A medication has daily times ("07:00,19:00"), a number of pills per dose and a stock.
From that we compute the next dose, how many doses the stock covers and when it runs out.
"""
from datetime import date, datetime, time, timedelta


def parse_times(times: str) -> list[time]:
    """'19:00, 07:00' -> [07:00, 19:00] (sorted, validated)."""
    out = []
    for raw in times.split(","):
        raw = raw.strip()
        if not raw:
            continue
        hh, mm = raw.split(":")
        out.append(time(int(hh), int(mm)))
    if not out:
        raise ValueError("at least one time is required")
    return sorted(set(out))


def slots_from(times: list[time], start: datetime, start_date: date, end_date: date | None):
    """Yield scheduled datetimes >= start, inside [start_date, end_date]."""
    day = max(start.date(), start_date)
    while end_date is None or day <= end_date:
        for t in times:
            slot = datetime.combine(day, t)
            if slot >= start:
                yield slot
        day += timedelta(days=1)


def doses_left(stock: float, pills_per_dose: float) -> int:
    if pills_per_dose <= 0:
        raise ValueError("pills_per_dose must be positive")
    # small epsilon so 6.25 / 1.25 is exactly 5, not 4.999...
    return int(stock / pills_per_dose + 1e-9)


def run_out(times: list[time], stock: float, pills_per_dose: float, after: datetime,
            start_date: date, end_date: date | None) -> dict:
    """Last dose the stock covers, counting pending doses from `after` onwards.

    Returns {'doses_left', 'last_covered_dose', 'first_uncovered_dose', 'days_left'}.
    If the treatment ends before the stock runs out, 'first_uncovered_dose' is None.
    """
    n = doses_left(stock, pills_per_dose)
    last = None
    first_missing = None
    for i, slot in enumerate(slots_from(times, after, start_date, end_date)):
        if i < n:
            last = slot
        else:
            first_missing = slot
            break
    days = None
    if first_missing is not None:
        days = (first_missing - after).total_seconds() / 86400
    return {
        "doses_left": n,
        "last_covered_dose": last.isoformat() if last else None,
        "first_uncovered_dose": first_missing.isoformat() if first_missing else None,
        "days_left": round(days, 1) if days is not None else None,
    }
