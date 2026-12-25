import pytest
from pipeline.core.status_sweep import calculate_status

def test_calculate_status_open():
    status = calculate_status("2099-12-31T00:00:00+00:00", "2020-01-01T00:00:00+00:00")
    assert status == "OPEN"

def test_calculate_status_closed():
    status = calculate_status("2020-12-31T00:00:00+00:00")
    assert status == "CLOSED"

def test_calculate_status_upcoming():
    # If reg_open is in the future
    status = calculate_status("2099-12-31", "2099-01-01")
    assert status == "UPCOMING"

def test_upcoming_wins_over_a_short_closing_window():
    # Registration opens in 3 days and closes in 5: not open yet, so not "closing soon".
    from datetime import date, timedelta

    today = date.today()
    opens = (today + timedelta(days=3)).isoformat()
    closes = (today + timedelta(days=5)).isoformat()
    assert calculate_status(closes, opens) == "UPCOMING"


def test_short_window_that_is_already_open_is_closing_soon():
    from datetime import date, timedelta

    today = date.today()
    opens = (today - timedelta(days=2)).isoformat()
    closes = (today + timedelta(days=3)).isoformat()
    assert calculate_status(closes, opens) == "CLOSING_SOON"
