"""Check dated expectations in a local calendar export."""
import argparse
import json
import re
import sys
from datetime import date, datetime, timezone, timedelta
from pathlib import Path

from icalendar import Calendar
import recurring_ical_events


def utc(value):
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("Only timestamps with an explicit timezone are supported.")
    return value.astimezone(timezone.utc)


def timestamp(value):
    return utc(datetime.fromisoformat(value.replace("Z", "+00:00")))


def calendar_date(value):
    if not isinstance(value, str) or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
        raise ValueError("All-day windows and expectations require YYYY-MM-DD dates.")
    return date.fromisoformat(value)


def display(value):
    return value.isoformat().replace("+00:00", "Z")


def check(path, spec):
    # Choose date-only mode solely from the requested window; never guess a timezone.
    date_only = any(isinstance(spec[k], str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", spec[k])
                    for k in ("from", "until"))
    parse = calendar_date if date_only else timestamp
    begin, end = parse(spec["from"]), parse(spec["until"])
    if not timedelta(0) < end - begin <= timedelta(days=31):
        raise ValueError("The window must be greater than zero and at most 31 days.")
    occurrences = spec.get("occurrences")
    if not isinstance(occurrences, list):
        raise ValueError("Expected 'occurrences' to be a JSON array.")
    expected = {}
    expected_ends = {}
    for row in occurrences:
        key = parse(row["id"])
        start = parse(row["start"])
        status = row["status"]
        if not begin <= start < end or key in expected:
            raise ValueError("Expected IDs must be unique and their effective starts inside the window.")
        if status not in {"CONFIRMED", "TENTATIVE", "CANCELLED", "UNSPECIFIED"}:
            raise ValueError("Invalid expected event status.")
        expected[key] = (start, status)
        if "end" in row:
            if date_only:
                raise ValueError("End expectations require a one-off timed event.")
            stop = timestamp(row["end"])
            if stop < start:
                raise ValueError("Expected end cannot be earlier than the expected start.")
            expected_ends[key] = stop
    cal = Calendar.from_ical(path.read_bytes())
    selected = [e for e in cal.walk("VEVENT") if str(e.get("UID", "")) == spec["uid"]]
    if not selected:
        raise ValueError("No event matches the specified UID.")
    masters = [event for event in selected if "RECURRENCE-ID" not in event]
    if len(masters) != 1:
        raise ValueError("The selected UID must have exactly one master event.")
    if expected_ends:
        event = masters[0]
        if len(selected) != 1 or any(k in event for k in ("RRULE", "RDATE", "EXDATE", "EXRULE")):
            raise ValueError("End expectations require a one-off timed event.")
        if "DTEND" not in event or "DURATION" in event:
            raise ValueError("End expectations require an explicit DTEND without DURATION.")
        source_start = utc(event.decoded("DTSTART"))
        actual_end = utc(event.decoded("DTEND"))
        if actual_end < source_start:
            raise ValueError("Calendar event end precedes its start.")
    if date_only:
        event = masters[0]
        start = event.decoded("DTSTART")
        if type(start) is not date:
            raise ValueError("A date-only window requires an all-day event.")
        if len(selected) != 1 or any(k in event for k in ("RRULE", "RDATE", "EXDATE", "EXRULE")):
            raise ValueError("Recurring all-day events are not supported.")
        actual = {start: (start, str(event.get("STATUS", "UNSPECIFIED")).upper())} if begin <= start < end else {}
    else:
        actual = timed_occurrences(cal, selected, begin, end)
    differences = differences_between(actual, expected)
    for key, stop in sorted(expected_ends.items()):
        if key in actual and actual_end != stop:
            differences.append(f"{display(key)}: expected end {display(stop)}, got {display(actual_end)}")
    return differences


def timed_occurrences(cal, selected, begin, end):
    override_ids = set()
    focused = Calendar()
    for name in ("PRODID", "VERSION", "CALSCALE"):
        if name in cal:
            focused[name] = cal[name]
    for zone in cal.walk("VTIMEZONE"):
        focused.add_component(zone)
    for event in selected:
        utc(event.decoded("DTSTART"))
        if "RECURRENCE-ID" in event:
            rid = event["RECURRENCE-ID"]
            if rid.params.get("RANGE"):
                raise ValueError("Recurrence overrides with RANGE are not supported.")
            override_id = utc(rid.dt)
            if override_id in override_ids:
                raise ValueError("Calendar contains duplicate recurrence overrides.")
            override_ids.add(override_id)
        for prop in ("EXDATE", "RDATE"):
            values = event.get(prop, [])
            for item in values if isinstance(values, list) else [values]:
                for value in item.dts:
                    utc(value.dt)
        for rule in event.get("RRULE", []) if isinstance(event.get("RRULE"), list) else [event.get("RRULE")]:
            if rule and any(str(v) not in {"DAILY", "WEEKLY", "MONTHLY", "YEARLY"} for v in rule.get("FREQ", [])):
                raise ValueError("Subdaily recurrence is not supported.")
        focused.add_component(event)
    query = recurring_ical_events.of(focused, keep_recurrence_attributes=True)
    actual = {}
    for event in query.between(begin, end):
        start = utc(event.decoded("DTSTART"))
        key = utc(event.decoded("RECURRENCE-ID", event.decoded("DTSTART")))
        if not begin <= start < end:
            continue
        if key in actual:
            raise ValueError("Calendar produced duplicate occurrence IDs.")
        actual[key] = (start, str(event.get("STATUS", "UNSPECIFIED")).upper())
    return actual


def differences_between(actual, expected):
    differences = []
    for key in sorted(actual.keys() | expected.keys()):
        before, after = expected.get(key), actual.get(key)
        if before == after:
            continue
        def describe(value):
            return "absent" if value is None else f"{display(value[0])} {value[1]}"
        differences.append(f"{display(key)}: expected {describe(before)}, got {describe(after)}")
    return differences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("calendar", type=Path)
    parser.add_argument("expectations", type=Path)
    args = parser.parse_args()
    try:
        spec = json.loads(args.expectations.read_text(encoding="utf-8"))
        differences = check(args.calendar, spec)
    except Exception as exc:
        print(f"Cannot check export: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    if differences:
        print("\n".join(differences))
        return 1
    print(f"Matched {len(spec['occurrences'])} expected occurrences.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
