# PRD 02 catalog release evidence

Current reconciliation (7 December 2026): the implementation/acceptance PRs below
were subsequently maintainer-merged. Historical pending statements describe the
recorded observation, not today's merge state. See the
[MVP acceptance audit](mvp-acceptance-reconciliation.md) for verified merges, reruns,
current issue/board status and the final PRD 09 documentation review boundary.

Observed on 26 November 2026 in the target Apple-silicon Mac workspace. This report
records release evidence for [US-035](https://github.com/shuklasaket/cosmetics-product-advisor/issues/35)
in PR #60, subsequently merged by the maintainer as `1c9429f` on 26 November 2026.
It does not make product-safety, regulatory-compliance, or source-permission claims
beyond the recorded source policy and fact-level provenance.

## Environment and startup

| Check | Observed result |
| --- | --- |
| Platform | macOS 26.5.2, arm64 |
| `uv` | 0.13.1 |
| Pinned Python through `uv` | 3.12.15 |
| Streamlit | 1.66.0 |
| SQLite | 3.53.1 |
| Bind address | `127.0.0.1:8508` |
| First launch health | `ok`; root response HTTP 200 |
| Restart health | `ok` |
| Post-restart PRD 02 verifier | `passed` |

The local workspace used the frozen lock. The app loaded the reviewed seed and
payload-free PRD 02 evidence into a fresh SQLite database before startup. No external
source fetch, LLM, account, credential, image, review text, or raw API payload was
used during this check.

## Observed release workflow

Fresh import reported `committed` for the catalog (537 accepted rows, zero rejected,
zero unresolved) and for the five reviewed release-evidence mappings/outcomes. The
read-only PRD 01 verifier passed for 25 products. The strict PRD 02 verifier passed
with 12 sunscreens, 13 moisturisers, five reviewed mappings, five accepted outcomes,
the approved 7-day price/availability and 30-day other-fact limits, and no failures.

The original ten products retain their October evidence alongside 72 newly selected
observations and 20 dated source records. The selected product identity for Mamaearth
Vitamin C Daily Glow 50 g now states SPF 50 PA++++ after the maintainer confirmed the
current official-page label corrects the same exact variant. Its earlier PA+++ record
remains available as immutable history. A pre-correction database rejects this changed
product identity even with `--update-resolutions`; its prior observations and selected
PA+++ identity remain readable. The documented recovery path is to create a fresh
database from the corrected seed rather than overwriting the last-valid catalog.

## Acceptance mapping

| Criterion | Evidence |
| --- | --- |
| AC-1 — permitted genuine evidence | 25 reviewed India variants; source policy and exact-pack review in `data/seed/README.md`; `tests/test_prd02_genuine_catalog.py`. |
| AC-2 — real retrieval outcomes | Five reviewed Open Beauty Facts mappings and accepted payload-free outcomes; `tests/test_prd02_release_evidence.py`; passed PRD 02 verifier. |
| AC-3 — provenance, conflict, freshness, UI | Fresh selected evidence for all original products, including the corrected Mamaearth PA rating; `tests/test_prd02_release.py`; existing Streamlit AppTests and the two loopback startup checks. |
| AC-4 — recovery matrix | Existing deterministic failure/replay/offline suite in `make check`; pre-correction import rejection preserves the previous catalog in `tests/test_prd02_release.py`; restart retains the fresh catalog and passes the read-only verifier. |

`make check` passed with 399 tests, Ruff, mypy, documentation, skill inventory and
dependency-export checks. GitHub CI validates the same quality suite for the pull
request's latest revision.

## Acceptance recheck — 6 December 2026

Rechecked on Apple M1 MacBookPro17,1, 8 GiB RAM, macOS 26.5.2, Python 3.12.15,
Streamlit 1.66.0, SQLite 3.53.1. This closes missing execution/visual evidence; it
does not continuously renew an offer or certify full later-PRD acceptance.

### Genuine live source and cache

Executed the new explicit `scripts.verify_refresh_journey` against an isolated
schema-v9 catalog loaded from the existing 25-product seed and reviewed mappings.
Final run began at **05:07:38 UTC / 10:37:38 IST**, actual current time.

| Exact mapped barcode | Product | Fetch / cache | Requests / cache requests | Returned fields | Stored provenance |
| --- | --- | --- | --- | --- | --- |
| 8904091145669 | La Shield Fisico 50 g | fetched / cached | 1 / 0 | 4 / 4 | PASS |
| 3337875909525 | CeraVe Oil Control 52 ml | fetched / cached | 1 / 0 | 4 / 4 | PASS |
| 3337875597210 | CeraVe Lotion 236 ml | fetched / cached | 1 / 0 | 4 / 4 | PASS |
| 8699956514185 | Bioderma Atoderm Ultra 200 ml | fetched / cached | 1 / 0 | 4 / 4 | PASS |
| 3337875840620 | CeraVe AM SPF30 52 ml | fetched / cached | 1 / 0 | 4 / 4 | PASS |

Twenty returned fields have original source/evidence IDs, actual retrieval/completion
times, field validation and accepted stored outcomes. Twenty cached fields retain
the same evidence IDs/dates, with zero new retrievals. All five exact identity/pack/
formulation checks passed. All previous observations and selected resolutions were
retained byte-equivalently. Retrieved candidates remain **unverified**, and never
replace a selected fact merely because the network succeeded. No raw response,
review, image or private request was retained in the report or Git.

The initial run found empty `ingredients_text_en` on Oil Control with the exact
reviewed declaration present in `ingredients_text`. A focused regression failed
(`partial` instead of `fetched`), then passed after choosing the first nonempty
allowlisted text field. The stored exact-formulation gate is unchanged. Another run
encountered transient transport failures; bounded attempts and failed outcomes stayed
visible, with last-valid selections intact. The final successful run above is the
measured result; earlier attempts were not relabeled successful.

### Freshness and provenance

A separate fresh seed-only database reproduces the historical **26 November** gate:
25 variants (12 sunscreen / 13 moisturiser), five mappings, five accepted outcomes,
no failures. The current-date gate correctly fails for expired selected price/
availability. This is REF-06's required stale behavior, not evidence that those
November offers are current. No clock override is used by the real app or live check,
no timestamp is renewed, and stale offers remain outside recommendations.

### Native Mac UI, persistence and recovery

Real Chrome on loopback `127.0.0.1:8540` used the genuine catalog. Searching sunscreen
at the published example budget shows the dated discovery records while ranking
withholds stale/conflicting candidates. La Shield details expose original verified
25 November source/attribution/time alongside retained unverified observations,
visible conflict counts and the manual refresh control. Explicit refresh produced
`fetched`, one attempt and four new evidence records; the next click produced
`cached`, zero attempts and **No new retrieval date**. The 500-pixel window kept
controls/status readable. Operator stale/conflict and read-only evidence checks use
the same actual database, with no automatic source request on view open.

![Actual Mac cached refresh and unchanged date disclosure](assets/us035-refresh.png)

### AC evidence and validation

- **AC-1:** existing permitted 25-product seed, immutable attribution/mapping audit,
  `tests/test_prd02_genuine_catalog.py`; PRD 01 catalog verifier PASS (25 retained).
- **AC-2:** five distinct genuine fetch/cache executions above; actual service and
  real SQLite provenance/field/outcome inspection PASS.
- **AC-3:** native details/refresh/operator inspection, original dates, stale/conflict
  disclosure and current-date withholding; focused refresh UI/policy checks PASS.
- **AC-4:** timeout, rate limit, malformed, missing, partial, replay, conflicting
  ingredient, stale-cache and recovery checks in the focused offline matrix PASS.
  Last-valid catalog preserved for every failing fixture; live failures retained.

TDD: journey stub produced 3 observed failures/1 pass before implementation; the
completed journey passed all four cases, including mismatched formulation and timeout.
The empty-localized-field regression also failed before its fix. Refactored focused
checks PASS (55 tests including the new regression). `make check` PASS: **898 offline
tests**, formatting/lint, strict mypy, docs/diagram structure, skill integrity and
locked/hashed exports. Source failures are separately exercised with mocked transport;
synthetic tests are not presented as genuine retrievals.

The acceptance PR remains open for maintainer final review/merge. Continuous catalog
freshness and full later-PRD policy/review certification are not inferred from this
dated acceptance run. Rollback the code change to restore the earlier adapter; keep
the last-valid database or discard only the isolated acceptance copy. No schema,
dependency, endpoint, source permission or ranking policy changed.
