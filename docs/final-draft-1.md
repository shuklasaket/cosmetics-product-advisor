# Final draft 1: feature inventory and recovery

Baseline accepted by the maintainer on 14 December 2026. The complete versioned
project is preserved at [backup/final-draft-1](https://github.com/shuklasaket/cosmetics-product-advisor/tree/backup/final-draft-1),
commit [`fa4c7afa5e04922b31991f79061d9de09eb9316c`](https://github.com/shuklasaket/cosmetics-product-advisor/commit/fa4c7afa5e04922b31991f79061d9de09eb9316c).
This branch is a recovery reference, not a working branch or a new tagged release.
Keep it unchanged and do future work on separate task branches.

## Achieved state and feature list

All nine local-MVP increments were maintainer-merged before this snapshot. The
[acceptance reconciliation](reports/mvp-acceptance-reconciliation.md) records dated
genuine evidence, synthetic scenarios and model evaluations. The baseline passes
`make check`, including **1,025 offline tests**. These checks establish regression
behavior; they do not renew product facts or certify current source/model quality.

| Feature | Existing behavior preserved | Guide / code |
| --- | --- | --- |
| Local catalog | 25 exact variants: 12 sunscreens and 13 moisturisers for India; evidence-backed facts, explicit unknowns and field provenance | [Catalog release](catalog-release.md), [repository](../repositories/catalog.py) |
| Form search | Category, skin type, INR budget, ingredient exclusions, texture/finish and optional collected/analyzed unique-review minimums; contextual help and explicit submission | [Search](catalog-search.md), [form](../ui/search_form.py) |
| Product groups | Catalog discovery, ranked shortlist, withheld products and products requiring verification; compact results retain scores and reasons | [Groups](../ui/product_groups.py), [withholding](../services/withheld_products.py) |
| Deterministic ranking | Hard eligibility, at most five results, stable ties, decimal component scores, source/sample review distinctions and disclosed customer-review fallback | [Ranking](ranking-comparison.md), [scores](../services/ranking_scores.py) |
| Comparison and recommendation cards | Side-by-side comparison before details; numbered bold fields, grouped customer feedback, explicit missing values, collapsed audit and original sources | [Ranking UI](../ui/ranking.py), [explanation UI](../ui/explanations.py) |
| Ingredient screening | Personal exclusions plus one reviewed, scoped India rule; unresolved applicability requires verification; no overall safety or allergy assurance | [Screening](ingredient-screening.md), [rules](../data/rules/README.md) |
| Approved manual refresh | Explicit mapped-product Open Beauty Facts requests, bounded retries/timeouts, cache, freshness/conflict history and preservation of last-valid selected facts | [Refresh](manual-refresh.md), [service](../services/manual_refresh.py) |
| Catalog and review imports | Validated atomic imports, exact variants, provenance/permission checks, deduplication; review merge/refresh/dry-run modes | [Catalog import](catalog-import.md), [review import](review-import.md) |
| Review analysis | Bounded local Ollama extraction, supported findings and review citations, explicit skin metadata, coverage counts and versioned validated cache | [Review analysis](review-analysis.md), [service](../services/review_analysis.py) |
| Review coverage planning | Catalog coverage table and downloadable collection plan; sample counts remain separate from source-wide totals | [Review coverage](customer-review-coverage.md), [UI](../ui/review_coverage.py) |
| Grounded explanations | Trusted evidence manifest, Python-owned facts/wording/citations, optional bounded local claim selection and factual fallback | [Explanation claims](explanation-claims.md), [service](../services/explanations.py) |
| Five-role controller | Fixed intake → catalog → review → policy/ranking → explanation sequence; validated handoffs, shared limits, cancellation and stale-result suppression | [Controller](recommendation-controller.md), [implementation](../services/recommendation_controller.py) |
| Preference memory | Explicit opt-in reviewed save of currency, country and finish only; delete/disable removes memory; clear session retains saved defaults | [Preferences](preference-storage.md), [service](../services/preferences.py) |
| Usage | Separate Usage view, recorded model attempts, nullable/partial token totals, redacted JSON download; local API cost zero, device cost unmeasured | [Usage](usage-reporting.md), [UI](../ui/usage_reporting.py) |
| Evaluation and demonstration | Frozen synthetic replay packs, explicit installed-model opt-in, isolated demonstration database and release verifiers | [Evaluation](evaluation.md), [demo](demo-guide.md) |
| Local operation and recovery | Loopback Streamlit, SQLite migrations/backups, pinned uv environment, offline checks and sanitized restoration guidance | [Setup](../README.md), [storage](catalog-storage.md) |

Current availability is part of this baseline:

- **Conversation is disabled in the UI** at the maintainer's request because it is
  not working. Its implementation and regression tests remain available. Form and
  Usage are enabled; see [conversation availability](conversation-ui.md).
- **Operator status and results-level review analysis are hidden** by their current
  availability switches. Manual mapped-product refresh, cached review displays,
  coverage planning and the underlying services remain implemented.
- Evidence dates still expire. The reviewed scoring baseline remains uncalibrated;
  ingredient coverage is limited. The separately tracked
  [ingredient expansion #114](https://github.com/shuklasaket/cosmetics-product-advisor/issues/114)
  remains blocked/backlog and is outside this maintenance work.
- Review text and runtime stores are private local evidence. Offline tests do not
  replace the dated genuine-data and installed-model acceptance reports. Hosted
  inference and multi-user deployment remain outside the supported local MVP.

## Restore the versioned project from GitHub

Use a new directory to inspect or run draft 1 without overwriting current work:

```sh
git clone --branch backup/final-draft-1 --single-branch \
  https://github.com/shuklasaket/cosmetics-product-advisor.git cosmetics-draft-1
cd cosmetics-draft-1
git rev-parse HEAD
uv sync --locked
```

The revision must be `fa4c7afa5e04922b31991f79061d9de09eb9316c`.
Follow the snapshot's README to initialize/import a clean public catalog, or use
local recovery below for the existing private runtime state. To base future work
on draft 1, create a new task branch. Reverting merged changes to `main` requires a
separate reviewed PR under the existing maintainer-only merge workflow.

## Full local workspace backup

A separate local archive was created before refactoring:

```text
data/local/backups/cosmetics-final-draft-1-20261214.tar.gz
data/local/backups/cosmetics-final-draft-1-20261214.tar.gz.sha256
```

It contains the workspace, including `.git`, ignored `.env`, `database/`, private
`data/local/`, `.venv` and caches. Only the backup destination itself was excluded
to avoid recursively archiving backups. This archive stays ignored and local;
repository policy excludes credentials, private reviews and runtime databases from
GitHub. The GitHub branch preserves every versioned file, including requirements,
source, tests, documentation, permitted seed data, dependency lock and settings.
The archive checksum was verified, all 324 versioned files matched the baseline's
Git blob hashes, and all seven archived runtime/backup SQLite databases passed
`PRAGMA quick_check`. macOS metadata sidecars were excluded from database checks.
The local archive is needed to recover the private runtime state as it existed
when captured. Keep a private copy on separate storage if protection against loss
of this device is required; no off-device private-data backup was performed.

From the current repository root, verify the checksum and restore to an empty
sibling directory after stopping the app:

```sh
shasum -a 256 -c data/local/backups/cosmetics-final-draft-1-20261214.tar.gz.sha256
mkdir ../cosmetics-draft-1-local
tar -xzf data/local/backups/cosmetics-final-draft-1-20261214.tar.gz \
  -C ../cosmetics-draft-1-local
```

Do not extract over an active or modified project. Environment paths can be
machine-specific: recreate `.venv` with `uv sync --locked` in the restored directory
if needed, and review local configuration before starting. The archive's Git HEAD
names the newly created maintenance branch at the baseline commit; the source
snapshot still matches the draft-1 commit above.

## Smaller-file maintenance

This behavior-preserving refactor separates existing responsibilities and retains
existing public import paths. It does not compress readable logic into dense
one-liners or remove validation to reduce line counts. Extra module imports mean
total source lines can rise slightly while individual files become easier to read.

| Original file | Before | After | Extracted responsibility |
| --- | ---: | ---: | --- |
| `services/recommendation_controller.py` | 607 | 340 | [Trusted run state/accounting/publication](../services/controller_execution.py): 298 |
| `services/review_analysis.py` | 497 | 305 | [Inference, prompts and batching](../services/review_inference.py): 225 |
| `services/explanations.py` | 435 | 193 | [Product facts and citation projection](../services/explanation_manifest.py): 253 |
| `ui/ranking.py` | 571 | 313 | [Comparison/audit fields](../ui/ranking_fields.py): 203; [review snapshot reading](../ui/ranking_evidence.py): 66 |
| `scripts/verify_usage_release.py` | 431 | 353 | [Frozen scenario boundaries](../scripts/usage_scenarios.py): 94 |
| `scripts/verify_review_release.py` | 415 | 324 | [Private input validation](../scripts/review_release_inputs.py): 102 |

Nine oversized test files are also split into focused regression modules, reusing
existing helpers/fixtures. All **185 maintained Python files** are below 400 physical
lines, counting blank lines and comments: the largest is 389 lines; the largest
application module is 384. `app.py` remains 69 lines. Vendored skill helpers are
excluded from this inventory because their source hashes/format are preserved by
the skill registry; dependency, generated and runtime files are also excluded.

Use 200–400 lines as a practical range for larger modules, with **400 as the
preferred maximum**, and keep cohesive smaller files small. Split at a real
responsibility boundary; avoid duplicate helpers, circular runtime imports,
unnecessary classes or padding. No behavior, schema, dependency, model prompt,
scoring policy, source permission, or UI availability change is intended.
