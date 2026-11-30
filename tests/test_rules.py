from datetime import date

import pytest

from slated import dates
from slated.verification.rule_checker import check_event

TODAY = date(2026, 11, 29)
PAGE = ("02 Aug 2026\nOld rules now apply\n02 Dec 2027\nRules for high-risk systems apply\n"
        "02 Aug 2028\nRules for regulated products apply\nThe company was founded in 2019. "
        "A new colony opens in 2150. The plant opens on 02/08/2029 near Paris.")


def check(event):
    return check_event(event, PAGE, TODAY)


def test_valid_event_is_accepted_across_line_breaks(make):
    assert check(make()) == ("accept", "")


@pytest.mark.parametrize("quote", ["Flying cars arrive in 2027", "  "])
def test_quote_not_on_page(make, quote):
    assert check(make(quote=quote)) == ("reject", "quote is not on the page")


def test_year_missing_from_quote(make):
    assert check(make(quote="Rules for high-risk systems apply")) == (
        "reject", "year 2027 is not in the quote")


@pytest.mark.parametrize("year, quote", [(2019, "The company was founded in 2019."),
                                         (2150, "A new colony opens in 2150.")])
def test_year_out_of_range(make, year, quote):
    status, reason = check(make(year=year, month=None, day=None, quote=quote, date_end=None))
    assert status == "reject" and "out of range" in reason


@pytest.mark.parametrize("day", [2, None])
def test_date_already_passed_this_year(make, day):
    event = make(year=2026, month=8, day=day, quote="02 Aug 2026 Old rules now apply", date_end=None)
    assert check(event) == ("reject", "date has already passed")


def test_today_has_not_passed(make):
    page = "29 Nov 2026 the new launch happens"
    event = make(event="Launch happens", year=2026, month=11, day=29, quote=page, date_end="2026-11-29")
    assert check_event(event, page, TODAY)[0] == "accept"


@pytest.mark.parametrize("month, day", [(13, None), (0, None), (2, 30), (None, 2)])
def test_impossible_dates(make, month, day):
    assert check(make(month=month, day=day))[0] == "reject"


# The gaps found while testing D5

def test_bare_year_cannot_carry_an_invented_event(make):
    assert check(make(event="Flying cars arrive", year=2028, month=None, day=None, quote="2028",
                      date_end=None)) == ("reject", "quote does not describe an event")


@pytest.mark.parametrize("month, day", [(3, 2), (12, 5)])
def test_wrong_month_or_day(make, month, day):
    assert check(make(month=month, day=day, date_end=None)) == (
        "reject", "month or day does not match the quote")


def test_quote_spanning_two_entries_is_not_settled_by_code(make):
    quote = "02 Dec 2027 Rules for high-risk systems apply 02 Aug 2028"
    assert check(make(quote=quote))[0] == "unsure"
    assert check(make(quote=quote, year=2028, month=8, date_end=None))[0] == "unsure"


def test_unrelated_description_is_not_settled_by_code(make):
    assert check(make(event="Flying cars"))[0] == "unsure"


def test_ambiguous_numeric_date_is_not_settled_by_code(make):
    event = make(event="The plant opens", year=2029, month=8, day=2, date_end=None,
                 quote="The plant opens on 02/08/2029 near Paris.")
    assert check(event)[0] == "unsure"


@pytest.mark.parametrize("text, start, end", [
    ("2 December 2027", "2027-12-02", "2027-12-02"), ("Dec. 2, 2027", "2027-12-02", "2027-12-02"),
    ("2027-12-02", "2027-12-02", "2027-12-02"), ("March 2028", "2028-03-01", "2028-03-31"),
    ("Q3 2027", "2027-07-01", "2027-09-30"), ("second half of 2027", "2027-07-01", "2027-12-31"),
    ("late 2027", "2027-09-01", "2027-12-31"), ("in 2027", "2027-01-01", "2027-12-31")])
def test_dates_read_by_code(text, start, end):
    mention, = dates.find_dates(text)
    assert (mention.start.isoformat(), mention.end.isoformat()) == (start, end)


@pytest.mark.parametrize("text", ["summer 2027", "fiscal 2027", "end of 2027"])
def test_vague_dates_are_left_to_the_model(text):
    assert [m.kind for m in dates.find_dates(text)] == ["unclear"]
