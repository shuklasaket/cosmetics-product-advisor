# Reproducible ranking service

[US-074](https://github.com/shuklasaket/cosmetics-product-advisor/issues/74)
implements the model-free scoring handoff for RNK-02–05/07 in
[PRD 05](requirements/05-ranking-and-comparison.md). The
[`rank_products`](../services/ranking_scores.py) service revalidates the complete
catalog, requirements, reviewed rules, optional public screening inputs and review
evidence before scoring. It recomputes [hard eligibility](ranking-eligibility.md);
an optional existing eligibility result must exactly match that recomputation.
It never accepts caller-supplied scores or screening decisions.

```python
from datetime import UTC, datetime
from services.ranking_scores import rank_products

# requirements, catalog and rules are the existing validated, in-memory contracts.
result = rank_products(requirements, catalog, rules, now=datetime.now(UTC))
for product in result.shortlist:
    print(product.product_id, product.total)  # synthetic/local inspection only
```

`RankingResult.ranked` contains eligible products meeting any selected review
minimum, ordinarily ordered by descending unrounded total and stable product ID.
The explicit customer-review fallback described below can change that order. `shortlist` takes at most five. The embedded
eligibility result accounts for excluded and verification-required products; none
receive numeric scores. Empty and partial results are preserved. Sponsorship is
verified display metadata (`yes`, `no`, or `unknown`) and never enters arithmetic
or tie-breaking. The service does no I/O, persistence, caching or model dispatch.

## Frozen proposed policy

[`ScoringPolicy`](../schemas/ranking_scores.py) records `ranking-reviews-v3`,
weights, smoothing and coverage parameters, vocabulary, freshness and category
membership. Its exact parameters are immutable and revalidated at the boundary;
changing parameters requires an explicitly supported new policy version. This is
the PRD's proposed baseline, **uncalibrated and requiring maintainer product/data
review before release**. Its inclusion does not certify effectiveness or safety.

All arithmetic uses an independent Decimal context with 50 significant digits and
`ROUND_HALF_EVEN`, including sums and sorting. No display rounding or quantization
is applied to the returned numbers. Finite precision division uses that recorded
context; ambient precision, rounding and traps do not affect results. The total is
`0.35*S + 0.30*R + 0.20*I + 0.15*P`; components remain within 0–100.

| Component | Evidence and calculation |
| --- | --- |
| S: comparative suitability | `100 * supported attributes / requested attributes`. Skin type counts once; each selected texture/finish counts once, even if both select the same label. A current selected sourced skin-type claim or validated explicit review skin-type finding with positive sentiment and a supported positive aspect supports skin type. Reviewer skin metadata alone, mixed/negative/unknown feedback, and unselected attributes do not provide positive skin-type support. A preference requires an exact case-insensitive positive aspect from the existing reviewed vocabulary: `absorbs smoothly`, `lightweight`, `moisturizing`, `hydrating`, `non-greasy`. No synonym, negative observation, arbitrary preference, or model prose is inferred as support. Catalog evidence IDs and review IDs record origins; dual origins cannot double-count an attribute. |
| R: review evidence | A selected verified 1–5 rating and positive integer source count must share exact product, source ID, snapshot ID and source reference, and both be current. `adjusted=(n*r+50*C)/(n+50)`; `R=100*(adjusted-1)/4*coverage`. Missing/zero count, incompatible evidence or unavailable analysis disables this aggregate path without inventing `n`. Policy v3 then uses separately labeled real sample stars or supported sentiment as specified in the [customer-review policy](customer-review-coverage.md#review-scoring-and-fallback). No usable customer evidence gives zero. |
| I: ingredient evidence | Complete sourced declarations with resolved relevant checks score 100 when both declaration/completeness evidence are current, otherwise 50 for stale evidence. Absent or unresolved critical declarations are withheld by eligibility and never scored. `catalog-v1` requires verification timestamps: an absent date is rejected rather than silently treated as current. |
| P: affordability proxy | `100*(1-price_paise/budget_paise)` bounded to 0–100. A verified zero price at zero budget scores 100. This does not normalize pack sizes. |

All catalog evidence used by ranking is current from age zero through exactly
90 days after verification, and cannot be future-dated. This includes optional
claims/ratings/counts, ingredient evidence, price and availability. Each invocation takes an explicit timezone-aware assessment
time; callers must invoke it again when evidence, inputs or a freshness boundary
changes.

`C` is the unweighted mean of compatible current rating/count pairs for **all
same-category variants in the snapshot, including the candidate**, independent of
budget, personal exclusions or eligibility. Sum in stable product-ID order. Record
the mean, peer IDs and rating/count evidence IDs. If no valid pairs exist, record
the neutral fallback `C=3` and `mean_fallback=True`. Never pool incompatible source
ratings or individual sample ratings to manufacture an aggregate.

## Review handoff and fallback

Pass `ReviewScoringEvidence(sample=current_imported_sample,
candidates=validated_batches)` to use public extraction from the existing review
pipeline. It accepts `AnalysisRun.candidates` from successful batches, including
partial successful analysis, without starting or reconstructing a model run.
The sample must identify current exact variants; findings are revalidated against
their actual review text and explicit metadata using the current review support
policy. Earlier evidence payloads still parse and undergo the current support checks. Unknown
IDs, duplicate review IDs/findings, future samples, changed variant mappings,
unsupported claims and unknown protocol versions are rejected. Each candidate
batch belongs to one product. Partial or failed batches contribute no findings.

The existing [review aggregation](review-analysis.md) computes unique analyzed
coverage, exact/near repetition and the low/medium/high factors 0.5/0.75/1: fewer
than 10, 10–29, and at least 30 analyzed reviews. Repetition downgrades one band,
with low as the floor. No analysis remains explicitly `unavailable`; the separate
sample-star scoring path may still have a nonzero coverage factor. The shared `summarize_findings` helper keeps the existing UI and ranking on
the same coverage calculation.

With no review handoff, factual eligible results remain usable with `R=0` and
catalog claim support. An invalid handoff raises only fixed `RankingInputError`
diagnostics. A caller handling a known review failure can rerun without that
handoff and expose unavailable analysis; it must never publish an old success for
the failed request. UI integration and this explicit fallback presentation belong
to [US-075](https://github.com/shuklasaket/cosmetics-product-advisor/issues/75).

## Privacy, versions and downstream use

The result, eligibility decisions, request-derived fingerprint and support details
are **session-only**. Never persist, log, export or cache them. The service always
recomputes; its private fingerprint incorporates requirements, public evidence,
rules, policy and assessment time. Fingerprints do not certify eligibility. Public
catalog/review fingerprints include the evidence content and versions, while the
rule fingerprint captures the full reviewed rule set. Identical versioned inputs
at fixed time yield byte-equivalent numeric fields/order.

`result.audit_artifact()` constructs the separate `RankingAudit` allowlist from
explicit fields: role/contract identity, public catalog/review/rule versions,
eligibility and scoring policies, product IDs and the five component/total values.
It excludes the request fingerprint, eligibility findings, budget, skin type, raw
preferences/exclusions and detailed reasons. The [US-075 integration](ranking-comparison.md)
adds the schema-v7 audit writer, shopper comparison, persistence and recovery.
Callers must not serialize a
whole result and redact it afterward.

## Verification and recovery

Run `uv run --frozen pytest tests/test_ranking_scores.py` and `make check`.
The synthetic vectors cover exact components, smoothing/category means, confidence
boundaries and repetition, missing/incompatible evidence, freshness, zero budgets,
ties and sub-display-precision order, 0/1/2/3/more candidates, sponsorship-only
changes, immutable inputs/results, private audit sentinels and changed/forged
handoffs. These do not certify genuine catalog freshness, model quality or a PRD
release. Existing discovery/screening/review callers continue independently;
stopping use of this service requires no migration or data restoration.

Policy v2 changes freshness and the shortlist cap to five; score weights, smoothing and coverage factors remain unchanged. Historical `ranking-proposed-v1` audit payloads with their recorded 30-day optional-evidence parameter remain readable without rewriting them. Historical v2 remains readable; new results and explanation citations identify v3.
Policy v3 adds conservative sample-star/sentiment scoring, review filtering and
the disclosed best-customer-review fallback. Its exact formulas, tie order and
source/sample separation are specified in the [coverage guide](customer-review-coverage.md).
