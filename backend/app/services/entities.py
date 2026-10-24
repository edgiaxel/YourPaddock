"""Link items to drivers, constructors, races and regulations by matching names in the item text.

Only names that occur in the item's own title/excerpt are linked, and drivers/constructors/races
must resolve to a structured record (Jolpica data). Model-named entities go through the same
resolution, so the model cannot introduce an entity the text does not mention.
"""

import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from uuid import UUID

from app.core.text import contains_phrase, fold
from app.db.enums import EntityType

# Common names that differ from Jolpica's constructor names, keyed by constructor external_id.
_CONSTRUCTOR_ALIASES: dict[str, tuple[str, ...]] = {
    "red_bull": ("Red Bull", "Red Bull Racing"),
    "rb": ("Racing Bulls", "VCARB", "Visa Cash App RB"),
    "sauber": ("Sauber", "Kick Sauber", "Stake"),
    "audi": ("Audi",),
    "haas": ("Haas",),
    "alpine": ("Alpine",),
    "aston_martin": ("Aston Martin",),
    "cadillac": ("Cadillac",),
    "mclaren": ("McLaren",),
    "ferrari": ("Ferrari",),
    "mercedes": ("Mercedes",),
    "williams": ("Williams",),
}
# Headline shorthands, keyed by the folded race-name prefix before "Grand Prix": each becomes
# "<short> GP" / "<short> Grand Prix" (e.g. "US GP").
_RACE_SHORTHANDS: dict[str, tuple[str, ...]] = {
    "united states": ("US", "USA"),
    "mexico city": ("Mexico", "Mexican"),
    "sao paulo": ("Brazilian", "Brazil"),
}
# Venue names that identify a race on their own when Jolpica's locality differs from common usage.
_RACE_VENUES: dict[str, tuple[str, ...]] = {
    "sao paulo": ("Interlagos",),
    "emilia romagna": ("Imola",),
    "hungarian": ("Hungaroring",),
    "abu dhabi": ("Yas Marina",),
}
# Regulation topics recognised by keyword: phrase -> (key, display name).
_REGULATION_KEYWORDS: dict[str, tuple[str, str]] = {
    "technical directive": ("technical-directives", "Technical directives"),
    "cost cap": ("cost-cap", "Cost cap"),
    "budget cap": ("cost-cap", "Cost cap"),
    "track limits": ("track-limits", "Track limits"),
    "parc ferme": ("parc-ferme", "Parc fermé"),
    "sporting regulations": ("sporting-regulations", "Sporting regulations"),
    "technical regulations": ("technical-regulations", "Technical regulations"),
    "power unit regulations": ("power-unit-regulations", "Power unit regulations"),
    "grid penalty": ("grid-penalties", "Grid penalties"),
    "time penalty": ("time-penalties", "Time penalties"),
}
_MIN_ALIAS_CHARS = 4
_SLUG = re.compile(r"[^a-z0-9]+")


@dataclass(frozen=True)
class EntityRef:
    type: EntityType
    key: str
    name: str


@dataclass(frozen=True)
class DriverRecordRef:
    external_id: str
    given_name: str
    family_name: str


@dataclass(frozen=True)
class ConstructorRecordRef:
    external_id: str
    name: str


@dataclass(frozen=True)
class RaceRecordRef:
    id: UUID
    season: int
    name: str
    circuit_name: str | None = None
    locality: str | None = None


def regulation_slug(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return _SLUG.sub("-", ascii_name.lower()).strip("-")[:60]


class EntityMatcher:
    def __init__(
        self,
        drivers: Iterable[DriverRecordRef],
        constructors: Iterable[ConstructorRecordRef],
        races: Iterable[RaceRecordRef],
    ) -> None:
        self._drivers: dict[str, EntityRef] = {}
        self._constructors: dict[str, EntityRef] = {}
        # alias -> {season: ref}; a race is resolved for the item's season when possible.
        self._races: dict[str, dict[int, EntityRef]] = defaultdict(dict)
        self._build_drivers(list(drivers))
        self._build_constructors(constructors)
        self._build_races(races)

    # --- index building -----------------------------------------------------------------

    def _build_drivers(self, drivers: list[DriverRecordRef]) -> None:
        family_counts: dict[str, int] = defaultdict(int)
        for d in drivers:
            family_counts[fold(d.family_name)] += 1
        for d in drivers:
            ref = EntityRef(EntityType.DRIVER, d.external_id, f"{d.given_name} {d.family_name}".strip())
            aliases = {f"{d.given_name} {d.family_name}"}
            given_parts = d.given_name.split()
            if len(given_parts) > 1:  # "Andrea Kimi Antonelli" is usually "Kimi Antonelli"
                aliases.add(f"{given_parts[-1]} {d.family_name}")
            if family_counts[fold(d.family_name)] == 1 and len(d.family_name) >= _MIN_ALIAS_CHARS:
                aliases.add(d.family_name)
            for alias in aliases:
                self._drivers[fold(alias)] = ref

    def _build_constructors(self, constructors: Iterable[ConstructorRecordRef]) -> None:
        for c in constructors:
            display = re.sub(r"\s+(F1 Team|Team)$", "", c.name).strip() or c.name
            ref = EntityRef(EntityType.CONSTRUCTOR, c.external_id, display)
            for alias in {c.name, display, *_CONSTRUCTOR_ALIASES.get(c.external_id, ())}:
                if len(alias) >= 3:
                    self._constructors[fold(alias)] = ref

    def _build_races(self, races: Iterable[RaceRecordRef]) -> None:
        locality_owners: dict[tuple[int, str], set[UUID]] = defaultdict(set)
        races = list(races)
        for r in races:
            if r.locality:
                locality_owners[(r.season, fold(r.locality))].add(r.id)
        for r in races:
            ref = EntityRef(EntityType.RACE, str(r.id), r.name)
            aliases = {r.name}
            prefix = re.sub(r"\s+Grand Prix$", "", r.name).strip()
            if prefix != r.name:
                aliases.update({f"{prefix} GP", f"{prefix} Grand Prix"})
                for short in _RACE_SHORTHANDS.get(fold(prefix), ()):
                    aliases.update({f"{short} GP", f"{short} Grand Prix"})
                aliases.update(_RACE_VENUES.get(fold(prefix), ()))
            if r.circuit_name:
                aliases.add(r.circuit_name)
            if r.locality and len(r.locality) >= _MIN_ALIAS_CHARS and len(locality_owners[(r.season, fold(r.locality))]) == 1:
                aliases.add(r.locality)
            for alias in aliases:
                self._races[fold(alias)][r.season] = ref

    # --- matching -----------------------------------------------------------------------

    @staticmethod
    def _pick_race(by_season: dict[int, EntityRef], season: int | None) -> EntityRef:
        if season is not None and season in by_season:
            return by_season[season]
        return by_season[max(by_season)]

    def match(self, text: str, *, season: int | None = None) -> list[EntityRef]:
        folded = fold(text)
        found: dict[tuple[EntityType, str], EntityRef] = {}
        for alias, ref in self._drivers.items():
            if contains_phrase(folded, alias):
                found.setdefault((ref.type, ref.key), ref)
        for alias, ref in self._constructors.items():
            if contains_phrase(folded, alias):
                found.setdefault((ref.type, ref.key), ref)
        for alias, by_season in self._races.items():
            if contains_phrase(folded, alias):
                ref = self._pick_race(by_season, season)
                found.setdefault((ref.type, ref.key), ref)
        for phrase, (key, name) in _REGULATION_KEYWORDS.items():
            if contains_phrase(folded, phrase):
                found.setdefault((EntityType.REGULATION, key), EntityRef(EntityType.REGULATION, key, name))
        return sorted(found.values(), key=lambda r: (r.type.value, r.name))

    def resolve(self, model_type: str, name: str, *, season: int | None = None) -> EntityRef | None:
        """Resolve a model-named entity (already grounded in the text) to a structured record."""
        folded = fold(name)
        if model_type == "driver":
            return self._drivers.get(folded) or self._drivers.get(folded.split(" ")[-1])
        if model_type == "team":
            return self._constructors.get(folded)
        if model_type in ("race", "circuit"):
            by_season = self._races.get(folded)
            return self._pick_race(by_season, season) if by_season else None
        if model_type == "regulation":
            key = regulation_slug(name)
            return EntityRef(EntityType.REGULATION, key, name.strip()[:80]) if key else None
        return None
