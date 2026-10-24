"""Model output is validated and grounded; hallucinated evidence is dropped."""

import pytest

from app.ai.base import LLMError
from app.ai.extraction import extract_item, ground, parse_output
from tests.support import FakeLLM

SOURCE = "Team confirms new floor\nThe team has confirmed a revised floor will run in practice."

VALID = {
    "category": "technical",
    "reporting": "reported_fact",
    "summary": "The team confirmed a revised floor will run in practice.",
    "entities": [{"type": "team", "name": "The team"}],
    "claims": [
        {
            "text": "A revised floor will run in practice.",
            "claim_type": "fact",
            "evidence_excerpt": "a revised floor will run in practice",
        }
    ],
    "importance": 3,
    "uncertainties": [],
}


def test_parse_rejects_invalid_json():
    with pytest.raises(LLMError, match="not valid JSON"):
        parse_output("not json")


def test_parse_rejects_missing_fields():
    with pytest.raises(LLMError, match="failed validation"):
        parse_output('{"summary": "too short"}')


def test_ground_drops_hallucinated_claims_and_entities():
    output = parse_output(
        __import__("json").dumps(
            VALID
            | {
                "entities": [
                    {"type": "team", "name": "The team"},
                    {"type": "driver", "name": "Max Verstappen"},
                ],
                "claims": VALID["claims"]
                + [
                    {
                        "text": "The car is half a second faster.",
                        "claim_type": "fact",
                        "evidence_excerpt": "half a second faster than last year",
                    }
                ],
            }
        )
    )
    entities, claims, dropped_claims, dropped_entities = ground(output, SOURCE)
    assert dropped_claims == 1
    assert dropped_entities == 1
    assert len(claims) == 1
    assert all(e.name != "Max Verstappen" for e in entities)


@pytest.mark.asyncio
async def test_extract_item_uses_canned_valid_output():
    llm = FakeLLM(VALID)
    result = await extract_item(
        llm, publisher="Formula 1", source_type="official",
        title="Team confirms new floor", excerpt="The team has confirmed a revised floor will run in practice.",
    )
    assert result.attempts == 1
    assert result.output.category.value == "technical"
    assert result.dropped_claims == 0
    assert "ARTICLE" in llm.calls[0]
    assert "<<<" in llm.calls[0]


@pytest.mark.asyncio
async def test_extract_item_retries_then_fails_on_bad_output():
    llm = FakeLLM("not json", "still not json")
    with pytest.raises(LLMError, match="not valid JSON"):
        await extract_item(
            llm, publisher="Formula 1", source_type="official",
            title="Team confirms new floor", excerpt="The team has confirmed a revised floor will run in practice.",
        )
    assert len(llm.calls) == 2
