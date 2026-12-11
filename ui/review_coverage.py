"""Read-only coverage planning and explicitly authorized bounded local analysis."""

import csv
from io import StringIO
from time import monotonic

import streamlit as st

from repositories.catalog import CatalogRepository, CatalogStorageError
from repositories.model_usage import ModelUsageRepository
from repositories.review_cache import ReviewCacheRepository
from repositories.reviews import ReviewRepository, ReviewStorageError
from schemas.catalog import CatalogEnvelope
from schemas.ranking_scores import RankingResult, ReviewScoringEvidence
from schemas.requirements import UserRequirements
from schemas.review_analysis import ReviewCandidate
from schemas.settings import Settings
from services.customer_reviews import coverage_rows
from services.review_analysis import OllamaAdapter, ReviewAnalysisService
from services.review_validation import cache_key

# Temporary UI availability switch; retain bounded analysis for a later re-enable.
SHORTLIST_ANALYSIS_UI_ENABLED = False


def render_coverage_audit(settings: Settings) -> None:
    with st.expander("Customer review coverage"):
        st.caption(
            "Target: at least five unique reviews per product. Coverage does not establish "
            "positive feedback. Source-wide ratings and totals require separate verified evidence."
        )
        if not st.checkbox("Show catalog review coverage", key="show_review_coverage"):
            return
        try:
            catalog = CatalogRepository(settings.database_path).read()
            sample = ReviewRepository(settings.database_path).read()
            candidates: list[ReviewCandidate] = []
            cache = ReviewCacheRepository(settings.database_path)
            if sample and settings.ollama_model and cache.has_entries():
                adapter = OllamaAdapter(settings)
                digest = adapter.model_digest()
                service = ReviewAnalysisService(
                    adapter, ModelUsageRepository(settings.database_path), cache=cache
                )
                for pid in sorted({r.product_id for r in sample.reviews}):
                    candidates.extend(service.cached(sample, pid, digest=digest).candidates)
            evidence = (
                ReviewScoringEvidence(sample=sample, candidates=tuple(candidates))
                if sample
                else None
            )
            rows = coverage_rows(catalog, evidence)
        except (CatalogStorageError, ReviewStorageError, ValueError):
            st.warning("Coverage unavailable. Check the catalog and review import recovery guide.")
            return
        ready = sum(row["Coverage"] == "Ready" for row in rows)
        st.text(
            f"{ready} of {len(rows)} catalog products have at least five unique customer reviews."
        )
        st.dataframe(
            rows, hide_index=True, alt="Catalog review coverage and remaining collection needs"
        )
        output = StringIO()
        if rows:
            writer = csv.DictWriter(output, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(
                {
                    key: (
                        "'" + value
                        if isinstance(value, str)
                        and value.startswith(("=", "+", "-", "@", "\t", "\r"))
                        else value
                    )
                    for key, value in row.items()
                }
                for row in rows
            )
        st.download_button(
            "Download review collection plan",
            data=output.getvalue(),
            file_name="review-collection-plan.csv",
            mime="text/csv",
        )
        st.caption(
            "Import only reviewed exact-variant evidence using scripts.import_reviews. "
            "Use --mode merge to add evidence, "
            "--mode refresh to replace selected source snapshots, "
            "and --dry-run to preview. Record approved source IDs and the permission reference. "
            "No retail site is fetched by this view."
        )


def render_shortlist_analysis(
    settings: Settings,
    request: UserRequirements,
    catalog: CatalogEnvelope,
    result: RankingResult,
    evidence: ReviewScoringEvidence | None,
) -> None:
    if not SHORTLIST_ANALYSIS_UI_ENABLED or evidence is None:
        return
    available = {r.product_id for r in evidence.sample.reviews}
    # Include eligible products hidden by an analyzed-only filter so the action can satisfy it.
    eligible = {p.product_id for p in result.eligibility.eligible}
    ordered = [s.product_id for s in result.ranked if s.product_id in available]
    ordered.extend(sorted((eligible & available) - set(ordered)))
    targets = ordered[:5]
    if not targets:
        return
    st.caption(
        "Review analysis is optional. Existing validated analysis is reused when compatible; "
        "new inference runs only when you select Analyze reviews for these results. "
        "At most five eligible products and five minutes per action."
    )
    if settings.ollama_model is None:
        st.info("Configure the documented local Ollama model to analyze the collected reviews.")
    if not st.button(
        "Analyze reviews for these results",
        key="analyze_result_reviews",
        disabled=settings.ollama_model is None,
    ):
        return
    service = ReviewAnalysisService(
        OllamaAdapter(settings),
        ModelUsageRepository(settings.database_path),
        cache=ReviewCacheRepository(settings.database_path),
    )
    deadline = monotonic() + 300

    def cancelled() -> bool:
        return monotonic() >= deadline or st.session_state.get("active_search_request") != request

    with st.status("Analyzing customer reviews locally…", expanded=True) as status:
        for pid in targets:
            if cancelled():
                break
            try:
                if (
                    ReviewRepository(settings.database_path).read() != evidence.sample
                    or CatalogRepository(settings.database_path).read() != catalog
                ):
                    break
            except (ReviewStorageError, CatalogStorageError):
                break
            run = service.analyze(
                evidence.sample,
                pid,
                cancelled=cancelled,
                authorize_repair=True,
                deadline_at=deadline,
            )
            records = tuple(r for r in evidence.sample.reviews if r.product_id == pid)
            st.session_state[f"review_run_{pid}"] = (
                cache_key(records, settings.model_dump_json()),
                run,
            )
            name = next(p.name for p in catalog.products if p.product_id == pid)
            st.write(f"{name}: {run.candidate_count} validated review records; {run.status}.")
        status.update(
            label="Review analysis finished; partial and unavailable results remain labeled.",
            state="complete",
        )
    st.rerun()
