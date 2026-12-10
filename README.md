# Calendar Occurrence Check

Check what a recurring event actually does before shipping a calendar export. One event series can look valid while cancelling more meetings than its organizer intended.

This local Python CLI compares a single event UID against explicit occurrence expectations. It shows the date and exact difference and exits nonzero so an exporter maintainer can use the same check in CI. It does not upload calendars, modify them, or print event summaries and contact fields for normal check results. It relies on icalendar and recurring-ical-events for parsing and expansion. Use ics-query instead if you simply want to list the expanded events.

```sh
python -m pip install -r requirements.txt
python prepare_real_inputs.py
python verify_live.py
python occurrence_check.py live/attendee.ics live/nextcloud.json
```

The final command should exit 1 and identify three extra cancellations. The matching organizer export exits 0. The expectations file names the event UID, a timestamp window (`from` inclusive, `until` exclusive), and every occurrence whose effective start falls in that window. An occurrence that only overlaps the window is not counted. An original recurrence ID may fall outside the window when the meeting moves into it. Each row has an original `id`, effective `start`, and `status` (CONFIRMED, TENTATIVE, CANCELLED, or UNSPECIFIED). A file or input error exits 2.

Use `"occurrences": []` to assert that a known series has no effective starts in the window. Missing or non-array expectations and unknown UIDs still exit 2. To check that a moved meeting leaves no duplicate at its original time, run `python occurrence_check.py live/moved.ics live/moved-empty-old.json` (exit 0). The same empty expectation in the new time window, `live/moved-empty-new.json`, exits 1 and reports the moved meeting.

For a non-recurring all-day event, use `YYYY-MM-DD` for both window bounds and the expected `id` and `start`. They are calendar dates, not midnight timestamps. For example, run `python occurrence_check.py live/holidays.ics live/holiday.json` to check Boxing Day on December 28, 2026. The date window is inclusive at the start and exclusive at the end, and still selects by start date, not by overlap.

For a one-off timed event with an explicit `DTEND`, add an optional timezone-aware `"end"` to its expected row. The CLI compares exact instants, so `23:00-05:00` and `04:00Z` the next day are equal. The window still selects by start; the end can fall after the window. Omitting `end` preserves the original check. End assertions do not cover all-day events, recurrences, `DURATION`-only events, or exports with no `DTEND`.

The [Game Awards 2026 organizer's calendar export](https://www.addevent.com/event/rx0pysw9tk36) is a manual acceptance check for the planned 00:30–04:00 UTC block on December 11. Download the original export using **Add to Calendar → Apple**, then run `GAME_AWARDS_ICS=/path/to/event.ics python verify_live.py -v`. The check uses the original file unchanged, including a correct start with an intentionally wrong expected end. The calendar is not redistributed with this repository.

## Real source checks

- [Nextcloud Calendar issue 6655](https://github.com/nextcloud/calendar/issues/6655) contains a historical pair of exports. January 26, 2025 is cancelled in both. January 27, 28, and 29 are confirmed only in the organizer copy. This checks the reported examples, not current Nextcloud behavior.
- [Nextcloud Server issue 61114](https://github.com/nextcloud/server/issues/61114) contains an invitation with a four-day series. The June 23, 2026 meeting moves from 08:00 to 09:00 UTC without changing its original recurrence ID or adding a second meeting. This checks event timing, not the attendee response issue.
- [W3C CSS weekly meeting export](https://www.w3.org/events/meetings/f7fc20fd-5d9e-4427-94cd-34268db72ca8/export/): the normal New York noon time corresponds to 17:00 UTC on March 10, 2027 and 16:00 UTC on March 17. A separate control checks the cancelled November 4, 2026 occurrence. The public schedule can change, so investigate a failure against the event page before updating expectations.

- [GOV.UK bank holidays](https://www.gov.uk/bank-holidays): the England and Wales export lists the 2026 Boxing Day substitute on December 28. The earlier and later windows do not include it.

The acceptance script fetches only published source materials. Keep downloaded calendars and generated local expectations out of commits. The Nextcloud attachments contain contact fields, and the W3C series has organizer information.

Windows are at most 31 days. The checker supports timezone-aware timed events and non-recurring all-day events. It does not support floating events, recurring all-day events, hourly/minutely/secondly RRULE frequencies, or recurrence overrides with RANGE. It is not a general ICS validator or an Outlook or Google Calendar simulator.
