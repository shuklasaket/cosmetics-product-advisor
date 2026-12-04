"""Controller-owned reservations and independent session cancellation/publication."""

from collections.abc import Callable
from dataclasses import dataclass
from threading import RLock
from time import monotonic
from uuid import uuid4

from schemas.controller import (
    ROLES,
    ControllerResult,
    Counts,
    ErrorCode,
    Role,
    RoleLimit,
    RunLimits,
)


class RunStopped(Exception):
    def __init__(self, code: ErrorCode) -> None:
        self.code = code
        super().__init__(code)


class RunSignal:
    """A UI/worker may invalidate a run without waiting for model transport."""

    def __init__(self, request_version: int) -> None:
        if type(request_version) is not int or request_version < 0:
            raise ValueError("Invalid request version.")
        self._lock = RLock()
        self._version = request_version
        self._cancelled = False
        self._result: ControllerResult | None = None

    def cancel(self) -> None:
        with self._lock:
            self._cancelled = True
            self._result = None

    def supersede(self, request_version: int) -> None:
        with self._lock:
            if type(request_version) is not int or request_version <= self._version:
                raise ValueError("Request versions must increase.")
            self._version = request_version
            self._cancelled = False
            self._result = None

    def check(self, version: int) -> None:
        with self._lock:
            if version != self._version:
                raise RunStopped("superseded")
            if self._cancelled:
                raise RunStopped("cancelled")

    def publish(self, result: ControllerResult) -> None:
        with self._lock:
            self.check(result.request_version)
            self._result = ControllerResult.model_validate_json(result.model_dump_json())

    @property
    def result(self) -> ControllerResult | None:
        with self._lock:
            return self._result

    @property
    def request_version(self) -> int:
        with self._lock:
            return self._version


@dataclass(frozen=True)
class Grant:
    role: Role
    token: str


# Not a callable registry: authority is fixed and never constructed from model output.
TOOLS: dict[Role, frozenset[str]] = {
    "intake-and-clarification": frozenset(),
    "catalog-evidence": frozenset({"catalog"}),
    "review-evidence": frozenset({"review", "model-identity"}),
    "policy-and-ranking": frozenset({"gate", "rank"}),
    "explanation-and-citation": frozenset({"explain"}),
}


class RunContext:
    def __init__(
        self,
        signal: RunSignal,
        version: int,
        limits: RunLimits,
        *,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self.limits = RunLimits.model_validate_json(limits.model_dump_json())
        self.signal, self.version, self.clock = signal, version, clock
        self.started = clock()
        self.deadline = self.started + limits.seconds
        self._grant: Grant | None = None
        self._entered: set[Role] = set()
        self._role_started = self.started
        self._counts = Counts()
        self._role_counts = Counts()
        self._products: dict[str, int] = {}
        self._role_limit = RoleLimit(role=ROLES[0])

    @property
    def counts(self) -> Counts:
        return self._counts

    def check(self) -> None:
        self.signal.check(self.version)
        if self.clock() >= min(self.deadline, self._role_started + self._role_limit.seconds):
            raise RunStopped("deadline")

    def enter(self, role: Role) -> Grant:
        self.check()
        if role in self._entered:
            raise RunStopped("capability")
        self._entered.add(role)
        self._grant = Grant(role, uuid4().hex)
        self._role_started = self.clock()
        self._role_counts = Counts()
        self._role_limit = next(
            (r for r in self.limits.roles if r.role == role), RoleLimit(role=role)
        )
        return self._grant

    def authorize(self, grant: Grant) -> None:
        self.check()
        if grant != self._grant:
            raise RunStopped("capability")

    def reserve_tool(self, grant: Grant, capability: str) -> None:
        self.authorize(grant)
        if capability not in TOOLS[grant.role]:
            raise RunStopped("capability")
        if self._counts.tool_calls >= self.limits.tools or (
            self._role_counts.tool_calls >= self._role_limit.tools
        ):
            raise RunStopped("limit")
        self._counts = self._counts.model_copy(update={"tool_calls": self._counts.tool_calls + 1})
        self._role_counts = self._role_counts.model_copy(
            update={"tool_calls": self._role_counts.tool_calls + 1}
        )

    def can_fresh(self, product_id: str) -> bool:
        return product_id in self._products or len(self._products) < self.limits.fresh_products

    def reserve_model(self, grant: Grant, output: int, *, product_id: str | None = None) -> None:
        self.authorize(grant)
        role = grant.role
        if role not in {ROLES[0], ROLES[2], ROLES[4]} or (
            (role == ROLES[2]) != (product_id is not None)
        ):
            raise RunStopped("capability")
        max_call = 600 if role == ROLES[0] else 1000 if role == ROLES[2] else 1500
        if type(output) is not int or output <= 0 or output > max_call:
            raise RunStopped("capability")
        fixed_role = 20 if role == ROLES[2] else 2
        if (
            self._counts.model_calls >= self.limits.model_calls
            or self._role_counts.model_calls >= min(fixed_role, self._role_limit.models)
            or self._counts.output_tokens + output > self.limits.output_tokens
            or self._role_counts.output_tokens + output > self._role_limit.output_tokens
            or product_id is not None
            and (
                not self.can_fresh(product_id)
                or self._products.get(product_id, 0) >= self.limits.review_calls_per_product
            )
        ):
            raise RunStopped("limit")
        if product_id is not None:
            self._products[product_id] = self._products.get(product_id, 0) + 1
        for attr in ("_counts", "_role_counts"):
            before = getattr(self, attr)
            setattr(
                self,
                attr,
                Counts(
                    tool_calls=before.tool_calls,
                    model_calls=before.model_calls + 1,
                    output_tokens=before.output_tokens + output,
                    fresh_products=len(self._products),
                ),
            )

    @property
    def stop_at(self) -> float:
        return min(self.deadline, self._role_started + self._role_limit.seconds)

    @property
    def remaining_tools(self) -> int:
        return max(
            0,
            min(
                self.limits.tools - self.counts.tool_calls,
                self._role_limit.tools - self._role_counts.tool_calls,
            ),
        )

    @property
    def remaining_models(self) -> int:
        return max(
            0,
            min(
                self.limits.model_calls - self.counts.model_calls,
                self._role_limit.models - self._role_counts.model_calls,
            ),
        )

    @property
    def remaining_output_tokens(self) -> int:
        return max(
            0,
            min(
                self.limits.output_tokens - self.counts.output_tokens,
                self._role_limit.output_tokens - self._role_counts.output_tokens,
            ),
        )
