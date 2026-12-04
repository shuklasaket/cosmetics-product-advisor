"""US-087 synthetic shopper turns; no real user information."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from schemas.intake import IntakeCandidate, IntakeDraft, IntakeSession
from schemas.requirements import UserRequirements
from services.intake import QUESTIONS, apply_candidate, reset_session


def test_ac1_partial_then_budget_matches_form_contract():
    first = apply_candidate(
        "I need sunscreen for oily skin.",
        IntakeCandidate(category="sunscreen", skin_type="oily"),
    )
    assert first.status == "awaiting_input"
    assert first.questions == ("budget_inr",)
    assert (first.country, first.currency) == ("India", "INR")
    second = apply_candidate("800.25", IntakeCandidate(budget_inr="800.25"), session=first.session)
    assert second.status == "ready"
    assert second.requirements.budget_paise == 80025
    assert second.requirements.category == "sunscreen"
    assert second.requirements.skin_type == "oily"
    assert second.session.request_version == 2
    assert first.session.request_version == 1
    assert first.session.draft.budget_inr is None


def test_ac2_cheaper_requires_explicit_new_maximum():
    first = apply_candidate(
        "sunscreen oily 800 avoid fragrance matte",
        IntakeCandidate(
            category="sunscreen",
            skin_type="oily",
            budget_inr="800",
            exclusions=("fragrance",),
            finish="matte",
        ),
    )
    second = apply_candidate("Show cheaper options", IntakeCandidate(), session=first.session)
    assert second.status == "awaiting_input" and second.questions == ("budget_inr",)
    assert second.session.draft.exclusions == ("fragrance",)
    third = apply_candidate("600", IntakeCandidate(budget_inr="600"), session=second.session)
    assert third.requirements.budget_inr == Decimal("600")
    assert third.requirements.preferences.finish == "matte"
    assert third.session.request_version == 3
    assert IntakeSession().request_version == 0


def complete():
    return apply_candidate(
        "sunscreen oily 800 avoid fragrance matte",
        IntakeCandidate(
            category="sunscreen",
            skin_type="oily",
            budget_inr="800",
            exclusions=("fragrance",),
            finish="matte",
        ),
    )


@pytest.mark.parametrize(
    "quote,text",
    [("1", "-1"), ("1", "+1"), ("800", "800.123"), ("800", "1800"), ("800", "800,000")],
)
def test_ac1_never_accept_subnumber_or_remove_sign(quote, text):
    result = apply_candidate(text, IntakeCandidate(budget_inr=quote), session=complete().session)
    assert result.status == "invalid_output" and result.requirements is None


@pytest.mark.parametrize(
    "field,quote,text",
    [
        ("category", "sunscreen", "not sunscreen"),
        ("skin_type", "oily", "not oily"),
    ],
)
def test_ac1_never_treat_negated_choices_as_corrections(field, quote, text):
    result = apply_candidate(text, IntakeCandidate(**{field: quote}), session=complete().session)
    assert result.status == "invalid_output" and result.requirements is None


def test_ac1_model_cannot_silently_drop_an_exclusion():
    result = apply_candidate("avoid harsh chemicals", IntakeCandidate(), session=complete().session)
    assert result.status == "awaiting_input" and result.questions == ("exclusions",)
    assert result.requirements is None


def test_ac1_vague_exclusions_cannot_become_exact_ingredients():
    result = apply_candidate(
        "avoid harsh chemicals",
        IntakeCandidate(exclusions=("harsh chemicals",)),
        session=complete().session,
    )
    assert result.status == "awaiting_input" and result.questions == ("exclusions",)


def test_ac2_uninterpreted_turn_does_not_republish_old_requirements():
    result = apply_candidate("make budget 500", IntakeCandidate(), session=complete().session)
    assert result.status == "invalid_output" and result.requirements is None


@pytest.mark.parametrize("budget", ["0", "0.00", "600.25", "₹800", "INR 800", "800 rupees"])
def test_ac1_exact_budget_and_optional_preferences(budget):
    result = apply_candidate(
        f"moisturizer sensitive {budget}",
        IntakeCandidate(category="moisturizer", skin_type="sensitive", budget_inr=budget),
    )
    assert result.status == "ready" and not result.questions
    expected = Decimal("600.25") if budget == "600.25" else Decimal(0 if budget[0] == "0" else 800)
    assert result.requirements == UserRequirements(
        category="moisturiser", skin_type="sensitive", budget_inr=expected
    )
    assert result.requirements.preferences is None


@pytest.mark.parametrize(
    "field,value",
    [
        ("category", "serum"),
        ("skin_type", "acne"),
        ("country", "USA"),
        ("currency", "USD"),
        ("budget_inr", "-1"),
        ("budget_inr", "NaN"),
        ("budget_inr", "Infinity"),
        ("budget_inr", "800.001"),
        ("budget_inr", "500 to 800"),
        ("budget_inr", "1e3"),
        ("category", "invented"),
    ],
)
def test_ac1_unsupported_values_never_ready_and_preserve_draft(field, value):
    previous = complete()
    result = apply_candidate(value, IntakeCandidate(**{field: value}), session=previous.session)
    assert result.status == "invalid_output" and result.requirements is None
    assert result.session.draft == previous.session.draft
    assert result.session.request_version == previous.session.request_version + 1


def test_ac1_model_values_must_be_grounded_in_current_turn():
    result = apply_candidate("hello", IntakeCandidate(budget_inr="800"), session=complete().session)
    assert result.status == "invalid_output"
    assert result.requirements is None
    assert "800" not in repr(result)


def test_ac1_only_missing_required_or_ambiguous_questions():
    result = apply_candidate("hello", IntakeCandidate())
    assert result.questions == ("category", "skin_type", "budget_inr")
    assert all(q in QUESTIONS for q in result.questions)
    assert all("finish" not in q and "texture" not in q for q in result.questions)
    result = apply_candidate(
        "avoid irritants",
        IntakeCandidate(ambiguous_exclusions="irritants"),
        session=complete().session,
    )
    assert result.questions == ("exclusions",)
    result = apply_candidate(
        "fragrance", IntakeCandidate(exclusions=("fragrance",)), session=result.session
    )
    assert result.status == "ready" and result.requirements.exclusions == ("fragrance",)


def test_ac2_corrections_add_replace_and_explicit_clear_exclusions():
    first = complete()
    second = apply_candidate(
        "dry 600 avoid alcohol smooth",
        IntakeCandidate(
            skin_type="dry", budget_inr="600", exclusions=("alcohol",), texture="smooth"
        ),
        session=first.session,
    )
    assert second.requirements.skin_type == "dry"
    assert second.requirements.exclusions == ("fragrance", "alcohol")
    assert second.requirements.preferences.finish == "matte"
    replaced = apply_candidate(
        "replace exclusions with parfum",
        IntakeCandidate(replace_exclusions="replace exclusions", exclusions=("parfum",)),
        session=second.session,
    )
    assert replaced.requirements.exclusions == ("parfum",)
    cleared = apply_candidate(
        "clear exclusions",
        IntakeCandidate(clear_exclusions="clear exclusions"),
        session=replaced.session,
    )
    assert cleared.requirements.exclusions == ()
    cheaper = apply_candidate(
        "cheaper up to 400", IntakeCandidate(budget_inr="400"), session=cleared.session
    )
    assert cheaper.requirements.budget_inr == 400
    reset = reset_session(cheaper.session)
    assert reset.request_version == cheaper.session.request_version + 1
    assert reset.draft == IntakeDraft()
    assert "fragrance" not in reset.model_dump_json()
    assert first.requirements.skin_type == "oily"


@pytest.mark.parametrize(
    "candidate,text",
    [
        (IntakeCandidate(clear_exclusions="fragrance"), "fragrance"),
        (IntakeCandidate(exclusions=()), "hello"),
        (
            IntakeCandidate(replace_exclusions="fragrance", exclusions=("alcohol",)),
            "fragrance alcohol",
        ),
        (IntakeCandidate(replace_exclusions="replace exclusions"), "replace exclusions"),
        (
            IntakeCandidate(clear_exclusions="clear exclusions", exclusions=("alcohol",)),
            "clear exclusions alcohol",
        ),
    ],
)
def test_ac2_no_unapproved_or_ambiguous_exclusion_removal(candidate, text):
    first = complete()
    result = apply_candidate(text, candidate, session=first.session)
    assert result.status == "invalid_output" and result.requirements is None
    assert result.session.draft == first.session.draft


def test_ac3_validate_constructed_handoffs_and_bound_private_text():
    with pytest.raises(ValidationError):
        apply_candidate(
            "hello", IntakeCandidate(), session=IntakeSession.model_construct(request_version=-1)
        )
    with pytest.raises(ValidationError):
        apply_candidate(
            "hello",
            IntakeCandidate(),
            session=IntakeSession(draft=IntakeDraft.model_construct(budget_inr=Decimal("-1"))),
        )
    result = apply_candidate("hello", IntakeCandidate.model_construct(category="invented"))
    assert result.status == "invalid_output"
    for text in ("", " " * 10, "₹" * 1000):
        assert apply_candidate(text, IntakeCandidate()).status == "input_limit"
    assert "fragrance" not in repr(complete())
    assert "matte" not in repr(complete().session)


@pytest.mark.parametrize(
    "text,quote",
    [
        ("sunscreen oily SPF 50 under ₹800", "50"),
        ("budget 600 to 800", "800"),
        ("budget -₹800", "₹800"),
        ("budget INR -800", "800"),
    ],
)
def test_ac1_budget_must_not_strip_currency_sign_or_choose_spf_or_range(text, quote):
    result = apply_candidate(text, IntakeCandidate(budget_inr=quote), session=complete().session)
    assert result.status == "invalid_output" and result.requirements is None


def test_ac2_conflicting_clear_and_replace_never_ready():
    result = apply_candidate(
        "clear exclusions then replace exclusions",
        IntakeCandidate(
            clear_exclusions="clear exclusions", replace_exclusions="replace exclusions"
        ),
        session=complete().session,
    )
    assert result.status == "invalid_output" and result.requirements is None


def test_ac3_output_handoff_cannot_claim_ready_without_matching_requirements():
    from schemas.intake import IntakeResult

    with pytest.raises(ValidationError):
        IntakeResult(session=IntakeSession(), status="ready")
    previous = complete()
    with pytest.raises(ValidationError):
        IntakeResult(
            session=reset_session(previous.session),
            status="ready",
            requirements=previous.requirements,
        )
    with pytest.raises(ValidationError):
        IntakeResult(session=previous.session, status="awaiting_input", questions=("budget_inr",))


def test_ac1_ambiguous_terms_never_enter_the_exact_exclusion_list():
    first = apply_candidate(
        "avoid harsh chemicals",
        IntakeCandidate(exclusions=("harsh chemicals",)),
        session=complete().session,
    )
    second = apply_candidate(
        "Exclude alcohol", IntakeCandidate(exclusions=("alcohol",)), session=first.session
    )
    assert second.status == "ready" and second.requirements.exclusions == ("fragrance", "alcohol")


def test_ac3_invalid_unicode_turn_is_sanitized():
    result = apply_candidate("\ud800PRIVATE", IntakeCandidate())
    assert result.status == "input_limit" and result.requirements is None


@pytest.mark.parametrize("text", ["budget - INR 800", "budget - ₹800", "budget minus 800"])
def test_ac1_spaced_or_word_negative_sign_cannot_be_removed(text):
    result = apply_candidate(text, IntakeCandidate(budget_inr="800"), session=complete().session)
    assert result.status == "invalid_output" and result.requirements is None
