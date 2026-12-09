"""The figure check of a written row against the facts it cites. Offline."""

from fact_extractor.summaries.check import passes, readable, replaced_values
from fact_extractor.summaries.parse import change_ids


def test_a_figure_only_in_a_citation_or_the_source_text_is_not_missing():
    cited = {"fact_id": "a", "text": "Bonds are required", "source_text": "", "citations": [{"text": "Bonds of 5% apply"}]}
    sourced = {"fact_id": "b", "text": "Bonds are required", "source_text": "Bonds of 7% apply", "citations": []}
    assert passes("Bonds of 5%", [cited]) and passes("Bonds of 7%", [sourced])
    assert not passes("Bonds of 9%", [cited]) and not passes("Bonds of 5%", [])


def test_a_row_that_gives_the_replaced_value_as_current_fails():
    fact = {"fact_id": "a", "text": "Proposals due 2027-03-01", "value": "2027-03-01",
            "value_now": {"status": "decided", "value": "2027-03-20"}}
    assert replaced_values("Proposals due 2027-03-01", [fact]) == [("2027-03-01", "2027-03-20")]
    assert not passes("Proposals due 2027-03-01", [fact])


def test_values_are_read_as_a_person_would():
    assert readable("date:2027-03-01") == "2027-03-01" and readable("50000") == "50,000" and readable("12") == "12"


def test_change_ids_are_read_in_order_each_once():
    assert change_ids("C2, c1 and C2 again") == ["C2", "C1"]
