# Product evidence and test data

Genuine consumer-facing records must have permitted use and traceable provenance. No product, price, review, ingredient list, or regulatory restriction may be invented to complete the catalog.

## Intake templates

Conversation turns, drafts, exclusions and results live only in the current
Streamlit session, with no history/checkpoint export. See the
[conversation privacy and reset guide](../docs/conversation-ui.md). Frozen
[synthetic acceptance cases](evaluation/README.md) must stay separate from genuine
catalog evidence.

The CSV files in [templates/](templates/) contain headers only; they are collection aids, not a loaded seed catalog or an implemented import API.

| Template | Purpose |
| --- | --- |
| [products.csv](templates/products.csv) | Stable product/variant identity across sunscreen and moisturiser |
| [sources.csv](templates/sources.csv) | Source identity, permitted access/reuse, attribution, and verification date |
| [facts.csv](templates/facts.csv) | Each sourced observation linked to product and source IDs |

For each real product, establish category, India availability, INR price/pack identity, claims, ratings/counts where available, ingredient declaration/completeness, sponsorship status, and fact-level provenance. A retailer price and manufacturer ingredient declaration require separate observation rows. Represent unknown values explicitly; do not substitute zero or false.

Use timezone-aware UTC dates. Monetary observations should store integer paise; the UI can format them as INR. `value_json` holds the typed field value, such as a JSON number, string, list, object, or null. The [catalog-v1 contracts](../docs/catalog-contracts.md) now validate these conventions
in memory. The [local JSON importer](../docs/catalog-import.md) loads catalog-v1
envelopes with explicit resolutions and complete permission metadata. CSV-to-contract
mapping remains manual; this command does not parse the intake templates.

PRD 02's [approved-source registry](../docs/approved-source-registry.md) is a separate
authorization boundary for retrieval. A catalog-v1 source observation does not by itself
authorize network access. No enabled connector registration is committed by US-034;
operator/data review is required before a later adapter can be enabled.

## Collection policy

1. Check the source's access/reuse conditions and record the reference, attribution, and check date.
2. Verify the exact formulation/pack variant; do not combine mismatched ratings, ingredients, and prices.
3. Keep conflicting observations and their sources. Resolve them explicitly using the release's policy.
4. Collect only permitted review text and necessary metadata; remove unnecessary reviewer identifiers.
5. Regulatory data needs exact authoritative references and domain review before PRD 03 uses it.

The bounded, source-reviewed India rule manifest used by PRD 03 is kept separately in
[`rules/`](rules/README.md). It contains only typed, applicable rules with exact source
sections and review dates; it never contains personal exclusions or screening results.

The versioned [India genuine catalog](seed/README.md) contains 25 reviewed products:
twelve sunscreens and thirteen moisturisers. The header-only templates do not add to
these counts. Its separate payload-free release-evidence fixture records five exact
reviewed Open Beauty Facts mappings and accepted outcomes. The original PRD 02 freshness gate passed on 26 November 2026; current-time checks
expire old price/availability evidence as designed. Live refresh does not renew
selected facts. For the five-product live/cache and dated freshness evidence,
see the [PRD 02 release report](../docs/reports/prd-02-catalog-release-report.md).

## Storage and fixtures

`data/local/` is ignored for local imports and working copies. Only verified material
whose redistribution is allowed belongs in committed seed data. The committed starter
seed records its maintainer-approved non-commercial factual-use boundary and attribution
beside the dataset.

Tests use temporary directories/databases and labeled synthetic profiles or recorded responses. Synthetic product/review fixtures must stay in test fixtures and never appear as genuine catalog entries. Raw user conversations, current budgets, avoid lists, and medical details must not enter committed fixtures, databases, logs, or exports.

The PRD 04 genuine review sample is **private local evidence**, separately authorized
by the maintainer on 6 December 2026. Its 20 excerpts and intake receipts stay under
ignored `data/local/prd04/`; the original eight-review file remains intact. The
text-free [acceptance manifest](seed/prd04-review-evidence-v1.json) is metadata, not
a redistributable review dataset or a runtime source registration. It binds the local
file hash, records the permission boundary and exact new source pack/review IDs, and
defines expected supported findings. No reviewer names/profiles or review excerpts
belong in that manifest, the public report or Git. See the
[private intake and verification procedure](../docs/review-import.md).

Local review samples belong in ignored `data/local/` and are imported with the
[review import guide](../docs/review-import.md). The eight-review Nykaa sample used
for US-064 is a maintainer-authorized private test input, not a source-wide
redistribution approval or committed seed. Keep source links and dates, remove
reviewer identifiers, and do not put raw review excerpts in Git history.

## Local persistence

The [catalog storage and recovery guide](../docs/catalog-storage.md) documents schema v1,
complete snapshot writes, immutable evidence history, explicit migrations and backup/restore.
Validated public catalog/review evidence and separately allowlisted usage/score
artifacts belong there; requests and detailed personal reasons remain in memory.
See the [ranking audit guide](../docs/ranking-comparison.md) for schema v7. The
[JSON importer](../docs/catalog-import.md) validates and merges local batches;
the CSV templates are collection aids. Storage/import tests use synthetic temporary
databases and do not establish a genuine seed.
Generated databases, journals and backup directories must remain uncommitted.

The [recommendation controller](../docs/recommendation-controller.md) adds schema-v8
redacted stage/counter events only. Request payloads, conversations, budgets,
exclusions and raw graph checkpoints remain forbidden in persistent stores.


Schema v9 adds one [reviewed local preference profile](../docs/preference-storage.md)
with only INR, India and matte/natural/dewy finish. Only an explicit session-recorded
reviewed save action may write it; roles have no preference tools. App-managed
catalog backups omit this profile to prevent deletion replay. All other personal
inputs remain session-only. The preferences UI/release checks follow separately.
