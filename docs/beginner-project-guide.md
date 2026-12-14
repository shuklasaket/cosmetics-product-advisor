# Beginner folder and coding guide

Open the [interactive visual guide](../deliverables/beginner-project-guide.html)
in a browser. It is a self-contained local HTML file: no server, installation or
network access is needed. In VS Code, reveal it in Finder and open it in a browser
if clicking the link shows its source. Its diagrams and prose remain readable
without JavaScript; JavaScript enables the searchable file explorer.

The guide is for a reader who knows the product goal but is new to Python. Read
the folder map first, follow the enabled Form request, then select individual
files in the explorer. The learning order at the end prepares for later
file-by-file Python explanations.

## What is included

- Three visual diagrams: folder responsibilities, one Form request, and the
  existing five-role conversation implementation.
- A searchable inventory of all 341 Git-tracked files at source commit
  `eb1596e`, plus the guide's three new artifacts. Python files include their
  public top-level definitions and direct project-module imports as reading aids.
  Imports describe dependencies rather than an exact execution trace.
- Plain-language file purposes, optional-memory boundaries, generated-folder
  explanations, a short coding dictionary and a suggested study order.

The [editable draw.io source](architecture/beginner-folder-architecture.drawio)
has three matching pages. Open it in diagrams.net or a compatible VS Code
draw.io extension. The HTML contains static SVG previews of the same node/edge
content, so viewing the diagrams does not require a draw.io installation.

## Accuracy and privacy boundaries

This is a learning snapshot inspected on 14 December 2026, based on the
maintainer-merged modularization at `eb1596e`. Form and Usage are enabled;
Conversation is disabled. The operator-status panel and results-level review
analysis control are also hidden by their current availability switches.
Product-detail controls and explicit AI explanations have separate paths.

The normal Form path calls shared deterministic services directly; it does not
invoke the five-role conversation controller. Local Ollama calls are bounded,
explicit model actions. Python retains eligibility, arithmetic, score ordering,
evidence validation and publication authority.

The file explorer covers versioned source/support files. Local database contents,
private evidence, `.env` values, backups, Git internals, installed dependencies
and cache internals are represented by their roles rather than copied into the
guide. Their contents vary by machine. The default runtime database path is
`database/advisor.db`, subject to validated configuration. The presence of code
or passing tests does not establish fresh product evidence or medical safety.

## Maintenance and verification

Update the HTML inventory, its source-snapshot note and matching draw.io pages
when files, responsibilities or availability change. The explorer is an embedded
snapshot, not a live directory scan. The guide itself performs no file reads,
model calls, imports or database writes. Relative file links assume it stays
inside `deliverables/` next to this repository's source folders.

Run `make docs`, `make check` and `git diff --check`. Inspect all three previews
for clipping and arrows, and check the explorer's folder expansion, search,
file selection, import navigation and lesson shortcuts in a browser.

The [accepted baseline](final-draft-1.md), [project overview](project-overview.md),
[architecture guide](architecture/README.md) and [setup guide](../README.md)
provide deeper operational context. This guide documents existing behavior and
introduces no new runtime component or architectural decision.
