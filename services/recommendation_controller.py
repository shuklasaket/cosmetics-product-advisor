"""Exactly five fixed LangGraph stages; private artifacts never enter graph state."""

from collections.abc import Callable
from datetime import UTC, datetime
from time import monotonic

import httpx
from langchain_core.runnables import RunnableLambda
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from repositories.catalog import CatalogRepository
from repositories.review_cache import ReviewCacheRepository
from repositories.reviews import ReviewRepository, ReviewStorageError
from schemas.catalog import CatalogEnvelope
from schemas.controller import (
    ROLES,
    CatalogView,
    ControllerEvent,
    ControllerResult,
    Coverage,
    ExplanationView,
    IntakeView,
    PolicyView,
    ReviewView,
    RoleResult,
    RunLimits,
)
from schemas.explanations import ExplanationResult
from schemas.ingredient_screening import IngredientRuleSet
from schemas.intake import IntakeResult
from schemas.ranking_scores import RankingResult, ReviewScoringEvidence
from schemas.review_analysis import ReviewCandidate
from schemas.reviews import ReviewSample
from schemas.search import CatalogFilters
from schemas.settings import Settings
from services.controller_execution import ExecutionContext, GraphState
from services.explanation_generation import ExplanationGenerationService
from services.explanations import build_manifest, explain
from services.intake_interpretation import IntakeService
from services.ranking_eligibility import evaluate_eligibility
from services.ranking_scores import rank_products
from services.review_analysis import ReviewAnalysisService, plan_reviews
from services.run_control import Grant, RunSignal, RunStopped


class RecommendationController:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = monotonic,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        on_event: Callable[[ControllerEvent], None] = lambda event: None,
    ) -> None:
        self.settings = Settings.model_validate(settings.model_dump())
        self.transport, self.clock, self.now, self.on_event = transport, clock, now, on_event

    def run(
        self,
        view: IntakeView,
        signal: RunSignal,
        *,
        rules: IngredientRuleSet,
        limits: RunLimits | None = None,
    ) -> ControllerResult:
        execution = _Execution(self, signal.request_version, signal, limits or RunLimits())
        try:
            execution.view = IntakeView.model_validate_json(view.model_dump_json(warnings=False))
            execution.rules = IngredientRuleSet.model_validate_json(
                rules.model_dump_json(warnings=False)
            )
            if execution.view.request_version != execution.version:
                raise RunStopped("superseded")
            execution.ctx.check()
        except (ValueError, TypeError, AttributeError):
            execution.error = "invalid_handoff"
        except RunStopped as exc:
            execution.error = exc.code
        if execution.error is None:
            graph = StateGraph(GraphState)
            nodes = (
                execution.intake_stage,
                execution.catalog_stage,
                execution.review_stage,
                execution.policy_stage,
                execution.explanation_stage,
            )
            for role, node in zip(ROLES, nodes, strict=True):
                graph.add_node(role, RunnableLambda(execution.wrap(role, node)))
            graph.add_edge(START, ROLES[0])
            for index, role in enumerate(ROLES):
                target = ROLES[index + 1] if index + 1 < len(ROLES) else END
                graph.add_conditional_edges(
                    role,
                    lambda state: "stop" if state["halt"] else "next",
                    {"stop": END, "next": target},
                )
            # Explicitly prevent inherited checkpoints, stores, callbacks and hosted tracing.
            compiled = graph.compile(checkpointer=False, store=None)
            with tracing_context(enabled=False):
                compiled.invoke({"halt": False}, config={"callbacks": [], "recursion_limit": 8})
        return execution.finish()


class _Execution(ExecutionContext):
    def intake_stage(self, grant: Grant) -> str:
        value = self.invocation(grant, self.view).payload
        result = value.result
        if result is None:
            assert value.text is not None
            run = IntakeService(
                self.controlled(grant), self.usage, clock=self.owner.clock
            ).interpret(
                value.text,
                session=value.session,
                authorize_repair=True,
                remaining_calls=self.ctx.remaining_models,
                deadline=self.ctx.stop_at,
                cancelled=self.stopped,
            )
            result = run.result
        self.ctx.check()
        self.intake = self.validate(
            grant,
            RoleResult[IntakeResult](
                role=grant.role,
                status="validated",
                payload=result,
            ),
        )
        if result.session.request_version != self.version:
            raise RunStopped("invalid_handoff")
        if result.status not in {"ready", "awaiting_input"}:
            if result.status == "accounting_unavailable":
                raise RunStopped("accounting_unavailable")
            raise RunStopped("unavailable")
        return "validated"

    def catalog_stage(self, grant: Grant) -> str:
        assert self.intake is not None and self.intake.requirements is not None
        req = self.intake.requirements
        self.invocation(
            grant,
            CatalogView(
                filters=CatalogFilters(
                    category=req.category,
                    country=req.country,
                    currency=req.currency,
                    budget_paise=req.budget_paise,
                )
            ),
        )
        self.ctx.reserve_tool(grant, "catalog")
        # Retain the complete public snapshot: category-mean peers must match the form.
        catalog = CatalogRepository(self.owner.settings.database_path).read()
        self.catalog = self.validate(
            grant,
            RoleResult[CatalogEnvelope](
                role=grant.role,
                status="validated" if catalog.products else "empty",
                payload=catalog,
                provenance="local",
                evidence_ids=tuple(o.evidence_id for o in catalog.observations),
            ),
        )
        return "validated" if catalog.products else "empty"

    def review_stage(self, grant: Grant) -> str:
        assert self.intake is not None and self.intake.requirements is not None
        assert self.catalog is not None
        # Controller preflight validation, not a model decision or an early role invocation.
        hard = evaluate_eligibility(
            self.intake.requirements, self.catalog, self.rules, now=self.assessed
        )
        eligible = tuple(c.product_id for c in hard.eligible)
        sample = None
        if eligible:
            try:
                stored = ReviewRepository(self.owner.settings.database_path).read()
                if stored is not None:
                    sample = ReviewSample.model_validate(
                        {
                            **stored.model_dump(),
                            "reviews": tuple(r for r in stored.reviews if r.product_id in eligible),
                            "source_aggregates": tuple(
                                a for a in stored.source_aggregates if a.product_id in eligible
                            ),
                        }
                    )
                    products = {p.product_id: p for p in self.catalog.products}
                    if sample.collection_date > self.assessed.date() or any(
                        r.variant_label != products[r.product_id].variant for r in sample.reviews
                    ):
                        raise ValueError("Invalid review snapshot.")
            except (ReviewStorageError, ValueError):
                self.partial = True
                sample = None
        view = self.invocation(grant, ReviewView(sample=sample, eligible_ids=eligible)).payload
        candidates: list[ReviewCandidate] = []
        analyzed = cached = fresh = analyzed_reviews = 0
        unique = (
            sum(
                plan_reviews(view.sample, pid, self.owner.settings).unique_count for pid in eligible
            )
            if view.sample
            else 0
        )

        def coverage() -> Coverage:
            return Coverage(
                eligible=len(eligible),
                analyzed=analyzed,
                unanalyzed=len(eligible) - analyzed,
                cached_products=cached,
                fresh_products=self.ctx.counts.fresh_products,
                fresh_limit=self.ctx.limits.fresh_products,
                analyzed_reviews=analyzed_reviews,
                unprocessed_reviews=unique - analyzed_reviews,
            )

        self.coverage = coverage()
        if view.sample is not None:
            for pid in sorted(view.eligible_ids):
                if not any(r.product_id == pid for r in view.sample.reviews):
                    continue
                self.ctx.reserve_tool(grant, "review")
                analysis = ReviewAnalysisService(
                    self.controlled(grant, pid),
                    self.usage,
                    clock=self.owner.clock,
                    cache=ReviewCacheRepository(self.owner.settings.database_path),
                ).analyze(
                    view.sample,
                    pid,
                    authorize_repair=True,
                    cancelled=self.stopped,
                    allow_fresh=self.ctx.can_fresh(pid),
                )
                self.ctx.check()
                if analysis.status == "accounting_unavailable":
                    raise RunStopped("accounting_unavailable")
                candidates.extend(analysis.candidates)
                analyzed += bool(analysis.candidate_count)
                cached += bool(analysis.cache_hit_count)
                fresh += bool(analysis.attempts)
                analyzed_reviews += analysis.candidate_count
                if analysis.status not in {"candidates"}:
                    self.partial = True
                self.review = ReviewScoringEvidence(
                    sample=view.sample, candidates=tuple(candidates)
                )
                self.coverage = coverage()
        if view.sample is not None:
            self.review = self.validate(
                grant,
                RoleResult[ReviewScoringEvidence](
                    role=grant.role,
                    status="partial" if self.coverage.unanalyzed else "validated",
                    payload=ReviewScoringEvidence(sample=view.sample, candidates=tuple(candidates)),
                    provenance="mixed" if fresh and cached else "cache" if cached else "local",
                    evidence_ids=tuple(f.review_id for c in candidates for f in c.findings),
                ),
            )
        if eligible and self.coverage.unanalyzed:
            self.partial = True
        return "partial" if self.partial else "validated" if eligible else "empty"

    def policy_stage(self, grant: Grant) -> str:
        assert self.intake is not None and self.intake.requirements is not None
        assert self.catalog is not None
        value = self.invocation(
            grant,
            PolicyView(
                requirements=self.intake.requirements,
                catalog=self.catalog,
                rules=self.rules,
                review=self.review,
            ),
        ).payload
        self.ctx.reserve_tool(grant, "rank")
        result = rank_products(
            value.requirements,
            value.catalog,
            value.rules,
            now=self.assessed,
            review_evidence=value.review,
        )
        self.ranking = self.validate(
            grant,
            RoleResult[RankingResult](
                role=grant.role,
                status="validated" if result.ranked else "empty",
                payload=result,
                provenance="local",
            ),
        )
        return "validated" if result.ranked else "empty"

    def explanation_stage(self, grant: Grant) -> str:
        assert self.intake is not None and self.intake.requirements is not None
        assert self.catalog is not None and self.ranking is not None
        manifest = build_manifest(
            self.intake.requirements,
            self.catalog,
            self.rules,
            self.ranking,
            now=self.assessed,
            review_evidence=self.review,
        )
        value = self.invocation(grant, ExplanationView(manifest=manifest)).payload
        if not manifest.products:
            self.explanation = explain(manifest)
            return "empty"
        self.ctx.reserve_tool(grant, "explain")
        generated = ExplanationGenerationService(
            self.controlled(grant),
            self.usage,
            clock=self.owner.clock,
        ).generate(
            value.manifest,
            authorize_repair=True,
            remaining_calls=self.ctx.remaining_models,
            deadline=self.ctx.stop_at,
            cancelled=self.stopped,
        )
        self.ctx.check()
        if generated.status == "accounting_unavailable":
            raise RunStopped("accounting_unavailable")
        self.explanation = self.validate(
            grant,
            RoleResult[ExplanationResult](
                role=grant.role,
                status="validated" if generated.status == "validated" else "partial",
                payload=generated.result,
            ),
        )
        self.partial |= generated.status != "validated"
        return "partial" if generated.status != "validated" else "validated"
