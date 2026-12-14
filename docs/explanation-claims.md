# Grounded explanation claim boundary

[US-080](https://github.com/shuklasaket/cosmetics-product-advisor/issues/80)
implements the deterministic foundation of
[PRD 06](requirements/06-grounded-explanations.md). The callable service is in
[services/explanations.py](../services/explanations.py); immutable contracts are in
[schemas/explanations.py](../schemas/explanations.py).
[US-082](https://github.com/shuklasaket/cosmetics-product-advisor/issues/82) adds
bounded local dispatch and redacted attempt accounting. Recommendation-card
integration and full release checks remain subsequent work under
[the PRD tracking issue](https://github.com/shuklasaket/cosmetics-product-advisor/issues/79).
This boundary alone does not claim a deployable AI explanation release or measured
local-model quality.

## Build the trusted handoff

The application calls `build_manifest(requirements, catalog, rules, ranking,
now=assessment_time, review_evidence=review_evidence,
screening_inputs=screening_inputs)` after ranking with the **same** assessment time
and snapshots. The builder recursively revalidates inputs and recomputes ranking
through the existing pure service. Any changed request, time, evidence, rules,
policy, order, selected facts or score invalidates the supplied ranking. Rebuild
ranking and manifest together when these change; do not reuse an old assessment
time to bypass freshness. Invalid inputs raise only a fixed
`ExplanationInputError`; a stale ranking is never rendered as successful fallback.

The `explanation-claims-v1` manifest carries only the first zero to five selected
products in their deterministic order. Each contains immutable identity/pack,
integer-paise price, rank, Decimal components/total, policy version, screening
status, supported claim choices, citations and limitations. Only the requested
supported skin-type attribute is projected. Other catalog products, withheld
reasons, the full request, budget, avoid list, raw reviews, arbitrary source pages,
private request fingerprints and tool handles are absent. Public version hashes
identify catalog/review evidence, not the personal request. The entire manifest
and result nevertheless remain session-only because fit/affordability and selected
attributes can reflect a personal request. Do not log, cache, export or persist them.

Only this application builder produces the trusted manifest. A model is allowed
to return **only** `ExplanationCandidate`; never deserialize its output as a
manifest, citation, final fact record or rendered result. Frozen models use tuples
and frozen nested contracts. Input revalidation also catches constructed/copied
Pydantic objects that bypass initial validation; see the
[Pydantic model documentation](https://docs.pydantic.dev/latest/concepts/models/).

## Constrained claim vocabulary

A candidate contains the exact ordered selected product IDs. For each product, it
returns only `option_ids`: integer references to the optional choices listed for
that product in the model handoff, with at most one choice per product. It cannot
return claim fields, evidence IDs, prose, a price, rank, score, screening status,
source URL, rule, instruction or tool action. Python resolves each reference
against the original manifest and rejects duplicates, unlisted options, extra
products and reordered products.

| Kind | Codes and supported content | Evidence |
| --- | --- | --- |
| Product claim | `skin_type_claim` for the requested supported skin type | Current selected catalog claim observations; manufacturer or other sourced origin remains labeled |
| Review observation | `review_positive` or `review_negative` with the existing closed aspect vocabulary | Semantically validated findings for this exact selected variant; unique supporting review IDs |
| Screening finding | `screening_status`, `restricted_satisfied` | Recomputed eligible screening, declaration/completeness observations and exact rule references/sections |
| Comparative score fact | `comparative_score` | Application-computed fact/version reference; numeric facts are rendered separately |

The positive review vocabulary is absorbs smoothly, lightweight, moisturizing,
hydrating and non-greasy; the negative vocabulary is sticky, greasy, drying,
irritation and strong fragrance. Existing review support validation runs again
through ranking and aggregation; arbitrary model summary assertions are not input.
No source-provided sentence is an approved narrative template.

`explain(manifest, candidate)` validates shape and then resolves each option ID only
from the trusted product's selectable options. A negative/out-of-range/unlisted or
duplicate ID, mismatched product order, extra product, or attempted claim-content
field rejects the whole candidate. Because the model never returns claim details,
it cannot alter kind/code/value or substitute evidence IDs. Contract validity alone
does not establish semantic support. A candidate with no choices still gets the
mandatory factual score/screening context and every supported drawback.

Python supplies all wording. Fit reasons come from supported skin claims and
comparative score facts; positive review aspects provide supported customer
observations, negative aspects provide drawbacks, screening findings provide
ingredient considerations, and immutable limitations provide missing information.
All supported negative review observations and restriction/screening/score context
are included even if the model omits them. This prevents a mixed sample from being
presented through positive findings alone. Manufacturer claims remain claims and
customer observations remain sample observations, never efficacy or safety claims.

## Citation and fallback behavior

Every rendered factual claim resolves to its exact typed citations. Catalog
citations retain original evidence ID, source URL/document reference, verification
UTC date, origin and content version. Ingredient citations include rule ID,
reference, exact section, version and checked date. Review citations include the
original review reference/date, sample ID, supporting unique IDs/count, collected
and analyzed counts, and source total (null when unknown). A computed score citation
is explicitly a `document:ranking-proposed-v2` application reference (or the recorded historical policy version), not an
external product endorsement. Session-only opaque citation IDs retain 128 bits of SHA-256 and resolve to the
unchanged original evidence IDs. All external strings remain data; the UI uses plain-text display rather than
executing HTML or source instructions.

`explain(manifest)` returns factual fallback with `validation_code=unavailable`.
Invalid candidate output returns the same product facts/claims/limitations with
`validation_code=invalid_candidate`. Both label the AI explanation unavailable.
Approved choices use `status=validated` and `validation_code=supported_choices`;
this is validation of supplied choices, not proof that a model was invoked.
An empty shortlist is a valid empty result and never padded.

Every product retains ingredient coverage, comparative-score interpretation and
uncertainty limits. Unavailable review/benefit/drawback evidence is explicit; an
analyzed but unknown finding is not positive evidence. Missing pack size, current
compatible rating or current skin-type claim is disclosed. Missing drawbacks do
not become invented balance or a claim of no drawbacks.

The pure `services.explanations` service still performs no I/O. The separate
[bounded generation service](../services/explanation_generation.py) now uses it
before publishing any generated choices. The ranked shortlist now invokes this
service only through its explicit **Generate AI explanations** button.

## Bounded local generation

Construct `ExplanationGenerationService(OllamaAdapter(settings),
ModelUsageRepository(settings.database_path))` after explicit database setup, then
call `generate(manifest, authorize_repair=False, remaining_calls=2,
remaining_output_tokens=3000, deadline=monotonic_deadline, cancelled=cancel_signal)`.
Use a freshly app-built manifest. The trusted caller owns the independent cancellation
signal and sets it for superseded requests; the service does not create a graph or
worker. Do not publish cancelled/deadline runs. Empty shortlists complete as `empty`
without a model call. No configured model returns `unconfigured` factual fallback.

The request follows the official [Ollama chat API](https://docs.ollama.com/api/chat)
and [structured-output contract](https://docs.ollama.com/capabilities/structured-outputs),
using `/api/chat` with `stream=false`, `think=false`, temperature
zero and `ExplanationCandidate` JSON schema. System instructions are static and
separate from the JSON evidence message; no tools or source-following capability is
sent. Only optional fit/benefit choices and their supporting evidence are sent to the
model; Python retains all mandatory drawback/screening/score claims and complete
original citations for rendering. The schema is supplied once through structured
output. The selector asks for one optional claim per product. This smaller projection preserves the evidence/authority boundary while
reducing local context memory. Immutable facts, selected order,
supported options, original evidence and limitations remain available. Raw model
output and diagnostic text are never echoed into a repair prompt.

At most two whole-shortlist calls are permitted, including one validation repair
only when the trusted caller sets `authorize_repair=True`. Timeout/HTTP failures
are not retried. Remaining caller allowances can reduce the call count and total
reserved output tokens, never expand the limits. Each dispatch reserves its full
output allowance even when measured counts are missing. Defaults are
`ADVISOR_EXPLANATION_CONTEXT_TOKENS=12288` (4096–32768),
`ADVISOR_EXPLANATION_OUTPUT_TOKENS=1500` (1–1500), and
`ADVISOR_EXPLANATION_TIMEOUT_SECONDS=60` (1–60). The local model/endpoint use the
existing `ADVISOR_OLLAMA_MODEL` and loopback-only endpoint. A conservative UTF-8
byte allowance for the full request/schema/framing plus reserved output must fit
context; oversized evidence yields `input_limit` fallback without truncating facts.
This bound is not measured token usage. Tune context against actual target hardware;
12288 is the default; higher settings require target-Mac evaluation.

The earlier of the caller's monotonic deadline and five minutes governs the service.
Timeouts are tightened to the remaining deadline; cancellation/deadline checks run
before dispatch, after validation and after usage storage. A call can finish after
cancellation, but its choices are discarded and no repair starts. Invalid, truncated,
foreign-model, tool-call, excess-output or unsupported semantic output produces
bounded repair or factual fallback. Check `run.status` for the reason and
`run.result` for immutable factual cards, original citations and limitations.

Every attempted model call first stores a redacted reservation and then its terminal
event in the existing `model_attempts` JSON table. Explanation events have role
`explanation-and-citation`, protocol `explanation-claims-v1`, prompt
`explanation-selection-v3` (legacy v1/v2 usage remains readable) and schema
`explanation-candidate-v2` (legacy v1 remains readable). The model selects compact
option IDs; Python resolves the IDs to exact claims and evidence. Only random run/call
IDs, model identity, timings, repair/dispatch/validation status and nullable measured
token counts/provenance persist. No manifest, choices, product selection, prompt,
response, preference, exclusion, or exception payload is stored. Exact model digest
is currently unknown (`null`); the configured model tag does not pin a revision.
Local API expenditure is zero; device cost is unmeasured. Unknown counts stay null,
so aggregate totals must be labeled partial. A cancelled reservation before dispatch
is recorded `not_dispatched`; `run.attempts` contains only dispatched calls.

Accounting failure stops dispatch/publication with `accounting_unavailable` factual
fallback. If a terminal write fails, a durable `started`/`reserved` event honestly
retains unknown completion; keep the database for recovery. A terminal `validated`
event records claim validation, while a later run cancellation can still prevent
publication. Old review events retain their existing schema/role and remain readable;
no SQL migration or dependency change is needed. Manifests, candidates and returned
results remain session-only and must not be cached/exported. Roll back the code
change to remove generation; existing review/ranking/storage paths remain usable.

## Verification

Run `uv run --frozen pytest tests/test_explanations.py` for synthetic 0/1/3/5
candidate selection, unlisted/duplicate option IDs, attempted claim/citation injection, altered facts,
minimum attributes, missing/unknown evidence, mixed review counts/origins,
restriction references, stale/forged handoffs, hostile data and truthful fallback.
Run `uv run --frozen pytest tests/test_explanation_generation.py` for synthetic
structured dispatch, repair limits, shared budgets, timeout/deadline/cancellation,
late publication, redacted accounting failure and mixed review/explanation history.
Routine tests prohibit outbound network access. Run `make check` for all existing
regressions and repository checks. No genuine data refresh, clinical validation,
local-model quality or full PRD 06 release is established by these fixtures.


## Recommendation cards and session lifecycle

Find products builds a fresh manifest alongside the current ranking. Every selected
card groups the explanation into numbered Why this recommendation — Fit, Customer
feedback, Ingredient checks and Comparative score fields. Detail sentences use literal
text bullets; blank or missing values show Not Available. Ratings are details under
Customer feedback, without a separate Source rating heading. Benefits/drawbacks share
the feedback section, with supporting counts and sample attribution;
missing-evidence disclosures appear with the related
information. Screening and score limitations stay visible beside their facts.
Overlapping limitation messages are consolidated in presentation only; immutable
service results, claim validation and evidence contracts are unchanged. Without
generation, these sections use deterministic factual explanations.
No products means no generation control. The side-by-side comparison retains its
existing application facts and scores.

Select **Generate AI explanations** to ask the configured local model to choose
supported claims for the full shortlist. This trusted UI action authorizes one
validation repair within the existing two-call/1,500-output-token-per-call bounds.
A visible status distinguishes validated AI choices from unavailable factual fallback;
timeout, unavailable model, invalid choices, context/budget limits and accounting
failure retain useful factual cards. Ordinary page reruns do not make model calls.
An unconfigured model offers factual cards plus setup guidance; no automatic model
installation, source fetch or review extraction occurs.

Expand **Original evidence** inside a recommendation to inspect each claim beside
its original evidence ID, origin, date, version and reference. Review evidence adds
sample ID, source total (Unknown when absent), collected/analyzed/supporting counts
and supporting review IDs. Rule evidence adds the exact section. The same collapsed
section includes product/price provenance and catalog/calculation audit details;
shared citations are listed once with their supported claims. HTTPS references use the existing safe
link policy; document references remain plain text. Model output/source strings
never enter executable HTML or generated Markdown.

Explanations and their input identity live only in Streamlit session state. New
search submissions (including invalid submissions), Clear, changed evidence/rules/
review handoffs/settings or changed current eligibility remove the previous result.
The manifest is rebuilt at each assessment; timestamp-only reruns with unchanged
facts do not trigger regeneration. The complete request participates only in the
session-local invalidation key and is never sent wholesale to the model. The UI
signals cancellation on supersession and rechecks catalog/rules/reviews/configuration
and current-time eligibility after generation before publication. Changed snapshots
rerun into current factual cards; late choices are discarded.

## Reproducible acceptance replay

The frozen [synthetic evaluation fixture](../data/evaluation/README.md) contains
three explicitly fictional products, manufacturer-origin facts, mixed customer
observations and reviewed synthetic rule cases. It is separate from genuine seeds.
Run the offline matrix without a model or database:

```sh
uv run --frozen python -m scripts.verify_explanation_release
```

Opt into the installed model on the target Mac; this does not download anything:

```sh
uv run --frozen python -m scripts.verify_explanation_release --live-model qwen3:4b
```

Optionally add `--database database/advisor.db` to read an existing, migrated
catalog with the fixed published oily-skin sunscreen/₹800 example. No private
requirements or review sample are consumed by this check, and source dates are
never rewritten. Zero genuine selections are reported truthfully. The command
requires existing compatible storage; use the [storage guide](catalog-storage.md)
for explicit migration/recovery, or a fresh ignored database with the committed
permitted seed. It does not migrate or repair the supplied database.

The JSON report includes fixture hash/version, 3/1/0 coverage, citation/selection
invariants, adversarial cases and optional redacted local-model attempts/digest/
parameters/timing. Model runs require validated nonempty results for checks_passed;
an unavailable model still retains safe cards but fails this positive-model gate.
It saves no manifest or raw output. Prior-PRD data/policy approval and browser
layout checks remain separately assessed. See the [executed report](reports/prd-06-explanation-report.md).

Rollback the UI changes to remove the button/explanations; no schema/configuration
migration, dependency change or saved personal output needs recovery. Existing
redacted model-attempt history remains readable.
