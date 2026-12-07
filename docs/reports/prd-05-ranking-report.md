# PRD 05 integration verification

Current reconciliation (7 December 2026): the implementation/acceptance PRs below
were subsequently maintainer-merged. Historical pending statements describe the
recorded observation, not today's merge state. See the
[MVP acceptance audit](mvp-acceptance-reconciliation.md) for verified merges, reruns,
current issue/board status and the final PRD 09 documentation review boundary.

Observed on 4 December 2026 for
[US-075](https://github.com/shuklasaket/cosmetics-product-advisor/issues/75).
This is an implementation review candidate, not a certified PRD release. The
maintainer owns final review and merge.

## Scope and environment

macOS 26.5.2 arm64; uv 0.13.1; Python 3.12.15; Streamlit 1.66.0; SQLite 3.53.1.
The locked environment ran the app bound to `127.0.0.1:8515`. Health returned `ok`
and the root returned HTTP 200. No new runtime dependency, hosted service or
ranking-time model call was introduced.

Browser visual inspection/screenshots could not run: the browser access host was
unavailable and its inventory returned no browsers. Native widget/content checks
used Streamlit AppTest instead. This does not establish browser layout quality;
visual review remains with the maintainer.

## Synthetic verification

The initial focused TDD run failed six cases for the missing ranked shortlist and
audit table. After implementation, the focused suites pass. Additional observed
Red/Green regressions covered mixed analyzed/unavailable review columns and shared
form/detail exclusions. Refactoring reused one card/table field mapping and
evaluated freshness once per product's displayed fields; focused checks passed again.

Final `make check`: PASS with 532 offline tests, formatting/lint, strict typing,
documentation links, skill integrity and locked dependency/export verification.
The three story suites contain 21 focused cases. `git diff --check` passed.

| Criterion | Evidence |
| --- | --- |
| AC-1 | `tests/test_ranking_ui.py`: 0/1/2/3/5 candidates, top-three cards/table, editable zero results, hard exclusion reasons and separate verification group. |
| AC-2 | Shared card/table facts, source dates/links, explicit unknowns, review counts, single-observation findings, comparative labels and mixed review-coverage columns. Controlled synthetic extraction is not genuine consumer evidence. |
| AC-3 | Changed exclusions, catalog replacement, rules, unsupported policy, review text, invalid findings and crossing seven-day freshness boundary recompute/suppress the view. Clear and invalid resubmit remove old recommendations. A forbidden model-call boundary remains unused by ranking. |
| AC-4 | `tests/test_ranking_audit.py`: public allowlist, exact component persistence, duplicate prevention, rejection of full results, sanitized write failure, v6→v7 backup/recovery and transactional DDL failure. Existing v4/v5 upgrade fixtures include the new table boundary. |
| AC-5 | Repeated fixed public examples in `scripts.verify_ranking_release.py`; earlier eligibility/scoring/discovery/screening/review suites; genuine zero-result AppTests and Mac loopback health. Pending release gates are explicit below. |

## Genuine current-time demonstration

Loaded the committed, permitted 25-product seed and five reviewed PRD 02
mapping/outcome records into a fresh ignored schema-v7 database. No source dates
were changed. The read-only PRD 01 catalog verifier passed for 12 sunscreens and
13 moisturisers. These are recorded facts, not live stock/price confirmation.

Assessment: 4 December 2026, 10:16:51 UTC (15:46:51 IST). The read-only PRD 05
replay passed deterministic checks with these honest outcomes:

| Fixed published example | Recommendations | Excluded | Requires verification |
| --- | ---: | ---: | ---: |
| Oily-skin sunscreen at ₹800 | 0 | 14 | 11 |
| Dry-skin moisturiser at ₹600 | 0 | 15 | 10 |
| Sensitive-skin sunscreen at ₹800, fixed Parfum exclusion | 0 | 14 | 11 |
| Zero-budget sunscreen / fewer-than-three boundary | 0 | 25 | 0 |

Every product has stale selected critical price/availability evidence at assessment
time. Other recorded limitations include missing/unresolved ingredient declarations,
unresolved identity/price and unverified critical facts. Candidates may have multiple
reasons; fixed known failures put them in the excluded group even when verification
reasons also exist. No stale fact is relabeled current, and no candidate is padded
into the recommended set.

Genuine AppTests ran both source-budget examples, checked zero-result guidance,
stale reason codes and separate verification groups, then cleared the session.
There was no model dispatch or private review import in this run. Review evidence
is unavailable and the fallback is explicitly R=0. The ignored eight-review,
four-product private smoke sample was not copied into Git or treated as a released
review dataset.

## Remaining release gates

- Product/data approval of `ranking-proposed-v1` remains required; no calibration
  or clinical suitability claim is made by the implementation or passing tests.
- Permitted current critical product evidence must be reviewed before demonstrating
  a genuine nonempty shortlist. Current-time zero results verify withholding, not
  positive recommendation coverage. Ingredient evidence gaps remain visible.
- Genuine review coverage/permissions and PRD 04 release acceptance remain limited;
  synthetic review extraction and fallback tests do not satisfy those gates.
- Browser layout inspection/screenshots remain unverified because browser access
  was unavailable. Final user review/merge and the latest PR CI are tracked on the PR.

The parent PRD remains open. Keep this story In review for the maintainer; do not
mark Done solely from the integration checks. Follow the
[rollout and recovery guide](../ranking-comparison.md) before upgrading an existing database.

## Acceptance recheck — 6 December 2026

The prior implementation PR #78 was maintainer-merged as `554522e`. This follow-up
resolves the genuine-positive, policy-review preparation and browser-evidence gaps
against current `origin/main` (`22732d7`). It retains all five story ACs and the
frozen policy. The final acceptance PR remains open for maintainer review and merge.

### Current permitted genuine evidence

A bounded manual recheck of two **existing** exact 50 ml Foxtale variants, under
the existing factual-only source policy, is committed as the incremental
[`catalog-recheck-20261206.json`](../../data/seed/catalog-recheck-20261206.json).
The [seed guide](../../data/seed/README.md#bounded-ranking-recheck--6-december-2026)
records the exact official pages, main price panels, pack and review timestamp.
Ten new observations cover regular price, India cart availability, full declared
ingredients/completeness, and the typed manufacturer skin-type claim. No ratings,
review text/counts, marketing claims or new products are collected. Historical
observations/dates remain unchanged. Every source retains permission/attribution.

A fresh schema-v9 database loaded the original 25 products, then the incremental
batch with explicit resolution approval: 52 accepted rows, 30 unchanged records,
four changed selections, zero rejected/unresolved. Replay is unchanged. The base
seed and other 23 variants are not silently renewed. This is dated evidence and
expires under the unchanged freshness policy.

The actual read-only fixed-example verifier ran at **05:23:21 UTC / 10:53:21 IST**:

| Published example | Genuine shortlist | Exact unrounded total | Excluded / verification |
| --- | --- | --- | --- |
| Oily sunscreen ₹800 | Foxtale Glow 50 ml, regular ₹375 | 62.9687500 | 14 / 10 |
| Dry moisturiser ₹600 | Foxtale Hydrating Ceramide 50 ml, regular ₹335 | 61.625 | 15 / 9 |
| Sensitive sunscreen ₹800 with Parfum exclusion | 0; unresolved exclusion checks withheld | N/A | 14 / 11 |
| Zero budget / fewer-than-three boundary | 0; no padded candidates | N/A | 25 / 0 |

The explicit Niacinamide exclusion separately excludes the genuine Glow candidate.
Both positive examples have S=100 from a labeled manufacturer claim, R=0 with no
compatible review/rating data, I=100 from current complete declarations, and P from
the fixed formula. Sunscreen P=53.125; moisturiser P=44.166666… under the recorded
50-digit Decimal context. Repeated unchanged inputs produce byte-equivalent numeric
fields/order. At eight days beyond the fixed review date both examples are withheld;
no live application clock is frozen to retain eligibility.

### Policy assessment and review ownership

The [parameter-by-parameter review](prd-05-policy-review.md) checks RNK-01–07 against
the exact `.35S + .30R + .20I + .15P` baseline, smoothing/coverage/zero-budget rules,
hard-eligibility precedence, neutrality, provenance and privacy. Engineering
recommends accepting the unchanged **uncalibrated comparative demo baseline**. This
is the concrete policy decision included in the maintainer's final PR review; no
maintainer approval, calibrated quality or clinical suitability is fabricated.
The runtime policy/version/caveats remain unchanged.

Genuine full-review-dataset and earlier-PRD certification remain with their parents.
This story does not expand review rights or require invention of missing reviews;
its required unavailable-review path is exercised explicitly with R=0 and unknown
benefits/drawbacks/counts. Synthetic validated-review tests establish integration
behavior separately from that genuine fallback demonstration.

### Actual Mac visual journeys

Apple M1 MacBookPro17,1 / 8 GiB / macOS 26.5.2 / Python 3.12.15 / Streamlit 1.66.0;
real Chrome, local `127.0.0.1:8541`, actual current time and the genuine database.
The 500-pixel window shows the single-result disclosure, sourced price/date/pack,
manufacturer origin, unknown ratings/counts, analyzed 0 / R=0, ingredient/rule
limitations and numeric components. The side-by-side table exposes the same fields
with its native horizontal scrolling/fullscreen controls. No extra model request
was made by ranking, comparison or reruns; AI generation remained unrequested.
The dry/moisturiser journey, zero-result editing and Clear were inspected separately.

![Actual genuine numeric score and manufacturer-origin limitation](assets/us075-score.png)

![Actual side-by-side comparison](assets/us075-comparison.png)

![Actual unavailable-review factual fallback](assets/us075-ranking.png)

### Final AC evidence

| Criterion | Rechecked evidence |
| --- | --- |
| AC-1 | Existing AppTest 0/1/2/3/5 vectors; real one-result examples, zero and exclusion paths; separate withheld/verification groups. |
| AC-2 | Genuine source/price/date/pack/claim/rule/components and unknown reviews in real Chrome cards/table; synthetic validated mixed-review AppTests remain separate. |
| AC-3 | Genuine dated expiry and Niacinamide exclusion integration; existing input/catalog/review/rule/policy/time/clear/failure suites; no ranking model dispatch. |
| AC-4 | Existing real temporary SQLite allowlist/migration/recovery/privacy suite; no new persistence authority or schema. |
| AC-5 | Current genuine 1/1/0/0 verifier, exact repeatability, unchanged frozen policy review; existing sponsorship/missing/stale/conflict/model-failure vectors, native Mac visual evidence and full regressions. |

TDD: the incremental batch initially retained only old evidence; the genuine integration
failed with no sunscreen shortlist. After the factual review/transcription, it passes
positive examples, preserved history, idempotent import, exact exclusion and automatic
expiry. The first administrative assertion also failed on `unchanged`; that was
corrected before treating the missing positive shortlist as the behavioral Red.
Refactored focused suite PASS: **77 tests**. Final `make check` PASS: **894 offline
tests**, Ruff, strict mypy, docs/diagram structure, skill integrity, frozen lock and
hashed exports. No application arithmetic or runtime behavior change was needed.

Rollout: stop writers, back up, load base seed then the dated batch with
`--update-resolutions`; keep all evidence dates. The report is reproducible at its
recorded assessment date; current-time eligibility naturally expires. Rollback the
optional recheck by restoring the verified pre-import backup; never delete historical
observations or backdate current facts. No dependency/configuration/migration/ADR
change is required. The final maintainer review/merge is the only acceptance action
left on this PR; parent PRD certification is not falsely inferred.
