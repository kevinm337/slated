import json

import pytest

from slated.knowledge import database

URL = "https://example.com/roadmap"


def rows(conn, table):
    return [dict(r) for r in conn.execute(f"SELECT * FROM {table}")]


def test_new_event(conn, make):
    assert database.save_event(conn, make(), URL) == ("new", 1)
    stored, = rows(conn, "events")
    assert (stored["event"], stored["date_start"], stored["source_url"]) == (
        "High-risk rules apply", "2027-12-02", URL)
    assert rows(conn, "changes") == []


def test_unchanged_event(conn, make):
    database.save_event(conn, make(), URL)
    assert database.save_event(conn, make(known_id=1), URL) == ("unchanged", 1)
    assert len(rows(conn, "events")) == 1 and rows(conn, "changes") == []


@pytest.mark.parametrize("new", ["2028-12-02", "2027-11-02", "2027-12-09"])
def test_date_change_is_logged(conn, make, new):
    database.save_event(conn, make(), URL)
    moved = make(known_id=1, date_start=new, date_end=new, date_text=new, quote="new wording")
    assert database.save_event(conn, moved, URL) == ("changed", 1)
    assert rows(conn, "events")[0]["date_start"] == new
    change, = rows(conn, "changes")
    assert (change["old_start"], change["new_start"]) == ("2027-12-02", new)
    assert (change["old_quote"], change["new_quote"]) == (make()["quote"], "new wording")


def test_slip_inside_one_year_is_logged(conn, make):
    database.save_event(conn, make(month=None, day=None, date_start="2027-01-01", date_end="2027-04-30"), URL)
    late = make(known_id=1, month=None, day=None, date_start="2027-09-01", date_end="2027-12-31")
    assert database.save_event(conn, late, URL)[0] == "changed"


def test_more_precise_date_is_not_a_move(conn, make):
    database.save_event(conn, make(date_start="2027-01-01", date_end="2027-12-31"), URL)
    assert database.save_event(conn, make(known_id=1), URL)[0] == "refined"
    vague = make(known_id=1, date_start="2027-12-01", date_end="2027-12-31")
    assert database.save_event(conn, vague, URL)[0] == "unchanged"
    assert rows(conn, "events")[0]["date_start"] == "2027-12-02" and rows(conn, "changes") == []


def test_known_id_from_another_source_is_ignored(conn, make):
    database.save_event(conn, make(), URL)
    assert database.save_event(conn, make(known_id=1, year=2030), "https://example.org/") == ("new", 2)


def test_review_is_queued_once_and_approval_stores_it(conn, make):
    for _ in range(2):
        database.add_review(conn, "event", URL, "judge unsure", make())
    assert len(rows(conn, "reviews")) == 1
    assert database.decide_review(conn, 1, True) == "new (event 1)"
    assert "no pending" in database.decide_review(conn, 1, True)


def test_rejected_review_stores_nothing(conn, make):
    database.add_review(conn, "event", URL, "judge unsure", make())
    database.decide_review(conn, 1, False)
    assert rows(conn, "events") == []


def test_change_log_survives_a_clean_machine(conn, make, tmp_path):
    database.save_event(conn, make(), URL)
    database.save_event(conn, make(known_id=1, date_start="2028-01-01", date_end="2028-01-01"), URL)
    state = tmp_path / "data" / "state.json"
    database.write_state(conn, state)
    copy = database.open_with_state(tmp_path / "new.db", state)
    assert all(rows(copy, t) == rows(conn, t) for t in database.TABLES)
    assert "page" not in json.loads(state.read_text())
