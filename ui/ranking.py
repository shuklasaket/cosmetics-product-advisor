"""Fresh session-only recommendations, factual comparison and explicit withholding."""

from datetime import UTC, datetime

import streamlit as st

from repositories.catalog import CatalogRepository, CatalogStorageError
from repositories.ranking_audit import RankingAuditError, RankingAuditRepository
from repositories.reviews import ReviewStorageError
from schemas.explanations import ExplanationManifest
from schemas.requirements import UserRequirements
from schemas.search import CatalogFilters
from schemas.settings import Settings
from services.explanations import ExplanationInputError, build_manifest
from services.ingredient_rules import RULE_MANIFEST_PATH
from services.ranking_scores import RankingInputError, rank_products
from services.withheld_products import (
    discovery_product_links,
    ranked_product_links,
    verification_product_links,
    withheld_product_links,
)
from ui.catalog_results import safe_https_reference
from ui.explanations import (
    cancel_explanation_work,
    clear_explanations,
    explanation_controls,
    render_explanation,
    snapshot_identity,
)
from ui.ingredient_screening import _store
from ui.product_groups import render_product_groups
from ui.ranking_evidence import session_review_evidence
from ui.ranking_fields import audit_fields, comparison_fields
from ui.review_coverage import render_shortlist_analysis
from ui.search_form import build_search_request
from ui.styling import recommendation_details, recommendation_field, recommendation_label


def assessment_time() -> datetime:
    return datetime.now(UTC)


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
