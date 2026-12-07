# PRD 07 conversation acceptance report

Current reconciliation (7 December 2026): the implementation/acceptance PRs below
were subsequently maintainer-merged. Historical pending statements describe the
recorded observation, not today's merge state. See the
[MVP acceptance audit](mvp-acceptance-reconciliation.md) for verified merges, reruns,
current issue/board status and the final PRD 09 documentation review boundary.

Executed 5 December 2026 on arm64 macOS 26.5.2 for
[US-089](https://github.com/shuklasaket/cosmetics-product-advisor/issues/89).
The conversation/worker increment and its scoped verification pass. This report
**does not certify a complete product release**: earlier genuine-data, source and
policy acceptance stays with parents #33/#55/#63/#72/#79. No source dates, hard
eligibility rules, scoring weights or permissions were changed to produce results.

## Frozen and installed-model replay

`uv run --frozen python -m scripts.verify_conversation_release` passes five paired
end-to-end requests, six follow-up turns and eight explicit failure/boundary cases.
All five graphs enter exactly the five fixed roles and produce 100% equality with
the existing structured ranking over identical validated requirements and public
review extractions. The fixed October assessment timestamp is a controlled fixture
clock, not a claim that facts remain fresh today. No user history is exported.

`uv run --frozen python -m scripts.verify_conversation_release --live-model qwen3:4b`
also passes five paired end-to-end requests and all six clarification/correction
turns. This is actual installed-model extraction/review/explanation, not recorded
response substitution. A fresh temporary public cache is cold for the first run
and reused afterward; no forced model unload. Local API spend is zero and device
energy cost remains unmeasured. Model, prompts and fixtures are identified below.

| Synthetic case | Outcome | Wall seconds | Models | Tools | Structured parity |
| --- | --- | --- | --- | --- | --- |
| oily | partial | 53.672 | 3 | 5 | PASS |
| dry | partial | 55.202 | 3 | 5 | PASS |
| sensitive | partial | 31.909 | 2 | 5 | PASS |
| combination | partial | 57.974 | 3 | 5 | PASS |
| normal | partial | 57.154 | 3 | 5 | PASS |

Each run selects three eligible variants. Only one has two review records; two
variants have no review evidence, so every overall result is explicitly Partial.
The oily and sensitive explanation candidates validate. Dry, combination and normal
explanation candidates fail both permitted attempts; the existing validated factual
fallback is displayed, with unchanged eligibility/scores/citations and no additional
retry. These failures remain recorded; Partial does not imply full model coverage.

The first installed replay exposed an invented normal-skin maximum (1201 for 1200),
which Python rejected on both allowed attempts. Intake prompt v2 reinforces verbatim
digit copying using an unrelated example and stronger bounded-repair instructions.
A direct replay then preserved the exact maximum on its first attempt; the full
five-case replay above passes, with every intake validated on its first attempt.
The synthetic invented-digit regression retains rejection and exact bounded repair.
Old v1 redacted ledger entries remain readable; there is no migration or validator
relaxation, and no attempt/budget increase.

- Installed digest: `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`.
- Model settings: temperature 0; contexts 8,192 intake/review and 12,288 explanation;
  output caps 600/1,000/1,500; timeouts 45/45/60 seconds. Shared hard limits retain
  30 tools, 20 nested model calls, six review attempts/product, five fresh products
  and 300 seconds/run. No model download, hosted provider or tracing was enabled.
- Protocols: five-role-v1, intake-quotes-v1 / intake-candidate-v1 /
  intake-extraction-v2, review-evidence-v1 / review-extraction-v3 /
  review-support-v1, and existing explanation claim/selection contracts.
- Conversation fixture SHA-256: `80f77a190a089039601d9037dc5c1d13c6f03e5bd6571e5164df15c738ba58dd`.
- Evidence fixture SHA-256: `1675be00810854ee741d4fc8b2a0c4a0ed1ce9a948beffce55df964e36c73a2d`.

## Boundaries, privacy and UI evidence

The executable offline matrix records invalid role output, denied tool instructions,
limit exhaustion, missing reviews, unavailable source/local store, and cancellation
while each of Intake/Review/Explanation inference is dispatched. Cancelled signals
publish no result. Existing controller tests additionally cover every role boundary,
blocked transport, supersession, nested repair/output/deadline ceilings, minimum
immutable handoffs, denied capabilities and fail-closed usage/audit persistence.
A graph replay with a hostile retrieved product name preserves fixed routing and
cannot turn that name into an approved claim; UI output is plain text.

`tests/test_conversation_worker.py` and `tests/test_conversation_ui.py` exercise the
actual controller with controlled synthetic HTTP boundaries and isolated real SQLite:
clarify → budget → cheaper → lower maximum, no rerender redispatch, 20 rapid
corrections with one active worker/one latest queued replacement, completed/partial/
empty/failed outcomes, immediate cancellation, reset, private sentinel absence,
session isolation, oversized UTF-8 input and sanitized worker failure. No persistent
raw history, request drafts, exclusions or recommendation artifacts are introduced.
Reset drops UI-owned state immediately; an already executing transport buffer lives
only until its bounded call unwinds. Late results remain suppressed.

Native Chrome on this Mac completed the actual Streamlit journey using installed
qwen3:4b with a clearly labeled temporary synthetic catalog, fixture rules and the
frozen October clock. The browser connector host was unavailable; native Computer
Use supplied visual verification without changing permissions or installing software.
Observed: Form/Conversation switch; visible India/INR defaults; missing-budget
question; three source-grounded cards with partial coverage; expanded ten-transition
execution table (five roles, five tools, three model calls); cheaper clarification
clearing the shortlist; 600.25 recomputation returning Empty/over_budget for all three
variants; cancellation during Explanation showing Cancelled with no result; Reset
removing all turns, draft/results and execution display. The frame remained usable
through inference. Half-second polling did not create additional runs.

Product-only screenshots exclude browser chrome and unrelated tabs. The capture
precedes a wording-only progress-label change from “Validated controller transitions”
to “Controller stages finished”; the final AppTest suite verifies the updated UI.

![Actual five-role execution table and partial evidence coverage](assets/prd07-execution.png)

![Conversation cleared after reset, with synthetic acceptance label](assets/prd07-reset.png)

## Genuine evidence assessment

A separate temporary schema-v8 database loaded the committed permitted 25-product
seed unchanged. The fixed public oily-skin sunscreen/₹800 example was assessed at
2026-12-05T05:36:07.107114+00:00 UTC: zero shortlisted, 14 excluded,
11 requiring verification. Critical evidence remains stale/incomplete or unverified;
there is no permitted genuine review sample establishing nonempty recommendation
coverage. No old working database was migrated or modified. Genuine nonempty model
quality is therefore **not established**, exactly as the existing upstream gates
record. This is a data-evidence limitation reported by AC-3, not a fabricated pass.

## Acceptance mapping and operation

| Criterion | Executed evidence |
| --- | --- |
| AC-1 | Worker/AppTest clarification, explicit corrections, cheaper/new maximum, versioned recomputation, defaults, reset and private sentinel tests; all six installed follow-up turns pass. |
| AC-2 | AppTest actual progress and four terminal outcomes, blocked-call cancellation, newest-only queue, no implicit dispatch, redacted errors and stale-result rejection; native Mac progress/cancel/reset observed. |
| AC-3 | Five paired frozen and five actual installed-model scenarios, 100% numeric/eligibility parity; boundary matrices, hostile source and role/capability tests; genuine seed assessment and native Mac screenshots above. Prior release gates explicitly retained. |

Final `make check`: PASS — 817 offline tests, Ruff formatting/lint, strict mypy
(73 source files), docs/draw.io, skill integrity, frozen lock and hashed exports. PR metadata and latest required
GitHub CI are recorded in the open implementation PR. This report records executed
story evidence; the maintainer owns final acceptance and merge.

See [conversation operation/recovery](../conversation-ui.md). There are no new
settings, packages, migrations, permissions or changes to diagram topology. The
existing ADR remains Proposed. Stop the app and restore the previous application
revision to remove the conversation UI; preserve schema-v8 public/audit data.
