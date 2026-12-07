"""Exactly five fixed LangGraph stages; private artifacts never enter graph state."""

from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime
from time import monotonic
from typing import Literal, TypedDict
from uuid import uuid4

import httpx
from langchain_core.runnables import RunnableLambda
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from repositories.catalog import CatalogRepository, CatalogStorageError
from repositories.controller_events import ControllerEventRepository
from repositories.model_usage import ModelUsageRepository, UsageStorageError
from repositories.review_cache import ReviewCacheRepository
from repositories.reviews import ReviewRepository, ReviewStorageError
from schemas.catalog import CatalogEnvelope
from schemas.common import Contract
from schemas.controller import (
    ROLES,
    CatalogView,
    ControllerEvent,
    ControllerResult,
    Coverage,
    ErrorCode,
    ExplanationView,
    IntakeView,
    PolicyView,
    ReviewView,
    Role,
    RoleInvocation,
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
from services.controller_dispatch import ControlledAdapter, RunUsage
from services.explanation_generation import ExplanationGenerationService
from services.explanations import build_manifest, explain
from services.intake_interpretation import IntakeService
from services.ranking_eligibility import evaluate_eligibility
from services.ranking_scores import rank_products
from services.review_analysis import OllamaAdapter, ReviewAnalysisService, plan_reviews
from services.run_control import Grant, RunContext, RunSignal, RunStopped
from services.withheld_products import verification_product_links, withheld_product_links


class GraphState(TypedDict):
    halt: bool  # Only control state: no prompt, requirements, evidence, or private payload.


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


class _Execution:
    """Trusted controller memory. No instance/state is supplied as a role payload."""

    def __init__(
        self, owner: RecommendationController, version: int, signal: RunSignal, limits: RunLimits
    ) -> None:
        self.owner, self.version = owner, version
        self.run_id = uuid4().hex
        self.ctx = RunContext(signal, version, limits, clock=owner.clock)
        self.audit = ControllerEventRepository(owner.settings.database_path)
        self.usage = RunUsage(
            ModelUsageRepository(owner.settings.database_path), self.run_id, self.ctx
        )
        self.adapter = OllamaAdapter(owner.settings, transport=owner.transport)
        self.events: list[ControllerEvent] = []
        self.error: ErrorCode | None = None
        self.view: IntakeView
        self.rules: IngredientRuleSet
        self.intake: IntakeResult | None = None
        self.catalog: CatalogEnvelope | None = None
        self.review: ReviewScoringEvidence | None = None
        self.ranking: RankingResult | None = None
        self.explanation: ExplanationResult | None = None
        self.coverage = Coverage(fresh_limit=limits.fresh_products)
        self.assessed = owner.now()
        self.partial = False
        self._digest: str | None = None
        self._digest_checked = False

    def invocation[T: Contract](self, grant: Grant, payload: T) -> RoleInvocation[T]:
        self.ctx.authorize(grant)
        checked = type(payload).model_validate_json(payload.model_dump_json(warnings=False))
        value = RoleInvocation(
            role=grant.role,
            capability_token=grant.token,
            request_version=self.version,
            remaining_tools=self.ctx.remaining_tools,
            remaining_models=self.ctx.remaining_models,
            remaining_output_tokens=self.ctx.remaining_output_tokens,
            remaining_seconds=max(0.0, self.ctx.stop_at - self.owner.clock()),
            payload=checked,
        )
        return value

    def validate[T: Contract](self, grant: Grant, result: RoleResult[T]) -> T | None:
        self.ctx.authorize(grant)
        trusted = type(result).model_validate_json(result.model_dump_json(warnings=False))
        if trusted.role != grant.role:
            raise RunStopped("invalid_handoff")
        return trusted.payload

    def emit(
        self,
        role: Role,
        stage: Literal[
            "started",
            "validated",
            "partial",
            "empty",
            "unavailable",
            "stopped",
        ],
        error: ErrorCode | None = None,
    ) -> None:
        capabilities: tuple[Literal["intake", "catalog", "review", "rank", "explain"], ...] = (
            "intake",
            "catalog",
            "review",
            "rank",
            "explain",
        )
        event = ControllerEvent(
            event_id=uuid4().hex,
            run_id=self.run_id,
            role=role,
            stage=stage,
            capability=capabilities[ROLES.index(role)],
            elapsed_ms=max(0, int((self.owner.clock() - self.ctx.started) * 1000)),
            counts=self.ctx.counts,
            error=error,
        )
        self.audit.save(event)
        self.events.append(event)
        self.owner.on_event(event)

    def wrap(self, role: Role, node: Callable[[Grant], str]) -> Callable[[GraphState], GraphState]:
        def step(state: GraphState) -> GraphState:
            try:
                grant = self.ctx.enter(role)
                self.emit(role, "started")
                self.ctx.check()
                outcome = node(grant)
                self.ctx.check()
                self.emit(
                    role,
                    "empty"
                    if outcome == "empty"
                    else ("partial" if outcome == "partial" else "validated"),
                )
                self.ctx.check()
            except (
                RunStopped,
                UsageStorageError,
                CatalogStorageError,
                ValueError,
                TypeError,
                AttributeError,
                KeyError,
            ) as exc:
                self.error = (
                    exc.code
                    if isinstance(exc, RunStopped)
                    else (
                        "accounting_unavailable"
                        if isinstance(exc, UsageStorageError)
                        else (
                            "unavailable"
                            if isinstance(exc, CatalogStorageError)
                            else "invalid_handoff"
                        )
                    )
                )
                try:
                    self.emit(role, "stopped", self.error)
                except UsageStorageError:
                    self.error = "accounting_unavailable"
                return {"halt": True}
            return {"halt": self.intake is not None and self.intake.status != "ready"}

        return step

    def stopped(self) -> bool:
        try:
            self.ctx.check()
        except RunStopped:
            return True
        return False

    def controlled(self, grant: Grant, product_id: str | None = None) -> ControlledAdapter:
        return ControlledAdapter(
            self.adapter,
            self.ctx,
            grant,
            self.usage,
            product_id=product_id,
            digest=lambda: self.digest(grant),
        )

    def digest(self, grant: Grant) -> str | None:
        if self.adapter.settings.ollama_model is None:
            return None
        if not self._digest_checked:
            self.ctx.reserve_tool(grant, "model-identity")
            try:
                data = self.adapter.request(
                    "/api/tags", None, min(3, max(0.001, self.ctx.stop_at - self.owner.clock()))
                )
                models = data.get("models")
                if isinstance(models, list):
                    for model in models:
                        if isinstance(model, dict) and (
                            model.get("name") == self.adapter.settings.ollama_model
                        ):
                            digest = model.get("digest")
                            if isinstance(digest, str) and digest:
                                self._digest = digest
            except (httpx.HTTPError, ValueError):
                pass
            self.ctx.check()
            self._digest_checked = True
        return self._digest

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

    def finish(self) -> ControllerResult:
        self.coverage = self.coverage.model_copy(
            update={
                "fresh_products": self.ctx.counts.fresh_products,
            }
        )
        try:
            self.ctx.signal.check(self.version)
        except RunStopped as exc:
            self.error = exc.code
        if self.error is not None and (not self.events or self.events[-1].error != self.error):
            try:
                self.emit(self.events[-1].role if self.events else ROLES[0], "stopped", self.error)
            except UsageStorageError:
                if self.error not in {"cancelled", "superseded"}:
                    self.error = "accounting_unavailable"
        cancelled = self.error in {"cancelled", "superseded"}
        allow_partial = (
            self.error in {"deadline", "limit", "unavailable"} and self.ranking is not None
        )
        if cancelled or self.error is not None and not allow_partial:
            self.ranking = None
            self.explanation = None
        if allow_partial and self.explanation is None:
            # No dispatch after a hard stop: publish only the already validated ranking.
            self.partial = True
        status: Literal["completed", "partial", "empty", "awaiting_input", "failed", "cancelled"]
        if cancelled:
            status = "cancelled"
        elif self.error is not None and not allow_partial:
            status = "failed"
        elif self.intake is not None and self.intake.status == "awaiting_input":
            status = "awaiting_input"
        elif self.ranking is not None and not self.ranking.ranked:
            status = "empty"
        elif self.partial or allow_partial:
            status = "partial"
        else:
            status = "completed"
        result = ControllerResult(
            run_id=self.run_id,
            request_version=self.version,
            status=status,
            error=self.error,
            intake=None if cancelled else self.intake,
            ranking=self.ranking,
            explanation=self.explanation,
            withheld_products=(
                withheld_product_links(self.catalog, self.ranking.eligibility.excluded)
                if self.ranking is not None and self.catalog is not None
                else ()
            ),
            verification_products=(
                verification_product_links(
                    self.catalog, self.ranking.eligibility.verification_required
                )
                if self.ranking is not None and self.catalog is not None
                else ()
            ),
            coverage=self.coverage,
            counts=self.ctx.counts,
            events=tuple(self.events),
        )
        if not cancelled:
            try:
                self.ctx.signal.publish(result)
            except RunStopped as exc:
                # Preserve cancellation even if its final audit write is unavailable.
                with suppress(UsageStorageError):
                    self.emit(
                        self.events[-1].role if self.events else ROLES[0], "stopped", exc.code
                    )
                return ControllerResult(
                    run_id=self.run_id,
                    request_version=self.version,
                    status="cancelled",
                    error=exc.code,
                    counts=self.ctx.counts,
                    events=tuple(self.events),
                )
        return result
