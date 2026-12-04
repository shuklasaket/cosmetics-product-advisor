# PRD 06 explanation integration verification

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
