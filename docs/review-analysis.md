# Bounded local review extraction

US-065 implements the local dispatch boundary for [PRD 04](requirements/04-review-analysis.md).
Sourced reviews remain readable without Ollama. Extraction produces **untrusted candidates**;
US-066 validates support, permits one caller-authorized repair and caches validated public
extraction. US-067 aggregates validated findings and displays coverage, confidence and source links. Unvalidated
candidates are never displayed or persisted.

## Setup and health

Install Ollama from its [official distribution](https://ollama.com/download/mac), then run
`ollama pull qwen3:4b` and start the Ollama service (`ollama serve` if it is not already running).
The story records the selected qwen3:4b smoke evidence for the target M1 MacBook Pro with 8 GB
memory. A downloaded model is an external local prerequisite, not a Python package dependency.

Back up and explicitly migrate the existing database using the
[storage procedure](catalog-storage.md). Import the [permitted review sample](review-import.md).
In a local `.env`, set `ADVISOR_OLLAMA_MODEL=qwen3:4b`; use `.env.example` for the remaining
settings. Defaults: loopback `http://127.0.0.1:11434`, context 8,192 tokens, output at most
1,000 tokens, and a 45-second per-call timeout. Configuration permits context 4,096–32,768,
output 1–1,000, and timeout 1–60 seconds. Context must fit the installed model and available RAM.
Only HTTP loopback origins are accepted; credentials, paths, redirects and environment proxies
are disabled. No hosted fallback exists.

Run `make run`, search for a product, and open its details. **Read sourced reviews** works with
no model configured. **Check local analysis** checks `/api/tags` for the exact configured model.
**Analyze customer reviews** makes bounded `/api/chat` requests on explicit action only;
ordinary rendering sends no model request. On failures the raw evidence stays readable.
Model responses are not printed in the UI or logs. When caching is enabled, `/api/tags` resolves the installed model digest before cache lookup.
Missing digest disables caching for that run. The digest and inference settings participate
in cache identity; model attempts record the resolved digest when available.

## Contract and limits

`services/review_analysis.py` directly composes the local adapter, reviews-v1 sample and usage
repository. The protocol is `review-evidence-v1`, prompt `review-extraction-v4`, support policy
`review-support-v2`, candidate schema
`review-candidate-v1`, role `review-evidence`. Only review ID, permitted excerpt and explicit
skin types are dispatched. Each candidate has a review ID, sentiment, positive/negative aspects
and explicit skin types. Schema, complete batch ID coverage and duplicate IDs are checked;
support is independently checked against a conservative vocabulary (see below). Tools are neither supplied nor executed.

Python deduplicates source/text and stable IDs, sorts by review ID, and selects at most 60 unique
reviews per product. It greedily packs at most 20 reviews per batch within the configured context.
A conservative UTF-8 byte allowance includes schema, prompts and framing plus reserved output;
it is an input-bound estimate, never reported as measured usage. Oversized individual excerpts
are excluded rather than silently truncated. At most six calls are dispatched per product run, including repairs; remaining batches
are unprocessed. `authorize_repair=True` allows one repair per entire product run after invalid
output, with the same fixed prompt and evidence. It never includes the rejected response; a fixed repair reminder asks the model to recheck
exact labels, IDs, sentiment and explicit metadata. The input bound reserves that reminder.
The default permits no repair. Failed HTTP calls and timeouts are not retried.
Every explicit extraction action creates a new run with a five-minute deadline. The service also
accepts a cancellation signal, stops new dispatch and discards cancelled or late candidates.

The UI separates unique, submitted, candidate, failed and unprocessed counts. `candidate + failed +
unprocessed = unique`. Unprocessed includes sampling/context/call-budget exclusions and unavailable
model work. Duplicates are separate, and truncation is zero because no excerpt is cut. These are
extraction counts; they do not claim semantically validated analyzed reviews or source totals.

## Accounting and recovery

Schema v5 adds `model_attempts` in the existing SQLite database. Before dispatch, an allowlisted
`started` event reserves the attempt; after completion it is replaced with the sanitized outcome.
If pre-dispatch recording fails, no model call runs. If terminal recording fails, work stops and
the durable `started` record preserves the fact of dispatch with unknown usage. After a process
crash, `started` means interrupted/unknown, not a successful zero-token call. The raw input and
model result never enter this table. Do not delete the ledger as part of routine analysis.

Reservation records distinguish reserved/unknown dispatch, completed dispatch, and
known non-dispatch when cancellation/deadline expires during accounting. No request starts
after that final dispatch check. Events carry run/product/sample/attempt IDs, batch index, model tag, nullable digest, role,
protocol/prompt/schema versions, start time, monotonic duration, outcome and nullable token counts.
Ollama's prompt/evaluation counts are measured when present; missing counts remain null and
provenance is partial or unknown. Local API cost is $0 and device cost is unmeasured. Invalid,
truncated, tool-bearing, oversized, HTTP-error and timeout responses return fixed diagnostics.
The response envelope is capped at 128 KiB. No operational error includes raw source/model text.

Disable extraction by removing the model setting; catalog search and raw review reading continue.
For schema rollback, preserve the current file and restore a pre-upgrade backup to a new path
under the [storage recovery procedure](catalog-storage.md). No review excerpt, model file or
runtime database belongs in Git. The locally permitted sample is for private work only;
reuse outside that boundary requires a separate permission decision.

Protocol reference: [Ollama chat API](https://docs.ollama.com/api/chat) and
[structured outputs](https://docs.ollama.com/capabilities/structured-outputs).

## Validated public extraction cache

Schema v6 adds `review_extractions`; migration backs up the v5 database before upgrading.
Only schema- and support-validated public candidates enter this table. Cache keys hash the
complete permitted review artifacts plus model identity/settings, prompt, schema, role, protocol
and support-policy versions. Cached findings are revalidated on read; corrupt entries miss.
Cache hits produce no usage events. Cache write failure preserves validated in-memory results.
Delete derived rows with the app stopped to rebuild; retain model-attempt history. No shopper
text, exclusions or allergy fields are accepted by this API or stored in the cache/usage tables.

The support policy intentionally favors precision over recall: canonical positive labels are
absorbs smoothly, lightweight, moisturizing, hydrating and non-greasy; negative labels are
sticky, greasy, drying, irritation and strong fragrance. A label must occur verbatim in a
non-negated, non-conditional, non-instructional sentence. Ambiguous wording and other labels
are rejected, including medical/safety claims. Sentiment must agree with supported aspects
or remain unknown; missing evidence cannot become neutral. Skin types must be a subset of
explicit imported metadata. This vocabulary limits recall; it is not general semantic proof.
Adding vocabulary requires reviewed support rules, tests and a support-policy version bump.

## Shopper findings view

Open product details → Review analysis. Analyze on explicit action; optionally enable
**Allow one repair if extraction is invalid**. Results survive ordinary session reruns.
Changing evidence or configured model settings invalidates the current session view;
rerun analysis to check the installed digest and reuse only matching validated cache entries.
No model call occurs on ordinary page rendering.

Python counts each unique analyzed review once. Two or more unique supporting reviews
make an aspect recurring; one is labeled Single observation. Each links to its imported
source reference. Ratings remain unknown when absent. Sentiment unknown means unsupported
or absent evidence, never neutral or positive. The overall summary lists supported positive
and negative aspects plus sentiment counts.

Coverage always separates source total (Unknown if any source total is missing), collected,
unique, analyzed, failed and unprocessed counts. The source total is not the analyzed sample
and may include uncollected reviews. Unprocessed includes sampling, context, call budget and
unavailable-model exclusions. Collected counts describe the currently stored import sample,
not discarded rows from previous imports.

Confidence uses unique analyzed reviews: low <10, medium 10–29, high ≥30. Exact duplicates or
near-duplicate patterns downgrade one band (floor low); zero analyzed means unavailable.
These are coverage heuristics, not truth probabilities or fake-review detection. Sparse and
partial evidence remains visibly limited. Skin-type feedback is derived in session from the
active search selection and explicit imported metadata confirmed by extraction; absent or
ambiguous evidence is not established. No skin type is inferred from sentiment.

US-105 expands the original eight-review sample to 20 genuine private excerpts, five
per existing product. The [private acceptance manifest](../data/seed/prd04-review-evidence-v1.json)
and [report](reports/prd-04-review-evidence-report.md) record the exact sample,
recurring benefit/complaint, single observations, explicit skin evidence and executed
model/cache checks. Excerpts stay in ignored local storage. The maintainer's private-work
authorization does not grant redistribution rights; this is acceptance for that local
boundary, with final PR review/merge still owned by the maintainer.

Prompt v3 supplies per-review allowed aspect labels computed by the support policy. The model
selects only supported labels and must return unknown when no label is supported. Validation
remains independent of those instructions. Source text cannot expand the allowed vocabulary.
Duplicate weighting uses normalized text across sources, and clearing the search session also
clears active review results.

Prompt v4 additionally supplies each review's allowed sentiments and explicitly requires
unknown sentiment with empty aspect arrays when no allowed label is present. Favorable
skin-type feedback alone cannot establish a positive aspect. This fixes an observed
genuine-sample failure where qwen3:4b inferred moisturizing/hydrating synonyms. The same
independent support checks and single-repair/six-call limits remain enforced. The prompt
version invalidates v3 extraction caches; historical v1–v3 usage events remain readable.

## Recommendation coverage and cache reuse

[US-132](customer-review-coverage.md) adds a results-level explicit analysis action
for at most five eligible reviewed products within a shared five-minute deadline.
It also loads compatible persisted extractions into new Form/detail sessions.
Rendering never dispatches inference; existing extraction triggers a bounded local
model-tag/digest metadata lookup before reuse. Empty caches do not contact Ollama.
Evidence/model/settings/prompt/support changes and corrupt batches miss rather than
publishing stale findings. The results-level action and its guidance are temporarily
hidden behind `SHORTLIST_ANALYSIS_UI_ENABLED = False` in `ui/review_coverage.py`,
including for analyzed-only filtering. Its bounded implementation remains intact;
product-detail analysis and compatible cached evidence remain available. Source
totals, collected/unique/analyzed counts and sample ratings remain separate; unknown source-wide counts are never filled from the sample.
