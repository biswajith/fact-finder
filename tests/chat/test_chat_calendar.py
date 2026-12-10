"""The chat's calendar tool, the [[calendar:ID]] line, the two routes and the .ics file (DECISIONS 9.45). No model is called."""

import pytest
from apikit import client, create_app, make_services, settings_for
from chatkit import ctx_of, summaries, use
from ledger_kit import make_ledger
from ledger_kit import cite, fact

from fact_extractor.chat.args import CalendarArgs
from fact_extractor.chat.blocks import clean_blocks
from fact_extractor.chat.calendars import check_calendar, stored_calendar, stored_calendars
from fact_extractor.chat.errors import ToolError
from fact_extractor.chat.ics import ics_name, to_ics

FACTS = [
    fact("f_due", "D", "Proposals are due 10 June 2027 at 14:00.", [cite("p8.1", 8, "Proposals due 10 June 2027 at 14:00.")]),
    fact("f_q", "D", "Questions close on 2027-06-01.", [cite("p8.2", 8, "Questions close 1 June 2027.")]),
    fact("f_two", "D", "Site visits are on 3 May 2027 and 4 May 2027.", [cite("p9.1", 9, "Visits: 3 May 2027 and 4 May 2027.")]),
    fact("f_none", "D", "Proposals are due soon.", [cite("p9.2", 9, "Due soon.")]),
    fact("f_30", "D", "Estimated 30 days after the preceding schedule event.", [cite("p10.1", 10, "Estimated 30 days after the preceding event.")]),
    fact("f_60", "D", "Presentations are 60 days after the short-list is notified.", [cite("p10.2", 10, "60 days after short-list.")]),
    fact("f_1m", "D", "Contract start is 1 month after the award.", [cite("p10.3", 10, "1 month after award.")]),
    fact("f_biz", "D", "Award is 10 business days after the presentations.", [cite("p10.4", 10, "10 business days after.")]),
    fact("f_wk", "D", "Kick-off is 2 weeks after the contract is signed.", [cite("p10.5", 10, "2 weeks after signing.")]),
    fact("f_rng", "D", "Oral presentations are March 9–13, 2027.", [cite("p11.1", 11, "Orals: March 9–13, 2027.")]),
    fact("f_wkof", "D", "Interviews are the week of Wednesday March 10, 2027.", [cite("p11.2", 11, "Interviews: week of March 10, 2027.")]),
    fact("f_mix", "D", "Visits are March 9–13, 2027 and a briefing on 2027-03-20 at 10:00.", [cite("p11.3", 11, "Visits March 9-13, 2027; briefing 2027-03-20.")]),
    fact("f_end", "D", "Awards are made on 31 January 2027.", [cite("p10.6", 10, "Award 31 January 2027.")]),
]


async def make(tmp_path, events, title="Bid dates"):
    ledger = make_ledger(tmp_path, FACTS)
    return ledger, await use(ctx_of(ledger, summaries()), "calendar", title=title, events=events)


async def test_a_calendar_reads_each_date_and_time_from_its_fact_and_sorts_by_them(tmp_path):
    ledger, got = await make(tmp_path, [{"name": "Questions close", "fact_id": "f_q"}, {"name": "Proposals due", "fact_id": "f_due"}])
    kid = got["calendar_id"]
    assert got["marker"] == f"[[calendar:{kid}]]" and got["events"] == 2 and got["dropped"] == []
    stored = stored_calendar(ledger.bid.paths, kid)
    assert stored["id"] == kid and kid.startswith("k_") and stored_calendars(ledger.bid.paths) == {kid}
    assert [(e["name"], e["date"], e["label"], e["time"], e["page"]) for e in stored["events"]] == [
        ("Questions close", "2027-06-01", "Tue 1 Jun 2027", "", "8"), ("Proposals due", "2027-06-10", "Thu 10 Jun 2027", "14:00", "8")]
    assert stored["events"][1]["text"] == "Proposals are due 10 June 2027 at 14:00." and stored["events"][1]["fact_id"] == "f_due"


DUE = {"name": "Proposals due", "fact_id": "f_due"}


def after(name, fact_id, anchor, offset=30, unit="days", **more):
    return {"name": name, "fact_id": fact_id, "after": anchor, "offset": offset, "offset_unit": unit, **more}


async def test_each_reason_an_event_is_dropped_is_said_precisely(tmp_path):
    ledger, got = await make(tmp_path, [
        {"name": "Proposals due", "fact_id": "f_due"},
        {"name": "Ghost", "fact_id": "f_nope"},
        {"name": "Soon", "fact_id": "f_none"},
        {"name": "Visit 7", "fact_id": "f_two", "date": "2027-05-03"},
        {"name": "Site visit", "fact_id": "f_two"},
        {"name": "Site visit", "fact_id": "f_two", "date": "2027-05-05"},
        {"name": "Site visit", "fact_id": "f_two", "date": "3 May"},
        {"name": "Proposals due", "fact_id": "f_due", "date": "2027-06-11"},
        {"name": "Proposals due again", "fact_id": "f_due", "date": "2027-06-10"},
        {"name": "Proposals due again", "fact_id": "f_due"},
    ])
    assert got["dropped"] == [
        "Ghost: it cites no fact the bid has",
        "Soon: its fact names no date",
        "Visit 7: 7 is not in the fact it cites",
        "Site visit: its fact names 2 dates or spans (2027-05-03, 2027-05-04); give date, the first day of the one meant",
        "Site visit: its fact names no date or span that starts on 2027-05-05; it names 2027-05-03, 2027-05-04",
        "Site visit: date '3 May' is not written YYYY-MM-DD; its fact names 2027-05-03, 2027-05-04",
        "Proposals due: its fact names no date or span that starts on 2027-06-11; it names 2027-06-10",
        "Proposals due again: the same event is given twice",
        "Proposals due again: the same event is given twice",
    ]
    assert got["events"] == 1


async def test_a_fact_with_several_dates_is_dated_by_the_one_given_and_is_all_day(tmp_path):
    ledger, got = await make(tmp_path, [{"name": "First visit", "fact_id": "f_two", "date": "2027-05-03"},
                                        {"name": "Second visit", "fact_id": "f_two", "date": "2027-05-04"}])
    events = stored_calendar(ledger.bid.paths, got["calendar_id"])["events"]
    assert [(e["name"], e["date"], e["time"]) for e in events] == [("First visit", "2027-05-03", ""), ("Second visit", "2027-05-04", "")]


def test_a_fact_whose_value_the_bid_team_changed_is_dated_by_the_current_value():
    changed = {**FACTS[1], "value_now": {"key": "q.close", "value": "2027-06-03 09:30", "status": "decided"}}
    args = CalendarArgs.model_validate({"title": "t", "events": [{"name": "Questions close", "fact_id": "f_q"},
                                                                 {"name": "Questions close", "fact_id": "f_q", "date": "2027-06-01"}]})
    got = check_calendar(args, [changed])
    assert [(e["date"], e["time"], e["text"]) for e in got["events"]] == [("2027-06-03", "09:30", "Questions close on 2027-06-01.")]
    assert got["dropped"] == ["Questions close: its fact names no date or span that starts on 2027-06-01; it names 2027-06-03"]


async def test_a_calendar_with_nothing_kept_is_an_error_that_says_why_and_stores_nothing(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    with pytest.raises(ToolError, match="nothing could be put in the calendar: Ghost: it cites no fact the bid has; Soon: its fact names no date"):
        await use(ctx_of(ledger, summaries()), "calendar", title="t", events=[{"name": "Ghost", "fact_id": "f_nope"}, {"name": "Soon", "fact_id": "f_none"}])
    assert stored_calendars(ledger.bid.paths) == set()


async def test_a_title_or_name_out_of_its_limits_and_a_wrong_number_of_events_are_refused(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    ok = {"name": "Due", "fact_id": "f_q"}
    for args in ({"title": "", "events": [ok]}, {"title": "x" * 81, "events": [ok]}, {"title": "t", "events": []},
                 {"title": "t", "events": [{**ok, "name": "n" * 81}]}, {"title": "t", "events": [{**ok, "name": ""}]},
                 {"title": "t", "events": [ok] * 51}):
        with pytest.raises(ToolError):
            await use(ctx_of(ledger, summaries()), "calendar", **args)
    assert stored_calendars(ledger.bid.paths) == set()


def test_a_calendar_line_is_kept_only_for_a_calendar_the_bid_stored():
    text = "Dates. [[calendar:k_0123456789]]\n[[calendar:k_9999999999]]"
    assert clean_blocks(text, set(), calendars={"k_0123456789"}) == "Dates.\n[[calendar:k_0123456789]]\n"


def test_a_calendar_id_that_is_not_one_is_never_read(tmp_path):
    assert stored_calendar(make_ledger(tmp_path, FACTS).bid.paths, "../../manifest") is None


async def test_an_event_a_fact_gives_as_a_time_after_another_is_counted_by_code_and_stored_as_estimated(tmp_path):
    ledger, got = await make(tmp_path, [DUE, after("Short-list", "f_30", "proposals due ")])
    assert got["events"] == 2 and got["estimated"] == 1 and got["dropped"] == []
    events = stored_calendar(ledger.bid.paths, got["calendar_id"])["events"]
    assert [(e["name"], e["date"], e["label"], e["time"], e["estimated"], e["after"], e["offset"]) for e in events] == [
        ("Proposals due", "2027-06-10", "Thu 10 Jun 2027", "14:00", False, "", ""),
        ("Short-list", "2027-07-10", "Sat 10 Jul 2027", "", True, "Proposals due", "30 days")]


async def test_a_chain_of_events_counted_one_after_another_is_sorted_by_date(tmp_path):
    ledger, got = await make(tmp_path, [after("Presentations", "f_60", "Short-list", 60), DUE, after("Short-list", "f_30", "Proposals due")])
    assert got["dropped"] == ["Presentations: no event 'Short-list' is in the calendar before it"]  # an anchor must come first
    ledger, got = await make(tmp_path, [DUE, after("Short-list", "f_30", "Proposals due"), after("Presentations", "f_60", "Short-list", 60)])
    events = stored_calendar(ledger.bid.paths, got["calendar_id"])["events"]
    assert got["estimated"] == 2
    assert [(e["name"], e["date"], e["after"], e["offset"]) for e in events] == [
        ("Proposals due", "2027-06-10", "", ""), ("Short-list", "2027-07-10", "Proposals due", "30 days"),
        ("Presentations", "2027-09-08", "Short-list", "60 days")]


async def test_months_and_weeks_are_counted_and_a_short_month_ends_on_its_last_day(tmp_path):
    ledger, got = await make(tmp_path, [{"name": "Award", "fact_id": "f_end"}, after("Contract start", "f_1m", "Award", 1, "months"),
                                        after("Kick-off", "f_wk", "Contract start", 2, "weeks")])
    events = stored_calendar(ledger.bid.paths, got["calendar_id"])["events"]
    assert [(e["name"], e["date"], e["offset"]) for e in events] == [
        ("Award", "2027-01-31", ""), ("Contract start", "2027-02-28", "1 month"), ("Kick-off", "2027-03-14", "2 weeks")]


async def test_each_reason_an_event_counted_after_another_is_dropped_is_said_precisely(tmp_path):
    ledger, got = await make(tmp_path, [
        DUE,
        after("Both", "f_30", "Proposals due", date="2027-06-10"),
        after("No offset", "f_30", "Proposals due", None),
        after("Part of a day", "f_30", "Proposals due", 1.5),
        after("Negative", "f_30", "Proposals due", -30),
        after("Bad unit", "f_30", "Proposals due", 30, "fortnights"),
        after("Nobody", "f_30", "Ghost event"),
        after("Wrong unit", "f_30", "Proposals due", 30, "months"),
        after("Business", "f_biz", "Proposals due", 10),
        after("Wrong figure", "f_30", "Proposals due", 45),
        after("Figure 7", "f_30", "Proposals due"),
        after("Unknown fact", "f_nope", "Proposals due"),
        after("Short-list", "f_30", "PROPOSALS DUE"),
        after("Short-list again", "f_30", "Proposals due"),
    ])
    assert got["dropped"] == [
        "Both: give either date or a time after another event, not both",
        "No offset: after needs a whole offset in days, weeks or months",
        "Part of a day: after needs a whole offset in days, weeks or months",
        "Negative: after needs a whole offset in days, weeks or months",
        "Bad unit: after needs a whole offset in days, weeks or months",
        "Nobody: no event 'Ghost event' is in the calendar before it",
        "Wrong unit: the fact it cites do not count in months",
        "Business: the fact it cites count business days, which a calendar cannot place",
        "Wrong figure: 45 is not in the fact it cites",
        "Figure 7: 7 is not in the fact it cites",
        "Unknown fact: it cites no fact the bid has",
        "Short-list again: the same event is given twice",
    ]
    assert got["events"] == 2 and got["estimated"] == 1


async def test_an_event_without_after_whose_fact_gives_only_a_time_after_another_is_told_what_to_send(tmp_path):
    ledger, got = await make(tmp_path, [DUE, {"name": "Short-list", "fact_id": "f_30"}, {"name": "Soon", "fact_id": "f_none"}])
    assert got["dropped"] == [
        "Short-list: its fact gives a time after another event, not a date: give after (that event's name, earlier in events), offset and offset_unit",
        "Soon: its fact names no date"]


async def test_a_calendar_of_dated_and_relative_events_in_one_call_keeps_them_all(tmp_path):
    ledger, got = await make(tmp_path, [
        {"name": "Questions close", "fact_id": "f_q"}, DUE, {"name": "Site visit", "fact_id": "f_two", "date": "2027-05-03"},
        after("Short-list", "f_30", "Proposals due"), after("Presentations", "f_60", "Short-list", 60), {"name": "Left to decide", "fact_id": "f_none"}])
    assert got["events"] == 5 and got["estimated"] == 2 and got["dropped"] == ["Left to decide: its fact names no date"]
    names = [e["name"] for e in stored_calendar(ledger.bid.paths, got["calendar_id"])["events"]]
    assert names == ["Site visit", "Questions close", "Proposals due", "Short-list", "Presentations"]


async def test_only_estimated_events_with_no_anchor_kept_make_no_calendar(tmp_path):
    ledger = make_ledger(tmp_path, FACTS)
    with pytest.raises(ToolError, match="nothing could be put in the calendar: Short-list: no event 'Proposals due' is in the calendar before it"):
        await use(ctx_of(ledger, summaries()), "calendar", title="t", events=[after("Short-list", "f_30", "Proposals due")])


# --- the .ics ------------------------------------------------------------------------------------------------------

CAL = {"id": "k_0123456789", "title": "Bid dates; 2027, final", "created": "2026-12-06T10:00:00+00:00", "dropped": [], "events": [
    {"name": "Proposals due", "date": "2027-06-10", "label": "Thu 10 Jun 2027", "time": "14:00", "fact_id": "f_due", "text": "Due; by 14:00, sharp.\nNo extension.", "page": "8"},
    {"name": "Questions close", "date": "2027-06-30", "label": "Wed 30 Jun 2027", "time": "", "fact_id": "f_q", "text": "Questions close 30 June 2027.", "page": ""}]}


def test_the_ics_has_crlf_lines_escaped_text_and_a_timed_and_an_all_day_event():
    ics = to_ics(CAL)
    assert ics.endswith("END:VCALENDAR\r\n") and "\n" not in ics.replace("\r\n", "")
    lines = ics.split("\r\n")
    assert lines[:6] == ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//fact-extractor//calendar//EN", "CALSCALE:GREGORIAN",
                         "METHOD:PUBLISH", "X-WR-CALNAME:Bid dates\\; 2027\\, final"]
    assert lines.count("BEGIN:VEVENT") == 2 and "BEGIN:VALARM" not in ics
    timed, allday = ics.split("BEGIN:VEVENT")[1:]
    assert "UID:k_0123456789-f_due-20270610@fact-extractor" in timed and "DTSTAMP:20261206T100000Z" in timed
    assert "DTSTART:20270610T140000\r\n" in timed and "DTEND" not in timed and "DURATION" not in timed
    assert "DESCRIPTION:Due\\; by 14:00\\, sharp.\\nNo extension.\\n8\\nFact f_due" in timed
    assert "DTSTART;VALUE=DATE:20270630\r\nDTEND;VALUE=DATE:20270701\r\n" in allday
    assert "DESCRIPTION:Questions close 30 June 2027.\\nFact f_q\r\n" in allday
    assert to_ics(CAL) == ics  # the same file every time: the UIDs are stable


def test_an_estimated_event_is_all_day_named_estimated_and_says_what_it_is_counted_from():
    cal = {**CAL, "events": [{"name": "Short-list", "date": "2027-07-10", "label": "Sat 10 Jul 2027", "time": "", "fact_id": "f_30",
                              "text": "30 days after the preceding event.", "page": "10", "estimated": True, "after": "Proposals due", "offset": "30 days"}]}
    ics = to_ics(cal).replace("\r\n ", "")  # unfolded
    assert "SUMMARY:Short-list (estimated)\r\n" in ics
    assert "DESCRIPTION:Estimated: 30 days after Proposals due.\\n30 days after the preceding event.\\n10\\nFact f_30\r\n" in ics
    assert "DTSTART;VALUE=DATE:20270710\r\nDTEND;VALUE=DATE:20270711\r\n" in ics and "UID:k_0123456789-f_30-20270710@fact-extractor" in ics


def test_a_long_line_with_non_ascii_text_is_folded_at_75_octets_without_cutting_a_character():
    long = {**CAL, "events": [{**CAL["events"][1], "name": "Évaluation des offres " * 8}]}
    ics = to_ics(long)
    raw = ics.split("\r\n")
    assert all(len(line.encode("utf-8")) <= 75 for line in raw)
    start = next(i for i, line in enumerate(raw) if line.startswith("SUMMARY:"))
    assert raw[start + 1].startswith(" ")
    unfolded = ics.replace("\r\n ", "")
    assert "SUMMARY:" + ("Évaluation des offres " * 8) in unfolded


def test_the_download_name_is_an_ascii_slug_of_the_title():
    assert ics_name(CAL) == "bid-dates-2027-final.ics"
    assert ics_name({"title": "Échéances été"}) == "echeances-ete.ics"
    assert ics_name({"title": "日本語"}) == "calendar.ics"


# --- the routes ----------------------------------------------------------------------------------------------------

BID = "/api/bids/b1"


async def test_a_calendar_is_served_as_stored_and_as_an_ics_file_and_an_unknown_one_is_not(root):
    from fact_extractor.api.wire import CalendarView
    from fact_extractor.bid.manifest import Bid
    from fact_extractor.chat.calendars import store_calendar
    from fact_extractor.store import Layout

    made = store_calendar(Bid(Layout(root), "b1").paths, {k: v for k, v in CAL.items() if k not in ("id", "created")})
    app = create_app(settings_for(root), make_services(root))
    async with client(app) as c:
        got = await c.get(f"{BID}/chat/calendars/{made['id']}")
        assert got.status_code == 200
        view = CalendarView.model_validate(got.json())
        assert (view.id, view.title, view.dropped) == (made["id"], "Bid dates; 2027, final", [])
        assert [(e.name, e.date, e.label, e.time, e.fact_id, e.page) for e in view.events] == [
            ("Proposals due", "2027-06-10", "Thu 10 Jun 2027", "14:00", "f_due", "8"), ("Questions close", "2027-06-30", "Wed 30 Jun 2027", "", "f_q", "")]
        file = await c.get(f"{BID}/chat/calendars/{made['id']}/file")
        assert file.status_code == 200 and file.headers["content-type"] == "text/calendar; charset=utf-8"
        assert file.headers["content-disposition"] == 'attachment; filename="bid-dates-2027-final.ics"'
        assert file.text.startswith("BEGIN:VCALENDAR\r\n") and "SUMMARY:Proposals due" in file.text
        for suffix in ("", "/file"):
            assert (await c.get(f"{BID}/chat/calendars/k_9999999999{suffix}")).status_code == 404
            assert (await c.get(f"{BID}/chat/calendars/..%2Fmanifest{suffix}")).status_code == 404


async def test_a_calendar_stored_before_estimated_events_still_serves_and_one_with_them_shows_them(root):
    from fact_extractor.api.wire import CalendarView
    from fact_extractor.bid.manifest import Bid
    from fact_extractor.chat.calendars import store_calendar
    from fact_extractor.store import Layout

    paths = Bid(Layout(root), "b1").paths
    old = store_calendar(paths, {k: v for k, v in CAL.items() if k not in ("id", "created")})
    new = store_calendar(paths, {**{k: v for k, v in CAL.items() if k not in ("id", "created")}, "events": [
        {**CAL["events"][1], "estimated": True, "after": "Proposals due", "offset": "30 days"}]})
    app = create_app(settings_for(root), make_services(root))
    async with client(app) as c:
        events = CalendarView.model_validate((await c.get(f"{BID}/chat/calendars/{old['id']}")).json()).events
        assert [(e.estimated, e.after, e.offset) for e in events] == [(False, "", ""), (False, "", "")]
        events = CalendarView.model_validate((await c.get(f"{BID}/chat/calendars/{new['id']}")).json()).events
        assert [(e.estimated, e.after, e.offset) for e in events] == [(True, "Proposals due", "30 days")]


# --- spans of days ---------------------------------------------------------------------------------------------


async def test_a_fact_naming_one_span_gives_one_all_day_event_over_its_days(tmp_path):
    ledger, got = await make(tmp_path, [{"name": "Orals", "fact_id": "f_rng"}, {"name": "Interviews", "fact_id": "f_wkof"}])
    events = stored_calendar(ledger.bid.paths, got["calendar_id"])["events"]
    assert [(e["name"], e["date"], e["end"], e["label"], e["time"]) for e in events] == [
        ("Orals", "2027-03-09", "2027-03-13", "Tue 9 – Sat 13 Mar 2027", ""),
        ("Interviews", "2027-03-10", "2027-03-12", "Week of Wed 10 Mar 2027", "")]
    again = await use(ctx_of(ledger, summaries()), "calendar", title="t", events=[{"name": "Orals", "fact_id": "f_rng", "date": "2027-03-09"}])
    assert again["events"] == 1 and again["dropped"] == []


async def test_a_fact_naming_several_spans_needs_the_first_day_of_the_one_meant_and_the_error_names_them(tmp_path):
    ledger, got = await make(tmp_path, [
        {"name": "Visits", "fact_id": "f_mix"},
        {"name": "Visits", "fact_id": "f_mix", "date": "2027-03-11"},
        {"name": "Visits", "fact_id": "f_mix", "date": "2027-03-09"},
        {"name": "Briefing", "fact_id": "f_mix", "date": "2027-03-20"},
    ])
    assert got["dropped"] == [
        "Visits: its fact names 2 dates or spans (2027-03-09 to 2027-03-13, 2027-03-20); give date, the first day of the one meant",
        "Visits: its fact names no date or span that starts on 2027-03-11; it names 2027-03-09 to 2027-03-13, 2027-03-20"]
    events = stored_calendar(ledger.bid.paths, got["calendar_id"])["events"]
    assert [(e["name"], e["date"], e["end"], e["time"]) for e in events] == [
        ("Visits", "2027-03-09", "2027-03-13", ""), ("Briefing", "2027-03-20", "", "")]


async def test_an_event_counted_after_a_span_counts_from_its_last_day(tmp_path):
    ledger, got = await make(tmp_path, [{"name": "Orals", "fact_id": "f_rng"}, after("Award", "f_30", "orals", 30)])
    events = stored_calendar(ledger.bid.paths, got["calendar_id"])["events"]
    assert [(e["name"], e["date"], e["end"]) for e in events] == [("Orals", "2027-03-09", "2027-03-13"), ("Award", "2027-04-12", "")]


async def test_a_calendar_stored_without_end_still_serves_with_an_empty_end(root):
    from fact_extractor.api.wire import CalendarView
    from fact_extractor.bid.manifest import Bid
    from fact_extractor.chat.calendars import store_calendar
    from fact_extractor.store import Layout

    paths = Bid(Layout(root), "b1").paths
    old = store_calendar(paths, {k: v for k, v in CAL.items() if k not in ("id", "created")})
    app = create_app(settings_for(root), make_services(root))
    async with client(app) as c:
        events = CalendarView.model_validate((await c.get(f"{BID}/chat/calendars/{old['id']}")).json()).events
    assert [e.end for e in events] == ["", ""]


def test_the_ics_of_a_span_runs_from_its_first_day_to_the_day_after_its_last():
    cal = {**CAL, "events": [{"name": "Orals", "date": "2027-03-30", "end": "2027-04-02", "label": "x", "time": "", "fact_id": "f_rng",
                              "text": "Orals.", "page": "", "estimated": False, "after": "", "offset": ""}]}
    assert "DTSTART;VALUE=DATE:20270330\r\nDTEND;VALUE=DATE:20270403\r\n" in to_ics(cal)
