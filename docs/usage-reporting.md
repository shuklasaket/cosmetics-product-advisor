# Local usage and redacted reports

Select the borderless **Usage** control in the hidden Deploy button’s top-right
position. Deployment support is retained; only its header button is hidden.
Select **Form** to return to structured search; submitted form inputs remain in the current session. Conversation
remains visible but disabled beside Form. Viewing reports never starts inference,
refreshes a source, or cancels an active conversation. Choose one of up to 50 stored
run IDs. After a conversation finishes, its current session result supplies selected
product IDs, catalog/review/rule/scoring versions, terminal status and cache coverage.
Other stored runs retain their recorded attempts/transitions; private historical
requests and results are not reconstructed. Unknown metadata is labeled unknown.

The report groups actual attempts by role, activity and model. Each attempt includes
its model/digest when recorded, role protocol, prompt/schema versions, validation
outcome, dispatch state, duration and token provenance. Controller transitions expose
all five roles, including deterministic roles with no model calls. Sum call durations
separately from controller elapsed time; overlapping stages must not be counted twice
as wall time. Review cache coverage counts products (or batches in A/B), never calls.

Measured zero is zero. A missing token count remains null; the UI shows Unknown and
known subtotals separately. Pending pre-dispatch reservations are uncertain, because a
process may have stopped after dispatch. They prevent complete totals. Explicitly denied
attempts add no model call. A mismatch with controller reservations also makes the run
totals partial. Storage/migration/corruption failures show an actionable warning, with
no download or substituted zero report. An older run with no terminal snapshot is
unknown, not successful. Review `candidate` means validated extraction, not an entire
recommendation run's success.

**Download redacted JSON report** downloads `redacted-run-v1` to the browser. It is built
from an explicit typed allowlist, not by serializing then redacting a request. It includes
run/attempt/role IDs, public versions, current selected product IDs, aggregate usage,
controller counts/status, redacted errors and a constraint-publication outcome. It
excludes prompts, consumer budget/skin/exclusion/medical/finish values, matching reasons,
role payloads, credentials and model output. No export is saved automatically on the
server. Clearing/resetting the session removes the current result metadata; persistent
accounting retains only its original redacted records.

## Policy and bounds

Inference remains loopback Ollama. Local API expenditure is **$0 USD**; electricity,
device and opportunity costs are **unmeasured**. Only the existing bounded intake quote
extractor, Review Evidence and Explanation and Citation adapters use the model. Catalog
Evidence and Policy and Ranking remain deterministic Python. The visible policy reflects
this existing intake adapter; it does not imply natural language is parsed without a model.
Model tiering is **unbenchmarked**; no stronger-model/hosted comparison occurred.

The trusted controller retains 30 tool calls, 20 nested model attempts, 37,000 reserved
output tokens, at most six review attempts/product, five fresh products and a 300-second
run deadline. Existing per-role/per-call and stricter configured limits still apply;
repairs count, cache hits consume no model allowance, and denial occurs before dispatch.
Reserved output allowances are not measured token totals. Cancellation blocks new calls
and suppresses late publication. Reporting grants no extra capabilities.

There is no hosted provider/paid dispatch configuration in this release. The conditional
paid-rate/budget extension in PRD 09 is deliberately not enabled: no unknown rate is
reported as a zero-cost hosted call, and no silent paid fallback is available. Any future
hosted implementation must first supply dated rates, bounded input/output reservations,
atomic per-run/project ceilings and reconciliation under TR-21/26. Reporting does not
claim that an absent paid ledger has been implemented.

## Recovery

Use the [existing SQLite recovery procedure](catalog-storage.md) for missing/old/corrupt
stores. Keep the original database and restore a verified backup; do not overwrite it
with demonstration evidence. If usage accounting cannot reserve/save an attempt, existing
model dispatch remains fail closed. Conversation/form results can still disclose unavailable
model evidence. Reporting adds no migration, dependency, provider, secret or preference field.

For frozen A/B, replay commands and the isolated demo, see [evaluation](evaluation.md).
