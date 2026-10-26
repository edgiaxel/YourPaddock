"""Trend maths: order, windows, missing rounds, and DNFs. No model and no network."""

from decimal import Decimal

import pytest

from app.services.pulse_service import fingerprint
from app.services.trends import (
    RoundRef,
    TrendResult,
    completed_rounds,
    finish_outcome,
    finish_trend,
    missing_rounds,
    points_by_round,
    points_window,
)
from tests.test_pulse import RACE, STORY


def _row(round_number, driver, constructor, points, position=1, status="Finished", name="Race"):
    return TrendResult(
        season=2099,
        round_number=round_number,
        race_name=name,
        driver_key=driver,
        driver_name=driver,
        constructor_key=constructor,
        constructor_name=constructor,
        position=position,
        points=Decimal(points),
        status=status,
    )


def test_points_follow_round_order_and_sum_constructors():
    rows = [
        _row(2, "ANT", "mercedes", 10, name="B"),
        _row(1, "ANT", "mercedes", 25, name="A"),
        _row(1, "RUS", "mercedes", 18, name="A"),
    ]
    series = points_by_round(rows)
    antonelli = next(item for item in series["drivers"] if item["key"] == "ANT")
    assert [point["round_number"] for point in antonelli["points"]] == [1, 2]
    assert antonelli["points"][1]["cumulative"] == 35
    mercedes = next(item for item in series["constructors"] if item["key"] == "mercedes")
    assert mercedes["points"][0]["earned"] == 43


def test_window_uses_only_the_last_completed_rounds():
    rows = [_row(n, "ANT", "mercedes", n) for n in (1, 2, 3, 4, 5)]
    window = points_window(rows, last=3)
    assert [item["round_number"] for item in window["rounds"]] == [3, 4, 5]
    assert window["drivers"][0]["points"] == 12
    with pytest.raises(ValueError):
        points_window(rows, last=4)


def test_missing_rounds_stay_gaps_and_dnfs_are_not_positions():
    rounds = [
        RoundRef(2099, 1, "A", False),
        RoundRef(2099, 2, "B", False),
        RoundRef(2099, 3, "C", False),
    ]
    results = [
        _row(1, "ANT", "mercedes", 0, position=None, status="Retired"),
        _row(3, "ANT", "mercedes", 15, position=2, status="Lapped"),
    ]
    assert [gap.round_number for gap in missing_rounds(rounds, results)] == [2]
    assert [item.round_number for item in completed_rounds(rounds, results)] == [1, 3]
    trend = finish_trend(results)[0]["rounds"]
    assert trend[0]["outcome"] == "dnf"
    assert trend[0]["position"] is None
    assert trend[1]["outcome"] == "lapped"
    assert trend[1]["position"] == 2
    assert finish_outcome("Did not start", None) == "dnf"
    assert finish_outcome("Finished", 1) == "finished"


def test_watchlist_changes_the_briefing_fingerprint():
    same = fingerprint([STORY], RACE, model="gemma3:4b", prefs="antonelli||technical")
    other = fingerprint([STORY], RACE, model="gemma3:4b", prefs="||")
    assert same != other
