from fact_extractor.text import when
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
