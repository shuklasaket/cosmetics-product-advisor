# Interaction sequences

These five editable PlantUML sources show the planned interaction order from the
[technical requirements](../requirements/TECHNICAL_REQUIREMENTS.md)
and [PRDs 01–09](../requirements/README.md). They complement the
[system, recommendation, and data/privacy overviews](README.md). PRD 01 and PRD 02 manual refresh integration are implemented; PRD 02 genuine release
evidence remains pending. Other sequences describe target interactions and do not
claim those flows already run. US-065 implements bounded local review dispatch and usage
accounting; review validation/cache/aggregation in sequence 02 remain planned.

Time runs downward. A solid arrow is a request or dispatch; a dashed open arrow is a
result or status. Pale `opt` frames mark optional work. `alt` frames split mutually
exclusive outcomes. Redacted events and a validated cache are logical repository
responsibilities within the same local SQLite boundary, not additional databases.

## 01 — Catalog refresh

The operator starts a known-variant refresh. The service reads the approved source
registry, persisted reviewed mapping, and dated local facts, then uses the allowlisted
source adapter. Valid mapped observations append transactionally as unverified evidence.
Existing selections remain unchanged. Source failures store safe outcomes; changed
variants or storage failures reject writes. The UI separates execution and storage
status and shows dates, validation, freshness, conflicts, and recovery guidance.
The diagram covers the live Open Beauty Facts path; permitted manual imports use the
same validation and repository rules.

[Open PlantUML diagram](catalog-refresh.puml)

## 02 — Review analysis

The service loads permitted variant-mapped reviews and deduplicates before sampling.
[US-065 extraction](../review-analysis.md) reserves an attempt before local dispatch and
records its terminal outcome, exposing only candidate counts. The remaining planned flow
validates semantic support,
and looks up a cache keyed by evidence and model/prompt/schema versions. A miss uses
bounded local model batches. Validated review IDs and coverage counts determine what
can be cached or shown. Each actual model attempt contributes a redacted usage event;
a cache hit does not invent a new call.

[Open PlantUML diagram](review-analysis.puml)

## 03 — Conversational recommendation

The controller creates a request version and run context before interpreting chat.
Missing input triggers clarification. The trusted controller invokes five fixed roles:
Intake and Clarification, Catalog Evidence, Review Evidence, Policy and Ranking, and
Explanation and Citation. Each receives a typed minimum-necessary artifact and returns
only to the controller. Only selected evidence reaches explanation generation; Python
checks citation identity and claim support. An empty eligible set skips generation and
returns the actual limiting reasons. The structured form calls the same services directly
and must produce the same eligibility and numeric scores.

The [implemented PRD 05 structured-form path](../ranking-comparison.md) bypasses
the planned controller: validate form → read current catalog/rules/session review
findings → deterministic eligibility/scoring → persist allowlisted score/version
artifact → render comparison and withholding groups. Each full rerun repeats this
path; invalid inputs or audit failure suppress the recommendation view. It performs
no model dispatch or explanation generation. The conversational sequence below
remains a target flow.

[Open PlantUML diagram](recommendation-run.puml)

## 04 — Cancellation and supersession

A cancel action stops new calls across every role for the old run. A corrected request
also increases `request_version` and may start a new run. An already started source/model
call may finish, but its old result cannot replace current UI state. Only a redacted
terminal event persists; raw graph checkpoints remain disabled.

[Open PlantUML diagram](cancellation.puml)

## 05 — Preference memory

The shopper reviews the three allowed fields and explicitly saves them. The trusted
controller confirms that action; the preference tool and repository reject extra
fields and model-claimed consent. A later session reads validated defaults. Deleting
or disabling memory removes stored values. Clearing the current session is a
separate action that removes volatile personal input.

The [US-095 implementation](../preference-storage.md) follows this sequence using
the trusted Streamlit handler and its session-owned service outside the graph.
The “Trusted controller” participant here represents that save-action authority,
not an extra LangGraph role or process. The sequence topology is unchanged.

[Open PlantUML diagram](preference-memory.puml)

## Traceability and editing

| Page | Primary requirements |
| --- | --- |
| Catalog refresh | TR-07–08, 10–11, 20, 22–23; PRD 02 REF-01–08 |
| Review analysis | TR-14, 17, 19, 22, 25; PRD 04 REV-01–08 |
| Recommendation | TR-02, 04–05, 09, 12–17, 22–23; PRD 07 AGT-01–08 |
| Cancellation | TR-05, 19, 22–24; PRD 07 AGT-04–08 |
| Preference memory | TR-10, 18–19; PRD 08 MEM-01–07 |

Edit the relevant `.puml` source and preview it with a PlantUML-capable editor
extension or a local PlantUML renderer. The Plan UML VS Code extension requires Java
on `PATH`; on macOS, install it with `brew install --cask temurin@21`, confirm
`java -version`, then restart VS Code. Its PlantUML JAR downloads into extension
storage, not this repository. These sequence diagrams do not require Graphviz.
Review each diagram for clipped text and truthful `alt`/`opt` conditions before
running `make docs` and `make check`. The numeric limits shown in source documents
remain proposed until the corresponding release validates them.

## Usage reporting after execution

After a controller run, the Usage view reads existing redacted attempts/transitions
and the current session's validated publication metadata. It never re-enters the role
chain or grants a model capability. A browser download contains only the typed report
allowlist. Historical request-specific metadata remains unknown after session clear;
there is no new persistence flow. See [usage reporting](../usage-reporting.md).
