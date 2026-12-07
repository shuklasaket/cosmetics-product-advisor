# Local MVP acceptance reconciliation

Executed 7 December 2026 against maintainer-merged `main` at `a0da6f2`.
All nine feature increments are merged. The previously open PRD 02, 03, 05, 06
and 07 parents are reconciled against their actual acceptance evidence. PRD 09
remains In review for this final documentation change; its implementation and
executed release checks pass. The maintainer alone reviews and merges this PR.
The maintainer merged [PR #111](https://github.com/shuklasaket/cosmetics-product-advisor/pull/111)
later on 7 December 2026. Required CI passed and [PRD 09 #98](https://github.com/shuklasaket/cosmetics-product-advisor/issues/98)
was read back as closed with the Done label and Project status. The pre-merge
status below records the original audit handoff.

No tagged/public release, calibrated product quality or clinical assurance is claimed.

## Requirement and merge coverage

The linked GitHub issues retain stories, stable ACs, decisions and per-criterion
evidence. This is a release audit, not a replacement story backlog. Every listed
acceptance PR was actually merged by `shuklasaket`, and its final required
**Python quality and offline verification** check succeeded. Earlier cancelled or
failed runs do not substitute for that final result.

| Scope | Existing implementation stories | Final merged acceptance | Reconciliation |
| --- | --- | --- | --- |
| CAT-01–07 | #13–20, #30 | [#31](https://github.com/shuklasaket/cosmetics-product-advisor/pull/31), [#32](https://github.com/shuklasaket/cosmetics-product-advisor/pull/32) | #12 already Done; catalog regression retained. |
| REF-01–08 | #34–39 | [#60](https://github.com/shuklasaket/cosmetics-product-advisor/pull/60), [#102](https://github.com/shuklasaket/cosmetics-product-advisor/pull/102) | #33 Done; five new live fetch/cache checks and dated/current freshness checks. |
| ING-01–08 | #56/#57 | [#59](https://github.com/shuklasaket/cosmetics-product-advisor/pull/59), [#61](https://github.com/shuklasaket/cosmetics-product-advisor/pull/61) | #55 Done; exact manifest review was already recorded in #57, resolving its obsolete blocker. |
| REV-01–08 | #64–67, #105 | [#106](https://github.com/shuklasaket/cosmetics-product-advisor/pull/106) | #63/#105 already Done; genuine private-model/UI/cache acceptance rerun passes. |
| RNK-01–08 | #73–75, #107/#109 | [#103](https://github.com/shuklasaket/cosmetics-product-advisor/pull/103), [#108](https://github.com/shuklasaket/cosmetics-product-advisor/pull/108), [#110](https://github.com/shuklasaket/cosmetics-product-advisor/pull/110) | #72 Done; genuine positive examples, frozen policy review and both compact lists accepted through actual merges. |
| EXP-01–07 | #80/#82/#84 | [#104](https://github.com/shuklasaket/cosmetics-product-advisor/pull/104) | #79 Done; prior Mac visual gap resolved; new genuine explanations and citations checked. |
| AGT-01–08 | #87–89 | [#92](https://github.com/shuklasaket/cosmetics-product-advisor/pull/92) | #86 Done; upstream acceptance reconciled, five genuine journeys and frozen correction/boundary checks pass. |
| MEM-01–07 | #94/#95 | [#97](https://github.com/shuklasaket/cosmetics-product-advisor/pull/97) | #93 already Done; nine fresh-process stages and private-byte checks pass again. |
| USE-01–08 | #99/#100 | [#101](https://github.com/shuklasaket/cosmetics-product-advisor/pull/101) | #98 In review for final documentation; seven live-model cases, twelve boundaries and measured A/B pass. |

## Genuine data, policy and model decisions

- The catalog contains 25 exact variants: 12 sunscreens and 13 moisturisers, within
  the original 20–30 target. The existing source decisions, five exact API mappings,
  attribution and field-level provenance remain unchanged.
- PRD 02's strict **26 November** freshness gate reproduces successfully. At actual
  **7 December** time, the seed-only gate fails solely for expired selected facts.
  That is the required REF-06 result. A new live response remains unverified and
  cannot silently renew an old selected offer or ingredient declaration.
- New actual fetches for `8904091145669`, `3337875909525`, `3337875597210`,
  `8699956514185` and `3337875840620` each used one request. Each immediate cache
  reuse used zero requests. All 20 returned fields and their cached counterparts
  retained source/time/validation/outcome provenance; selected facts and old
  observation history remained unchanged. These are live executions, not fixture
  outcomes imported and described as live.
- The reviewed [India manifest](../../data/rules/README.md) remains exactly one
  scoped rule: CDSCO Cosmetics Rules, 2020 rule 39(4), for sunscreen/moisturiser.
  Its review/section/version/date were already recorded in #57 and included in
  maintainer-merged #61. Acceptance does not expand regulatory coverage.
- The [scoring review](prd-05-policy-review.md) was explicitly part of final
  acceptance PR #103, subsequently maintainer-merged on 6 December. The accepted
  local comparative baseline still uses `ranking-proposed-v1`; it remains
  uncalibrated. No model may change eligibility or numeric scores.
- PRD 04's hash-bound 20-review sample remains authorized for **private local work**
  only. Every product again had five collected/unique/analyzed reviews, zero failed
  or unprocessed, and Low confidence. Four first-attempt model calls passed; four
  warm reuses made zero calls. Recurring benefit/complaint, single observations,
  explicit skin relevance, original IDs, UI counts and version invalidation passed.
  No excerpt, raw prompt/response, reviewer profile or private input is in this PR.

The target remains Apple M1 / 8 GiB, macOS 26.5.2 arm64, Python 3.12.15,
uv 0.13.1 and Streamlit 1.66.0. The installed `qwen3:4b` digest is
`359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`.
Temperature is 0, review/intake contexts 8,192, explanation context 12,288,
output caps 1,000/600/1,500 respectively, with existing timeout/call/deadline limits.
The locked environment was installed in a fresh isolated worktree; no model was
downloaded, hosted inference enabled, or operator database migrated/overwritten.

## Current genuine-catalog controller journeys

An isolated schema-v9 database loaded the original seed, the unchanged
`catalog-recheck-20261206.json` batch and the authorized private sample. Five fixed
public example profiles were entered through actual local-model natural-language
intake and the real five-role controller. The application assessment clock used
actual current time. The sponsorship comparison alone changes sponsorship
observations in a **separate synthetic counterfactual copy**, never the genuine store.

| Published scenario | Selected | Outcome | Local explanation | Measured input/output tokens |
| --- | ---: | --- | --- | --- |
| Oily sunscreen, INR 800 | 1 | Partial | Validated | 1,260 / 191 |
| Dry moisturiser, INR 600 | 1 | Partial | Validated | 1,409 / 194 |
| Sensitive sunscreen, explicit Niacinamide exclusion | 0 | Empty; confirmed match excluded | Factual empty result | 778 / 172 |
| Zero budget | 0 | Empty; no padded candidates | Factual empty result | 357 / 75 |
| Sponsorship-only counterfactual of oily case | 1 | Partial; identical numeric selection | Validated | 1,260 / 191 |

All five pass: exactly five fixed roles, matching structured eligibility/IDs/order/
numeric fields, original evidence-manifest claim support, controller/attempt usage
reconciliation, and absence of sensitive input keys in redacted exports. The sensitive
case used one permitted intake repair; no bound was increased.

The positive products are the existing Foxtale Glow 50 ml (regular INR 375, exact
total `62.9687500`) and Foxtale Hydrating Ceramide 50 ml (INR 335, exact total `61.625`).
Their current evidence is the accepted **6 December** batch, not a new collection.
Neither has review coverage in the private sample: `R=0`, missing customer findings
and Partial coverage are explicit. The four genuinely analyzed review products are
tested separately and are not promoted past stale critical facts. Other 23 catalog
variants are not relabeled fresh. This closes integrated execution evidence without
claiming full review coverage or clinical suitability for every recommendation.

## Frozen replay, usage and privacy

The current offline conversation pack passes five paired cases, six correction/
clarification follow-ups and eight explicit boundaries. All 83 affected controller/
storage/worker/conversation tests pass. The installed-model follow-up and native
Mac progress/cancel/reset evidence remains the dated acceptance in #92; it is not
presented as a new screenshot session.

The current **installed-model** PRD 09 pack passes seven cases (five named scenarios,
missing ingredients and source failure) plus twelve boundary checks. Its evidence
and profiles are explicitly fictional; its October assessment clock is frozen.
The source-failure transport is a controlled boundary, separate from the actual
Open Beauty Facts checks above. This confirms the latest `review-extraction-v4`
prompt still preserves the frozen reference, immutable facts and required limits.

| Measured cache A/B | A: two raw workloads | B: cold creation + warm reuse |
| --- | ---: | ---: |
| Dispatched attempts | 2 | 1 |
| Input tokens | 1,724 | 862 |
| Output tokens | 234 | 117 |
| Summed model duration | 19,126 ms | 5,877 ms |
| Arm elapsed time | 19,175 ms | 6,024 ms |
| Local API expenditure | USD 0 | USD 0 |

Observed reduction: **50%**, including cache creation. Both arms use `r-000`/`r-001`;
critical benefit/complaint IDs match the frozen reference, eligibility/scores remain
equal, and warm reuse makes zero calls. This exceeds the proposed 20% target for
this small repeated workload only. Device/electricity cost is unmeasured, exact
digest is unknown in A's stored attempt rows, and latency is not a randomized
benchmark. The separately queried installed digest and B's measured identity remain
explicit. The older v3 report's 1,416/708 tokens remain historical, not overwritten.

USE-04's wording is aligned with **existing** AGT-01/TR-17 and the maintainer-merged
intake implementation: the controller may authorize bounded local candidate extraction
for tool-free Intake, alongside assigned Review/Explanation operations. This grants
no role tool, dispatch choice, persistence or preference-write authority. It resolves
a documentation contradiction; it does not add model behavior or waive a guardrail.

## Reproduction and evidence retention

Use [evaluation/startup/recovery](../evaluation.md) and the existing isolated verifiers:

```sh
uv sync --locked
uv run --frozen python -m scripts.verify_conversation_release
uv run --frozen python -m scripts.verify_explanation_release
uv run --frozen python -m scripts.verify_preference_release
uv run --frozen python -m scripts.verify_usage_release --live-model qwen3:4b
make check
```

The private review verifier additionally requires the retained, separately authorized
sample; a clean public checkout cannot recreate private excerpts from metadata:

```sh
uv run --frozen python -m scripts.verify_review_release \
  /absolute/path/to/private/reviews-v1.json --check-ui
```

For live refresh, prepare a disposable database as in the
[PRD 02 runbook](../catalog-release.md), then explicitly run
`python -m scripts.verify_refresh_journey /absolute/path/to/copy.db --live-source`.
For current genuine ranking, import the dated batch with `--update-resolutions` as
documented in the [seed guide](../../data/seed/README.md), then run
`python -m scripts.verify_ranking_release /absolute/path/to/copy.db`. Historical
freshness can be reproduced only as a labeled historical assessment; production
continues to use actual time and automatically withholds expired facts.

The one-time cross-release controller probe and metadata-only outputs are retained
locally under `/private/tmp/cpa-genuine-run.py` and `/private/tmp/cpa-final-evidence/`.
They are supplemental audit evidence, not a new runtime command or public dataset.
The checked-in pack remains the portable, retailer-independent final demonstration;
its [11-minute guide](../demo-guide.md) and [project overview](../project-overview.md)
remain applicable. No new browser layout observation is claimed in this audit.
Existing dated native evidence remains linked from each accepted release report.

## Tracking and final handoff

Final `make check` passes **949 offline tests** in 44.46 seconds, formatting/lint,
strict typing, documentation/draw.io links, skill integrity, lock and hashed exports.
Focused reruns pass 58 refresh, 17 ingredient, 107 ranking/presentation, 102 explanation,
83 controller/conversation and 14 usage cases; these overlap the full suite and are
not additional independent test counts. Fresh-environment loopback startup on port
8550 returns health `ok` and root HTTP 200; the temporary server is stopped afterward.
Documentation changes have TDD N/A: no executable behavior changed and no new
synthetic failing tests were invented for prose. The observed live/provenance/privacy
checks above remain separate from these offline tests.

Issue status labels and shared Project Status are read back after each transition.
The previously missing PRD 03 parent and child cards are added once. Completed stories with stale
In-review labels are reconciled only after verifying their actual maintainer merges,
full scoped acceptance and final CI. No issue is counted Done merely because it closed.

PRD 09 remains In review until the maintainer merges this final documentation PR;
then verify that merge, update its label/card to Done and read back both. Runtime
code, dependencies, source facts, SQL schemas, architecture topology and Proposed
ADR status are unchanged. Revert the documentation commit to roll back these prose
changes; issue history retains the dated audit. No source, clinical, calibrated-policy,
public-hosting, redistribution or continuous-freshness certification is implied.
