# PRD 04 — Evidence-Backed Customer Review Analysis

Status: Implemented; scoped local acceptance reconciled 7 December 2026 · Dependencies: [PRD 01](01-catalog-and-search.md) · Source: report §§2, 4–5, 13, 15–17

See the [dated acceptance reconciliation](../reports/mvp-acceptance-reconciliation.md)
for maintainer merges, verification evidence and continuing data/model limits.

## Problem and outcome

An average rating hides recurring complaints, limited coverage, and feedback relevant to a skin type. Shoppers need a concise summary that can be checked against genuine review evidence.

**Minimum deployable increment:** a review-analysis tab on product details that runs a compatible local Ollama model over permitted review samples and displays validated findings and coverage.

**Smallest delivery path:** import a small, permitted review sample for known variants,
deduplicate and batch it in Python, then use one configured local Ollama model for
structured extraction. The Review Evidence role receives only permitted review evidence
and returns a typed candidate artifact; Python validates and aggregates it. Cache only
validated public-evidence extraction keyed by its inputs. One model adapter and the
existing SQLite database are sufficient; a scraper, reviewer profile store, and
general model-routing framework are outside this increment.

## Goals and scope

- Link every displayed benefit/complaint to the review evidence supporting it.
- Distinguish a source's total review count from collected, deduplicated, analyzed, and explicitly skin-type-relevant counts.
- Complete local analysis within declared context/call bounds and expose honest failure states.

Include genuine, attributed review imports and one local model. Do not claim fake-review detection, infer reviewer skin type from sentiment, collect reviewer profiles, or depend on a live retailer scraper.

## Must-have requirements

| ID | Requirement and acceptance condition |
| --- | --- |
| REV-01 | Import permitted reviews with product/variant ID, stable review ID, source URL/reference, collection date, allowed excerpt/text, rating if present, and explicitly supplied skin-type metadata. Keep source aggregate rating/count distinct from the sample. Strip reviewer identifiers unnecessary for analysis. |
| REV-02 | Validate review-product mapping and remove exact duplicates before analysis. Flag near-duplicate patterns as a confidence limitation without declaring fraud. Report collected, unique, analyzed, and failed/unprocessed counts consistently. |
| REV-03 | Connect the Review Evidence role to a locally configured Ollama model selected for the target MacBook. Its fixed protocol accepts only permitted review evidence and returns no tool request. Document installation, model configuration, and health check. A missing/unavailable model leaves raw sourced review evidence viewable and shows analysis unavailable. |
| REV-04 | Analyze batches sized to context capacity; proposed initial limits are 20 reviews per batch, 60 unique reviews per product, six model calls per product including validation retries, and 1,000 output tokens per call. Use deterministic sampling and record exclusions/truncation. Attribute model, tokens where available, duration, outcome, and role/protocol version to each attempt. |
| REV-05 | Validate the Review Evidence role's structured sentiment, positive/negative aspects, explicit skin-type mentions, and supporting review IDs with Pydantic. Reject unknown evidence IDs or unsupported claims. Allow at most one controller-governed repair attempt within the call cap; persistent invalid output produces unavailable/partial analysis rather than invented findings. |
| REV-06 | Aggregate validated findings in Python. Display recurring aspects only when supported by at least two unique analyzed reviews; label single-review observations individually. Proposed confidence bands: low for fewer than 10 unique analyzed reviews; medium for 10–29; high for 30+; downgrade one band for a flagged repetitive sample. Always show coverage and missing-data limits alongside the band. |
| REV-07 | Show an overall summary and feedback explicitly relevant to the selected skin type. Link findings to review sources and counts; absent explicit skin-type evidence produces “not established.” Empty reviews and missing ratings stay unknown, never neutral/positive sentiment. |
| REV-08 | Treat all reviews as untrusted data. Embedded instructions cannot change tools, eligibility, ranking, model settings, or role routing. Cache validated per-review/batch extraction by evidence hash, model, prompt, schema, role, and protocol versions; derive user-specific views in session so exclusions and raw user text are not persisted. |
| REV-09 | Audit every catalog variant against a minimum-five unique genuine-review collection target. Show covered/uncovered products, dates, sources and missing counts; export a text-free collection plan. Reviewed-only recommendations must meet the shopper's collected/analyzed minimum; missing coverage cannot be fabricated or counted as full-catalog acceptance. |
| REV-10 | Support maintained operator intake with approved source IDs and a recorded permission reference. Preview without changing reviews; merge new evidence or explicitly refresh selected product/source pairs atomically while preserving unrelated records, collection dates and the last valid sample on failure. Reject changed stable review identities; deduplicate before scoring. No unrestricted collector is enabled. |
| REV-11 | Reuse compatible persisted validated extraction in new Form/detail sessions without inference on rendering. Verify current model digest through bounded local metadata lookup when extraction exists; changes or corrupt batches miss. Offer explicit analysis for up to five eligible reviewed products, including products hidden by analyzed-only filters, under a shared five-minute scheduling deadline and existing per-product bounds. Keep raw reviews and real sample stars readable on model failure. |

The US-132 follow-up adds REV-09–11 for maintainer review; historical acceptance
above remains scoped to its executed sample. See the
[coverage and intake contract](../customer-review-coverage.md). The retained sample
has 35 reviews across seven of 25 products; all-product coverage is a collection
target with measured deficits, not an already satisfied release gate.

## Release verification

Launch the updated app, open a genuine sourced review sample, and run local analysis. Check a recurring benefit, a recurring complaint, a single observation, and an explicit skin-type mention against their evidence IDs. Repeating an unchanged analysis should reuse a valid cache entry; changing evidence/model/prompt invalidates it.

Exercise duplicate text, no reviews, mixed sentiment, a malformed model response, an unavailable Ollama service, and an instruction embedded inside a review. Confirm count reconciliation, bounded calls, honest partial results, and unchanged application controls.

## Success measures

- 100% of displayed findings resolve to existing supporting review IDs.
- Duplicate reviews add zero weight to recurring-aspect counts.
- 100% of model calls have a run/product reference, duration, and usage status; unavailable token counts are labeled unknown.

## Dependencies and decisions

Data/operator confirms permitted review access and a proposed minimum of five genuine reviews for at least four catalog products; sparse products may remain sparse. Engineering selects and smoke-tests the model on the target machine before release. The controller/role protocol and redacted event fields are a shared dependency with PRDs 05–09; this release remains directly callable. Confidence bands are proposed coverage heuristics, not probabilities of truth; their counts and limitations remain visible.

**Private evidence decision — 6 December 2026 (US-105):** the maintainer confirmed
“I am using it for private work. You may proceed.” The original eight-review private
test authorization in issue #64 is extended to a 20-review/four-product local sample,
five unique excerpts per existing variant. Restricted text and intake receipts stay
under ignored `data/local/`; the versioned acceptance manifest/report contain only
hashes, provenance, evidence IDs and derived results. This resolves the reuse decision
for the requested private local work. It does not grant redistribution permission or
authorize review collection through the existing factual-only source registry.
Distribution outside this boundary needs a separate rights-holder permission record.
The selected installed local model is `qwen3:4b` on the current Apple M1/8 GB MacBook;
see the [executed private evidence report](../reports/prd-04-review-evidence-report.md).
The acceptance PR stays open for maintainer review; neither the story nor PRD is Done
until the maintainer's actual merge and full acceptance are verified.
