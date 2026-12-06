"""Reconcile existing allowlisted records; no inference, private caches or persistence."""

from collections import defaultdict
from typing import Literal

from repositories.model_usage import UsageAttempt, parse_attempt
from schemas.controller import ControllerEvent, ControllerResult, Role
from schemas.usage_reporting import AttemptSummary, RunReport, UsageGroup, UsageTotals

POLICY = (
    "Local Ollama first; hosted inference disabled. API expenditure $0; device/electricity "
    "cost unmeasured. Model tiering unbenchmarked; no hosted comparison occurred.",
    "Python owns validation, eligibility, arithmetic, ranking and citations. Intake extracts "
    "bounded quotes; Review Evidence and Explanation and Citation use their fixed adapters. "
    "No role selects a provider or arbitrary tool; no silent data upload.",
    "Controller ceilings: 30 tools, 20 nested model calls, 37,000 reserved output tokens, "
    "six review calls/product, five fresh products, 300 seconds. Configured stricter limits apply. "
    "Reserved tokens are allowances, never measured usage.",
    "Missing measurements remain unknown; known subtotals are not complete totals. "
    "Unresolved reservations may have dispatched before a process/accounting failure.",
    "Cache coverage counts products or batches as labeled, never invented model calls. "
    "Historical attempt-only records cannot recover private session selection or terminal outcome.",
)


def aggregate_usage(attempts: tuple[UsageAttempt, ...]) -> UsageTotals:
    values = tuple(parse_attempt(a.model_dump_json()) for a in attempts)
    if len({a.attempt_id for a in values}) != len(values):
        raise ValueError("Duplicate attempt identities.")
    dispatched = tuple(a for a in values if a.dispatch_status == "dispatched")
    pending = sum(a.dispatch_status == "reserved" for a in values)
    known_in = sum(a.input_tokens for a in dispatched if a.input_tokens is not None)
    known_out = sum(a.output_tokens for a in dispatched if a.output_tokens is not None)
    complete_in = not pending and all(a.input_tokens is not None for a in dispatched)
    complete_out = not pending and all(a.output_tokens is not None for a in dispatched)
    return UsageTotals(
        model_calls=len(dispatched),
        pending_attempts=pending,
        denied_attempts=sum(a.dispatch_status == "not_dispatched" for a in values),
        input_tokens=known_in if complete_in else None,
        output_tokens=known_out if complete_out else None,
        known_input_tokens=known_in,
        known_output_tokens=known_out,
        complete=complete_in and complete_out,
        duration_ms=sum(a.duration_ms for a in dispatched),
    )


def _summary(a: UsageAttempt) -> AttemptSummary:
    activities: dict[str, Literal["intake", "review-extraction", "explanation"]] = {
        "intake-and-clarification": "intake",
        "review-evidence": "review-extraction",
        "explanation-and-citation": "explanation",
    }
    activity = activities[a.role]
    return AttemptSummary(
        attempt_id=a.attempt_id,
        role=a.role,
        activity=activity,
        model=a.model,
        model_digest=getattr(a, "model_digest", None),
        protocol_version=a.protocol_version,
        prompt_version=a.prompt_version,
        schema_version=a.schema_version,
        started_at=a.started_at,
        duration_ms=a.duration_ms,
        outcome=a.outcome,
        dispatch_status=a.dispatch_status,
        input_tokens=a.input_tokens,
        output_tokens=a.output_tokens,
        token_provenance=a.token_provenance,
    )


def build_run_report(
    run_id: str,
    attempts: tuple[UsageAttempt, ...],
    *,
    result: ControllerResult | None = None,
    events: tuple[ControllerEvent, ...] = (),
    cached_batches: int | None = None,
    terminal_outcome: str | None = None,
) -> RunReport:
    if any(a.run_id != run_id for a in attempts) or any(e.run_id != run_id for e in events):
        raise ValueError("Foreign run record.")
    if result is not None and result.run_id != run_id:
        raise ValueError("Foreign run result.")
    summaries = tuple(_summary(parse_attempt(a.model_dump_json())) for a in attempts)
    grouped: dict[tuple[Role, str, str], list[UsageAttempt]] = defaultdict(list)
    for value, summary in zip(attempts, summaries, strict=True):
        grouped[(value.role, summary.activity, value.model)].append(value)
    groups = tuple(
        UsageGroup(role=key[0], activity=key[1], model=key[2], totals=aggregate_usage(tuple(group)))
        for key, group in sorted(grouped.items())
    )
    ranking = result.ranking if result else None
    totals = aggregate_usage(attempts)
    limitations = list(POLICY)
    counts = result.counts if result else events[-1].counts if events else None
    if counts and counts.model_calls != totals.model_calls:
        limitations.append(
            "Controller reservations and recorded dispatches differ; accounting is partial."
        )
        totals = totals.model_copy(
            update={"complete": False, "input_tokens": None, "output_tokens": None}
        )
    if result and result.coverage.cached_products:
        groups = (
            *groups,
            UsageGroup(
                role="review-evidence",
                activity="review-extraction",
                model=None,
                cache_status="validated-cache",
                cached_products=result.coverage.cached_products,
                totals=aggregate_usage(()),
            ),
        )
    return RunReport(
        run_id=run_id,
        terminal_outcome=result.status if result else terminal_outcome or "unknown",
        selected_product_ids=tuple(p.product_id for p in ranking.shortlist) if ranking else None,
        catalog_version=ranking.catalog_version if ranking else None,
        review_version=ranking.review_version if ranking else None,
        rule_version=ranking.eligibility.rule_set_version if ranking else None,
        policy_version=ranking.policy.version if ranking else None,
        constraint_outcome="validated-before-publication"
        if ranking
        else "no-publication"
        if result
        else "unknown",
        counts=counts,
        cached_products=result.coverage.cached_products if result else None,
        cached_batches=cached_batches,
        totals=totals,
        groups=groups,
        attempts=summaries,
        transitions=result.events if result else events,
        limitations=tuple(limitations),
    )
