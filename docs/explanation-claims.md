# Grounded explanation claim boundary

[US-080](https://github.com/shuklasaket/cosmetics-product-advisor/issues/80)
implements the deterministic foundation of
[PRD 06](requirements/06-grounded-explanations.md). The callable service is in
[services/explanations.py](../services/explanations.py); immutable contracts are in
[schemas/explanations.py](../schemas/explanations.py). Model dispatch, repair/usage
accounting and recommendation-card integration remain subsequent stories under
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

The `explanation-claims-v1` manifest carries only the first zero to three selected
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

A candidate contains the exact ordered selected product IDs, each with at most 64
claim choices. A choice supplies `kind`, `code`, optional finite `value`, and one
to 256 distinct evidence IDs. It cannot supply prose, a price, rank, score,
screening status, source URL, rule, instruction or tool action.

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

`explain(manifest, candidate)` validates shape and then exact membership of each
choice in the trusted product's options, including kind/code/value and the complete
reference tuple. A fabricated citation, another product's citation, a real citation
for an unrelated claim, reversed polarity, duplicate claim, reordered/extra product
or extra immutable-fact/prose field rejects the whole candidate. Contract validity
alone does not establish semantic support. A candidate with no choices still gets
the mandatory factual score/screening context and every supported drawback.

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
is explicitly a `document:ranking-proposed-v1` application reference, not an
external product endorsement. All external strings remain data; a future UI must
use escaped/plain-text display rather than executing HTML or source instructions.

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

The service performs no model, network, repository, logging or filesystem work.
The next generation story must enforce PRD 06's two-call total (one repair),
1,500-output-token allowance per call, context/deadline/timeout checks, redacted
attempt accounting and unavailable-model fallback before any UI enables dispatch.
There is no new configuration, dependency, migration or recovery operation here;
reverting this addition leaves the existing ranking UI/database usable.

## Verification

Run `uv run --frozen pytest tests/test_explanations.py` for synthetic 0/1/3/5
candidate selection, unrelated/foreign/fabricated citations, altered facts,
minimum attributes, missing/unknown evidence, mixed review counts/origins,
restriction references, stale/forged handoffs, hostile data and truthful fallback.
Routine tests prohibit outbound network access. Run `make check` for all existing
regressions and repository checks. No genuine data refresh, clinical validation,
local-model quality or full PRD 06 release is established by these fixtures.
