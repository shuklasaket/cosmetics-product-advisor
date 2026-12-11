# Customer-review recommendation integration — 11 December 2026

[US-132](https://github.com/shuklasaket/cosmetics-product-advisor/issues/132)
implements the maintainer's five review-coverage improvements together with the
requested customer-review fallback. This is implementation evidence for an open
review; it is not maintainer acceptance, a release, or full-catalog review coverage.

## Genuine local execution

The configured recovered database had 25 products, no review sample, no cached
extraction and no selected source-wide ratings/counts. A complete private SQLite
backup was retained under ignored `database/.backups/` before intake. The existing
7 December private sample passed its text-free manifest/file-hash, review-ID and
exact-pack provenance preflight. An approved merge preview succeeded, followed by
an atomic import of 35 unique genuine reviews for seven products.

Configured local `qwen3:4b` was available. All seven products completed one first
attempt each under `review-extraction-v4` and `review-support-v2`: five unique and
five validated analyzed reviews per product, no failed/unprocessed reviews, Low
analysis confidence. The fresh cache replay reused one validated batch per product,
with zero new attempts. No review excerpt or model response is reproduced here.

The run used model digest
`359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`,
temperature 0, context 8,192, output allowance 1,000 and per-call timeout 45 seconds.
The seven recorded attempts measured 7,249 input and 2,025 output tokens, totaling
123,576 ms of attempt duration. All token counts were measured. Product extraction
caches were initially empty; model cold/warm state was not measured. The local API
cost is $0 and device cost remains unmeasured.

| Product | Unique / analyzed | Supported positive / negative aspects |
| --- | ---: | ---: |
| Aqualogica Glow+ Dewy Sunscreen 50 g | 5 / 5 | 1 / 0 |
| CeraVe Oil Control Gel-Cream 52 ml | 5 / 5 | 1 / 0 |
| Mamaearth Vitamin C Daily Glow Sunscreen 50 g | 5 / 5 | 0 / 1 |
| Minimalist Light Fluid SPF 50 Sunscreen 50 ml | 5 / 5 | 1 / 0 |
| Minimalist Vitamin B5 Moisturizer 50 g | 5 / 5 | 1 / 0 |
| Re'equil Ceramide & Hyaluronic Acid Moisturiser 100 g | 5 / 5 | 2 / 0 |
| Re'equil Ultra Matte Dry Touch Sunscreen Gel 50 g | 5 / 5 | 0 / 2 |

Separate fresh Form AppTest sessions for Sunscreen and Moisturiser used a fictional
INR 1,000 request, the five-analyzed-review filter, and existing hard checks. Each
produced one eligible genuinely reviewed recommendation. The adapter explicitly
forbade `/api/chat` during these checks; two `/api/tags` metadata checks and zero
inference calls were observed across the fresh sessions.

Native Chrome at the running loopback preview was refreshed and inspected. The
review filter, constrained shortlist, collected/unique/analyzed counts, supported
complaints, sample rating and source-wide Unknown fields were visible. Screenshots
were inspected locally; browser chrome contained unrelated personal tabs/bookmarks,
so those screenshots were not committed or uploaded. The original preview remains
running for maintainer review. No saved preference was changed by verification.

## Automated verification

Observed test-first Red: five ranking tests failed for missing sample scoring,
filter contract and fallback fields; cache reuse failed for the absent read-only
cached method; two intake tests failed for the absent maintained-intake arguments.
Their focused Green runs passed after implementation. Subsequent integration tests
cover explicit results analysis satisfying an analyzed-only filter, fresh-session
cache reuse, digest changes, count reconciliation, quality ordering, budget gates,
atomic source refresh, conflict rollback and deadline propagation. UI regression
tests were added after the initial UI implementation; no UI-first Red is claimed.

`make check` passed all 1,005 offline tests, Ruff, mypy (96 files), documentation/
draw.io checks, skill integrity and dependency exports. The latest required GitHub
CI result is recorded in the PR and story handoff. Existing controller failure tests
now compare against real sample stars without invented model findings; historical
v1/v2 audit parsing is retained alongside v3. Source aggregate mismatch/freshness
tests still forbid using incompatible aggregate evidence while permitting separately
labeled real sample evidence. No dependency or schema-version change was needed.

## Limits and recovery

The audit measures seven of 25 products at the minimum-five target. Eighteen
variants still need 90 additional permitted, exact-variant unique reviews. The UI
plan and offline completeness gate expose this deficit; this PR does not claim it
has collected those missing reviews. Only reviewed products can satisfy the
minimum-review filter, and only eligible products can enter the fallback.

Source-wide ratings/counts remain unknown where exact-pack aggregates have not
been verified. Sample means and supported sentiment do not fill those fields.
The sample is small and selected, and scoring v3 remains uncalibrated. Positive
and negative aspect counts describe the imported sample, not source-wide consensus.
Private-use authorization does not grant redistribution rights. A clean checkout
needs its own authorized local sample; restricted text is intentionally absent.

See [the coverage/intake policy](../customer-review-coverage.md) for scoring,
source approvals, repeated collection, cache identity, rollout and the pre-intake
backup recovery path. The maintainer alone performs final review and merging.
