# Architecture

New to the code? Start with the [beginner visual folder guide](../beginner-project-guide.md)
and its [three-page editable folder/request map](beginner-folder-architecture.drawio).
It explains the current Form path, file responsibilities, and the existing but
currently disabled Conversation path in plain language.

The [editable draw.io diagram](cosmetic-advisor-architecture.drawio) shows the
implemented foundation and the planned bounded five-role path through PRDs 02–09. It
is one local Streamlit application with shared Python services, one SQLite database,
and a separate local Ollama process when model analysis begins. The approved external
API is the only required remote runtime boundary. The [PRD index](../requirements/README.md#delivery-baseline-and-remaining-path)
records delivery status; the diagram does not imply that planned components exist.

![Incremental local architecture: existing catalog and source contracts, a trusted controller with five fixed roles, and local model](system-architecture.drawio.svg)

## Read the diagram

- The top row is the existing PRD 01 catalog and source-contract foundation.
  Streamlit validates requests and calls the same catalog/search service that reads
  the SQLite evidence repository. The source registry is already stored there.
- PRD 02 defines the Catalog Evidence role boundary; PRDs 03–06 add the Review
  Evidence, Policy and Ranking, and Explanation and Citation role boundaries to the
  shared service layer. The model adapter begins with PRD 04; only local Ollama is
  required for the MVP.
- PRD 07 adds one fixed LangGraph controller that invokes exactly five roles: Intake
  and Clarification, Catalog Evidence, Review Evidence, Policy and Ranking, and
  Explanation and Citation. It calls the same services as the structured form. Python
  retains authority over eligibility, arithmetic, evidence, citations, tool permissions,
  role routing, and final publication.
- PRD 08 adds one reviewed, allowlisted preference record to the same database.
  PRD 09 displays redacted usage events captured from the first model call and runs
  frozen evaluation scenarios. Budgets, exclusions, raw chat, and active results stay
  in the current session. Public evidence and validated public extraction artifacts
  may persist; sensitive prompts and raw checkpoints do not.
- Role handoffs are typed, minimum-necessary, and controller-validated. Roles cannot
  delegate, call one another, select tools, or persist state. Failed refreshes retain
  dated last-valid evidence. Model failure leaves factual results available. A cancelled
  or superseded run cannot replace the current result.

[ADR-0004](../adr/0004-bounded-five-role-orchestration.md) records the proposed
controller/role decision. [ADR-0001](../adr/0001-local-modular-architecture.md) and
[ADR-0003](../adr/0003-incremental-remaining-implementation.md) retain their historical
local/incremental rationale. None of these ADRs changes existing behavior.

## Implemented eligibility service

The [ranking eligibility boundary](../ranking-eligibility.md) now implements the
first pure Python Policy and Ranking handoff over existing catalog, freshness and
ingredient services. It stays in memory and introduces no new process or storage
edge. [Scoring and comparison](../ranking-comparison.md) now run directly from the
structured form, with a schema-v7 public score/version audit in the same SQLite
repository boundary. Review extraction is an explicit detail/results action; ranking reuses current
session analysis or compatible persisted extraction and never dispatches inference.
A bounded local metadata lookup verifies the model digest for persisted reuse.
[Review coverage and selection](../customer-review-coverage.md) extend the existing
services and stores without adding a process, role or topology edge. The
[explanation claim boundary](../explanation-claims.md) now validates constrained
choices and renders factual fallback as another pure service. It adds no model
dispatch, I/O or storage edge itself. The separate bounded explanation generation
service reuses the existing loopback Ollama transport and redacted usage JSON table;
request-specific manifests/results remain session-only. No new process or store is
introduced. Ranked recommendation cards now invoke generation explicitly and keep
validated explanations in session state with snapshot invalidation and factual fallback.
The [private intake service](../conversation-intake.md) now adds the tool-free
Intake and Clarification handoff and controller-authorized local extraction using
that same transport/usage store. Drafts and current turns remain in memory; no
conversation UI is introduced by intake. The [bounded five-role controller](../recommendation-controller.md)
now composes those direct services using in-process LangGraph with immutable
minimum views, shared limits and cancellation. Its graph state holds only a halt
flag; sensitive artifacts remain ephemeral and raw checkpoints/tracing are disabled.
Schema v8 adds redacted controller events inside the existing SQLite boundary.
The target diagram retains the same process/storage topology. The
[conversation UI and session worker](../conversation-ui.md) now expose that graph
with actual redacted transitions, independent cancellation and current-version
publication. The daemon stays in the existing Streamlit process; no new store,
service, role or topology is introduced. Earlier data/policy release gates remain
open as recorded in the [PRD 07 report](../reports/prd-07-conversation-report.md).

The [preference storage service](../preference-storage.md) now adds the schema-v9
single profile inside the same SQLite boundary. An explicit session-recorded save
action authorizes only three reviewed fields; all role grants continue to deny
preference operations. Catalog backups strip this profile before writing to disk.
The US-095 sidebar now exposes reviewed saves, visible form/conversation defaults,
separate session clear and delete/disable with truthful failure status.
No process, role, store or diagram
topology changes are needed.

## Interaction sequences

The [PlantUML sequence guide](sequences.md) retains detailed planned paths for
catalog refresh, review analysis, recommendation, cancellation, and preference
memory. These are target flows, not implementation claims. Their nodes should call
shared services from the overview rather than create separate runtimes.

## Editing and verification

Edit `cosmetic-advisor-architecture.drawio` as the source. The
`system-architecture.drawio.svg` is the matching static preview. Update both from the
same layout, inspect the preview for clipping and misleading arrows, then run `make
docs` and `make check`. The `.puml` files are editable sources for the sequence diagrams.
Keep diagram changes aligned with the PRDs and technical requirements.

## PRD 09 reporting and replay

The Usage view now reads the existing redacted attempt/controller repositories and
builds a typed, allowlisted JSON download. Consumer selection/version metadata is read
only from the current session result; historical private requests are not reconstructed.
No new database, schema, checkpoint, runtime role or provider is introduced. The existing
UI → service → repository topology and five-role sequence diagrams therefore remain
accurate. See [report contracts](../usage-reporting.md) and
[frozen replay/demo](../evaluation.md). The separate `evaluation_demo.py` entry isolates
fictional evidence and a frozen clock from production `app.py`.
