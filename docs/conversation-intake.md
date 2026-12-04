# Private conversational intake

[US-087](https://github.com/shuklasaket/cosmetics-product-advisor/issues/87)
implements the direct-call intake boundary for [PRD 07](requirements/07-conversational-workflow.md).
It returns the same [UserRequirements](../schemas/requirements.py) used by the form.
The graph/controller and conversation UI are the following stories, not new runtime
paths in this increment. The existing form and recommendation behavior stay available.

## Contracts and authority

The [candidate](../schemas/intake.py) contains only bounded exact quotes from the
current turn. The local model receives that turn, a fixed system instruction and a
JSON schema, with no transcript, prior draft, evidence, tool handle or storage access.
Python checks quote support, supported category/skin type, India/INR, and exact decimal
budget/paise validation. It rejects malformed/unsupported candidates, invented quotes,
negated choices, numeric substrings/sign removal, SPF-as-budget and ambiguous ranges.
The model cannot choose tools, questions, routes, scoring or persistence.

The [pure intake role](../services/intake.py) builds an immutable `IntakeSession`
containing only the current draft and monotonically increasing `request_version`.
`IntakeResult` validates that ready requirements equal that draft and that questions
match only missing category, skin type, budget or ambiguous exclusions. Its `country`
and `currency` fields explicitly disclose India/INR defaults. Zero is a valid maximum;
optional texture/finish are never required. Questions use the fixed `QUESTIONS` map,
not model-authored prose. A non-ready result never exposes ready requirements.

Each submitted turn advances the version once, including failed/cancelled turns.
Explicit supplied fields replace their prior values. Omitted fields retain their
prior values; a cheaper/lower-budget request clears the old maximum unless a new
numeric maximum is supplied. An uninterpreted complete-draft turn cannot republish
old requirements as a newly interpreted request.

Exclusions accumulate exact terms by default. Replacing or clearing them requires
an explicit `replace exclusions` or `clear exclusions`/`remove exclusions` instruction.
Vague terms such as “harsh chemicals” trigger clarification and never enter the exact
ingredient list. Missing extraction of a recognized avoid/exclusion instruction also
asks for clarification. Existing explicit terms survive clarification, failures and
unapproved removal. This is requirement collection; ingredient matching and legal/
medical coverage remain the existing screening services' authority. Natural-language
extraction is fallible: unsupported wording can yield a non-ready result; this small
replay is not a general-language or clinical-quality guarantee.

## Bounded interpretation and cancellation

[The trusted interpreter](../services/intake_interpretation.py) reuses the existing
HTTP loopback-only Ollama transport (`trust_env=False`, no redirects, bounded response
size). Hosted processing stays disabled. No model call occurs from app startup or a
normal form rerun. No health/digest request is hidden inside an intake call.

| Setting / bound | Default | Hard limit |
| --- | --- | --- |
| Current turn | Nonempty UTF-8 text | 2,048 bytes; invalid Unicode rejected |
| `ADVISOR_INTAKE_CONTEXT_TOKENS` | 8,192 | 4,096–32,768 |
| `ADVISOR_INTAKE_OUTPUT_TOKENS` | 600 | 1–600 per call |
| `ADVISOR_INTAKE_TIMEOUT_SECONDS` | 45 | 1–60 seconds per call |
| Model calls per turn | Up to two | One initial plus one explicitly caller-authorized validation repair |
| Output reservation | 1,200 | Caller remaining allowance can lower it |
| Deadline | Five minutes | Earlier caller deadline wins |

Set the existing `ADVISOR_OLLAMA_MODEL` only after verifying the installed local model.
The interpreter conservatively reserves input bytes plus schema/framing/output inside
the configured context; this is an estimate, separate from measured model token counts.
Every attempt, including repair, consumes the caller's remaining calls and reserved
output. A repair uses only the original turn and a fixed retry hint; rejected model
output is never echoed into a repair prompt. Transport failures have no hidden retry.

A caller must reserve `next_session(previous).request_version` in its session owner
before starting work, pass `previous` as `session`, and supply an independently
signalled `cancelled` callback that also tests whether that reserved version is still
current. On return, publish only if the returned version is still current and the
result is ready. The interpreter checks the signal/deadline before reservation,
again before dispatch, after transport and after accounting; it suppresses late
results and further repair. An in-flight call may finish; it cannot become ready
after cancellation. `reset_session(current)` clears the draft and advances the
version, invalidating pending work. The future controller/UI stories own the worker,
current-version slot and final publication; this synchronous service does not install
a worker or a durable checkpoint.

Unconfigured, oversized, invalid, budget, timeout, unavailable, cancelled, deadline
and accounting failures return fixed status codes with no private diagnostics. The
prior valid draft remains available for a subsequent explicit correction but a failed
turn cannot publish its old requirements.

## Persistence and recovery

Only `IntakeAttempt` enters the existing `model_attempts` JSON table: IDs, fixed role/
protocol/prompt/schema versions, model identity, time, repair/dispatch/outcome, nullable
measured usage and provenance. Attempts record the configured model tag; no hidden
digest lookup occurs, so per-call model digest is unmeasured. The release replay
inspects the installed digest separately. Local API cost is zero; device cost is unmeasured.
No turn, budget, exclusion, preference, draft, candidate or model output is stored,
cached, logged or exported. Missing token counts stay unknown/partial. Database schema
remains v7; prior review and explanation usage remains readable. A reservation is
written before dispatch and a terminal event after it. Accounting failure stops further
dispatch/publication; an interrupted reservation remains `started`, never success.

Use the existing [storage recovery guide](catalog-storage.md) when usage recording
is unavailable. Do not recreate or migrate a database implicitly from intake. Reset
clears session-only data. Reverting this increment leaves public catalog/evidence and
existing schema intact; clear the in-memory intake session when changing versions.

## Verification

```sh
uv run --frozen pytest tests/test_intake.py tests/test_intake_interpretation.py tests/test_intake_replay.py
make check
# Explicitly uses only frozen synthetic turns, a temporary database and installed model:
uv run --frozen python -m scripts.verify_intake --live-model --model qwen3:4b
```

The replay exports only metrics/statuses and deletes its temporary database. Never
substitute a real user's conversation or add a prompt-input argument to this verifier.
See the [executed intake report](reports/prd-07-intake-report.md). The schema interface
follows [Ollama's structured-output contract](https://docs.ollama.com/capabilities/structured-outputs).
Service verification does not certify full PRD 07, genuine evidence availability, or
prior policy/data release gates.
