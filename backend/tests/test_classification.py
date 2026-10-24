"""Reporting labels come from the source and the wording, never from model uncertainty."""

from app.db.enums import ReportLabel, SourceType, StoryCategory
from app.services.classification import classify_label, item_importance, rule_category


def test_rumour_needs_unconfirmed_language_in_the_item():
    rumoured = classify_label(
        source_type=SourceType.EDITORIAL.value,
        title="Hamilton rumoured to join Ferrari for 2027",
        excerpt="Paddock sources discuss a possible move.",
    )
    assert rumoured.label == ReportLabel.RUMOUR

    denial = classify_label(
        source_type=SourceType.EDITORIAL.value,
        title="Hamilton denies rumours of a Ferrari move",
        excerpt="The driver said the reports were not true.",
    )
    assert denial.label == ReportLabel.CONFIRMED


def test_model_uncertainty_alone_is_not_a_rumour():
    decision = classify_label(
        source_type=SourceType.EDITORIAL.value,
        title="Ferrari introduces a new floor in Bahrain",
        excerpt="The team ran a revised floor in practice.",
        model_reporting="unconfirmed_report",
    )
    assert decision.label == ReportLabel.CONFIRMED


def test_model_unconfirmed_plus_excerpt_language_is_a_rumour():
    decision = classify_label(
        source_type=SourceType.EDITORIAL.value,
        title="Ferrari introduces a new floor in Bahrain",
        excerpt="The team is rumoured to have a revised floor ready.",
        model_reporting="unconfirmed_report",
    )
    assert decision.label == ReportLabel.RUMOUR


def test_official_requires_an_official_publisher():
    editorial = classify_label(
        source_type=SourceType.EDITORIAL.value,
        title="FIA announces new technical directive",
        excerpt="The governing body published the document.",
    )
    assert editorial.label == ReportLabel.CONFIRMED

    fia = classify_label(
        source_type=SourceType.FIA.value,
        title="Technical directive TD012 issued",
        excerpt="The directive takes effect immediately.",
    )
    assert fia.label == ReportLabel.OFFICIAL


def test_analysis_from_headline_or_question():
    preview = classify_label(
        source_type=SourceType.OFFICIAL.value,
        title="Preview: what to expect in Sprintville",
        excerpt="A look at the weekend ahead.",
    )
    assert preview.label == ReportLabel.ANALYSIS

    question = classify_label(
        source_type=SourceType.EDITORIAL.value,
        title="Can McLaren keep the lead?",
        excerpt="The championship fight is close.",
    )
    assert question.label == ReportLabel.ANALYSIS


def test_rule_category_prefers_title_then_body():
    assert rule_category("Team confirms new floor", "Will run on Friday.", has_team_or_driver=True) == StoryCategory.TECHNICAL
    assert rule_category("Stewards issue decision", None, has_team_or_driver=False) == StoryCategory.FIA_REGULATION
    assert rule_category("Driver signs a new deal", None, has_team_or_driver=True) == StoryCategory.TEAM_DRIVER
    assert rule_category("A photo gallery from the paddock", None, has_team_or_driver=False) == StoryCategory.OTHER


def test_rumour_importance_is_capped():
    assert item_importance(ReportLabel.RUMOUR, StoryCategory.TECHNICAL, 5) <= 3
    assert item_importance(ReportLabel.OFFICIAL, StoryCategory.FIA_REGULATION, None) == 3
    assert item_importance(ReportLabel.CONFIRMED, StoryCategory.OTHER, 5) <= 2
