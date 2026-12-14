# Ranked shortlist, comparison and audit

[US-075](https://github.com/shuklasaket/cosmetics-product-advisor/issues/75)
integrates [PRD 05](requirements/05-ranking-and-comparison.md) with the structured
form. The [eligibility service](ranking-eligibility.md) and
[frozen scoring policy](ranking-scoring.md) remain the only ranking authority.
See the [observed integration report](reports/prd-05-ranking-report.md) for evidence
and pending release gates.

## Shopper workflow

Select category, skin type, INR ceiling, optional exact ingredient exclusions and
texture/finish preferences, then select **Find products**. The ranked shortlist
contains at most five eligible products. Partial and zero results are honest outcomes;
the app keeps all constraints. Edit and resubmit the form to retry.
[US-124](https://github.com/shuklasaket/cosmetics-product-advisor/issues/124)
introduced the **Product results** summary above the detailed shortlist.
[US-130](https://github.com/shuklasaket/cosmetics-product-advisor/issues/130)
uses four columns in this exact order, removing the duplicate Matching products column:

1. **Catalog Discovery** — all existing category/India-availability/budget matches,
   ordered by product name then stable ID. These products are unscored; discovery
   does not establish ingredient eligibility.
2. **Ranked Shortlist** — up to five eligible recommendations in score order,
   including each total comparative score out of 100.
3. **Withheld Products** — at most five excluded products in stable product-ID order.
4. **Requires verification** — at most five verification-required products in stable
   product-ID order.

[US-128](https://github.com/shuklasaket/cosmetics-product-advisor/issues/128)
adds brief definitions of all four groups before the table, including why products
are withheld or require verification. Comparative-score limitations also appear
before the table. The duplicate **Ranked shortlist** heading and introductory
paragraph below the table are removed; recommendation cards, comparison and
explanation controls remain available.

Rows across columns are independent lists; a discovery product can also appear in
its corresponding eligibility column. An empty list shows **None**; shorter lists
have blank trailing cells. Each product shows its numbered brand/name and a
**Product URL** link. Only Ranked Shortlist includes scores. Withheld and verification
numbers are for navigation, not recommendation ranks.
Verified manufacturer product references are preferred, then other verified
product references. Missing usable HTTPS links display **URL unavailable**. No
technical IDs, reason codes or detail controls appear in the summary table.
Policy reasons remain in the session-only eligibility handoff. Sponsorship and
model text cannot promote withheld or verification products.
[US-134](https://github.com/shuklasaket/cosmetics-product-advisor/issues/134)
places **Side-by-side comparison** immediately after the summary table, followed
by **Recommendation details** with the detailed shortlist cards and explanation
controls. The comparison and details heading appear only when recommendations exist.
**Catalog Discovery** appears only in the summary table; the separate bottom discovery
cards and their **View details** buttons are removed. The table retains its sourced
product links. Discovery in the summary is reloaded with the submitted filters on
each ranking rerun rather than retaining an older discovery snapshot.

[US-107](https://github.com/shuklasaket/cosmetics-product-advisor/issues/107)
introduced the compact withheld renderer retained by the hidden conversation. Its
**Withheld products** and **Requires verification** sections remain separate. The controller
publishes only the five public identity/link summaries from its assessed snapshot;
rerendering never reloads withheld names or links from a newer database. Unsafe
references remain inert, and source-controlled names render as literal text.
[US-109](https://github.com/shuklasaket/cosmetics-product-advisor/issues/109)
applies the same renderer, safe link selection and snapshot-bound summaries to
verification-required products. Each section has its own stable five-item cap.
The summaries add no model calls, persistence or change to eligibility/scoring.

[US-146](https://github.com/shuklasaket/cosmetics-product-advisor/issues/146)
groups the comparison into eight rows: identity/variant, price/pack with source and
checked date, declared skin-type claims, customer feedback, ingredient status,
sponsorship, total score and component scores. Customer feedback combines source-wide
ratings/counts, review coverage, sample ratings and supported observations. Source-wide
ratings and collected-sample ratings remain explicitly distinguished.

Each recommendation card numbers its main fields: **1. Product / variant**,
**2. Price / pack**, **3. Sponsorship**, **4. Why this recommendation — Fit**,
**5. Customer feedback**, **6. Ingredient checks** and **7. Comparative score**.
The combined fit heading replaces two consecutive headings; Customer feedback holds
rating/coverage and findings without a separate Source rating heading. Score breakdown
is a detail within Comparative score. Field labels remain bold native headings at
1.25 times body size. Detail sentences use literal-text bullets, so source Markdown
and HTML remain inert. Blank/missing values explicitly show **Not Available**;
zero counts and scores remain values. Unavailable findings retain their uncertainty
and absence-of-findings disclosures. This layout also applies to factual fallback
and the shared explanation renderer (numbered from Fit when used alone).

Feedback retains supported benefits and drawbacks, supporting review counts and
sample attribution. Manufacturer claims remain attributed claims. Ingredient and
score limitations stay beside their facts. Provenance, policy versions and evidence
IDs remain in the collapsed evidence section.

One collapsed **Original evidence** section holds claim-to-source references, dates,
exact rule sections, sample/counts, selected catalog observations (including the full
ingredient declaration), provenance and calculation details/weights. Each citation is
listed once, retaining its supported claims. HTTPS sources have safe link buttons;
other references and source text stay inert. Missing explanation evidence retains
current factual cards and source links. Neither presentation nor generation changes
selected products, order, scores, prices or screening. Scores remain comparative,
proposed and uncalibrated; they do not establish effectiveness, safety probability
or pack-normalized value.

Ranking loads current complete catalog evidence and refreshes the public rule
manifest on every full rerun. It recalculates at current UTC time without a shared
cache or a saved ranking. Changed inputs received on a rerun invalidate the old
view until resubmission. Source, rule, settings and freshness changes cannot reuse
an earlier result. Clear removes the private request/results, inputs, selected
detail and active review runs. Detail screening uses the same submitted exclusions.

Review analysis remains explicit in product details. **Analyze reviews for these
results** is temporarily hidden with its guidance; its bounded implementation is
retained behind an internal UI flag. Ranking also rehydrates compatible persisted
extraction in a fresh session, resolving the installed model digest with a bounded local metadata
lookup only when extraction exists. Rendering makes no inference request.
Findings are revalidated against imported evidence. Missing/failed analysis leaves
raw reviews and real sample ratings usable; unsupported benefits stay unavailable.
The optional minimum collected/analyzed review filter and automatic customer-review
fallback preserve all hard constraints. Source aggregates and sample statistics
are separate. See [US-132 coverage and policy](customer-review-coverage.md).

## Audit and migration

Stop the app and explicitly run the existing migration before using this revision:

```sh
uv run --frozen python -c 'from repositories.catalog import migrate; from schemas.settings import Settings; migrate(Settings().database_path)'
```

Schema v7 adds `ranking_audits` without changing catalog, review or cache payloads.
The existing migration validates and backs up the older catalog before applying
transactional DDL/version changes. Repeating it is a no-op. The app never migrates
implicitly. Keep the returned pre-upgrade backup and follow the
[storage recovery procedure](catalog-storage.md#back-up-and-restore).

Only `result.audit_artifact()` crosses the persistence boundary. Its schema allows
role/contract, public catalog/review/rule/eligibility/scoring-policy versions and
product IDs with S/R/I/P/total numeric values. Decimal text remains exact; display
rounding never changes ranking or storage. The repository revalidates this separate
contract and rejects a full result. The content hash deduplicates identical public
artifacts, including ordinary reruns. It is not a private request identity or a
mechanism for replaying shopper requests.

Budget, skin type, raw preferences/exclusions, conversation, request fingerprints
and detailed personal reasons never enter this table, logs or exports. Failed
ranking writes no successful audit; an audit-storage failure suppresses the current
recommendation view and emits fixed recovery guidance. No previous success is
published, and the catalog remains intact. Discovery remains independently usable.
Do not log caught exception payloads or serialize full session state.

## Checks and rollback

```sh
uv run --frozen pytest tests/test_ranking_ui.py tests/test_ranking_audit.py tests/test_ranking_release.py
uv run --frozen python -m scripts.verify_ranking_release database/advisor.db
make check
```

The replay command reads an existing database, evaluates four fixed public PRD
examples twice, and emits allowed score/version artifacts plus aggregate counts.
It accepts no private request input, performs no writes/model calls/source fetches,
and never certifies release approval. `checks_passed: true` means the replay checks
ran consistently; `release_certified: false` records outstanding policy/data gates.
Synthetic edge vectors and genuine demonstrations remain separate.

To roll back code, stop the app, preserve the v7 database and backup, and restore
the pre-upgrade database with the matching prior application to a new path. Point
`ADVISOR_DATABASE_PATH` at the verified recovery file and restart. Do not downgrade
`user_version`, drop tables or overwrite a live database. No dependency or settings
change is required by this integration; hosted inference remains disabled.
