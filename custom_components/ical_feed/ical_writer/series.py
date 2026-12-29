"""Publish the occurrences of recurring events as series."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, tzinfo

from dateutil.rrule import rrulestr

from .event import Event, format_utc, sort_key


def combine_series(events: list[Event], time_zone: tzinfo) -> list[Event]:
    """Publish the occurrences of a recurring event as one series.

    Calendars return each occurrence separately. Occurrences that follow the
    rule of their series become one event with an RRULE, ending at the last
    occurrence in the feed. A moved or changed occurrence replaces its time
    in the series with a RECURRENCE-ID, and times without an occurrence
    become an EXDATE. So the feed holds exactly the occurrences the calendar
    returned.
    """
    groups: dict[tuple[str, str, str], list[Event]] = {}
    single: list[Event] = []
    for event in events:
        if event.series and event.rrule:
            groups.setdefault((*event.series, event.rrule), []).append(event)
        else:
            single.append(_without_rule(event))

    for (_, series_uid, rule), occurrences in groups.items():
        occurrences.sort(key=lambda event: sort_key(event.start, time_zone))
        if (series := _series(series_uid, rule, occurrences, time_zone)) is None:
            single.extend(_without_rule(occurrence) for occurrence in occurrences)
            continue
        master, others = series
        single.append(master)
        for occurrence in others:
            _without_rule(occurrence)
            if (slot := _replaced_slot(occurrence, master.exdates, time_zone)) is None:
                single.append(occurrence)
                continue
            master.exdates.remove(slot)
            occurrence.uid = series_uid
            occurrence.replaces = slot
            single.append(occurrence)
    return single


def _series(
    series_uid: str, rule: str, occurrences: list[Event], time_zone: tzinfo
) -> tuple[Event, list[Event]] | None:
    """Return the series event and the occurrences it does not cover.

    The series starts at an occurrence that follows the rule: DTSTART always
    counts as an occurrence, so a moved first occurrence cannot be it.
    """
    # The feed shows a window: the series ends at its last occurrence in it.
    parts = [
        part
        for part in rule.removeprefix("RRULE:").split(";")
        if part and not part.upper().startswith(("COUNT=", "UNTIL="))
    ]
    rule = ";".join(parts)
    by_time = {_expansion_time(event.start, time_zone): event for event in occurrences}
    end = _expansion_time(occurrences[-1].start, time_zone)
    for first in occurrences[:-1]:
        dtstart = _expansion_time(first.start, time_zone)
        # Calendar events only hold rules that dateutil parses.
        expected = rrulestr(rule, dtstart=dtstart).between(dtstart, end, inc=True)
        if not expected or expected[0] != dtstart:
            continue
        all_day = not isinstance(first.start, datetime)
        covered: list[Event] = []
        exdates: list[date | datetime] = []
        for slot in expected:
            occurrence = by_time.get(slot)
            if occurrence is not None and occurrence.same_details(first):
                covered.append(occurrence)
            else:
                exdates.append(slot.date() if all_day else slot)
        if len(covered) >= 2:
            break
    else:
        return None

    last = covered[-1].start
    until = (
        last.strftime("%Y%m%d") if not isinstance(last, datetime) else format_utc(last)
    )
    master = Event(
        uid=series_uid,
        start=dtstart.date() if all_day else dtstart,
        end=(dtstart.date() if all_day else dtstart) + first.duration,
        summary=first.summary,
        description=first.description,
        location=first.location,
        status=first.status,
        rrule=f"{rule};UNTIL={until}",
        # Times after the last covered occurrence fall outside the rule.
        exdates=[
            slot
            for slot in exdates
            if sort_key(slot, time_zone) < sort_key(last, time_zone)
        ],
    )
    covered_ids = {id(event) for event in covered}
    return master, [event for event in occurrences if id(event) not in covered_ids]


def _replaced_slot(
    occurrence: Event, exdates: list[date | datetime], time_zone: tzinfo
) -> date | datetime | None:
    """Return the time in the series that a moved occurrence replaces.

    Calendars report the original start as a recurrence ID, like `20261221`,
    `20261221T083000` in local or UTC time, or `20261221T073000Z`.
    """
    recurrence_id = occurrence.recurrence_id or ""
    candidates: list[date | datetime] = []
    try:
        if "T" not in recurrence_id:
            candidates.append(datetime.strptime(recurrence_id, "%Y%m%d").date())
        else:
            moment = datetime.strptime(recurrence_id.rstrip("Z"), "%Y%m%dT%H%M%S")
            if not recurrence_id.endswith("Z"):
                candidates.append(moment.replace(tzinfo=time_zone))
            candidates.append(moment.replace(tzinfo=UTC))
    except ValueError:
        return None
    for candidate in candidates:
        for slot in exdates:
            # A date never equals a datetime, so series types cannot mix.
            if type(slot) is type(candidate) and slot == candidate:
                return slot
    return None


def _without_rule(event: Event) -> Event:
    """Return an occurrence as a single event."""
    event.rrule = None
    return event


def _expansion_time(value: date | datetime, time_zone: tzinfo) -> datetime:
    """Return the time at which a rule is expanded.

    Local time keeps a series at the same hour after a DST change.
    """
    if isinstance(value, datetime):
        return value.astimezone(time_zone)
    return datetime.combine(value, time())
