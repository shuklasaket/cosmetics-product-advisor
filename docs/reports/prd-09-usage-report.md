# PRD 09 usage and evaluation evidence

Current reconciliation (7 December 2026): the implementation/acceptance PRs below
were subsequently maintainer-merged. Historical pending statements describe the
recorded observation, not today's merge state. See the
[MVP acceptance audit](mvp-acceptance-reconciliation.md) for verified merges, reruns,
current issue/board status and the final PRD 09 documentation review boundary.

Executed 5 December 2026 on Apple M1 MacBook Pro (MacBookPro17,1), 8 GiB RAM,
arm64 macOS 26.5.2, Python 3.12.15, Streamlit 1.66.0.
Final strengthened live replay completed at 15:19:47 UTC (20:49:47 IST).
Scope: [US-099](https://github.com/shuklasaket/cosmetics-product-advisor/issues/99)
and [US-100](https://github.com/shuklasaket/cosmetics-product-advisor/issues/100).
This records implementation verification, not a tagged release or genuine-product
certification. The maintainer alone reviews and merges the open PR.

## Frozen evidence and scenario results

`data/evaluation/usage-v1.json` is fictional project-authored public test evidence with
separately labeled synthetic profiles. Assessment time: 19 October 2026 12:00 UTC.
Actual execution: 5 December 2026. No retailer was contacted and no genuine evidence
freshness or regulatory approval was renewed. The pack prints its SHA-256 and actual
case results, not expected outcomes presented as measurements.

Both offline controlled-response and live installed-model commands passed:

```sh
uv run --frozen python -m scripts.verify_usage_release
uv run --frozen python -m scripts.verify_usage_release --live-model qwen3:4b
```

| Case | Observed shortlist | Live model calls | Measured input tokens | Outcome |
| --- | ---: | ---: | ---: | --- |
| Oily sunscreen ₹800 | 3 | 2 | 2,714 | PASS; paired eligibility/scores/citations |
| Dry moisturiser ₹600 | 1 | 1 | 889 | PASS; dry-skin manufacturer support |
| Sensitive with explicit exclusion | 0 | 0 | 0 | PASS; confirmed match excluded, others require clarification |
| Very limited budget | 0 | 0 | 0 | PASS; over-budget reasons retained |
| Sponsorship-only change | 3 | 2 | 2,718 | PASS; identical eligible IDs/scores/order |
| Missing ingredient declaration | 2 | 1 | 1,171 | PASS; unverified product withheld |
| Source/API failure | 3 from frozen local evidence | 2 | 2,714 | PASS; recorded source outage bounded to three attempts, fallback explicit |

All published cards resolve to allowed claims/citations and preserve deterministic
selection/facts. Partial status remains visible for incomplete review coverage; a passing
scenario does not imply complete reviews on every candidate. Profiles enter as validated
intake artifacts; the separately executed conversation verifier covers natural-language
intake and clarification.

Twelve boundary checks PASS: tool/model/output ceilings; invalid handoff; unsupported
role capability; unsupported country; duplicates; conflicting prices; cross-session
preference reuse; preference deletion; invalid citations/prompt injection; and missing
required input/cancellation. The latter checks reuse the existing conversation and
explanation adversarial matrices. Routine tests additionally verify corrupt/absent
accounting, pending/denied/failed calls, zero/unknown totals, no UI dispatch, export
privacy and controller/attempt mismatch. A changed expected-count oracle causes an
observed failing pack rather than a false PASS.

## Measured A/B

Installed model `qwen3:4b`, digest
`359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`, Q4_K_M,
local loopback only. Temperature 0; review context 8,192; output cap 1,000; timeout 45 s.
The two fixed review IDs are `r-000` and `r-001`. Each arm executes two identical
workloads. B starts with an empty validated extraction cache, includes cold creation,
then revalidates/reuses it. No forced model unload; A precedes B.

| Measurement | A: raw, no summary reuse | B: cold creation + warm reuse |
| --- | ---: | ---: |
| Actual dispatched attempts | 2 | 1 |
| Measured input tokens | 1,416 | 708 |
| Measured output tokens | 234 | 117 |
| Summed attempt duration | 17,993 ms | 5,975 ms |
| Arm wall time including validation/cache work | 18,031 ms | 6,112 ms |
| Local API expenditure | $0 USD | $0 USD |
| Device/electricity cost | Unmeasured | Unmeasured |

Observed input reduction: `100*(1416-708)/1416 = 50%`, above the proposed 20% target.
Supported lightweight benefit, sticky complaint, source review IDs/sentiment, eligibility
and numeric scores were preserved. All four workload outputs also matched the frozen
critical-finding reference; equally incomplete extraction cannot pass by agreement. B warm phase made zero model calls and reported one
cached batch. These measurements include creation overhead; no repair was needed in
this live A/B. A separate test forces a cold-creation repair and records 0% savings,
truthfully missing the target. Unknown/zero denominators produce no percentage.

The comparison establishes reuse for this small repeated workload, not generalized
savings or a latency guarantee. Offline fixture token counts are not this measurement.
No second-model/hosted comparison occurred; model tiering remains unbenchmarked.

## Privacy, operation and acceptance boundaries

The consumer report uses `redacted-run-v1`: run/role/attempt/public-version/selected-ID
and aggregate outcomes only. Synthetic private sentinels, budget/exclusion fields,
matching reasons, prompts, model output and role payloads are absent from exports.
There is no new database migration, provider, preference field or persistent checkpoint.
Historical request/result metadata remains unknown; missing accounting cannot become a
successful zero-usage report. Local API cost stays $0; paid dispatch is absent.

The isolated `evaluation_demo.py` entry labels fictional evidence and a fixed clock,
uses only `data/local/prd09-demo/`, and leaves production `app.py` on current time and
reviewed rules. The startup/recovery, project overview and 11-minute demo guides are
linked from README. Earlier genuine catalog/review/permission/rule release gates remain
recorded with their existing parents; these checks do not certify them.

## Native Mac usage view and download

Native Chrome verification used the actual isolated demo and installed local model.
The complete sunscreen/oily/₹800 conversation produced three selected IDs, ten controller
transitions and a truthful partial outcome (one analyzed product, two without reviews).
Usage reconciled three dispatched calls, 3,078 measured input tokens, 596 output tokens,
52,696 ms summed attempt duration and 3,100 reserved output tokens. No new inference
started by opening Usage. A 500-pixel-wide window retained readable totals, grouped
attempts, expandable versions and the download control.

Keyboard navigation reached Download redacted JSON report. Chrome's receipt showed
`advisor-run-report.json`, 9.6 KB, Done. Reading the downloaded bytes confirmed all three
selected IDs, catalog/review/rule/policy versions, three attempts, ten transitions and
matching totals. Raw prompts, budget, skin/exclusion/preferences, matching details and
role payload fields were absent. This used synthetic example inputs only.

![Product-only narrow Usage view](assets/prd09-usage.png)

Browser bridge inventory/open returned unavailable; native Chrome through the existing
computer-use runtime completed the visual/download check. The screenshot contains only
the product UI; no unrelated browser content is included.

## Automated checks and TDD

Final `make check` PASS: 893 offline tests, Ruff formatting/lint, strict mypy (85 source
files including the demo entry point), documentation/draw.io structure, skill provenance,
frozen lock and hashed dependency exports. `git diff --check` PASS. Seventeen new focused
reporting/UI/replay/A/B cases pass, including real temporary SQLite and AppTest. No real
shopper data or live retailer was used. The report's fixed fixture SHA-256 is
`d0e27910edba6eba468d0c5a2d1a86c26fb589db7b80d62d2dd396e2565eafcf`.

Observed Red → Green: aggregation/report stubs failed focused behavioral tests before
implementation; missing stored-run API failed before its query; absent Usage navigation
failed AppTest before UI wiring; A/B/replay stubs failed before implementation; missing
terminal attempts exposed incorrectly complete totals before reconciliation; equal but
incomplete A/B findings failed the frozen-reference assertion before gold comparison.
Focused tests passed after refactoring; full checks passed afterward. Other added
boundaries were added during implementation without a separately recorded Red; no
unobserved test-first history is claimed. Documentation/demo bootstrapping was checked
with AppTest, full checks and actual Mac startup/download.
