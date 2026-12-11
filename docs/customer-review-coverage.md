# Customer reviews in recommendations

[US-132](https://github.com/shuklasaket/cosmetics-product-advisor/issues/132)
extends the existing review import, analysis and deterministic ranking boundaries.
It does not add a retailer scraper or fabricate missing evidence.

## Finding reviewed products

In Form, enable **Has customer reviews**, choose **Collected reviews** or
**Analyzed reviews**, and set a minimum from 1 to 60 unique reviews (default 5).
Collected coverage needs no model. Analyzed coverage requires validated extraction.
The filter applies after the existing hard eligibility checks. Category, India
availability, budget, ingredient checks and exclusions are preserved; fewer than
five or zero reviewed matches remain explicit. Catalog Discovery remains an
unscored list under its original category/market/budget filters.

**Analyze reviews for these results** is temporarily hidden, together with its
action-specific guidance. The implementation is retained behind the internal
`SHORTLIST_ANALYSIS_UI_ENABLED = False` flag in `ui/review_coverage.py`; restore it
through a reviewed code change. Hidden actions do not dispatch inference, including
stale button state. Compatible cache reuse, collected/analyzed filters and the
coverage audit remain available.

When enabled, the action explicitly analyzes at most five eligible
products with imported reviews, including products hidden by an analyzed-only
filter. The whole action stops scheduling work at five minutes; each product
retains its six-call/one-repair and per-call timeout limits. Ordinary rendering
never sends `/api/chat`. When persisted extraction exists, one bounded local
`/api/tags` lookup in the Form verifies the configured model digest before reuse.
Changed evidence, model digest/settings, prompt, schema or support policy misses
the cache; corrupt findings fail validation. An unavailable model leaves raw
reviews and sample ratings readable. User requirements and derived personal views
remain session-only. Clear removes active session data, not public evidence caches.

The cards show source-wide rating/count separately from the **Sample customer
rating**, collected/analyzed counts and review ranking basis. A sample mean is
never presented as the retailer's aggregate. Missing source totals remain Unknown.
Benefits and drawbacks still need supported analysis; an absent drawback does not
establish that a product has none.

## Review scoring and fallback

`ranking-reviews-v3` retains the weighted comparative total
`0.35S + 0.30R + 0.20I + 0.15P`, hard eligibility and stable product-ID ties.
For a compatible current source-wide rating/count with analyzed coverage, the
existing aggregate smoothing and analyzed-coverage factor remain unchanged.
Otherwise real imported 1–5 sample ratings can support R independently of model
availability. With no compatible sample stars, supported analyzed positive,
negative or mixed sentiment can support R; unknown sentiment is excluded.

For `k` unique usable observations, let `x` be the sample mean normalized from
1–5 to 0–1, or the mean of positive=1, mixed=0.5, negative=0. The conservative
sample formula is `R = 100 * (k*x + 2.5)/(k+5) * coverage`. Five neutral
pseudo-observations temper a convenience sample. Coverage is 0.5 for fewer than
10 usable observations, 0.75 for 10–29, and 1 for 30+, with a one-band repetition
downgrade and a low floor. Zero usable observations gives zero, without applying
a positive prior. Thus five 5-star sample reviews give R=37.5, not 100.
The analysis-confidence label continues to count analyzed reviews; it is separate
from the scoring coverage factor. Scores are uncalibrated comparative evidence.

First calculate the normal fit-ranked list. If its top five contain no imported
customer reviews but other eligible reviewed products exist, automatically order
eligible products by: reviewed coverage present, descending R, analyzed count,
unique collected count, comparative total, then stable product ID. State this
fallback above the results. Unknown customer opinion remains unknown even when
coverage promotes a product. Unreviewed products can fill remaining positions
unless **Has customer reviews** is selected. If no eligible reviewed product
exists, explain the gap; never substitute an ineligible product.

## Maintained intake and coverage target

The operator target is at least five unique genuine reviews per regularly
recommended variant. Inspect **Customer review coverage → Show catalog review
coverage** for every catalog product, missing-to-target counts, dates and sources;
download its collection plan. The same read-only audit is available offline:

```sh
uv run --frozen python -m scripts.review_coverage
uv run --frozen python -m scripts.review_coverage --minimum 5 --require-complete
```

The second command exits nonzero until the entire catalog meets the target. It
does not silently remove uncovered products from the catalog or certify source
permission. The CLI does not inspect model caches: its analyzed count is null
with `analysis_checked=false`; the interactive audit can inspect compatible
validated caches using the configured local model digest. The retained,
separately authorized private sample has 35 reviews
across seven of 25 catalog products (four sunscreens, three moisturisers).
The remaining 18 require 90 additional unique reviews to reach five each. They
remain visible in the plan; no full-catalog review acceptance is claimed.

Use [review import](review-import.md) for exact-pack mapping, source permission,
anonymization and JSON preparation. `--mode merge` adds an approved source sample
without deleting unrelated evidence; `--mode refresh` replaces only the incoming
product/source pairs. Both require repeated `--approved-source` IDs and a reviewed
`--permission-reference`. `--dry-run` validates and previews the write without
changing reviews. These flags record operator attestations, not rights-holder
licenses or machine proof of authenticity. No URL triggers retrieval.

For the existing authorized private sample, after checking its manifest and backing
up the configured database:

```sh
uv run --frozen python -m scripts.import_reviews \
  data/local/prd04/reviews-v1-20261207.json --mode merge \
  --approved-source nykaa --approved-source nykaaman-private \
  --approved-source reviews:nykaa:18873612 \
  --approved-source reviews:nykaa:4524075 \
  --approved-source reviews:nykaa:654494 \
  --permission-reference 'Private local use approved in US-112; integration US-132' \
  --dry-run
```

Remove `--dry-run` only after reviewing the preview. The historical default
`--mode replace` retains its complete-sample replacement behavior; use it only
when intentionally replacing all evidence. Merge/refresh runs inside the existing
SQLite writer transaction, rejects conflicting stable IDs and older packages,
retains unrelated product/source records and preserves their collection dates.
Merge retains the oldest date for a continuing source sample; explicit refresh
can establish a newly reviewed source snapshot. Repeated identical imports are
unchanged. Failed validation/write preserves the prior sample. Incoming reports
describe the incoming batch; run the coverage audit for combined stored counts.

No new schema migration or dependency is required. Optional per-source
`collected_on` and `permission_reference` fields extend stored reviews-v1 metadata;
legacy samples remain readable in this revision. Keep private review text, approvals, runtime
databases/backups and execution reports ignored. Other checkouts must supply their
own authorized evidence. Earlier code does not understand v3 audit policies or
the new optional source metadata. Before rolling code back, preserve the current
database and restore the pre-intake backup to a new path through the
[documented recovery procedure](catalog-storage.md#back-up-and-restore), which
omits preference memory. Point the older app at that recovered path; do not
overwrite current evidence or restore deleted preferences from a raw SQLite copy.
