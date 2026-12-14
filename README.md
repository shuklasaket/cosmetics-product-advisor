# AI Cosmetic Product Advisor

A local application for comparing sunscreen and moisturiser available in India using sourced product facts, review evidence, ingredient screening, and transparent ranking.

**Current stage:** all nine local-MVP feature increments are maintainer-merged.
Scoped acceptance is complete for PRDs 01–09 following the
[final acceptance merge](https://github.com/shuklasaket/cosmetics-product-advisor/pull/111). The app includes the 25-product catalog, manual refresh, limited ingredient
screening, private review analysis, deterministic ranking/comparison, grounded local
explanations, five-role conversation, opt-in preferences and usage reports.
See the [7 December acceptance audit](docs/reports/mvp-acceptance-reconciliation.md)
for genuine versus synthetic results and remaining boundaries. Dated product facts
expire normally; review text remains private and the scoring baseline uncalibrated.

Conversation is temporarily hidden from the UI at the maintainer's request because
it is not working. Its implementation is retained; use **Form** for recommendations
and **Usage** for reports. See [conversation availability](docs/conversation-ui.md).

## Quick start

Prerequisites: Python **3.12.15**, uv **0.13.1**, and Git. The default `python3` on this development Mac is older; use the pinned interpreter through uv. Install instructions are available in the [uv guide](https://docs.astral.sh/uv/getting-started/installation/).

From the repository root:

```sh
uv sync --locked
uv run --frozen python -c 'from repositories.catalog import migrate; from schemas.settings import Settings; migrate(Settings().database_path)'
uv run --frozen python -m scripts.import_catalog data/seed/catalog-v1.json
uv run --frozen python -m scripts.verify_catalog_release database/advisor.db
uv run --frozen streamlit run app.py
```

Open `http://127.0.0.1:8501`. Press Ctrl+C in the terminal to stop the application.
No source API, Ollama installation, or credentials are needed. See the complete
[offline release runbook](docs/catalog-release.md), [storage](docs/catalog-storage.md),
and [import](docs/catalog-import.md) guides. Without a valid database, the app shows sanitized
restoration guidance. Choose a supported category and skin type, enter a non-negative
INR budget with at most two decimals, and optionally enter one ingredient exclusion per
line.

If the pinned interpreter is unavailable, `uv python install` installs the version in [.python-version](.python-version). Existing compatible installations can be reused.

## Configuration

Defaults work without a `.env` file. To override local data paths, copy [.env.example](.env.example) to `.env` and edit the documented keys. Environment variables override `.env` values. Invalid or unknown `.env` fields fail validation with values omitted from the UI error.

The [catalog storage API and recovery guide](docs/catalog-storage.md) covers explicit SQLite initialization, evidence persistence, migrations and backup/restore. The [local JSON import command](docs/catalog-import.md) loads validated batches with atomic writes and sanitized reports. The [catalog search and detail guide](docs/catalog-search.md) documents the private form, exact service filters, stable result ordering, evidence display, and empty/error recovery. The [release runbook](docs/catalog-release.md) combines them with the reviewed genuine seed and deterministic verifier. The [ingredient screening guide](docs/ingredient-screening.md) describes the synthetic-first evaluator and its provenance boundary.

The form keeps its validated request, result, exclusions, preferences, and selected
detail in the current Streamlit session. Clear removes them; a new session starts
with only explicitly saved, visibly attributed defaults. Ranking recomputes on
each rerun and writes only an allowlisted public
score/version artifact to an existing migrated database. See the
[shortlist and audit guide](docs/ranking-comparison.md) for migration and recovery.
The app does not create or migrate the database, load
product data or put inputs in the URL. Preference saving requires an explicit
reviewed save; model/source connections require analysis/refresh actions.
Ranking makes no model calls.
Hosted inference remains disabled. Streamlit is configured to listen on
loopback only.

The [preference storage guide](docs/preference-storage.md) describes schema v9,
the strict three-field local profile and session-authorized save/get/delete service.
The sidebar starts with memory disabled on a fresh installation. Enable **Remember
preferences on this device**, review INR/India/matte, natural or dewy, and click
**Save reviewed preferences**. Enabling or editing alone saves nothing. Later
sessions reuse and label these defaults in Form and Conversation; an explicit
current finish changes only that request. **Clear current session** cancels work
and removes private inputs/results while retaining saved preferences. **Delete
saved preferences** or turning memory off removes the profile. Catalog backups omit preferences so recovery
cannot restore deleted memory. Stop the app and run the existing explicit migration
before using memory. Run `uv run --frozen python -m scripts.verify_preference_release`
for the isolated fresh-process restart/deletion checks; see the
[PRD 08 acceptance report](docs/reports/prd-08-preference-report.md).

## Development commands

| Command | Purpose |
| --- | --- |
| `make setup` | Install the locked development environment |
| `make run` | Start the local preview |
| `make check` | Formatting, linting, typing, offline tests, documentation, and dependency-export checks |
| `make format` | Apply formatting and safe automatic lint fixes |
| `make test` | Run isolated tests with outbound network sockets disabled; allow local Unix sockets for Streamlit's event loop |
| `make docs` | Check repository links and editable diagram structure |
| `make skills` | Verify project skill provenance, file integrity, and helper syntax offline |
| `make exports` | Regenerate pip compatibility files from `uv.lock` |

`pyproject.toml` defines dependencies and tools; `uv.lock` records exact resolutions. The two `requirements*.txt` files are generated compatibility exports, not separately maintained dependency lists. See [CONTRIBUTING.md](CONTRIBUTING.md) for upgrades and optional local Git hooks.

Every change uses a dedicated branch and a pull request to `main`. Required GitHub CI must pass before a squash merge. Follow the [branch naming and mandatory PR template standards](docs/git-workflow.md) and the [Git workflow](CONTRIBUTING.md#local-workflow).

Product work follows [PRD → GitHub story issues → implementation → PR → completion](docs/story-workflow.md). Use the [Kanban board](https://github.com/users/shuklasaket/projects/2) to view story progress. The guide defines the mandatory developer agent lifecycle, matching issue/board statuses, readiness, dependencies, ownership, review handoff and completion after the user merges.

In a repository chat, use `$prd-to-stories` to draft a PRD's story plan or create/update its GitHub backlog when requested. See the [copy-paste chat examples](docs/skills.md#plan-stories-in-chat).

For a pip-only runtime installation, create a Python 3.12 virtual environment, activate it, and run `python -m pip install --require-hashes -r requirements.txt`, then `streamlit run app.py`. `requirements-dev.txt` includes runtime plus development dependencies. The standard contributor/CI workflow uses uv.

## Documentation

- [Final draft 1: current features, backup and recovery](docs/final-draft-1.md)

- [MVP acceptance reconciliation](docs/reports/mvp-acceptance-reconciliation.md)
- [Changelog](CHANGELOG.md)
- [Product requirements and release order](docs/requirements/README.md)
- [Technical requirements](docs/requirements/TECHNICAL_REQUIREMENTS.md)
- [Architecture diagram and guide](docs/architecture/README.md)
- [Beginner visual folder guide and file explorer](docs/beginner-project-guide.md)
- [Architecture decision records](docs/adr/README.md)
- [Development readiness and completion criteria](docs/development.md)
- [GitHub story backlog and implementation workflow](docs/story-workflow.md)
- [Testing strategy and TDD workflow](docs/testing.md)
- [Development foundation completion report](docs/reports/development-foundation-report.md)
- [PRD 01 catalog release report](docs/reports/prd-01-catalog-release-report.md)
- [Ranking comparison and audit](docs/ranking-comparison.md)
- [Grounded explanation cards, citations and bounded local generation](docs/explanation-claims.md)
- [PRD 05 ranking acceptance evidence](docs/reports/prd-05-ranking-report.md)
- [Bounded five-role recommendation controller](docs/recommendation-controller.md)
- [Conversation use, cancellation and release evidence](docs/conversation-ui.md)
- [Private conversational intake service](docs/conversation-intake.md)
- [Intake implementation and installed-model evidence](docs/reports/prd-07-intake-report.md)
- [Project skills, selection rationale, and usage](docs/skills.md)
- [Data intake, provenance, and fixture policy](data/README.md)

The supported MVP is single-user and local. Each PRD adds a usable increment with
its own acceptance evidence. An implementation PR does not certify every release gate.

Customer-review recommendations now support a minimum unique-review filter,
persisted validated findings, explicit analysis for eligible results, and a
customer-review fallback when the initial top five have no reviews. Source-wide
ratings/counts remain separate from sample ratings. Use **Customer review coverage**
to inspect gaps and download a collection plan; see the
[coverage, intake and scoring guide](docs/customer-review-coverage.md).
Private review samples must be imported into the configured database separately;
a catalog-only setup does not contain customer reviews.

Local review extraction: see the [Ollama setup and bounded analysis guide](docs/review-analysis.md).
The [PRD 04 private evidence report](docs/reports/prd-04-review-evidence-report.md)
records the expanded 20-review/four-product sample, genuine recurring complaints and
rerunnable acceptance checks. Review text remains local and is not redistributed.

## Usage reports and reproducible demonstration

Select **Usage** in the running app to inspect actual model attempts, partial token totals,
controller transitions and a redacted JSON download. Local API cost is $0; device cost is
unmeasured. See [usage reporting](docs/usage-reporting.md).

Run `uv run --frozen python -m scripts.verify_usage_release` for the frozen offline pack;
opt into an already installed model with `--live-model qwen3:4b`. The separate
`uv run --frozen streamlit run evaluation_demo.py --server.address 127.0.0.1` entry uses
explicitly fictional evidence and a disposable database, preserving the normal catalog.
See [startup/evaluation/recovery](docs/evaluation.md), the
[11-minute demo](docs/demo-guide.md), [project overview](docs/project-overview.md), and
[executed report](docs/reports/prd-09-usage-report.md).
