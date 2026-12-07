# Expanded private review evidence

The 7 December 2026 sample covers seven exact products. It preserves the 20
earlier sunscreen excerpts and adds five short, nonduplicate excerpts each
for three moisturisers. The maintainer approved this same-source expansion
for private local work in [US-112](https://github.com/shuklasaket/cosmetics-product-advisor/issues/112).
The [manifest](../../data/seed/prd04-review-evidence-20261207.json) contains
source and pack identifiers and hashes. The excerpt file remains ignored.

| Moisturiser | Review pack ID | Collected |
| --- | --- | ---: |
| Minimalist Vitamin B5 10%, 50 g | [4524075](https://www.nykaaman.com/minimalist-vitamin-b5-10percent-moisturizer/reviews/18876941) | 5 |
| Re'equil Ceramide and Hyaluronic Acid, 100 g | [654494](https://www.nykaaman.com/re-equil-ceramide-hyaluronic-acid-moisturiser-for-normal-to-dry-skin/reviews/654494) | 5 |
| CeraVe Oil Control Gel-Cream, 52 ml | [18873612](https://www.nykaaman.com/cerave-oil-control-gel-cream-lightweight-moisturizer/reviews/18873612) | 5 |

Each new review's variant ID matches the exact pack. Reviews attributed to
other pack sizes were excluded. Short excerpts were selected for inspectable
texture or skin-type evidence. This convenience sample skews positive, and
source-wide exact-pack totals remain unknown. The findings describe the sample.

The initial local replay exposed a validation error: a spaced `non` prefix
could leave a negated aspect eligible for a negative finding. Support policy
`review-support-v2` excludes the affected aspect before model dispatch and
revalidates it before publishing. The cache key includes the new policy and
legacy ranking handoff metadata remains readable. Synthetic regression cases
cover spaced and typographic separators and preserve valid positive evidence.

## Observed verification

The corrected run on the target Mac used installed `qwen3:4b`,
`review-extraction-v4`, and `review-support-v2`. All seven products had five
collected, unique and analyzed excerpts, no failures or unprocessed excerpts,
and Low confidence. Seven first attempts passed. All seven warm repeats
reused validated cache entries without dispatch. The Streamlit checks passed
for counts, cited findings and the cache path. The unsupported Minimalist
complaint disappeared, while explicit complaints in the existing sunscreen
samples still had supporting citations.

The focused suite passed 65 tests and full repository verification passed
953 tests. The Mac loopback check returned health `ok` and root HTTP 200
using a separate locally assembled database.

```sh
uv run --frozen python -m scripts.verify_review_release \
  /absolute/path/to/private/reviews-v1-20261207.json \
  --manifest data/seed/prd04-review-evidence-20261207.json --check-ui
```
