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


def _raw(title, description=""):
    from pipeline.connectors.base import RawHackathon

    return RawHackathon(
        source_id="1",
        title=title,
        organizer_name="Acme",
        apply_url="https://example.test/h",
        registration_close="2099-12-31",
        description=description,
    )


def test_a_theme_keyword_only_matches_whole_words():
    # "any" inside "Company" and "many", and "ml" inside "html", used to tag
    # every hackathon with the Open theme and any page with HTML with AI/ML.
    from pipeline.core.normalizer import normalize

    tags = normalize(
        _raw("Company Many Hackathon", "A company event with many sponsors and an html page.")
    )["theme_tags"]

    assert "Open" not in tags
    assert "AI/ML" not in tags


def test_an_auto_theme_still_matches_its_own_words():
    from pipeline.core.normalizer import normalize

    assert "Open" in normalize(_raw("Open to all", "Anyone can join."))["theme_tags"]
    assert "AI/ML" in normalize(_raw("Machine Learning Sprint", ""))["theme_tags"]
    assert "Web3" in normalize(_raw("AI/ML and Web3 Build", ""))["theme_tags"]


def test_auto_themes_do_not_push_the_tag_list_past_eight():
    from pipeline.core.normalizer import normalize

    tags = normalize(
        _raw(
            "AI ML Web3 crypto Fintech Health Gaming Social Impact climate EdTech Open Hardware IoT",
            "machine learning blockchain payments healthcare gaming sustainability education",
        )
    )["theme_tags"]

    assert len(tags) == 8
