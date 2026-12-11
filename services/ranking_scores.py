"""Pure-Python, model-free ranking service."""

from datetime import datetime, timedelta
from decimal import ROUND_HALF_EVEN, Context, Decimal, DecimalException, localcontext
from hashlib import sha256
from typing import Literal

from pydantic import TypeAdapter

from schemas.catalog import CatalogEnvelope, FactName, FactObservation, Rating, UtcTimestamp
from schemas.ingredient_screening import IngredientRuleSet, ScreeningInput
from schemas.ranking import EligibilityResult
from schemas.ranking_scores import (
    AttributeSupport,
    ProductScore,
    RankingResult,
    ReviewScoreDetails,
    ReviewScoringEvidence,
    ScoringPolicy,
)
from schemas.requirements import UserRequirements
from schemas.review_analysis import ReviewCandidate, ReviewFinding
from services.catalog_policy import CATALOG_FRESHNESS_DAYS
from services.customer_reviews import sample_quality, unique_reviews
from services.ranking_eligibility import (
    evaluate_eligibility,
    fingerprint,
    validate_eligibility_result,
)
from services.review_summary import ReviewSummary, summarize_findings
from services.review_validation import POSITIVE, validate_candidate


class RankingInputError(ValueError):
    """Fixed payload-free diagnostic."""


DEFAULT_POLICY = ScoringPolicy()


def rank_products(
    requirements: UserRequirements,
    catalog: CatalogEnvelope,
    rules: IngredientRuleSet,
    *,
    now: datetime,
    review_evidence: ReviewScoringEvidence | None = None,
    eligibility: EligibilityResult | None = None,
    screening_inputs: tuple[ScreeningInput, ...] = (),
    policy: ScoringPolicy = DEFAULT_POLICY,
) -> RankingResult:
    """Revalidate all handoffs, recompute hard policy, then score only eligible IDs.

    No memoization or I/O: each invocation incorporates current private requirements,
    public evidence/rules/policy and assessment time. Never persist this result.
    """
    try:
        req = UserRequirements.model_validate(requirements.model_dump(warnings=False))
        snap = CatalogEnvelope.model_validate(catalog.model_dump(warnings=False))
        selected_policy = ScoringPolicy.model_validate(policy.model_dump(warnings=False))
        if selected_policy != DEFAULT_POLICY:
            raise ValueError("New rankings require the current policy.")
        assessed = TypeAdapter(UtcTimestamp).validate_python(now)
        hard = (
            evaluate_eligibility(req, snap, rules, now=assessed, screening_inputs=screening_inputs)
            if eligibility is None
            else validate_eligibility_result(
                eligibility, req, snap, rules, now=assessed, screening_inputs=screening_inputs
            )
        )
        review = (
            None
            if review_evidence is None
            else ReviewScoringEvidence.model_validate(review_evidence.model_dump(warnings=False))
        )
        summaries, findings = _review_inputs(snap, review, assessed)
        # An explicit Context resets ambient precision, traps, rounding and exponent bounds.
        with localcontext(Context(prec=selected_policy.precision, rounding=ROUND_HALF_EVEN)):
            ratings = {
                p.product_id: _rating(snap, p.product_id, assessed)
                for p in sorted(snap.products, key=lambda p: p.product_id)
                if p.category == req.category
            }
            peers = {pid: rating for pid, rating in ratings.items() if rating is not None}
            mean = (
                sum((r[0].score for r in peers.values()), Decimal(0)) / len(peers)
                if peers
                else Decimal(3)
            )
            scores = tuple(
                _score(
                    req,
                    snap,
                    candidate.product_id,
                    assessed,
                    summaries.get(candidate.product_id),
                    findings.get(candidate.product_id, ()),
                    ratings[candidate.product_id],
                    mean,
                    tuple(sorted(peers)),
                    tuple(sorted(e.evidence_id for rating in peers.values() for e in rating[2])),
                    selected_policy,
                    review,
                )
                for candidate in hard.eligible
            )
            ranked = tuple(sorted(scores, key=lambda s: (-s.total, s.product_id)))
            filtered_count = 0
            if req.review_filter is not None:
                ranked = tuple(
                    s
                    for s in ranked
                    if (
                        s.review_details.unique_count
                        if req.review_filter.basis == "collected"
                        else s.review_details.analyzed_count
                    )
                    >= req.review_filter.minimum
                )
                filtered_count = len(scores) - len(ranked)
            selection_mode: Literal["comparative_fit", "customer_reviews_fallback"] = (
                "comparative_fit"
            )
            if (
                ranked
                and not any(s.review_details.unique_count for s in ranked[:5])
                and any(s.review_details.unique_count for s in ranked)
            ):
                ranked = tuple(
                    sorted(
                        ranked,
                        key=lambda s: (
                            -int(s.review_details.unique_count > 0),
                            -s.review,
                            -s.review_details.analyzed_count,
                            -s.review_details.unique_count,
                            -s.total,
                            s.product_id,
                        ),
                    )
                )
                selection_mode = "customer_reviews_fallback"
        review_version = fingerprint(review) if review else None
        identity = ":".join(
            (
                hard.input_fingerprint,
                review_version or "unavailable",
                fingerprint(selected_policy),
                assessed.isoformat(),
            )
        )
        return RankingResult(
            assessed_at=assessed,
            input_fingerprint=sha256(identity.encode()).hexdigest(),
            catalog_version=hard.catalog_fingerprint,
            review_version=review_version,
            policy=selected_policy,
            eligibility=hard,
            ranked=ranked,
            selection_mode=selection_mode,
            review_filtered_count=filtered_count,
        )
    except (ValueError, TypeError, AttributeError, KeyError, StopIteration, DecimalException):
        raise RankingInputError("Invalid ranking inputs; reload validated snapshots.") from None


def _selected(snap: CatalogEnvelope, pid: str, field: FactName) -> tuple[FactObservation, ...]:
    resolution = next(
        (r for r in snap.resolutions if r.product_id == pid and r.field_name == field), None
    )
    if resolution is None or resolution.status != "selected":
        return ()
    ids = set(resolution.evidence_ids)
    return tuple(
        sorted((o for o in snap.observations if o.evidence_id in ids), key=lambda o: o.evidence_id)
    )


def _current(items: tuple[FactObservation, ...], now: datetime) -> bool:
    return bool(items) and all(
        o.validation_status == "verified"
        and timedelta(0) <= now - o.verified_at <= timedelta(days=CATALOG_FRESHNESS_DAYS)
        for o in items
    )


RatingInput = tuple[Rating, int, tuple[FactObservation, ...]]


def _rating(snap: CatalogEnvelope, pid: str, now: datetime) -> RatingInput | None:
    rating, count = snap.resolved_value(pid, "rating"), snap.resolved_value(pid, "review_count")
    evidence = (*_selected(snap, pid, "rating"), *_selected(snap, pid, "review_count"))
    if (
        not isinstance(rating, Rating)
        or type(count) is not int
        or count <= 0
        or rating.scale_min != Decimal(1)
        or rating.scale_max != Decimal(5)
        or not _current(evidence, now)
        or len({(o.source_id, o.snapshot_id, o.source_reference) for o in evidence}) != 1
    ):
        return None
    return rating, count, evidence


def _review_inputs(
    snap: CatalogEnvelope,
    evidence: ReviewScoringEvidence | None,
    now: datetime,
) -> tuple[dict[str, ReviewSummary], dict[str, tuple[ReviewFinding, ...]]]:
    if evidence is None:
        return {}, {}
    sample = evidence.sample
    if sample.collection_date > now.date():
        raise ValueError("Future review sample")
    products = {p.product_id: p for p in snap.products}
    records = {r.review_id: r for r in sample.reviews}
    if len(records) != len(sample.reviews):
        raise ValueError("Duplicate review identities")
    for record in sample.reviews:
        if record.variant_label != products[record.product_id].variant:
            raise ValueError("Review variant mismatch")
    grouped: dict[str, list[ReviewFinding]] = {}
    batches: dict[str, list[ReviewCandidate]] = {}
    seen: set[str] = set()
    for candidate in evidence.candidates:
        batch = tuple(records[f.review_id] for f in candidate.findings)
        validate_candidate(candidate, batch)
        pids = {r.product_id for r in batch}
        if len(pids) != 1:
            raise ValueError("Analysis batch must identify one product")
        pid = next(iter(pids))
        for finding in candidate.findings:
            if finding.review_id in seen:
                raise ValueError("Duplicate analyzed review")
            seen.add(finding.review_id)
            grouped.setdefault(pid, []).append(finding)
        batches.setdefault(pid, []).append(candidate)
    summaries = {
        pid: summarize_findings(sample, pid, tuple(batches.get(pid, ()))) for pid in products
    }
    return summaries, {
        pid: tuple(sorted(items, key=lambda f: f.review_id)) for pid, items in grouped.items()
    }


def _score(
    req: UserRequirements,
    snap: CatalogEnvelope,
    pid: str,
    now: datetime,
    summary: ReviewSummary | None,
    findings: tuple[ReviewFinding, ...],
    rating: RatingInput | None,
    mean: Decimal,
    peer_ids: tuple[str, ...],
    category_evidence_ids: tuple[str, ...],
    policy: ScoringPolicy,
    review_evidence: ReviewScoringEvidence | None,
) -> ProductScore:
    support: list[AttributeSupport] = []
    claims = _selected(snap, pid, "skin_type_claims")
    if _current(claims, now) and any(
        isinstance(o.value, tuple) and req.skin_type in o.value for o in claims
    ):
        support.append(
            AttributeSupport(
                attribute="skin_type",
                origin="catalog_claim",
                reference_ids=tuple(o.evidence_id for o in claims),
            )
        )
    skin_reviews = tuple(
        f.review_id
        for f in findings
        if req.skin_type in f.explicit_skin_types
        and f.sentiment == "positive"
        and f.positive_aspects
    )
    if skin_reviews:
        support.append(
            AttributeSupport(attribute="skin_type", origin="review", reference_ids=skin_reviews)
        )
    requested = 1
    if req.preferences:
        for field in ("texture", "finish"):
            value = getattr(req.preferences, field)
            if value is None:
                continue
            requested += 1
            value = value.casefold().strip()
            ids = tuple(
                f.review_id for f in findings if value in POSITIVE and value in f.positive_aspects
            )
            if ids:
                support.append(
                    AttributeSupport.model_validate(
                        {"attribute": field, "origin": "review", "reference_ids": ids}
                    )
                )
    suitability = Decimal(100) * len({s.attribute for s in support}) / requested
    ingredient_evidence = (
        *_selected(snap, pid, "ingredient_declaration"),
        *_selected(snap, pid, "ingredient_completeness"),
    )
    ingredient = Decimal(
        100 if _current(ingredient_evidence, now) else 50 if ingredient_evidence else 0
    )
    price = snap.resolved_value(pid, "price_paise")
    if type(price) is not int:
        raise ValueError("Eligible product lacks price")
    affordability = (
        Decimal(100)
        if req.budget_paise == 0
        else max(
            Decimal(0), min(Decimal(100), Decimal(100) * (1 - Decimal(price) / req.budget_paise))
        )
    )
    confidence = summary.confidence if summary else "unavailable"
    factor = dict(zip(("low", "medium", "high"), policy.confidence_factors, strict=True)).get(
        confidence, Decimal(0)
    )
    adjusted = (
        None
        if rating is None
        else (rating[1] * rating[0].score + policy.prior_count * mean)
        / (rating[1] + policy.prior_count)
    )
    review_score = Decimal(0) if adjusted is None else Decimal(100) * (adjusted - 1) / 4 * factor
    records = unique_reviews(review_evidence.sample, pid) if review_evidence else ()
    quality = sample_quality(
        records,
        findings,
        summary.repetitive if summary else False,
        prior_count=policy.sample_prior_count,
    )
    basis: Literal["source_aggregate", "sample_ratings", "validated_sentiment", "unavailable"] = (
        "source_aggregate" if adjusted is not None and factor else "unavailable"
    )
    if rating is None or not factor:
        review_score = quality.score
        basis = quality.basis
        factor = quality.factor
    total = sum(
        (
            w * s
            for w, s in zip(
                policy.weights, (suitability, review_score, ingredient, affordability), strict=True
            )
        ),
        Decimal(0),
    )
    sponsorship = snap.resolved_value(pid, "sponsorship")
    return ProductScore(
        product_id=pid,
        suitability=suitability,
        review=review_score,
        ingredient=ingredient,
        affordability=affordability,
        total=total,
        support=tuple(support),
        ingredient_evidence_ids=tuple(o.evidence_id for o in ingredient_evidence),
        price_evidence_ids=tuple(o.evidence_id for o in _selected(snap, pid, "price_paise")),
        sponsorship="yes" if sponsorship == "yes" else "no" if sponsorship == "no" else "unknown",
        review_details=ReviewScoreDetails(
            category_mean=mean,
            mean_fallback=not peer_ids,
            peer_product_ids=peer_ids,
            category_evidence_ids=category_evidence_ids,
            rating_evidence_ids=tuple(o.evidence_id for o in rating[2]) if rating else (),
            source_count=rating[1] if rating else None,
            adjusted_rating=adjusted,
            analyzed_count=summary.analyzed_count if summary else 0,
            confidence=confidence,
            repetitive=summary.repetitive if summary else False,
            coverage_factor=factor,
            basis=basis,
            unique_count=len(records),
            sample_rating_count=len(quality.rating_ids),
            sample_rating_mean=quality.rating_mean,
            sample_rating_review_ids=quality.rating_ids,
            sentiment_review_ids=quality.sentiment_ids,
        ),
    )
