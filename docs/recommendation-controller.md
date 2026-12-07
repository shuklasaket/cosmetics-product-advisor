# Bounded recommendation controller

[US-088](https://github.com/shuklasaket/cosmetics-product-advisor/issues/88)
implements the service portion of [PRD 07](requirements/07-conversational-workflow.md).
`RecommendationController` composes the existing services using LangGraph 1.2.25.
The structured form remains available. [US-089's conversation UI](conversation-ui.md)
adds a session-owned worker, execution panel and installed-model/visual release checks.

## Fixed protocol and authority

Exactly five nodes run sequentially. Python selects all edges; role/model output
cannot select a node, capability, endpoint, database operation or another role.
`five-role-v1` identifies the controller handoff protocol; nested intake,
review and explanation adapters retain their existing extraction/claim versions.

| Role | Immutable input view | Controller-authorized operations |
| --- | --- | --- |
| Intake and Clarification | One new turn/prior draft, or a revalidated intake result | Local extraction, at most one repair; no tools |
| Catalog Evidence | Category, India/INR and integer-paise budget filters | Read the validated local catalog snapshot |
| Review Evidence | Eligible stable IDs and their permitted public review sample | Validated cache reads, bounded local review extraction |
| Policy and Ranking | Current requirements, public catalog/rules, validated review findings | Existing deterministic hard eligibility and ranking |
| Explanation and Citation | Selected immutable facts and their evidence manifest | Bounded local claim selection or existing factual fallback |

The catalog snapshot retains category peers, including over-budget variants, so
the frozen category rating mean matches the structured path. Public catalog facts
are not themselves recommendations. Before review dispatch the controller applies
the existing hard gate as handoff validation; the Policy and Ranking role recomputes
it before scoring. No model can repair an excluded or unverified product into eligibility.

Each invocation has a single-use-stage capability grant, request version and
remaining tool/model/output/deadline allowances. Role-specific payload types and
results are checked, including deliberately copied/constructed Pydantic objects.
The controller revalidates actual evidence and deterministic policy at the existing
service boundaries. Views contain data only: no tool handles, repositories, shared
state, preference operations or dispatch registry. This is a trusted Python
application boundary, not a sandbox for arbitrary executable role plugins.

## Calls and coverage

`RunLimits` accepts only limits at or below these hard maxima. Per-role limits can
further reduce calls, tools, output allowances and duration. Contexts/grants/counters
remain controller-owned and never enter a role/model payload.

| Bound | Maximum |
| --- | --- |
| Tools per run | 30 |
| Models per run, including every nested repair | 20 |
| Review attempts per product, including repair | 6 |
| Products receiving fresh review inference | 5, stable product-ID order |
| Run deadline | 300 seconds |
| Intake / explanation attempts | 2 each, including one authorized repair |
| Output per call | Intake 600; review 1,000; explanation 1,500 tokens |
| Reserved output per run | 37,000 tokens; lower run/role allowances win |

Tool counts include each catalog read, each product review operation (including
cache-only access), one model-identity lookup per run when needed, ranking, and
explanation generation. Nested inference attempts count separately as models;
they do not create duplicate tool invocations. Output counts are conservative
reserved allowances, never represented as measured token usage. The existing
usage ledger records measured/partial/unknown usage for each actual attempt under
the controller run ID. A denied nested reservation is marked not dispatched;
its precise stop reason appears in the controller event.

Each product checks valid cached batches before fresh work. A product served
entirely from cache does not consume a fresh-product slot. After five fresh
products, later eligible products still inspect all valid cached batches. Missing
analysis uses the existing R=0 policy; all eligible variants still rank if a global
bound has not stopped further work. Coverage reports eligible/analyzed/unanalyzed
products, cache/fresh products and analyzed/unprocessed unique reviews. Partial
analysis is not full coverage. Source observations remain local imported evidence;
fresh model inference does not become a live source retrieval or renew fact dates.

No new external source is fetched by this increment. The existing local catalog is
a supported evidence path; freshness/conflict and unknown-source restrictions
remain enforced by the same eligibility services. Missing/corrupt reviews or model
failure produce explicit partial factual results. Missing catalog/accounting fails
closed. Empty eligibility runs the empty review/explanation paths without model
work. Clarification stops after intake. A hard stop publishes only a ranking
already validated before the stop, or an explicit failure; it starts no fallback
model work. Cancellation and supersession always discard recommendation payloads.

## Cancellation, publication and privacy

Create one `RunSignal` for the session request version. `cancel()` is independent
of a blocked transport. On correction/reset call `supersede(new_version)` before
starting replacement work; versions must increase. It clears any published result.
Checks surround dispatch, handoffs, accounting and final publication. Late output
cannot replace the current version. Use `signal.result` as the authoritative UI
publication slot; a returned historical result must never be rendered independently
of the signal/version. Reset also clears the UI-owned draft/turns under the intake
contract. US-089 adds that UI integration.

The published result also carries public `withheld_products` (US-107) and
`verification_products` (US-109) identity/link summaries from the same assessed
catalog snapshot, each bounded to five products. These contain only
product ID, brand, name and a sourced HTTPS URL or null. They correspond to the first
five excluded or verification-required IDs respectively, remain session-only, and never enter prompts, ledgers or redacted
events. The conversation uses the same compact numbered renderer as structured
search, without reloading a newer catalog. Failed, cancelled and clarification
results carry neither group of summaries. Eligibility reasons remain in the private
ranking handoff; verification-required products remain separate.

LangGraph carries only a non-sensitive halt flag. Private typed views live in the
controller's ephemeral invocation. The graph compiles with `checkpointer=False`,
no store/caches/callbacks, and runs under `tracing_context(enabled=False)` even if
ambient LangSmith tracing is enabled. No thread IDs or raw graph checkpoints are
created. Redacted events alone are passed to `on_event` for a future progress panel.

Schema v8 adds `controller_events` to the existing SQLite database; it accepts only
fixed role/protocol/stage/capability identities, opaque generated IDs, elapsed
timing, aggregate counters and allowlisted error codes. It stores no request
version, budget, exclusions, prompts, role artifacts, exception payloads, private
fingerprints or conversations. Model attempts remain in their existing separate
ledger; public review extraction cache behavior is unchanged. Audit/usage write
failure stops publication rather than claiming unrecorded success.

## Setup, use and recovery

Run `make setup` for the updated locked LangGraph dependency and exports. Stop the
application and run the explicit migration in the [storage guide](catalog-storage.md).
An existing v7 database receives a validated backup before the atomic v8 upgrade;
older catalog/review/cache/usage/ranking records are preserved. Startup never
silently migrates. No new environment variables, provider, model download or source
permission are required; existing loopback Ollama settings apply.

```python
from schemas.controller import IntakeView
from services.recommendation_controller import RecommendationController
from services.run_control import RunSignal

# settings, reviewed_rules and ready_intake come from the existing validated services.
signal = RunSignal(ready_intake.session.request_version)
result = RecommendationController(settings).run(
    IntakeView(result=ready_intake), signal, rules=reviewed_rules
)
# A worker/UI consumes signal.result only while this request version remains current.
```

The conversation dispatches only on explicit submitted turns; fragment/form
rerenders do not start work. Roll back code and restore the validated pre-v8 backup with
the application stopped; do not lower `user_version` by hand. Raw sensitive state
cannot be recovered because it is never persisted.

## Verification

`tests/test_controller.py`, `tests/test_controller_limits.py` and
`tests/test_controller_integration.py` use synthetic profiles/evidence and temporary
real SQLite stores. They cover the five-role chain and immutable minimum views;
paired structured parity; hard/run/role/product/repair/output/deadline limits;
stable fresh/cache coverage; hostile/wrong-model output; missing review/source,
empty/withheld products; stage and in-flight cancellation/supersession; private
store inspection with ambient tracing enabled; and fail-closed audit/usage writes.
Existing migration/review tests and `make check` cover regression and recovery.
These checks establish controller behavior, not genuine catalog/policy approval or
full PRD 07 UI/model release acceptance.

Target-Mac smoke, 5 December 2026: the already installed `qwen3:4b` (digest
`359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`)
completed all five roles on arm64 macOS 26.5.2 using a temporary synthetic catalog,
two synthetic reviews and the fixed fixture assessment time. Three model calls
(intake/review/explanation), five tools and one fresh product completed in 31.299
seconds wall time; measured usage was 1,756 input and 302 output tokens, versus
3,100 reserved output tokens. All three artifacts validated; the run completed
without repair. Default contexts (8,192 intake/review and 12,288 explanation), output
caps (600/1,000/1,500) and timeouts (45/45/60 seconds) were used. Local Streamlit
health and root returned HTTP 200; the server was stopped and temporary data/logs
removed. This is an installed-model integration smoke, not calibration across
genuine products or the full UI/release journeys owned by US-089.

Library references: [StateGraph](https://reference.langchain.com/python/langgraph/graph/state/StateGraph)
and [explicitly disabled checkpoints](https://reference.langchain.com/python/langgraph/graph/state/StateGraph/compile).
