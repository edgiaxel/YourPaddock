from uuid import uuid4

from app.db.enums import EntityType
from app.services.entities import (
    ConstructorRecordRef,
    DriverRecordRef,
    EntityMatcher,
    RaceRecordRef,
)


def matcher() -> EntityMatcher:
    race_id = uuid4()
    return EntityMatcher(
        drivers=[
            DriverRecordRef("hamilton", "Lewis", "Hamilton"),
            DriverRecordRef("leclerc", "Charles", "Leclerc"),
        ],
        constructors=[
            ConstructorRecordRef("ferrari", "Ferrari"),
            ConstructorRecordRef("mercedes", "Mercedes"),
            ConstructorRecordRef("red_bull", "Red Bull Racing"),
        ],
        races=[
            RaceRecordRef(race_id, 2099, "Bahrain Grand Prix", "Bahrain International Circuit", "Sakhir"),
        ],
    )


def test_matches_names_that_appear_in_the_text():
    refs = matcher().match("Lewis Hamilton and Ferrari bring a new floor to the Bahrain Grand Prix.", season=2099)
    kinds = {(r.type, r.key if r.type != EntityType.RACE else "race") for r in refs}
    assert (EntityType.DRIVER, "hamilton") in kinds
    assert (EntityType.CONSTRUCTOR, "ferrari") in kinds
    assert any(r.type == EntityType.RACE and "Bahrain" in r.name for r in refs)


def test_does_not_invent_names_absent_from_the_text():
    refs = matcher().match("The team confirmed a revised floor will run in practice.", season=2099)
    assert refs == []


def test_unique_family_name_is_enough():
    refs = matcher().match("Hamilton set the pace in FP2.", season=2099)
    assert any(r.key == "hamilton" for r in refs)


def test_constructor_alias():
    refs = matcher().match("Red Bull brought a new floor.", season=2099)
    assert any(r.key == "red_bull" for r in refs)


def test_regulation_keyword():
    refs = matcher().match("The FIA issued a new technical directive on flexi-wings.", season=2099)
    assert any(r.type == EntityType.REGULATION and r.key == "technical-directives" for r in refs)


def test_resolve_grounds_model_names_in_structured_records():
    m = matcher()
    assert m.resolve("team", "Ferrari", season=2099) is not None
    assert m.resolve("driver", "Max Verstappen", season=2099) is None
    assert m.resolve("race", "Bahrain Grand Prix", season=2099) is not None
