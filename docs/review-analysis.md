# Bounded local review extraction

US-065 implements the local dispatch boundary for [PRD 04](requirements/04-review-analysis.md).
Sourced reviews remain readable without Ollama. Extraction produces **untrusted candidates**;
evidence-support validation, one authorized repair, caching, aggregation, confidence, and the
final findings view are dependent stories #66–67. Candidates are never displayed or persisted.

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
**Run local review extraction** makes bounded `/api/chat` requests on explicit action only;
ordinary rendering sends no model request. On failures the raw evidence stays readable.
Model responses are not printed in the UI or logs. The health list verifies the configured
tag, not a model digest; attempt digest remains unknown because `/api/chat` supplies no digest.
Exact model revision is therefore not established by this increment.

## Contract and limits

`services/review_analysis.py` directly composes the local adapter, reviews-v1 sample and usage
repository. The protocol is `review-evidence-v1`, prompt `review-extraction-v1`, candidate schema
`review-candidate-v1`, role `review-evidence`. Only review ID, permitted excerpt and explicit
skin types are dispatched. Each candidate has a review ID, sentiment, positive/negative aspects
and explicit skin types. Schema, complete batch ID coverage and duplicate IDs are checked;
this is not semantic claim validation. Tools are neither supplied nor executed.

Python deduplicates source/text and stable IDs, sorts by review ID, and selects at most 60 unique
reviews per product. It greedily packs at most 20 reviews per batch within the configured context.
A conservative UTF-8 byte allowance includes schema, prompts and framing plus reserved output;
it is an input-bound estimate, never reported as measured usage. Oversized individual excerpts
are excluded rather than silently truncated. At most six batches are dispatched per product run;
remaining batches are unprocessed. There are no automatic retries in this increment. A later
repair must consume the same run's remaining six-call budget rather than start a new run.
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
runtime database belongs in Git. The locally permitted sample is for private testing only;
general reuse/redistribution remains a release prerequisite.

Protocol reference: [Ollama chat API](https://docs.ollama.com/api/chat) and
[structured outputs](https://docs.ollama.com/capabilities/structured-outputs).
