# PRD 04 private genuine review evidence

Current reconciliation (7 December 2026): the implementation/acceptance PRs below
were subsequently maintainer-merged. Historical pending statements describe the
recorded observation, not today's merge state. See the
[MVP acceptance audit](mvp-acceptance-reconciliation.md) for verified merges, reruns,
current issue/board status and the final PRD 09 documentation review boundary.

Acceptance prepared on 6 December 2026 for
[US-105](https://github.com/shuklasaket/cosmetics-product-advisor/issues/105), under
[PRD 04 / #63](https://github.com/shuklasaket/cosmetics-product-advisor/issues/63).
The implementation PR remains open for maintainer review and merge. This report
does not mark the story or parent Done or imply a published release.

## Permission and retained evidence

The maintainer confirmed in the implementation session: “I am using it for private
work. You may proceed.” This extends the original eight-row private-test decision
recorded in [US-064](https://github.com/shuklasaket/cosmetics-product-advisor/issues/64).
The accepted use is private local work. Redistribution permission is **not granted**;
no rights-holder grant, general license or legal conclusion is invented.

The expanded sample and intake receipts are retained at
`data/local/prd04/reviews-v1.json` and `data/local/prd04/intake-receipts.json` in the
operator's original checkout. Both are ignored. The original `data/local/reviews-v1.json`
is preserved. The public [manifest](../../data/seed/prd04-review-evidence-v1.json)
contains permission scope/reference, attribution, hashes, source review/pack IDs and
acceptance expectations; it contains no excerpts, reviewer names or profile data.
Permission and source authenticity are operator attestations, not facts a hash proves.

Sample ID: `nykaa-four-sunscreens-private-2026-12-06`.
Exact file SHA-256:
`89bd9141b2f0f6d87df8b18337f4cbb33396d965b9aaebca5b44edc142425277`.

| Existing catalog variant | Collected | Unique | Analyzed | Failed | Unprocessed | Confidence |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Minimalist Light Fluid SPF 50, 50 ml | 5 | 5 | 5 | 0 | 0 | Low |
| Re'equil Ultra Matte Dry Touch SPF 50, 50 g | 5 | 5 | 5 | 0 | 0 | Low |
| Mamaearth Vitamin C Daily Glow SPF 50, 50 g | 5 | 5 | 5 | 0 | 0 | Low |
| Aqualogica Glow+ Dewy SPF 50+, 50 g | 5 | 5 | 5 | 0 | 0 | Low |

The 12 added records retain stable anonymous source review IDs. Exact source child
IDs are Re'equil `528137`, Mamaearth `9279640` and Aqualogica `5009759`, all 50 g.
Public parent pages also show other packs; mismatched child IDs were excluded.
The initial eight reviews retain their prior verification reference and identifiers.
Source aggregate counts remain unknown: parent-page ratings are not exact-variant
review totals. This is a small purposive sample, not a representative product survey.

Source references: [Minimalist](https://www.nykaa.com/minimalist-light-fluid-spf-50-face-sunscreen/reviews/20540004),
[Re'equil](https://www.nykaaman.com/re-equil-ultra-matte-dry-touch-sunscreen-gel-spf-50/reviews/8425811),
[Mamaearth](https://www.nykaaman.com/mamaearth-vitamin-c-daily-glow-sunscreen/reviews/9279642),
[Aqualogica](https://www.nykaaman.com/aqualogica-glow-dewy-sunscreen-with-papaya-vitamin-c/reviews/10593377).
New rows were selected from a bounded manual read of public source responses,
including lower ratings, after permission confirmation. No retailer collector or
network dependency was added to the application or acceptance verifier. Full source
responses/profiles are not part of the retained sample or committed evidence.

## Executed genuine findings

The installed `qwen3:4b` generated these findings; Python independently validated
the closed vocabulary, same-product IDs, source support and aggregation.

| Check | Supporting review IDs | Result |
| --- | --- | --- |
| Recurring benefit: lightweight, Minimalist | `nykaa-minimalist-20260813`, `nykaa-minimalist-20260720` | Two unique reviews; PASS |
| Recurring complaint: greasy, Re'equil | `nykaa-review-37133073`, `nykaa-review-25055114` | Two unique exact-50g reviews; PASS |
| Single observation: drying, Re'equil | `nykaa-review-25405279` | One unique review; PASS |
| Single observation: sticky, Mamaearth | `nykaa-review-36070694` | One unique review; PASS |
| Explicit oily relevance, Minimalist | `nykaa-minimalist-20260824` | Imported explicit metadata retained; PASS |

All displayed support IDs resolve to sample records and their source references.
No skin type is inferred from sentiment. Ratings, medically relevant claims and
unrecognized language do not become unsupported aspect labels. Confidence stays
low because each product has five unique analyzed reviews.

## Model, cache and recovery

Target: MacBookPro17,1, Apple M1, 8 GB unified memory, macOS 26.5.2 arm64, Python 3.12.15,
uv 0.13.1, Streamlit 1.66.0. Model: Qwen3 4B Q4_K_M,
digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`.
Settings: temperature 0, context 8,192, output cap 1,000 tokens, timeout 45 seconds,
at most six calls/product including one repair, `review-evidence-v1`,
`review-candidate-v1`, `review-support-v1`, prompt `review-extraction-v4`.
The extraction cache starts empty; model memory is not forcibly unloaded.

The initial prompt-v3 run correctly failed acceptance: Mamaearth returned unsupported
moisturizing/hydrating synonyms and positive sentiment without allowed aspects on
both permitted attempts. Minimalist needed one repair. No rejected candidate was
published or cached. A bounded diagnostic reproduced the unsupported fields.
Prompt v4 adds exhaustive per-review sentiment options and an explicit unknown-only
example for metadata-only/favorable but unsupported language. Validation, allowed
aspect vocabulary, evidence, model and call limits were preserved. Existing v3 cache
entries miss under v4; historical v1–v3 attempt records remain readable.

The subsequent full genuine run passed all four products. The final rerun with
UI verification at 08:59:10 UTC (14:29:10 IST) again passed every product on the
initial attempt, with no repair:

| Product | Measured input tokens | Measured output tokens | Call duration (ms) | Warm model calls | Warm cache hits |
| --- | ---: | ---: | ---: | ---: | ---: |
| Aqualogica | 1,025 | 285 | 15,814 | 0 | 1 |
| Mamaearth | 1,027 | 285 | 16,119 | 0 | 1 |
| Minimalist | 1,042 | 298 | 16,461 | 0 | 1 |
| Re'equil | 1,056 | 293 | 16,299 | 0 | 1 |

Input/output usage is measured from Ollama; local API expenditure is $0 and device
cost is unmeasured. These are observed timings, not a performance guarantee.
Changed evidence, model, prompt, schema, role, protocol and support-policy identities
missed the actual extraction cache. The unchanged warm runs matched validated
findings and counts, dispatched no calls and created no fictitious usage events.

## Reproduction and verification

From this branch, with the retained private sample and installed local model:

```sh
uv run --frozen python -m scripts.verify_review_release \
  /absolute/path/to/original-checkout/data/local/prd04/reviews-v1.json \
  --check-ui > /tmp/prd04-release-report.json
uv run --frozen pytest tests/test_review_release.py tests/test_review_validation.py
make check
```

The verifier preflights hashes/scope/provenance/coverage, imports the validated
snapshot into a temporary database and returns a nonzero exit code if expected
genuine findings, complete counts, ledger reconciliation or cache checks fail.
`--check-ui` runs the existing Streamlit review widgets against that validated
cache, checks counts/confidence/findings/source URLs and forbids fresh model calls.
It exports only metadata and derived results. Temporary runtime state is removed;
the consumer database and original private sample are unchanged.

Focused offline tests cover invalid permission/synthetic designation, hash/text or
pack mismatches, absent complaint, duplicate/empty evidence, unavailable/partial
model output, missing findings, sanitized CLI failure and multi-source counts.
These fixtures and controlled model responses are explicitly synthetic; genuine
acceptance is the separately executed local run above.

Final genuine `--check-ui` execution: PASS for all four products. Existing widgets
displayed complete five-review counts, low confidence, the expected recurring/single
findings and matching source URLs, with explicit skin relevance or not-established
states as applicable. UI checks reused actual validated caches; fresh chat requests
were forbidden. The redacted final JSON and earlier failed/v4 reports are retained
alongside the ignored sample. A separate genuine database also launched the full app
at `127.0.0.1:8544`: health `ok`, root HTTP 200. No consumer database was overwritten.

TDD: observed 14 initial failures for the absent verifier and duplicate per-product
import counts, then Green. The prompt-boundary regression failed with zero accepted
reviews before the v4 change, then passed with unknown sentiment and explicit skin
metadata. Optional UI verification failed for the missing option, then passed over
the real widget path. Additional known-total/CLI/legacy-version regressions were
added without separately recording Red; no unobserved chronology is claimed.

Final `make check`: PASS, 919 offline tests, Ruff format/lint, strict mypy over
88 files, documentation/draw.io links, skill integrity and locked dependency/export
verification. The first full run timed out in an existing conversation AppTest
while concurrent live-model/preview work was running. That test passed in isolation;
the sequential complete rerun passed in 47.54 seconds. `git diff --check` passed.

Browser visual inspection is unavailable in this session because the browser access
host could not open a tab. AppTest checks widget content and interactions, not layout.
No layout changes are made by this story. The maintainer retains final UI/PR review.

Recovery: retain the last valid ignored sample and consumer database. Normal import
continues to replace a complete sample transactionally and preserve prior evidence
on invalid/write failure. No migration/configuration/dependency change is required.
Reverting the prompt change causes a versioned cache miss; keep usage history.
The private source decision must be revisited before any wider reuse/distribution.
