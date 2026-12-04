"""Tool-free intake: Python validates quoted candidates and owns all questions."""

import re
from typing import cast

from pydantic import ValidationError

from schemas.common import Category, SkinType
from schemas.intake import (
    IntakeCandidate,
    IntakeDraft,
    IntakeResult,
    IntakeSession,
    Question,
)
from schemas.requirements import Preferences, UserRequirements

QUESTIONS: dict[Question, str] = {
    "category": "Which category: sunscreen or moisturiser?",
    "skin_type": "Which skin type: oily, dry, combination, normal or sensitive?",
    "budget_inr": "What is your maximum budget in INR? Zero is allowed.",
    "exclusions": "Which exact ingredients should be excluded?",
}
MAX_TURN_BYTES = 2048
CHEAPER = re.compile(r"\b(?:cheaper|lower (?:my |the )?(?:budget|maximum|price))\b", re.I)
EXCLUSION_INTENT = re.compile(
    r"\b(?:avoid|exclude|exclusions|allergic to|allergy to|without|free of)\b", re.I
)
VAGUE_EXCLUSION = re.compile(
    r"^(?:(?:harsh|harmful|unsafe|bad) )?(?:chemicals|ingredients|irritants|allergens)$", re.I
)
BUDGET = re.compile(
    r"(?:₹\s*|INR\s*|Rs\.?\s*)?([0-9]+(?:\.[0-9]{1,2})?)(?:\s*(?:INR|rupees|Rs\.?))?",
    re.I,
)


def valid_turn(text: str) -> bool:
    if not isinstance(text, str) or not text.strip():
        return False
    try:
        return len(text.encode()) <= MAX_TURN_BYTES
    except UnicodeError:
        return False


def next_session(session: IntakeSession) -> IntakeSession:
    """Reserve a new version before starting work; never mutate the prior snapshot."""
    trusted = IntakeSession.model_validate_json(session.model_dump_json())
    return IntakeSession(request_version=trusted.request_version + 1, draft=trusted.draft)


def reset_session(session: IntakeSession) -> IntakeSession:
    """Clear sensitive data while retaining monotonic invalidation of pending work."""
    return IntakeSession(request_version=next_session(session).request_version)


def _quote(text: str, quote: str) -> None:
    # Whole-token boundaries prevent "800" from grounding against "1800".
    pattern = r"(?<!\w)" + re.escape(quote) + r"(?!\w)"
    if not re.search(pattern, text):
        raise ValueError("Candidate is not supported by the current turn.")


def _merge(text: str, candidate: IntakeCandidate, draft: IntakeDraft) -> IntakeDraft:
    for field, value in candidate.model_dump(exclude_none=True).items():
        for quote in value if field == "exclusions" else (value,):
            _quote(text, quote)
    for quote in (candidate.category, candidate.skin_type):
        if quote is not None:
            occurrences = tuple(re.finditer(r"(?<!\w)" + re.escape(quote) + r"(?!\w)", text))
            if not any(
                not re.search(r"\b(?:not|no|never)\s+$", text[: m.start()], re.I)
                for m in occurrences
            ):
                raise ValueError("Negated choices cannot become requirements.")
    values = draft.model_dump()
    if candidate.category is not None:
        categories: dict[str, Category] = {
            "sunscreen": "sunscreen",
            "sun screen": "sunscreen",
            "moisturiser": "moisturiser",
            "moisturizer": "moisturiser",
        }
        values["category"] = categories[candidate.category.casefold()]
    if candidate.skin_type is not None:
        skin = re.sub(r"\s+skin$", "", candidate.skin_type.casefold())
        if skin not in {"oily", "dry", "combination", "normal", "sensitive"}:
            raise ValueError("Unsupported skin type.")
        values["skin_type"] = cast(SkinType, skin)
    if candidate.country is not None and candidate.country.casefold() != "india":
        raise ValueError("Unsupported country.")
    if candidate.currency is not None and candidate.currency.casefold() not in {
        "inr",
        "₹",
        "rs",
        "rs.",
        "rupees",
    }:
        raise ValueError("Unsupported currency.")
    if CHEAPER.search(text):
        values["budget_inr"] = None
    if candidate.budget_inr is not None:
        if not re.search(
            r"(?<![\w.+,\-])" + re.escape(candidate.budget_inr) + r"(?!\w|\.[0-9]|,[0-9])", text
        ):
            raise ValueError("Quote must include the complete budget and sign.")
        for occurrence in re.finditer(re.escape(candidate.budget_inr), text):
            before, after = text[: occurrence.start()], text[occurrence.end() :]
            if re.search(r"(?:[+\-−]|\bminus)\s*(?:(?:INR|Rs\.?|₹)\s*)?$", before, re.I):
                raise ValueError("Quote cannot remove a budget sign or currency prefix.")
            if re.search(r"\b(?:spf|pa)\s*$|[0-9]\s*(?:to|[-–])\s*$", before, re.I) or re.match(
                r"\s*(?:to|[-–])\s*[0-9]", after, re.I
            ):
                raise ValueError("A rating or ambiguous range is not a budget maximum.")
        match = BUDGET.fullmatch(candidate.budget_inr.strip())
        if not match:
            raise ValueError("Unsupported budget.")
        # Validation is the form's exact decimal/paise validator, not model arithmetic.
        values["budget_inr"] = UserRequirements.validate_budget(match[1])
    if candidate.clear_exclusions is not None:
        if not re.fullmatch(
            r"(?:clear|remove) (?:my |all )?exclusions", candidate.clear_exclusions, re.I
        ):
            raise ValueError("Exclusion clearing needs an explicit instruction.")
        if (
            candidate.exclusions is not None
            or candidate.ambiguous_exclusions is not None
            or candidate.replace_exclusions is not None
        ):
            raise ValueError("Conflicting exclusions.")
        values["exclusions"] = ()
        values["ambiguous_exclusions"] = False
    elif candidate.exclusions is not None:
        if not candidate.exclusions or candidate.ambiguous_exclusions is not None:
            raise ValueError("Unresolved exclusions.")
        exact = tuple(term for term in candidate.exclusions if not VAGUE_EXCLUSION.fullmatch(term))
        previous = draft.exclusions
        if candidate.replace_exclusions is not None:
            if not re.fullmatch(
                r"replace (?:my |all )?exclusions", candidate.replace_exclusions, re.I
            ):
                raise ValueError("Exclusion replacement needs an explicit instruction.")
            if exact and len(exact) == len(candidate.exclusions):
                previous = ()
        values["exclusions"] = tuple(dict.fromkeys((*previous, *exact)))
        values["ambiguous_exclusions"] = False
    elif candidate.replace_exclusions is not None:
        raise ValueError("Replacement exclusions are missing.")
    if (
        candidate.ambiguous_exclusions is not None
        or any(VAGUE_EXCLUSION.fullmatch(term) for term in candidate.exclusions or ())
        or EXCLUSION_INTENT.search(text)
        and candidate.exclusions is None
        and candidate.clear_exclusions is None
    ):
        values["ambiguous_exclusions"] = True
    if candidate.texture is not None or candidate.finish is not None:
        preferences = draft.preferences or Preferences()
        values["preferences"] = Preferences(
            texture=candidate.texture if candidate.texture is not None else preferences.texture,
            finish=candidate.finish if candidate.finish is not None else preferences.finish,
        )
    return IntakeDraft.model_validate(values)


def apply_candidate(
    text: str, candidate: IntakeCandidate, *, session: IntakeSession | None = None
) -> IntakeResult:
    """Advance exactly one turn; any invalid handoff denies ready publication."""
    advanced = next_session(session if session is not None else IntakeSession())
    if not valid_turn(text):
        return IntakeResult(session=advanced, status="input_limit")
    try:
        trusted = IntakeCandidate.model_validate_json(candidate.model_dump_json())
        draft = _merge(text, trusted, advanced.draft)
    except (ValidationError, ValueError, KeyError, TypeError):
        return IntakeResult(session=advanced, status="invalid_output")
    current = IntakeSession(request_version=advanced.request_version, draft=draft)
    questions: list[Question] = []
    for field in ("category", "skin_type", "budget_inr"):
        if getattr(draft, field) is None:
            questions.append(field)
    if draft.ambiguous_exclusions:
        questions.append("exclusions")
    if questions:
        return IntakeResult(session=current, status="awaiting_input", questions=tuple(questions))
    if not trusted.model_dump(exclude_none=True):
        return IntakeResult(session=advanced, status="invalid_output")
    try:
        requirements = UserRequirements.model_validate(
            draft.model_dump(exclude={"ambiguous_exclusions"})
        )
    except ValidationError:
        return IntakeResult(session=advanced, status="invalid_output")
    return IntakeResult(session=current, status="ready", requirements=requirements)
