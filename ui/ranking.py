"""Fresh session-only recommendations, factual comparison and explicit withholding."""

from collections.abc import Mapping
from datetime import UTC, datetime

import streamlit as st

from repositories.catalog import CatalogRepository, CatalogStorageError
from repositories.model_usage import ModelUsageRepository
from repositories.ranking_audit import RankingAuditError, RankingAuditRepository
from repositories.review_cache import ReviewCacheRepository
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
from services.review_analysis import AnalysisRun, OllamaAdapter, ReviewAnalysisService
from services.review_summary import summarize_findings
from services.review_validation import cache_key
from services.withheld_products import (
    discovery_product_links,
    ranked_product_links,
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
from ui.review_coverage import render_shortlist_analysis
from ui.search_form import build_search_request
from ui.styling import recommendation_details, recommendation_field, recommendation_label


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
    missing: list[str] = []
    adapter = OllamaAdapter(settings)
    cache = ReviewCacheRepository(settings.database_path)
    bound_session = any(
        isinstance(stored, tuple)
        and len(stored) == 2
        and isinstance(stored[1], AnalysisRun)
        and stored[1].model_digest
        for stored in state.values()
    )
    digest = (
        adapter.model_digest()
        if settings.ollama_model and (cache.has_entries() or bound_session)
        else None
    )
    for pid in sorted({r.product_id for r in sample.reviews}):
        records = tuple(r for r in sample.reviews if r.product_id == pid)
        stored = state.get(f"review_run_{pid}")
        identity = cache_key(records, settings.model_dump_json())
        if (
            isinstance(stored, tuple)
            and len(stored) == 2
            and stored[0] == identity
            and isinstance(stored[1], AnalysisRun)
            and (
                not settings.ollama_model
                or stored[1].model_digest is None
                or digest is not None
                and stored[1].model_digest == digest
            )
        ):
            candidates.extend(stored[1].candidates)
        else:
            missing.append(pid)
    if missing and settings.ollama_model:
        # One bounded local metadata lookup; no inference is dispatched during rendering.
        service = ReviewAnalysisService(
            adapter,
            ModelUsageRepository(settings.database_path),
            cache=cache,
        )
        for pid in missing:
            candidates.extend(service.cached(sample, pid, digest=digest).candidates)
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


def audit_fields(
    catalog: CatalogEnvelope,
    result: RankingResult,
    score: ProductScore,
    review: ReviewScoringEvidence | None,
) -> dict[str, str]:
    """Full provenance and policy details, available only in the collapsed audit."""
    pid = score.product_id
    basis_label = {
        "source_aggregate": "Source-wide rating with analyzed coverage",
        "sample_ratings": "Collected customer star ratings",
        "validated_sentiment": "Supported customer review sentiment",
        "unavailable": "Unavailable",
    }[score.review_details.basis]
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
        "No imported customer reviews; customer findings unavailable."
        if not score.review_details.unique_count
        else f"{score.review_details.unique_count} unique customer reviews collected; "
        f"{score.review_details.analyzed_count} analyzed. "
        f"Ranking evidence: {basis_label}."
    )
    details = score.review_details
    fields["Sample customer rating"] = (
        f"{details.sample_rating_mean:.2f} / 5 from "
        f"{details.sample_rating_count} unique sample reviews. "
        "Collected sample only; this is not the source-wide rating or count."
        if details.sample_rating_mean is not None
        else "Unknown — no compatible sample star ratings."
    )
    fields["Review ranking basis"] = (
        f"{basis_label}; coverage factor {details.coverage_factor}; "
        "small convenience samples are limited evidence, not customer consensus."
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
        f"C={score.review_details.category_mean}; aggregate prior n={result.policy.prior_count}; "
        f"sample prior n={result.policy.sample_prior_count}; "
        f"coverage factor={score.review_details.coverage_factor}; "
        f"compatible rating evidence: {rating_ids}; "
        "attribute support: "
        + "; ".join(
            f"{s.attribute} / {s.origin} / {', '.join(s.reference_ids)}" for s in score.support
        )
    )
    return fields


def comparison_fields(
    catalog: CatalogEnvelope,
    result: RankingResult,
    score: ProductScore,
    review: ReviewScoringEvidence | None,
) -> dict[str, str]:
    """Shopper-facing summaries; provenance and policy records stay in the audit."""
    pid = score.product_id
    product = next(p for p in catalog.products if p.product_id == pid)

    def fact(field: FactName) -> str:
        value = catalog.resolved_value(pid, field)
        if value is None or value == () or isinstance(value, str) and not value.strip():
            return "Not Available"
        return _fact_text(field, value)

    price_sources = _selected_evidence(catalog, pid, "price_paise")
    sources = {source.source_id: source for source in catalog.sources}
    price_context = "; ".join(
        dict.fromkeys(
            f"{sources[item.source_id].attribution}, checked {item.verified_at.date()}"
            for item in price_sources
        )
    )
    details = score.review_details
    coverage = (
        f"{details.unique_count} unique customer reviews collected; "
        f"analyzed: {details.analyzed_count}."
        if details.unique_count
        else "No customer reviews collected."
    )
    if details.sample_rating_mean is not None:
        coverage += (
            f" Sample rating: {details.sample_rating_mean:.2f} / 5 from "
            f"{details.sample_rating_count} reviews (collected sample only)."
        )
    summary = summarize_findings(review.sample, pid, review.candidates_for(pid)) if review else None
    if summary is not None:
        coverage += (
            f" {summary.collected_count} records collected; "
            f"coverage confidence: {summary.confidence}."
        )
    findings = []
    for label, polarity in (("Benefits", "positive"), ("Drawbacks", "negative")):
        observations = []
        if summary is not None:
            observations = [
                f"{aspect.aspect} ({'Recurring' if aspect.recurring else 'Single observation'})"
                for aspect in summary.aspects
                if aspect.polarity == polarity
            ]
        findings.append(f"{label}: " + ("; ".join(observations) or "Not Available"))
    coverage += " Sample evidence is not customer consensus."
    source_rating = (
        "Source-wide customer rating: "
        + fact("rating")
        + "; source review count: "
        + fact("review_count")
    )
    declaration = fact("ingredient_completeness")
    return {
        "Product / variant": f"{product.brand} · {product.name} · {product.variant}",
        "Price / pack": f"{fact('price_paise')} · {fact('pack_size')}"
        + (f" · {price_context}" if price_context else ""),
        "Declared skin-type claims": fact("skin_type_claims") + " (source claim)",
        "Source rating": source_rating,
        "Review coverage": coverage,
        "Customer observations": "\n".join(findings),
        "Ingredient status": f"Eligible within limited checks; declaration: {declaration.lower()}.",
        "Sponsorship": fact("sponsorship"),
        "Total comparative score": f"{score.total:.2f} / 100",
        "Score breakdown": (
            f"Comparative fit {score.suitability:.2f}; Review evidence {score.review:.2f}; "
            f"Ingredient evidence {score.ingredient:.2f}; Affordability {score.affordability:.2f} "
            "(each out of 100)"
        ),
    }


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
            has_reviews=st.session_state.get("search_has_reviews", False),
            minimum_reviews=st.session_state.get("search_minimum_reviews", 5),
            review_basis="analyzed"
            if st.session_state.get("search_review_basis") == "Analyzed reviews"
            else "collected",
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
        st.info(
            "No eligible products meet the selected review coverage and other requirements. "
            "Edit the inputs above and select Find products again."
            if request.review_filter
            else "No eligible products. Edit the inputs above and select Find products again."
        )
    elif len(result.shortlist) < 5:
        st.info(f"Only {len(result.shortlist)} eligible products; constraints were kept.")
    st.caption(f"Assessed at {result.assessed_at.isoformat()} · {result.policy.version}")
    if result.selection_mode == "customer_reviews_fallback":
        st.info(
            "The initial top five had no customer reviews. Showing the best customer-review "
            "evidence among eligible products first; "
            "your budget and ingredient constraints are unchanged. "
            "Review quality is considered before comparative fit in this fallback."
        )
    elif result.shortlist and not any(s.review_details.unique_count for s in result.shortlist):
        st.info(
            "No eligible product has imported customer reviews. "
            "These results use factual fit only. "
            "Import approved exact-variant reviews or enable Has customer reviews "
            "to require coverage."
        )
    if result.review_filtered_count:
        st.caption(
            f"{result.review_filtered_count} eligible products "
            "did not meet the selected review minimum."
        )
    render_shortlist_analysis(settings, request, catalog, result, review)
    ranked_links = ranked_product_links(
        catalog, tuple(score.product_id for score in result.shortlist)
    )
    render_product_groups(
        withheld_product_links(catalog, result.eligibility.excluded),
        verification_product_links(catalog, result.eligibility.verification_required),
        discovery=discovery_product_links(discovery),
        ranked=tuple(
            (product, score.total)
            for product, score in zip(ranked_links, result.shortlist, strict=True)
        ),
        customer_review_fallback=result.selection_mode == "customer_reviews_fallback",
    )
    shortlist_fields = [
        (score, comparison_fields(catalog, result, score, review)) for score in result.shortlist
    ]
    if shortlist_fields:
        # Keep detailed inputs for the claim renderer; group feedback only for display.
        comparison_summaries = []
        for _, fields in shortlist_fields:
            summary = {}
            for label, value in fields.items():
                if label == "Source rating":
                    summary["Customer feedback"] = "\n".join(
                        fields[key]
                        for key in ("Source rating", "Review coverage", "Customer observations")
                    )
                elif label not in ("Review coverage", "Customer observations"):
                    summary[label] = value
            comparison_summaries.append(summary)
        comparison = {"Field": list(comparison_summaries[0])}
        comparison.update(
            {
                f"Recommendation {index}": list(fields.values())
                for index, fields in enumerate(comparison_summaries, 1)
            }
        )
        st.markdown("### Side-by-side comparison")
        st.dataframe(
            comparison,
            hide_index=True,
            alt="Ranked products with price, review coverage, ingredient status and scores",
        )
        st.markdown("### Recommendation details")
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
    for index, (score, fields) in enumerate(shortlist_fields, 1):
        with st.container(border=True, key=f"recommendation_{index}"):
            recommendation_label(f"Recommendation {index}")
            with st.container(key=f"recommendation_summary_{index}"):
                recommendation_field(1, "Product / variant", fields["Product / variant"])
                recommendation_field(2, "Price / pack", fields["Price / pack"])
                recommendation_field(3, "Sponsorship", fields["Sponsorship"])
                if explanation is not None:
                    render_explanation(
                        explanation,
                        score.product_id,
                        details=fields,
                        audit=audit_fields(catalog, result, score, review),
                        start_number=4,
                    )
                else:
                    # A manifest failure must still leave the current factual result usable.
                    recommendation_field(
                        4, "Why this recommendation — Fit", fields["Declared skin-type claims"]
                    )
                    recommendation_field(
                        5,
                        "Customer feedback",
                        fields["Source rating"],
                        fields["Review coverage"],
                        fields["Customer observations"],
                    )
                    recommendation_field(6, "Ingredient checks", fields["Ingredient status"])
                    recommendation_details(
                        "Ingredient checks use only the supplied declaration and reviewed rules; "
                        "overall safety, efficacy and regulatory compliance are not established."
                    )
                    recommendation_field(
                        7,
                        "Comparative score",
                        fields["Total comparative score"],
                        "Score breakdown: " + fields["Score breakdown"],
                        "Comparative scores do not establish effectiveness or overall safety.",
                    )
                    with st.expander("Original evidence"):
                        references = sorted(
                            {
                                item.source_reference
                                for item in catalog.observations
                                if item.product_id == score.product_id
                            }
                        )
                        for source_index, reference in enumerate(references):
                            safe = safe_https_reference(reference)
                            if safe:
                                st.link_button(
                                    "Open source",
                                    safe,
                                    key=f"fallback_source_{score.product_id}_{source_index}",
                                )
                        for label, value in audit_fields(catalog, result, score, review).items():
                            recommendation_label(label)
                            st.text(value)
