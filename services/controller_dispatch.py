"""Private, controller-issued model boundary; never handed to a role artifact."""

from collections.abc import Callable

import httpx

from repositories.model_usage import ModelUsageRepository, UsageAttempt
from services.review_analysis import OllamaAdapter
from services.run_control import Grant, RunContext, RunStopped


class RunUsage(ModelUsageRepository):
    def __init__(self, original: ModelUsageRepository, run_id: str, ctx: RunContext) -> None:
        super().__init__(original.path)
        self.original, self.run_id, self.ctx = original, run_id, ctx
        self.pending: UsageAttempt | None = None

    def save(self, event: UsageAttempt) -> None:
        value = event.model_copy(update={"run_id": self.run_id})
        self.original.save(value)
        self.pending = value if value.outcome == "started" else None

    def denied(self, code: str) -> None:
        if self.pending is not None:
            outcome = (
                "cancelled"
                if code in {"cancelled", "superseded"}
                else ("deadline" if code == "deadline" else "unavailable")
            )
            self.original.save(
                self.pending.model_copy(
                    update={
                        "outcome": outcome,
                        "dispatch_status": "not_dispatched",
                    }
                )
            )
            self.pending = None


class ControlledAdapter(OllamaAdapter):
    def __init__(
        self,
        original: OllamaAdapter,
        ctx: RunContext,
        grant: Grant,
        usage: RunUsage,
        *,
        product_id: str | None = None,
        digest: Callable[[], str | None] = lambda: None,
    ) -> None:
        super().__init__(original.settings, transport=original.transport)
        self.original, self.ctx, self.grant, self.usage = original, ctx, grant, usage
        self.product_id, self.digest = product_id, digest

    def model_digest(self) -> str | None:
        self.ctx.authorize(self.grant)
        return self.digest()

    def request(
        self,
        path: str,
        body: dict[str, object] | None,
        timeout: float,
    ) -> dict[str, object]:
        try:
            self.ctx.authorize(self.grant)
            if path != "/api/chat" or body is None or "tools" in body:
                raise RunStopped("capability")
            options = body.get("options")
            if not isinstance(options, dict) or type(options.get("num_predict")) is not int:
                raise RunStopped("capability")
            self.ctx.reserve_model(self.grant, options["num_predict"], product_id=self.product_id)
        except RunStopped as exc:
            self.usage.denied(exc.code)
            raise
        allowance = min(timeout, max(0.001, self.ctx.stop_at - self.ctx.clock()))
        started = self.ctx.clock()
        result = self.original.request(path, body, allowance)
        if self.ctx.clock() - started >= allowance:
            raise httpx.ReadTimeout("Controller model timeout.")
        return result
