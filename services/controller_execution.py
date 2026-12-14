"""Trusted per-run state, validation, accounting and publication boundary."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import suppress
from typing import TYPE_CHECKING, Literal, TypedDict
from uuid import uuid4

import httpx

from repositories.catalog import CatalogStorageError
from repositories.controller_events import ControllerEventRepository
from repositories.model_usage import ModelUsageRepository, UsageStorageError
from schemas.catalog import CatalogEnvelope
from schemas.common import Contract
from schemas.controller import (
    ROLES,
    ControllerEvent,
    ControllerResult,
    Coverage,
    ErrorCode,
    IntakeView,
    Role,
    RoleInvocation,
    RoleResult,
    RunLimits,
)
from schemas.explanations import ExplanationResult
from schemas.ingredient_screening import IngredientRuleSet
from schemas.intake import IntakeResult
from schemas.ranking_scores import RankingResult, ReviewScoringEvidence
from services.controller_dispatch import ControlledAdapter, RunUsage
from services.review_analysis import OllamaAdapter
from services.run_control import Grant, RunContext, RunSignal, RunStopped
from services.withheld_products import verification_product_links, withheld_product_links

if TYPE_CHECKING:
    from services.recommendation_controller import RecommendationController


class GraphState(TypedDict):
    halt: bool  # Only control state: no prompt, requirements, evidence, or private payload.


class ExecutionContext:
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
