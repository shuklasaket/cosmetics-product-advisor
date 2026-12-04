"""US-088 synthetic controls; no genuine source/model quality evidence."""

import pytest
from pydantic import ValidationError

from schemas.controller import ROLES, CatalogView, RoleInvocation, RoleLimit, RoleResult, RunLimits
from schemas.search import CatalogFilters
from services.run_control import RunContext, RunSignal, RunStopped


def test_nested_reservations_share_hard_run_and_product_caps():
    ctx = RunContext(RunSignal(1), 1, RunLimits(model_calls=8), clock=lambda: 0)
    grant = ctx.enter("review-evidence")
    for _ in range(6):
        ctx.reserve_model(grant, 1000, product_id="p1")
    with pytest.raises(RunStopped, match="limit"):
        ctx.reserve_model(grant, 1000, product_id="p1")
    for _ in range(2):
        ctx.reserve_model(grant, 1000, product_id="p2")
    with pytest.raises(RunStopped, match="limit"):
        ctx.reserve_model(grant, 1000, product_id="p3")
    assert ctx.counts.model_calls == 8


def test_capability_grants_cannot_cross_roles_or_reset_counters():
    ctx = RunContext(RunSignal(1), 1, RunLimits(), clock=lambda: 0)
    intake = ctx.enter("intake-and-clarification")
    with pytest.raises(RunStopped, match="capability"):
        ctx.reserve_tool(intake, "rank")
    ctx.enter("catalog-evidence")
    with pytest.raises(RunStopped, match="capability"):
        ctx.reserve_model(intake, 600)
    with pytest.raises(RunStopped, match="capability"):
        ctx.enter("intake-and-clarification")


@pytest.mark.parametrize("reason", ["cancelled", "superseded", "deadline"])
def test_independent_stop_prevents_dispatch_and_publication(reason):
    time = [0.0]
    signal = RunSignal(1)
    ctx = RunContext(signal, 1, RunLimits(), clock=lambda: time[0])
    grant = ctx.enter("intake-and-clarification")
    if reason == "cancelled":
        signal.cancel()
    elif reason == "superseded":
        signal.supersede(2)
    else:
        time[0] = 300
    with pytest.raises(RunStopped, match=reason):
        ctx.reserve_model(grant, 600)
    assert ctx.counts.model_calls == 0


def test_fresh_products_and_output_reservations_are_not_refunded():
    ctx = RunContext(RunSignal(1), 1, RunLimits(output_tokens=5000), clock=lambda: 0)
    grant = ctx.enter("review-evidence")
    for i in range(5):
        ctx.reserve_model(grant, 1000, product_id=f"p{i}")
    with pytest.raises(RunStopped, match="limit"):
        ctx.reserve_model(grant, 1, product_id="sixth")
    assert ctx.counts.output_tokens == 5000


@pytest.mark.parametrize(
    "field,value",
    [
        ("tools", 31),
        ("model_calls", 21),
        ("seconds", 301),
        ("fresh_products", 6),
        ("review_calls_per_product", 7),
        ("tools", True),
        ("model_calls", -1),
    ],
)
def test_limits_reject_relaxation_and_invalid_configuration(field, value):
    with pytest.raises(ValidationError):
        RunLimits(**{field: value})


def test_thirty_tool_invocations_are_a_shared_hard_ceiling():
    ctx = RunContext(RunSignal(1), 1, RunLimits(), clock=lambda: 0)
    grant = ctx.enter(ROLES[1])
    for _ in range(30):
        ctx.reserve_tool(grant, "catalog")
    with pytest.raises(RunStopped, match="limit"):
        ctx.reserve_tool(grant, "catalog")
    assert ctx.counts.tool_calls == 30


def test_role_deadline_and_tools_are_stricter_than_run():
    time = [0.0]
    ctx = RunContext(
        RunSignal(1),
        1,
        RunLimits(roles=(RoleLimit(role=ROLES[1], tools=1, seconds=2),)),
        clock=lambda: time[0],
    )
    grant = ctx.enter(ROLES[1])
    ctx.reserve_tool(grant, "catalog")
    with pytest.raises(RunStopped, match="limit"):
        ctx.reserve_tool(grant, "catalog")
    time[0] = 2
    with pytest.raises(RunStopped, match="deadline"):
        ctx.reserve_tool(grant, "catalog")


def test_wrong_role_handoff_and_unavailable_success_are_rejected():
    view = CatalogView(
        filters=CatalogFilters(
            category="sunscreen", country="India", currency="INR", budget_paise=80000
        )
    )
    with pytest.raises(ValidationError):
        RoleInvocation[CatalogView](
            role=ROLES[0],
            capability_token="token",
            request_version=1,
            remaining_tools=1,
            remaining_models=1,
            remaining_output_tokens=1,
            remaining_seconds=1,
            payload=view,
        )
    with pytest.raises(ValidationError):
        RoleResult[CatalogView](role=ROLES[1], status="validated", payload=view)
    with pytest.raises(ValidationError):
        RoleResult(role=ROLES[0], status="validated")
