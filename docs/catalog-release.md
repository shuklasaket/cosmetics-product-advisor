# Run and verify the offline catalog release

This is the operator runbook for the [PRD 01](requirements/01-catalog-and-search.md)
local demo. It uses only the reviewed India-online seed, SQLite and Streamlit. No LLM,
hosted service, source fetch, account or credential is started by these commands.

## Prepare a Mac

Install Git and `uv`, clone the repository, and run these commands from its root. The
supported interpreter is the version in [`.python-version`](../.python-version); `uv`
selects it even when the Mac's system `python3` is older.

```sh
uv sync --locked
uv run --frozen python --version
uv run --frozen streamlit version
```

The lock file supplies exact dependency resolutions. For the compatibility-only pip
path, create a Python 3.12 environment and install `requirements.txt` with
`python -m pip install --require-hashes -r requirements.txt`.

## Create and load the local catalog

The application deliberately does not create, migrate or seed storage during startup.
With the app stopped, initialize once and load the reviewed non-commercial demo seed:

```sh
uv run --frozen python -c 'from repositories.catalog import migrate; from schemas.settings import Settings; migrate(Settings().database_path)'
uv run --frozen python -m scripts.import_catalog data/seed/catalog-v1.json
uv run --frozen python -m scripts.verify_catalog_release database/advisor.db
```

The importer must report `committed` on a new database or `unchanged` on an identical
replay. The verifier is read-only. It reports `passed` when the database retains the
original reviewed PRD 01 products, both required searches return at least five products,
and the Minimalist sunscreen retains separate retailer-price and manufacturer-ingredient
evidence with verification dates. The current seed contains 25 products after the
reviewed PRD 02 expansion. Verifier output contains catalog identifiers and software
versions, never shopper input or arbitrary source text.

If `ADVISOR_DATABASE_PATH` selects another location, use that same path as the verifier
argument. Do not commit the generated database or its backups.

## Launch, stop and restart

```sh
uv run --frozen streamlit run app.py
```

Open `http://127.0.0.1:8501`. The checked-in configuration binds only to loopback.
Search for sunscreen at ₹800, then moisturiser at ₹600. Open **Minimalist Light Fluid
SPF 50** and inspect each fact's attribution and verification time. Its India price and
ingredient declaration must show different sources.

Press Ctrl+C, run the same launch command again, and repeat either search. The catalog
persists in SQLite; startup does not contact an LLM or external product source. Run the
read-only verifier again after the restart for a deterministic persistence check.

## Boundaries and recovery

PRD 02 has a separate fail-closed release gate. Run it after importing the reviewed
catalog and its payload-free reviewed evidence:

```sh
uv run --frozen python -m scripts.import_prd02_release_evidence \
  data/seed/prd02-release-evidence-v1.json database/advisor.db
uv run --frozen python -m scripts.verify_prd02_release database/advisor.db
```

The gate requires 20–30 exact variants (at least 10 per category), five reviewed
variant mappings with accepted refresh outcomes, approved source permission and
attribution, and freshness within the inclusive 0–90-day window for all catalog facts. It emits only counts, fixed limits and sanitized failure
reasons; it never prints source payloads. The expanded seed and release-evidence import
satisfy the product-count, five exact-mapping, and five accepted-outcome checks. The gate
passed at the recorded 26 November 2026 assessment after the reviewed evidence import,
including the maintainer-approved correction of Mamaearth Vitamin C Daily Glow 50 g
from PA+++ to PA++++. At a later current date, expired selected facts correctly fail
the gate; importing historical evidence or a live unverified response does not renew
the selected facts. The immutable October evidence remains
inspectable. An existing database loaded with the old identity rejects the correction
without changing its last-valid catalog; create a fresh database from the corrected
seed. The maintainer-merged #102 and the
[acceptance audit](reports/mvp-acceptance-reconciliation.md) record final target-Mac,
live/cache and fallback evidence.
See the [seed recheck notes](../data/seed/README.md#legacy-fact-recheck--26-november-2026).

The automated acceptance suite covers exact-ceiling inclusion, over-budget exclusion,
unknown India availability, zero and invalid budgets, unsupported countries, duplicate
input, empty results, missing/invalid databases, atomic import failure, migration
failure, backup/restore and post-restore search. Run it with:

```sh
uv run --frozen pytest tests/test_catalog_release.py tests/test_genuine_starter_catalog.py tests/test_app.py tests/test_catalog_search.py tests/test_catalog_import.py tests/test_catalog_repository.py -q
```

For an import rejection, correct the local batch and retry; the previous valid catalog
remains intact. For a missing, corrupt or incompatible database, stop the app and follow
the [validated backup/restore procedure](catalog-storage.md#back-up-and-restore), restore
into a new path, point `ADVISOR_DATABASE_PATH` to it, run the verifier, and restart.

See the [release evidence report](reports/prd-01-catalog-release-report.md) for the
observed target-Mac run and the exact acceptance mapping.

The [PRD 02 release evidence report](reports/prd-02-catalog-release-report.md) records
the refreshed 25-product catalog, reviewed mappings/outcomes, corrected identity
evidence, startup/restart checks, and fail-closed identity-correction recovery check.

## Recover a legacy catalog without replacing its database

The app never seeds on startup. A legacy ten-product database may reject the current
seed because its immutable Mamaearth identity predates the reviewed PA-rating
correction. Keep that database intact and initialize a new unused path:

```sh
uv run --frozen python -c 'from pathlib import Path; from repositories.catalog import migrate; migrate(Path("database/advisor-recovered.db"))'
uv run --frozen python -m scripts.import_catalog data/seed/catalog-v1.json --database database/advisor-recovered.db
uv run --frozen python -m scripts.verify_catalog_release database/advisor-recovered.db
uv run --frozen python -m scripts.import_catalog data/seed/catalog-recheck-20261206.json --database database/advisor-recovered.db --update-resolutions
uv run --frozen python -m scripts.import_catalog data/seed/catalog-recheck-20261207.json --database database/advisor-recovered.db --update-resolutions
uv run --frozen python -m scripts.import_prd02_release_evidence data/seed/prd02-release-evidence-v1.json database/advisor-recovered.db
uv run --frozen python -m scripts.verify_prd02_release database/advisor-recovered.db
```

The legacy PRD 01 verifier checks the base seed's selected retailer/manufacturer
provenance before rechecks. The 7 December batch selects a newer official
manufacturer offer, so run the current PRD 02 gate after applying that batch.

Stop the app before switching `ADVISOR_DATABASE_PATH` in the ignored local `.env`,
then restart and submit both documented example searches. Validate existing review
sample mappings before reimporting them. Retain the old database for review/usage
history and any previously saved preferences; do not print or export those values.
A trusted local recovery may preserve an existing validated three-field preference
record in the new store without changing its values; it must not invent an opt-in
or new preferences. App-managed backups intentionally omit preferences.
Rollback by restoring the previous database setting and restarting. No source dates
are renewed by imports; the 90-day policy still expires dated evidence.
