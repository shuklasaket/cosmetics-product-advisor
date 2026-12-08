"""Fresh session-only recommendations, factual comparison and explicit withholding."""

from collections.abc import Mapping
from datetime import UTC, datetime

import streamlit as st

from repositories.catalog import CatalogRepository, CatalogStorageError
from repositories.ranking_audit import RankingAuditError, RankingAuditRepository
from repositories.reviews import ReviewRepository, ReviewStorageError
from schemas.catalog import CatalogEnvelope, FactName
from schemas.explanations import ExplanationManifest
from schemas.ranking_scores import ProductScore, RankingResult, ReviewScoringEvidence
from schemas.requirements import UserRequirements
from schemas.review_analysis import ReviewCandidate
from schemas.search import CatalogFilters
from schemas.settings import Settings
from services.catalog_policy import CatalogPolicyResult, evaluate_catalog
from services.explanations import ExplanationInputError, build_manifest
from services.ingredient_rules import RULE_MANIFEST_PATH
from services.ranking_scores import RankingInputError, rank_products
from services.review_analysis import AnalysisRun
from services.review_summary import summarize_findings
from services.review_validation import cache_key
from services.withheld_products import (
    discovery_product_links,
    matching_product_links,
    verification_product_links,
    withheld_product_links,
)
from ui.catalog_results import _fact_text, _selected_evidence, safe_https_reference
from ui.explanations import (
    cancel_explanation_work,
    clear_explanations,
    explanation_controls,
    render_explanation,
    snapshot_identity,
)
from ui.ingredient_screening import _store
from ui.product_groups import render_product_groups
from ui.search_form import build_search_request


def assessment_time() -> datetime:
    return datetime.now(UTC)


def session_review_evidence(
    settings: Settings, state: Mapping[str, object]
) -> ReviewScoringEvidence | None:
    """Consume current explicit analysis (including its validated cache hits), never dispatch."""
    sample = ReviewRepository(settings.database_path).read()
    if sample is None:
        return None
    candidates: list[ReviewCandidate] = []
    for pid in sorted({r.product_id for r in sample.reviews}):
        records = tuple(r for r in sample.reviews if r.product_id == pid)
        stored = state.get(f"review_run_{pid}")
        identity = cache_key(records, settings.model_dump_json())
        if (
            isinstance(stored, tuple)
            and len(stored) == 2
            and stored[0] == identity
            and isinstance(stored[1], AnalysisRun)
        ):
            candidates.extend(stored[1].candidates)
    return ReviewScoringEvidence(sample=sample, candidates=tuple(candidates))


def _fact(catalog: CatalogEnvelope, pid: str, field: FactName, policy: CatalogPolicyResult) -> str:
    text = _fact_text(field, catalog.resolved_value(pid, field))
    evidence = _selected_evidence(catalog, pid, field)
    fact = next((f for f in policy.facts if f.product_id == pid and f.field_name == field), None)
    sources = {s.source_id: s for s in catalog.sources}
    origins = [
        f"{o.evidence_id} · {sources[o.source_id].attribution} · {o.validation_status} "
        f"{o.verified_at.isoformat()} · {o.source_reference}"
        for o in evidence
    ]
    return (
        text
        + "\n"
        + "\n".join(origins or ["No selected source evidence."])
        + (f"\nFreshness: {fact.freshness if fact else 'unknown'}")
    )


def comparison_fields(
    catalog: CatalogEnvelope,
    result: RankingResult,
    score: ProductScore,
    review: ReviewScoringEvidence | None,
) -> dict[str, str]:
    """One factual presentation contract shared by cards and side-by-side columns."""
    pid = score.product_id
    product = next(p for p in catalog.products if p.product_id == pid)
    policy = evaluate_catalog(catalog, now=result.assessed_at)
    fields = {
        "Product / variant": f"{product.brand} · {product.name} · {product.variant} · {pid}",
        "Pack size": _fact(catalog, pid, "pack_size", policy),
        "India price / date / source": _fact(catalog, pid, "price_paise", policy),
        "Declared skin-type claims / origins": _fact(catalog, pid, "skin_type_claims", policy),
        "Source rating / scale": _fact(catalog, pid, "rating", policy),
        "Source review count": _fact(catalog, pid, "review_count", policy),
    }
    if review is not None:
        summary = summarize_findings(review.sample, pid, review.candidates_for(pid))
        source_total = summary.source_total_count
        fields["Review coverage"] = (
            f"Source total: {source_total if source_total is not None else 'Unknown'}; "
            f"collected: {summary.collected_count}; unique: {summary.unique_count}; "
            f"analyzed: {summary.analyzed_count}; unprocessed: {summary.unprocessed_count}; "
            f"confidence: {summary.confidence}; repetitive: {summary.repetitive}. "
            "Source totals may extend beyond the sample; coverage is not a probability."
        )
        records = {r.review_id: r for r in review.sample.reviews}
        for label, polarity in (("Benefits", "positive"), ("Drawbacks", "negative")):
            fields[label] = (
                "\n".join(
                    f"{a.aspect} ({'Recurring' if a.recurring else 'Single observation'}): "
                    + "; ".join(f"{rid} · {records[rid].source_reference}" for rid in a.review_ids)
                    for a in summary.aspects
                    if a.polarity == polarity
                )
                or "Unknown — no supported finding."
            )
    else:
        fields["Review coverage"] = "Unavailable — analyzed: 0; review evidence score R=0."
        fields["Benefits"] = fields["Drawbacks"] = "Unknown — no validated review analysis."
    fields["Review availability"] = (
        "Unavailable — no validated review analysis; R=0."
        if score.review_details.confidence == "unavailable"
        else "Validated analysis available; coverage and compatible aggregate rating limit R."
    )
    fields["Ingredient status"] = (
        "Eligible within limited checks; no safety or allergy guarantee. "
        f"Rule set: {result.eligibility.rule_set_id} / {result.eligibility.rule_set_version}. "
        "Coverage is limited; complete regulatory compliance is not established.\n"
        + _fact(catalog, pid, "ingredient_completeness", policy)
        + "\n"
        + _fact(catalog, pid, "ingredient_declaration", policy)
    )
    fields["Sponsorship"] = _fact(catalog, pid, "sponsorship", policy)
    for label, value, weight in zip(
        ("Comparative fit S", "Review evidence R", "Ingredient evidence I", "Affordability P"),
        (score.suitability, score.review, score.ingredient, score.affordability),
        result.policy.weights,
        strict=True,
    ):
        fields[label] = f"{value:.2f} / 100 · weight {weight}"
    fields["Total comparative score"] = f"{score.total:.2f} / 100"
    rating_ids = ", ".join(score.review_details.rating_evidence_ids) or "Unavailable"
    fields["Score evidence / policy"] = (
        f"{result.policy.version}; precision {result.policy.precision}; "
        f"C={score.review_details.category_mean}; prior n={result.policy.prior_count}; "
        f"coverage factor={score.review_details.coverage_factor}; "
        f"compatible rating evidence: {rating_ids}; "
        "attribute support: "
        + "; ".join(
            f"{s.attribute} / {s.origin} / {', '.join(s.reference_ids)}" for s in score.support
        )
    )
    return fields


def render_ranking(settings: Settings) -> None:
    cancel_explanation_work(st.session_state)
    request = st.session_state.get("active_search_request")
    if not isinstance(request, UserRequirements):
        clear_explanations(st.session_state)
        return
    if st.session_state.get("catalog_search_error"):
        clear_explanations(st.session_state)
        return
    try:
        current = build_search_request(
            category_label=st.session_state["search_category"],
            skin_type_label=st.session_state["search_skin_type"],
            budget=st.session_state["search_budget"],
            exclusions=st.session_state["search_exclusions"],
            texture=st.session_state["search_texture"],
            finish=st.session_state["search_finish"],
        )
    except ValueError:
        current = None
    if current != request:
        clear_explanations(st.session_state)
        st.info("Inputs changed. Select Find products to update your shortlist.")
        return
    try:
        repository = CatalogRepository(settings.database_path)
        catalog = repository.read()
        discovery = repository.search(
            CatalogFilters(
                category=request.category,
                country=request.country,
                currency=request.currency,
                budget_paise=request.budget_paise,
            )
        )
        outcome = _store().refresh(RULE_MANIFEST_PATH)
        if outcome.rules is None:
            clear_explanations(st.session_state)
            st.warning(outcome.message)
            return
        if outcome.message:
            st.warning(outcome.message)
        try:
            review = session_review_evidence(
                settings,
                {
                    key: st.session_state[key]
                    for key in st.session_state
                    if isinstance(key, str) and key.startswith("review_run_")
                },
            )
        except (ReviewStorageError, ValueError):
            review = None
        now = assessment_time()
        try:
            result = rank_products(request, catalog, outcome.rules, now=now, review_evidence=review)
        except RankingInputError:
            if review is None:
                raise
            review = None
            st.info("Review findings unavailable or invalid. Showing current factual results.")
            result = rank_products(request, catalog, outcome.rules, now=now)
        RankingAuditRepository(settings.database_path).save(result.audit_artifact())
    except (CatalogStorageError, RankingInputError, RankingAuditError):
        clear_explanations(st.session_state)
        st.error(
            "Ranking unavailable. Check database migration, evidence and recovery, then try again. "
            "No previous recommendation is reused."
        )
        return
    if not result.shortlist:
        st.info("No eligible products. Edit the inputs above and select Find products again.")
    elif len(result.shortlist) < 3:
        st.info(f"Only {len(result.shortlist)} eligible products; constraints were kept.")
    st.caption(f"Assessed at {result.assessed_at.isoformat()} · {result.policy.version}")
    matching = matching_product_links(
        catalog, tuple(score.product_id for score in result.shortlist)
    )
    render_product_groups(
        matching,
        withheld_product_links(catalog, result.eligibility.excluded),
        verification_product_links(catalog, result.eligibility.verification_required),
        discovery=discovery_product_links(discovery),
        ranked=tuple(
            (product, score.total)
            for product, score in zip(matching, result.shortlist, strict=True)
        ),
    )
    st.subheader("Ranked shortlist")
    st.caption(
        "Scores describe comparative fit, review evidence, ingredient evidence and affordability. "
        "They do not measure effectiveness, safety probability or pack-normalized value. "
        "Proposed policy: uncalibrated; product/data release review required."
    )
    rules = outcome.rules
    explanation = None
    try:
        manifest = build_manifest(request, catalog, rules, result, now=now, review_evidence=review)

        def identity_for(current_manifest: ExplanationManifest) -> str:
            return snapshot_identity(
                request.model_dump_json(),
                catalog.model_dump_json(),
                rules.model_dump_json(),
                review.model_dump_json() if review else "",
                settings.model_dump_json(),
                current_manifest.model_dump_json(exclude={"assessed_at"}),
            )

        identity = identity_for(manifest)

        def still_current() -> bool:
            try:
                latest_catalog = CatalogRepository(settings.database_path).read()
                latest_rules = _store().refresh(RULE_MANIFEST_PATH).rules
                latest_review = session_review_evidence(
                    settings,
                    {k: st.session_state[k] for k in st.session_state if isinstance(k, str)},
                )
                check_time = assessment_time()
                try:
                    latest_ranking = rank_products(
                        request,
                        latest_catalog,
                        rules,
                        now=check_time,
                        review_evidence=latest_review,
                    )
                except RankingInputError:
                    latest_review = None
                    latest_ranking = rank_products(request, latest_catalog, rules, now=check_time)
                if (
                    latest_catalog != catalog
                    or latest_rules != rules
                    or latest_review != review
                    or Settings() != settings
                    or st.session_state.get("active_search_request") != request
                ):
                    return False
                latest = build_manifest(
                    request,
                    catalog,
                    rules,
                    latest_ranking,
                    now=check_time,
                    review_evidence=review,
                )
                return identity_for(latest) == identity
            except (CatalogStorageError, ReviewStorageError, ValueError):
                return False

        explanation = explanation_controls(
            manifest, identity, settings, still_current=still_current
        )
    except ExplanationInputError:
        clear_explanations(st.session_state)
        st.info("Explanation evidence unavailable. Current factual recommendations remain below.")
    comparison: dict[str, list[str]] = {}
    for index, score in enumerate(result.shortlist, 1):
        fields = comparison_fields(catalog, result, score, review)
        comparison.setdefault("Field", list(fields))
        comparison[f"{index}. {score.product_id}"] = list(fields.values())
        with st.container(border=True):
            st.caption(f"Recommendation {index}")
            for label, value in fields.items():
                st.caption(label)
                st.text(value)
            if explanation is not None:
                render_explanation(explanation, score.product_id)
            references = sorted(
                {
                    o.source_reference
                    for o in catalog.observations
                    if o.product_id == score.product_id
                }
                | (
                    {
                        r.source_reference
                        for r in review.sample.reviews
                        if r.product_id == score.product_id
                    }
                    if review
                    else set()
                )
            )
            for ref_index, reference in enumerate(references):
                safe = safe_https_reference(reference)
                if safe:
                    st.link_button(
                        "Open shortlist evidence", safe, key=f"rank_source_{index}_{ref_index}"
                    )
    if comparison:
        st.markdown("### Side-by-side comparison")
        st.dataframe(
            comparison, hide_index=True, alt="Ranked products with facts, origins and scores"
        )
