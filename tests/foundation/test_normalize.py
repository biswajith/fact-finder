import pytest

from fact_extractor.text import Span, dates, spans, when
from fact_extractor.text.normalize import missing_values, values


def test_dates_and_times_normalised():
    src = "All proposals must be received no later than 5:00 PM Eastern on March 3, 2027."
    assert missing_values("Proposals due 5 PM ET 2027-03-03", [src]) == set()
    assert missing_values("Proposals due 2027-03-04", [src]) == {"date:2027-03-04"}
    assert "time:17:00" in values("17:00")
    assert values("3rd of March 2027") == {"date:2027-03-03"}


def test_money_and_scale():
    assert missing_values("Budget $1,200,000", ["budget is $1.2 million"]) == set()
    assert missing_values("Budget 1200000 USD", ["budget is $1,200,000"]) == set()
    assert missing_values("Budget $1.5 million", ["budget is $1,200,000"]) == {"1500000"}


def test_number_words_and_sections():
    assert missing_values("3 copies", ["three (3) copies"]) == set()
    assert missing_values("Submit 3 copies", ["Submit three copies"]) == set()
    assert missing_values("See Section 4.2", ["4.2 Submission Deadline"]) == set()
    assert missing_values("24/7 support", ["Item: Support hours | Requirement: 24/7"]) == set()
    assert missing_values("99.9% uptime", ["Uptime: 99.90%"]) == set()


def test_glued_pdf_text():
    # Strings as extracted from the City of Durham Oracle ERP RFP (RFP24 0031).
    cell = "IssuanceofRFP: LastdateforSubmittingQuestions/Time | May10 2024\n,: May24 2024 at2pmET , ,"
    assert missing_values("Questions due May 24, 2024 at 2:00 pm ET", [cell]) == set()
    assert missing_values("Questions due 2024-05-24", [cell]) == set()
    prose = "requests for clarification that require addenda, if received by the City afterMay 24, 2024 @ 2:00 pm ET."
    assert missing_values("Questions due 2024-05-24 2:00 pm ET", [prose]) == set()
    row = "IssuanceofRFP: NotificationtoShort -listedProponents | May10 2024\n,: Anestimated30daysafterthepreviousstep"
    assert missing_values("Shortlist notification an estimated 30 days after the previous step", [row]) == set()
    due = "ReceiveProposals/RFPCloseDate/Time | May10 2024\n,: June10 2024 at2pmET , ,"
    assert missing_values("Submit the proposal by 2024-06-10 2:00 pm ET", [due]) == set()


def test_glued_text_still_catches_wrong_values():
    cell = "LastdateforSubmittingQuestions/Time | May10 2024\n,: May24 2024 at2pmET"
    assert missing_values("Questions due 2024-05-25", [cell]) == {"date:2024-05-25"}
    assert missing_values("Questions due 2024-05-24 at 3 pm", [cell]) == {"time:15:00"}
    assert missing_values("an estimated 45 days", ["Anestimated30daysafterthepreviousstep"]) == {"45"}
    # Ulster County RFP: schedule cell and a form blank
    ulster = "Tuesday August 18 2026 , ,: WeekofSeptember7 2026 , | SelectionCommitteeevaluates Proposals"
    assert missing_values("Selection committee evaluates proposals: week of September 7 2026", [ulster]) == set()
    assert missing_values("MacBride Statement 2", ["___2."]) == set()
    # digit-then-letter is not split, so scale suffixes keep their meaning
    assert missing_values("Budget $10,000", ["budget of $10k"]) == set()


def test_spelled_out_numbers_in_sources():
    # Call transcripts and notes write numbers out; a summary writes them as digits.
    src = "The City has about ninety-five thousand utility billing customer accounts."
    assert missing_values("about 95,000 utility accounts", [src]) == set()
    assert missing_values("250 pages", ["no more than two hundred and fifty pages"]) == set()
    assert missing_values("$2,500,000", ["two million five hundred thousand dollars"]) == set()
    assert missing_values("$1,000,000 limit", ["a million dollar limit"]) == set()
    # Words that only sit side by side are not one number.
    assert missing_values("32 copies", ["three and two copies"]) == {"32"}
    assert missing_values("96,000 accounts", [src]) == {"96000"}


def test_a_date_written_without_its_year_supports_the_full_date():
    assert missing_values("The RFP was released 2024-05-10.", ["**2024-05-13, SW.** RFP out 5/10."]) == set()
    assert missing_values("Briefing call on 2024-07-24.", ["Briefing call 7/24."]) == set()
    assert missing_values("Presentations are the week of 2024-09-16.", ["the week of September 16th."]) == set()
    assert missing_values("Presentations start 2024-09-16.", ["from 16 Sept onwards"]) == set()
    # the month and day must still match, and a fact's own month/day form is not loosened
    assert missing_values("The RFP was released 2024-05-11.", ["RFP out 5/10."]) == {"date:2024-05-11"}
    assert missing_values("Due 6/10.", ["Due 6/11."]) != set()
    # a full date in the source is read as a full date, not as a month and day
    assert missing_values("Due 2025-06-10.", ["Due June 10, 2024."]) == {"date:2025-06-10"}


def test_when_reads_the_first_date_and_a_time_only_for_a_single_date():
    assert when("Due 2027-03-05 at 14:00") == ("2027-03-05", "14:00")
    assert when("Between 2027-03-05 and 2027-03-09 at 14:00") == ("2027-03-05", "")
    assert when("Opens March 9, 2027, closes March 3, 2027") == ("2027-03-03", "")
    assert when("no date here") == ("", "")


RANGE = [Span("2026-03-09", "2026-03-13", False)]


@pytest.mark.parametrize("text", [
    "March 9–13, 2026", "March 9-13, 2026", "March 9 — 13, 2026", "March 9 through 13, 2026", "March 9 to 13 2026", "from March 9 until 13, 2026",
    "9–13 March 2026", "9 to 13 March 2026", "9th-13th March 2026", "9 - 13 of March, 2026",
    "March 9 – March 13, 2026", "9 March – 13 March 2026", "March 9, 2026 - March 13, 2026",
    "between March 9, 2026 and March 13, 2026", "between 9 and 13 March 2026", "from 03/09/2026 through 03/13/2026",
    "2026-03-09 to 2026-03-13", "from 2026-03-09 thru 13 March 2026", "2026-03-09 – 2026-03-13",
])
def test_a_range_is_one_span_whose_two_ends_are_the_figures(text):
    assert spans(f"Orals: {text}.") == RANGE
    assert values(text) == {"date:2026-03-09", "date:2026-03-13"}
    assert {"2026", "9", "13", "3"} <= values(text, generous=True)


def test_ranges_across_a_month_and_a_year():
    assert spans("Interviews 30 March – 3 April 2026") == [Span("2026-03-30", "2026-04-03", False)]
    assert spans("March 30 - April 3, 2026") == [Span("2026-03-30", "2026-04-03", False)]
    assert spans("December 28 – January 3, 2027") == [Span("2026-12-28", "2027-01-03", False)]
    assert spans("28 December – 3 January 2027") == [Span("2026-12-28", "2027-01-03", False)]


def test_a_day_inside_a_range_is_not_a_figure_of_it():
    assert missing_values("Orals 2026-03-09 to 2026-03-13", ["Oral presentations: March 9–13, 2026"]) == set()
    assert missing_values("Orals 2026-03-11", ["Oral presentations: March 9–13, 2026"]) == {"date:2026-03-11"}
    assert missing_values("Orals 2026-03-09 to 2026-03-13", ["Orals 9 to 13 March 2026"]) == set()


@pytest.mark.parametrize("text", ["pages 9–13", "2026-2027", "Sections 3-5", "Rooms 9-13, 2026", "Phase 1 to 3 of 2026", "March 2026 - 13"])
def test_text_with_no_month_or_year_is_no_range(text):
    assert spans(text) == []


@pytest.mark.parametrize("text", ["March 13–9, 2026", "February 27–31, 2026", "9–9 March 2026", "March 9, 2026 - March 3, 2026"])
def test_a_range_that_ends_first_or_has_a_day_that_is_not_one_is_read_as_ordinary_text(text):
    assert not any(s.end for s in spans(text))


def test_iso_dates_and_a_single_date_still_read():
    assert spans("Due 2026-03-09.") == [Span("2026-03-09", "", False)]
    assert dates("Due 2026-03-09, again March 9, 2026 and 9/3/2026") == ["2026-03-09", "2026-09-03"]
    assert spans("Due 2026-03-09, again March 9, 2026") == [Span("2026-03-09", "", False)]  # once
    assert spans("Opens March 9, 2027, closes March 3, 2027") == [Span("2027-03-03", "", False), Span("2027-03-09", "", False)]
    assert spans("Due 2026-02-31") == []  # not a day of the calendar


@pytest.mark.parametrize(("text", "span"), [
    ("the week of March 9, 2026", Span("2026-03-09", "2026-03-13", True)),
    ("week commencing 9 March 2026", Span("2026-03-09", "2026-03-13", True)),
    ("week beginning Monday, March 9, 2026", Span("2026-03-09", "2026-03-13", True)),
    ("w/c 2026-03-11", Span("2026-03-11", "2026-03-13", True)),  # a Wednesday: to that Friday
    ("w/c March 13, 2026", Span("2026-03-13", "2026-03-13", True)),  # a Friday: itself, still a week
    ("week of March 14, 2026", Span("2026-03-14", "2026-03-20", True)),  # a Saturday: the next Friday
    ("week of March 15, 2026", Span("2026-03-15", "2026-03-20", True)),  # a Sunday: the next Friday
])
def test_a_week_of_span_runs_to_the_first_friday_and_its_end_is_not_a_figure(text, span):
    assert spans(text) == [span]
    assert values(text) == {f"date:{span.start}"}
    assert missing_values(f"Interviews {span.start}", [text]) == set()
    if span.end != span.start:
        assert missing_values(f"Interviews {span.end}", [text]) == {f"date:{span.end}"}


def test_a_range_stated_with_weekend_days_keeps_exactly_those_days():
    assert spans("March 14–22, 2026") == [Span("2026-03-14", "2026-03-22", False)]


def test_when_gives_a_time_only_for_one_single_day():
    assert when("Orals March 9–13, 2026 at 10:00") == ("2026-03-09", "")
    assert when("Orals the week of March 9, 2026 at 10:00") == ("2026-03-09", "")
    assert when("Orals March 9, 2026 at 10:00") == ("2026-03-09", "10:00")
