# PRD 06 explanation integration verification

Current reconciliation (7 December 2026): the implementation/acceptance PRs below
were subsequently maintainer-merged. Historical pending statements describe the
recorded observation, not today's merge state. See the
[MVP acceptance audit](mvp-acceptance-reconciliation.md) for verified merges, reruns,
current issue/board status and the final PRD 09 documentation review boundary.

Implementation and acceptance evidence for
[US-084](https://github.com/shuklasaket/cosmetics-product-advisor/issues/84),
observed on 4 December 2026. This is an open review increment; the maintainer owns
final review/merge. Prior-PRD release acceptance is not inferred.

## Delivered behavior

Ranked cards now show immediate factual explanations and explicit local AI generation.
Every claim retains original supporting evidence/date/origin and rule/sample/count
context. Python supplies immutable facts, mandatory drawbacks, screening/score context
and uncertainty. A model chooses optional fit/benefit claims; failed generation leaves
usable factual cards and a visible status. Selection/order/price/score/screening and
the side-by-side comparison remain application-owned.

New searches, Clear, invalid configuration, changed evidence/rules/review handoffs/
settings and freshness expiry invalidate the session result. Evidence changed during
dispatch prevents late publication. No implicit model calls occur on search/rerun.
Only redacted attempt metrics persist; manifests/results/private preferences do not.

## Environment and executed checks

Target Mac: Apple M1, 8 GB RAM, macOS 26.5.2 arm64. Python 3.12.15,
uv 0.13.1, Streamlit 1.66.0; locked dependencies unchanged.

TDD began with missing-card/button failures (8 failed, 1 passed). Initial UI wiring
passed all nine cases. Expanded snapshot/citation/privacy cases were added against
that implementation; three initial fixture failures were corrected to use real
immutable catalog replacement/append semantics rather than nonexistent version fields.
The invalid-configuration cleanup test then failed before its fix. The compact-handoff
bound failed at 26,695 reserved bytes before the projection change, then passed at
12,288 context. The prompt-v2/legacy-history test failed before the version update,
then passed. Existing timeout assertions now exercise 61 seconds against the new
60-second default. Additional adversarial tests exercise existing semantic validation;
no test-first history is claimed for those pre-existing boundaries.

Final `make check`: PASS — 634 offline tests in 18.74 seconds, Ruff formatting/lint,
strict mypy (61 source files), documentation/draw.io checks, skill integrity, lock
and generated dependency exports. `git diff --check` passed.

The focused UI suite checks 0/1/3 cards, one controlled whole-shortlist call, one
repair, exhausted invalid repair, timeout/unavailable fallback, mixed manufacturer/
customer evidence, original counts/dates/rule references, inert hostile/document
references, search/Clear/freshness and snapshot changes, late publication, private
persistence absence and invalid-configuration recovery. Controlled responses are
synthetic, not genuine model evidence.

The frozen replay uses `data/evaluation/explanations-v1.json`, version
`explanation-acceptance-v1`, SHA-256
`1675be00810854ee741d4fc8b2a0c4a0ed1ce9a948beffce55df964e36c73a2d`.
Its assessment timestamp is deliberately frozen at 19 October 2026, 12:00 UTC;
this does not relabel genuine evidence as current. All 3/1/0 synthetic selections
retain matching citations and unchanged selection/facts. Nine adversarial cases
cover fabricated/unrelated citations, altered price, extra product, unsafe prose,
polarity reversal, hostile source text, timeout and unavailable model.

Mac startup: app bound only to `127.0.0.1:8516`; `/_stcore/health` returned `ok`
and root HTTP 200. Server stopped after verification. Genuine-seed AppTest verified
current-time zero results, stale evidence, no generation control and Clear.

Browser inventory and an explicit in-app-browser attempt both returned
“The browser access host is unavailable.” Native browser screenshots/layout and
visual journeys could not be verified in this environment. AppTest verifies native
widget behavior/content, not pixel layout. This limitation remains visible for
maintainer review; no screenshot or visual success is fabricated.

## Installed local-model evaluation

Installed model: `qwen3:4b`, digest
`359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`.
No model download, hosted provider, source collection or user-data evaluation.
Parameters: temperature 0, thinking disabled, structured JSON, 12,288 context,
1,500 output tokens/call, 60-second call timeout; at most two calls including one
authorized repair. Protocol `explanation-claims-v1`, prompt
`explanation-selection-v2`, schema `explanation-candidate-v1`.

The initial 32K configuration occupied about 8.0 GB and split CPU/GPU execution;
3/1 cases timed out at 45 seconds with unknown token usage and intact factual fallback.
A compact projection now sends only optional claims and their evidence, supplies the
schema once and uses 128-bit session citation IDs with unchanged original evidence
mapping. Python retains the complete manifest and all mandatory claims/citations.
12,288 context occupied about 4.4 GB, 100% GPU in `ollama ps`. The first tuned run
validated one product but hit the old 45-second limit for three. Final tuned payload
validated three in 35.714 seconds (1,999 input / 403 output tokens), one in 17.521
seconds (1,155 / 209 tokens), zero with no call. Final prompt-v2 replay also passed: three products in 26.940 seconds
(1,999 input / 403 output tokens), one in 13.279 seconds (1,155 / 209),
zero with no call. Each nonempty case used one call, no repair, with measured usage. These observations are a small acceptance sample,
not a broad quality/latency benchmark or guaranteed cold-start bound.

Local API spend is $0; device cost is unmeasured. Model cache state was first
invocation followed by warm requests, with no forced unload for the final replay.
Raw prompts, responses and explanations were not saved. Attempt counters/durations
and validation outcomes are the evaluation evidence.

## Genuine evidence assessment and release boundary

A fresh ignored schema-v7 database loaded the committed permitted 25-product seed
without changing source dates. At 4 December 2026, 18:13:56 UTC (23:43:56 IST),
the published oily-skin sunscreen/₹800 example returned zero selected products,
14 excluded and 11 requiring verification. Critical evidence is stale; incomplete/
unverified ingredient and other recorded facts also limit eligibility. No fake
current fact, padded recommendation or private review sample is used. Genuine
nonempty recommendation/model coverage is therefore not established.

The old original-checkout database was not migrated or modified; its schema v2 (current requirement: v7) initially prevented the combined verifier, so genuine evidence was assessed
using the fresh ignored database instead. Both the old file and all unrelated work
remain intact. Prior data/permissions/policy release gates stay in the existing
parent issues. No requirements, product selection rules or source dates changed.

## Acceptance mapping and recovery

| Criterion | Actual evidence |
| --- | --- |
| AC-1 | `tests/test_explanation_ui.py` 0/1/3 cards and unchanged factual comparison. |
| AC-2 | UI-controlled actual bounded service, captured requests, repair/failure cases and `tests/test_explanation_generation.py`; real installed model replay separately. |
| AC-3 | Mixed/manufacturer/source-count/rule/date rendering, inert document references; existing semantic service adversarial tests and frozen replay. |
| AC-4 | Search/Clear/current freshness/data/rules/reviews/configuration changes, mid-dispatch replacement, private database/log absence and legacy usage compatibility. |
| AC-5 | Frozen nine-case adversarial matrix, real installed-model 3/1/0 checks, genuine catalog assessment and Mac health/AppTest PASS. Browser visual portion unverified due unavailable host. |

Configuration changes are documented in `.env.example` and the explanation guide.
There is no dependency, SQL schema or stored personal-result migration. Legacy v1
usage remains readable alongside v2. Roll back the UI/projection/default changes to
remove this increment; preserve the catalog and existing redacted usage history.
The architecture topology is unchanged; the architecture/technical guides now mark
direct explanation cards implemented while PRD 07 graph/controller remains planned.

## Acceptance recheck — 6 December 2026

The maintainer merged implementation PR #85 as `e5bbb0f`. This follow-up closes the
previously unverified browser portion of AC-5 and fixes a defect found while using
the already-merged isolated demo. All five ACs, model bounds, production eligibility,
source dates and citation requirements remain unchanged. The final acceptance PR
stays open for the maintainer's review and merge.

### Actual Mac browser evidence

Target: Apple M1 MacBookPro17,1, 8 GiB, macOS 26.5.2 arm64, Python 3.12.15,
Streamlit 1.66.0. Native Chrome inspected the actual loopback demo at
`127.0.0.1:8542` in a 500-pixel window. The bridge still reported unavailable; the
existing native computer-use path supplied actual screenshots and interactions.

The demo's persistent warning identifies fictional products/reviews/rules and its
frozen 19 October assessment clock. Production `app.py` uses actual current time;
no genuine evidence date or rule approval is renewed. The demo database stays in
ignored `data/local/prd09-demo/`; no consumer database was changed.

Observed journeys:

- Sunscreen/oily/₹800: exactly three immediate factual cards, selected IDs
  `synthetic-50ml`, `synthetic-50ml-1`, `synthetic-50ml-2`, regular price ₹800 each.
  Each has S=100/R=0/I=100/P=0, total 55, and unavailable customer findings disclosed.
  No generation occurs until the explicit button.
- After explicit generation and a clean corrected server restart: **AI explanation
  validated against the selected evidence**, one call, **17,149 ms**, measured
  **1,595 input / 302 output tokens**, no repair. The same IDs/order/price/components
  remain. Local API cost $0/device cost unmeasured is visible. Opening evidence and
  changing search criteria added zero calls to the actual redacted attempt history.
- Original evidence expansion exposes the manufacturer-origin fit claim, exact
  original ID, 19 October date, version/reference, ingredient-declaration/completeness
  support and the limited rule section. Computed scoring references are displayed as
  inert `document:` text. Narrow layout retains readable claims, limitations and
  reference controls; no external sample link was opened.
- Moisturiser/dry/₹600: exactly one factual card, `synthetic-moisturiser`, ₹500,
  total 57.50, manufacturer origin and unknown customer benefits/drawbacks. The prior
  generated result is invalidated and the status returns to unavailable-until-requested.

![Actual validated local generation and unchanged selected facts](assets/us084-validated.png)

![Actual original claim IDs, dates, origin and references](assets/us084-citations.png)

The zero-result/no-generation/Clear and unavailable/timeout/invalid-output branches
are covered by the executed AppTest/adversarial suites below. They are not claimed
as additional completed pixel checks in this follow-up. Actual native zero/edit/Clear
coverage of the same production form was recorded in the preceding US-075 acceptance
session; generation-specific invalidation is independently tested here. After the
core 3/1/citation checks, Chrome inspection returned `cgWindowNotFound`. An alternate
Safari inspection was automatically rejected as outside the authorized Chrome/local
demo surface, so no unrelated Safari content was read. Completed Chrome screenshots
and the focused automated failure evidence are retained; no visual outcome is invented.

### Defect exposed by the visual run

The isolated demo passed its synthetic database configuration to `app.main`, but
post-generation `ui.ranking.Settings()` still constructed the production database
configuration. Its freshness guard therefore discarded a valid demo result. The
new focused AppTest reproduced missing **AI explanation validated** before the fix.
The demo now supplies the same isolated settings to that comparison. After a clean
server restart, actual Chrome generation publishes correctly. The regression also
checks byte-equivalent comparison fields and no new call on rerun.

Only the explicit synthetic demo's settings patch changed. Production configuration,
`still_current` validation, late-publication suppression and request/evidence identity
checks are unchanged. Earlier debugging requests remain in the disposable redacted
usage history: four prior calls plus the final one-call visual journey; they are not
reported as zero-cost/zero-call work or hidden as the final measurement.

### Reexecuted bounded model and adversarial evidence

The existing offline verifier PASS and installed-model verifier PASS against the
unchanged frozen `explanation-acceptance-v1` pack/hash recorded above. Nine
adversarial boundaries still pass: fabricated/unrelated citations, altered price,
extra product, unsafe prose, polarity reversal, hostile source, timeout and
unavailable-model fallback. All displayed claims resolve to the trusted evidence;
immutable selected facts and mandatory limitations remain exact.

Model `qwen3:4b`, actual digest
`359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`;
temperature 0, thinking off, context 12,288, output cap 1,500, timeout 60 seconds,
at most two calls including one authorized repair. Protocol/prompt/schema remain
`explanation-claims-v1` / `explanation-selection-v2` / `explanation-candidate-v1`.
First invocation then warm; no forced unload or new model download.

| Frozen shortlist | Outcome | Calls | Measured input / output tokens | Duration |
| --- | --- | --- | --- | --- |
| 3 | validated, selection/citations unchanged | 1 | 1,999 / 403 | 38,580 ms |
| 1 | validated, selection/citations unchanged | 1 | 1,155 / 209 | 18,538 ms |
| 0 | empty, no model dispatch | 0 | 0 / 0 | no attempt |

These are actual installed-model measurements using labeled synthetic evidence,
not genuine consumer/model-quality certification. Native Form generation uses the
existing usage-demo pack, so its 1,595-token input differs from the frozen explanation
pack's 1,999-token input. No raw prompt, response or manifest is committed. The
native attempt's stored model digest is unknown; the digest above is the separately
queried live verifier identity, not a fabricated stored measurement.

### Genuine evidence assessment

At **05:31:50 UTC / 11:01:50 IST**, the read-only verifier also assessed the 25-product
local catalog with the separately reviewed two-variant factual update prepared in
US-075 PR #103. It found one genuine sunscreen selection, 14 excluded and 10 requiring
verification, with no private review handoff. This optional assessment uses existing
permitted facts and is separately identified from the frozen synthetic browser pack.
The data update is reviewable in PR #103; no code/schema dependency on that unmerged
PR is introduced. The original committed seed still has expired offers, and full
prior-PRD review/source/policy certification is not inferred. AC-5 requires an honest
assessment, not fabricated current facts or renewed permissions.

### AC mapping, checks and recovery

| Criterion | Follow-up evidence |
| --- | --- |
| AC-1 | Existing 0/1/3 AppTests; actual three and one factual-card Chrome journeys with unchanged comparison facts. |
| AC-2 | Actual explicit installed-model Chrome publication and bounded 3/1/0 replay; new demo publication/rerun regression; existing repair/invalid/unconfigured/timeout/unavailable/input/accounting suites. |
| AC-3 | Actual original manufacturer/rule/computed references in Chrome; mixed customer/sample/count/date, unsafe-link and semantic support AppTests plus frozen live replay. |
| AC-4 | Actual new search invalidates prior generation and adds no calls; focused Clear/evidence/settings/eligibility/time/late-publication/privacy regressions; demo rerun no-extra-call regression. |
| AC-5 | Dated native Mac screenshots/journeys, actual model/digest/parameters/usage, 3/1/0 replay, nine adversarial boundaries, genuine assessment and full checks. |

TDD Red: the new demo journey failed its validated-status assertion before the
settings patch. Green/refactored focused demo/explanation checks PASS (**22 tests**).
The broader explanation/semantic/generation/release matrix PASS (**102 tests**) before
the demo-only fix; its affected UI cases were rerun after the fix. Final `make check`
PASS: **894 offline tests**, Ruff, strict mypy, docs/diagrams, skill integrity, frozen
lock and hashed dependency exports. `git diff --check` PASS. Documentation/screenshots
have TDD N/A because they record observed evidence rather than executable behavior.

The [visual acceptance guide](../explanation-visual-acceptance.md) records repeatable
steps and evidence boundaries. No production UI, model prompt/schema/limits, source
permission, dependency, configuration setting, SQL migration or architecture change.
Rollback the two-line demo patch or stop the isolated demo; keep the last-valid catalog.
Final maintainer review/merge is still required; keep the story In review until verified.
