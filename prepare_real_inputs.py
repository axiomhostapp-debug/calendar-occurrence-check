"""Prepare public acceptance examples locally from their original sources."""
import json
import re
from pathlib import Path
from urllib.request import Request, urlopen

from icalendar import Calendar

DATA = Path(__file__).resolve().parent / "live"
NEXTCLOUD = "https://api.github.com/repos/nextcloud/calendar/issues/6655"
MOVED = "https://api.github.com/repos/nextcloud/server/issues/61114"
HOLIDAYS = "https://www.gov.uk/bank-holidays/england-and-wales.ics"
W3C = "https://www.w3.org/events/meetings/f7fc20fd-5d9e-4427-94cd-34268db72ca8/export/"


def fetch(url):
    with urlopen(Request(url, headers={"User-Agent": "calendar-occurrence-check"}), timeout=20) as response:
        data = response.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("Public source exceeded the download limit.")
    return data


def unchanged(start, status):
    return start, start, status


def write_spec(name, calendar, start, end, rows):
    events = Calendar.from_ical((DATA / f"{calendar}.ics").read_bytes()).walk("VEVENT")
    masters = [event for event in events if "RRULE" in event]
    if calendar == "w3c":
        masters = [event for event in masters if str(event.get("SUMMARY")) == "CSS weekly meeting"
                   and event.decoded("DTSTART").date().isoformat() == "2024-12-04"]
    uids = {str(event["UID"]) for event in masters}
    if len(uids) != 1:
        raise ValueError(f"{calendar} no longer contains exactly one series.")
    spec = {
        "uid": uids.pop(), "from": start, "until": end,
        "occurrences": [{"id": rid, "start": start, "status": status} for rid, start, status in rows],
    }
    (DATA / f"{name}.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")


def prepare_holidays():
    payload = fetch(HOLIDAYS)
    (DATA / "holidays.ics").write_bytes(payload)
    entries = [event for event in Calendar.from_ical(payload).walk("VEVENT")
               if str(event.get("SUMMARY")) == "Boxing Day"
               and event.decoded("DTSTART").isoformat() == "2026-12-28"]
    if len(entries) != 1:
        raise ValueError("The published Boxing Day event no longer matches the example.")
    uid = str(entries[0]["UID"])
    day = "2026-12-28"
    expected_row = {"id": day, "start": day, "status": "UNSPECIFIED"}
    for name, begin, end, rows in (
        ("holiday", day, "2026-12-29", [expected_row]),
        ("holiday-empty-before", "2026-12-25", day, []),
        ("holiday-empty-after", "2026-12-29", "2026-12-30", []),
        ("holiday-unexpected", day, "2026-12-29", []),
    ):
        spec = {"uid": uid, "from": begin, "until": end, "occurrences": rows}
        (DATA / f"{name}.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")


def main():
    body = json.loads(fetch(NEXTCLOUD))["body"]
    samples = re.findall(r"BEGIN:VCALENDAR.*?END:VCALENDAR", body, flags=re.S)
    if len(samples) != 2:
        raise ValueError("The Nextcloud report no longer includes exactly two exports.")
    DATA.mkdir(exist_ok=True)
    for name, sample in zip(("attendee", "organizer"), samples):
        payload = (sample.replace("\r\n", "\n").replace("\n", "\r\n") + "\r\n").encode()
        masters = [event for event in Calendar.from_ical(payload).walk("VEVENT") if "RRULE" in event]
        expected = "CANCELLED" if name == "attendee" else "CONFIRMED"
        if len(masters) != 1 or str(masters[0].get("STATUS")) != expected:
            raise ValueError("The two Nextcloud exports no longer match the documented roles.")
        (DATA / f"{name}.ics").write_bytes(payload)
    moved_body = json.loads(fetch(MOVED))["body"]
    moved_samples = re.findall(r"BEGIN:VCALENDAR.*?END:VCALENDAR", moved_body, flags=re.S)
    if len(moved_samples) != 1:
        raise ValueError("The Nextcloud move report no longer includes one export.")
    moved = moved_samples[0].replace("\r\n", "\n").replace("\n", "\r\n")
    (DATA / "moved.ics").write_bytes((moved + "\r\n").encode())
    override = ("2026-06-23T08:00:00Z", "2026-06-23T09:00:00Z", "CONFIRMED")
    write_spec("moved", "moved", "2026-06-22T00:00:00Z", "2026-06-26T00:00:00Z",
               [override] + [unchanged(f"2026-06-{d}T08:00:00Z", "CONFIRMED") for d in (22, 24, 25)])
    write_spec("moved-window", "moved", "2026-06-23T08:20:00Z", "2026-06-23T09:10:00Z",
               [override])
    write_spec("moved-empty-old", "moved", "2026-06-23T08:00:00Z", "2026-06-23T08:20:00Z", [])
    write_spec("moved-empty-new", "moved", "2026-06-23T09:00:00Z", "2026-06-23T09:10:00Z", [])
    prepare_holidays()
    (DATA / "w3c.ics").write_bytes(fetch(W3C))
    write_spec("nextcloud", "organizer", "2025-01-26T00:00:00Z", "2025-01-30T00:00:00Z",
               [unchanged(f"2025-01-{d}T23:30:00Z", "CANCELLED" if d == 26 else "CONFIRMED") for d in range(26, 30)])
    write_spec("w3c", "w3c", "2027-03-10T00:00:00Z", "2027-03-18T00:00:00Z",
               [unchanged("2027-03-10T17:00:00Z", "CONFIRMED"), unchanged("2027-03-17T16:00:00Z", "CONFIRMED")])
    write_spec("w3c-cancelled", "w3c", "2026-11-04T00:00:00Z", "2026-11-05T00:00:00Z",
               [unchanged("2026-11-04T17:00:00Z", "CANCELLED")])


if __name__ == "__main__":
    main()
