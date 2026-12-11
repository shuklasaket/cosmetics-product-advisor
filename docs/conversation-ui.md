# Private recommendation conversations

**Current availability (11 December 2026):** Conversation is visible as a disabled,
gray button next to **Form**. Borderless **Usage** occupies the hidden Deploy
control’s top-right position; select **Form** to return to structured search. The renderer, worker, controller
and tests are retained. This change does not repair or revalidate live conversation
behavior.

The internal `CONVERSATION_UI_ENABLED` constant in `ui/conversation.py` controls
availability and remains false. Existing conversation UI tests explicitly enable it
only within isolated tests. Enable it only after a separately verified repair; no
environment setting, migration or dependency change is required. Sessions with an
old Conversation selection return to Form. Submitted form inputs survive Usage navigation.

The following instructions describe the retained feature when it is restored.
Select **Conversation** beside **Form**. Use
`make setup`, explicitly migrate to the
existing schema v9 as described in [catalog storage](catalog-storage.md), configure
the already installed local model with `ADVISOR_OLLAMA_MODEL=qwen3:4b`, and `make run`.
There are no new dependencies, settings, source permissions or database changes.

Enter “I need sunscreen for oily skin.” The tool-free intake asks only for the
missing budget. India/INR defaults are visible. Supply a maximum, inspect the
validated shortlist and expand Execution details. “Show cheaper options” preserves
category/skin type and asks for a new maximum; “600.25” applies that maximum using
the same exact decimal validation as the form. Optional preferences may be omitted.
Exclusions are clarified when ambiguous; no model can relax ingredient eligibility.

The [preferences sidebar](preference-storage.md) separately saves only the three
reviewed fields. A new conversation visibly attributes saved India/INR/finish
defaults; an explicit current-turn finish overrides the default without writing
memory. Neither roles nor model output can trigger a preference operation.
**Clear current session** cancels and resets the conversation/form while keeping
the saved profile. Delete/disable controls affect saved preferences separately.

## Progress, correction and cancellation

One `ConversationWorker` belongs only to `st.session_state`. One daemon thread
executes the controller and never calls Streamlit. A half-second fragment polls
immutable controller events and the current `RunSignal.result`; it performs no
inference or source retrieval. Events show opaque run ID, fixed role/capability,
elapsed milliseconds, actual stage/status, call counts and allowlisted errors.
Finished stages are distinct from successful recommendation completion: partial,
empty, failed and awaiting-input outcomes remain explicit. Reserved output-token
allowances are labeled separately from measured usage. Review coverage shows
analyzed/unanalyzed eligible products, cache/fresh counts, the five-product cap,
and analyzed/unprocessed reviews. Imported local evidence never implies live refresh.

Submitting a correction immediately invalidates old publication. If transport is
still blocked, the same worker retains only the latest explicitly submitted
replacement and starts it when the old call unwinds. Intermediate replacements
never dispatch; rerenders cannot enqueue work. Only previously validated fields
are retained. There is no accumulating thread pool or detached result queue.

**Cancel recommendation** immediately clears publication and prevents additional
calls, including repair and later roles. An in-flight local request may finish under
its existing timeout, but its response cannot become current. **Reset conversation**
also clears turns, drafts, results, queued work, event display and the structured
form's private inputs. A transport already executing may briefly retain its input
buffer until it unwinds; reset does not claim to interrupt native inference or wipe
process memory. There is no durable replay. Configuration changes reset the same
worker before another submission; switching to Form cancels conversation work.

Only the latest twelve user turns are retained in session memory for display;
models receive one current turn or the existing role-specific minimal views.
Historical recommendation payloads are never rendered beside current answers.
Sensitive values never enter URLs, shared caches, SQLite, raw checkpoints, traces,
logs or exports. Existing public review extractions and redacted usage/events
retain their existing persistence contracts.

## Recovery and verification

On an unavailable/invalid model, retry with the required fields after checking local
Ollama configuration. Missing/corrupt catalog/accounting requires the documented
database recovery; startup never migrates automatically. Partial review/explanation
results disclose evidence limits and preserve deterministic eligibility. Empty
results retain constraints. Reset starts a clean session with a higher request
version; it does not delete the public catalog or redacted audit history.

Intake prompt `intake-extraction-v2` reinforces verbatim digit copying and bounded
repair after an installed-model replay found an invented budget. Validation and
the two-attempt maximum are unchanged; legacy v1 redacted attempts remain readable.

Run `uv run --frozen python -m scripts.verify_conversation_release` for the frozen
offline replay. Add `--live-model qwen3:4b` for the installed loopback model, and
`--database PATH` to assess an existing public catalog read-only with fixed
synthetic requirements. No download or hosted fallback is performed. Reports export
only redacted metrics, traces, fixture hashes and validation outcomes. See
[executed evidence and limitations](reports/prd-07-conversation-report.md).

Rollback to the prior application revision to remove this UI. This story adds no
schema, dependency or preference migration; preserve schema-v8 public data and
redacted ledgers. Stop/restart the app to discard all session workers and drafts.
