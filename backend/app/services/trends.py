"""Deterministic trend series from stored grand prix results.

Points are summed from ``race_results``. They are not official championship totals:
sprint results are not stored. Finishing position is not pace.
"""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

DNF_STATUSES = frozenset({
    "retired",
    "did not start",
    "disqualified",
    "withdrew",
    "excluded",
    "not classified",
    "damage",
})


@dataclass(frozen=True)
class TrendResult:
    season: int
    round_number: int
    race_name: str
    driver_key: str
    driver_name: str
    constructor_key: str
    constructor_name: str
    position: int | None
    points: Decimal
    status: str | None


@dataclass(frozen=True)
class RoundRef:
    season: int
    round_number: int
    race_name: str
    has_results: bool


def finish_outcome(status: str | None, position: int | None) -> str:
    """Classify a result. Lapped drivers are classified finishers, not DNFs."""
    text = (status or "").strip().lower()
    if text in DNF_STATUSES or text.startswith("did not"):
        return "dnf"
    if position is None:
        return "unclassified"
    if "lap" in text:
        return "lapped"
    return "finished"


def completed_rounds(rounds: list[RoundRef], results: list[TrendResult]) -> list[RoundRef]:
    """Rounds that have results, in round order. Scheduled rounds without results are gaps."""
    with_results = {(row.season, row.round_number) for row in results}
    ordered = [row for row in rounds if (row.season, row.round_number) in with_results]
    return sorted(ordered, key=lambda row: (row.season, row.round_number))


def missing_rounds(rounds: list[RoundRef], results: list[TrendResult]) -> list[RoundRef]:
    with_results = {(row.season, row.round_number) for row in results}
    return [
        row for row in sorted(rounds, key=lambda item: (item.season, item.round_number))
        if (row.season, row.round_number) not in with_results
    ]


def _cumulative(results: list[TrendResult], *, key: str, name: str) -> list[dict]:
    """key is 'driver' or 'constructor'."""
    rounds = sorted({(row.round_number, row.race_name) for row in results})
    buckets: dict[str, dict] = {}
    earned: dict[tuple[str, int], Decimal] = defaultdict(lambda: Decimal("0"))
    labels: dict[str, str] = {}
    for row in results:
        ident = row.driver_key if key == "driver" else row.constructor_key
        labels[ident] = row.driver_name if key == "driver" else row.constructor_name
        earned[(ident, row.round_number)] += row.points
    totals = {ident: sum((points for (who, _round), points in earned.items() if who == ident), Decimal("0")) for ident in labels}
    ranking = sorted(labels, key=lambda ident: (-totals[ident], labels[ident]))
    series = []
    for ident in ranking:
        running = Decimal("0")
        points = []
        for round_number, race_name in rounds:
            gained = earned.get((ident, round_number), Decimal("0"))
            running += gained
            points.append({
                "round_number": round_number,
                "race_name": race_name,
                "earned": float(gained),
                "cumulative": float(running),
            })
        series.append({"key": ident, "name": labels[ident], "points": points, "total": float(totals[ident])})
    return series


def points_by_round(results: list[TrendResult]) -> dict:
    ordered = sorted(results, key=lambda row: (row.round_number, row.driver_name))
    return {
        "drivers": _cumulative(ordered, key="driver", name="driver"),
        "constructors": _cumulative(ordered, key="constructor", name="constructor"),
    }


def points_window(results: list[TrendResult], *, last: int) -> dict:
    if last not in (3, 5):
        raise ValueError("window must be 3 or 5")
    rounds = sorted({(row.round_number, row.race_name) for row in results})
    chosen = rounds[-last:]
    chosen_numbers = {round_number for round_number, _name in chosen}
    subset = [row for row in results if row.round_number in chosen_numbers]
    series = _cumulative(subset, key="driver", name="driver")
    return {
        "last": last,
        "rounds": [{"round_number": number, "race_name": name} for number, name in chosen],
        "drivers": [
            {"key": item["key"], "name": item["name"], "points": item["total"]}
            for item in series
        ],
    }


def finish_trend(results: list[TrendResult]) -> list[dict]:
    grouped: dict[str, dict] = {}
    for row in sorted(results, key=lambda item: (item.round_number, item.driver_name)):
        entry = grouped.setdefault(row.driver_key, {"key": row.driver_key, "name": row.driver_name, "rounds": []})
        outcome = finish_outcome(row.status, row.position)
        entry["rounds"].append({
            "round_number": row.round_number,
            "race_name": row.race_name,
            "position": None if outcome == "dnf" else row.position,
            "outcome": outcome,
            "status": row.status,
        })
    return list(grouped.values())
