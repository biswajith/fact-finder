"""The chat's calendar tool, the [[calendar:ID]] line, the two routes and the .ics file (DECISIONS 9.45). No model is called."""

import pytest
from apikit import client, create_app, make_services, settings_for
from chatkit import ctx_of, make_ledger, summaries, use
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
        "Site visit: its fact names 2 dates (2027-05-03, 2027-05-04); give date to say which",
        "Site visit: its fact does not name 2027-05-05; it names 2027-05-03, 2027-05-04",
        "Site visit: date '3 May' is not written YYYY-MM-DD; its fact names 2027-05-03, 2027-05-04",
        "Proposals due: its fact does not name 2027-06-11; it names 2027-06-10",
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
    assert got["dropped"] == ["Questions close: its fact does not name 2027-06-01; it names 2027-06-03"]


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
