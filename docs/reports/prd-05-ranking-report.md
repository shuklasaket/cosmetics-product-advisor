# PRD 05 integration verification

Observed on 4 December 2026 for
[US-075](https://github.com/shuklasaket/cosmetics-product-advisor/issues/75).
This is an implementation review candidate, not a certified PRD release. The
maintainer owns final review and merge.

## Scope and environment

macOS 26.5.2 arm64; uv 0.13.1; Python 3.12.15; Streamlit 1.66.0; SQLite 3.53.1.
The locked environment ran the app bound to `127.0.0.1:8515`. Health returned `ok`
and the root returned HTTP 200. No new runtime dependency, hosted service or
ranking-time model call was introduced.

Browser visual inspection/screenshots could not run: the browser access host was
unavailable and its inventory returned no browsers. Native widget/content checks
used Streamlit AppTest instead. This does not establish browser layout quality;
visual review remains with the maintainer.

## Synthetic verification

The initial focused TDD run failed six cases for the missing ranked shortlist and
audit table. After implementation, the focused suites pass. Additional observed
Red/Green regressions covered mixed analyzed/unavailable review columns and shared
form/detail exclusions. Refactoring reused one card/table field mapping and
evaluated freshness once per product's displayed fields; focused checks passed again.

Final `make check`: PASS with 532 offline tests, formatting/lint, strict typing,
documentation links, skill integrity and locked dependency/export verification.
The three story suites contain 21 focused cases. `git diff --check` passed.

| Criterion | Evidence |
| --- | --- |
| AC-1 | `tests/test_ranking_ui.py`: 0/1/2/3/5 candidates, top-three cards/table, editable zero results, hard exclusion reasons and separate verification group. |
| AC-2 | Shared card/table facts, source dates/links, explicit unknowns, review counts, single-observation findings, comparative labels and mixed review-coverage columns. Controlled synthetic extraction is not genuine consumer evidence. |
| AC-3 | Changed exclusions, catalog replacement, rules, unsupported policy, review text, invalid findings and crossing seven-day freshness boundary recompute/suppress the view. Clear and invalid resubmit remove old recommendations. A forbidden model-call boundary remains unused by ranking. |
| AC-4 | `tests/test_ranking_audit.py`: public allowlist, exact component persistence, duplicate prevention, rejection of full results, sanitized write failure, v6→v7 backup/recovery and transactional DDL failure. Existing v4/v5 upgrade fixtures include the new table boundary. |
| AC-5 | Repeated fixed public examples in `scripts.verify_ranking_release.py`; earlier eligibility/scoring/discovery/screening/review suites; genuine zero-result AppTests and Mac loopback health. Pending release gates are explicit below. |

## Genuine current-time demonstration

Loaded the committed, permitted 25-product seed and five reviewed PRD 02
mapping/outcome records into a fresh ignored schema-v7 database. No source dates
were changed. The read-only PRD 01 catalog verifier passed for 12 sunscreens and
13 moisturisers. These are recorded facts, not live stock/price confirmation.

Assessment: 4 December 2026, 10:16:51 UTC (15:46:51 IST). The read-only PRD 05
replay passed deterministic checks with these honest outcomes:

| Fixed published example | Recommendations | Excluded | Requires verification |
| --- | ---: | ---: | ---: |
| Oily-skin sunscreen at ₹800 | 0 | 14 | 11 |
| Dry-skin moisturiser at ₹600 | 0 | 15 | 10 |
| Sensitive-skin sunscreen at ₹800, fixed Parfum exclusion | 0 | 14 | 11 |
| Zero-budget sunscreen / fewer-than-three boundary | 0 | 25 | 0 |

Every product has stale selected critical price/availability evidence at assessment
time. Other recorded limitations include missing/unresolved ingredient declarations,
unresolved identity/price and unverified critical facts. Candidates may have multiple
reasons; fixed known failures put them in the excluded group even when verification
reasons also exist. No stale fact is relabeled current, and no candidate is padded
into the recommended set.

Genuine AppTests ran both source-budget examples, checked zero-result guidance,
stale reason codes and separate verification groups, then cleared the session.
There was no model dispatch or private review import in this run. Review evidence
is unavailable and the fallback is explicitly R=0. The ignored eight-review,
four-product private smoke sample was not copied into Git or treated as a released
review dataset.

## Remaining release gates

- Product/data approval of `ranking-proposed-v1` remains required; no calibration
  or clinical suitability claim is made by the implementation or passing tests.
- Permitted current critical product evidence must be reviewed before demonstrating
  a genuine nonempty shortlist. Current-time zero results verify withholding, not
  positive recommendation coverage. Ingredient evidence gaps remain visible.
- Genuine review coverage/permissions and PRD 04 release acceptance remain limited;
  synthetic review extraction and fallback tests do not satisfy those gates.
- Browser layout inspection/screenshots remain unverified because browser access
  was unavailable. Final user review/merge and the latest PR CI are tracked on the PR.

The parent PRD remains open. Keep this story In review for the maintainer; do not
mark Done solely from the integration checks. Follow the
[rollout and recovery guide](../ranking-comparison.md) before upgrading an existing database.
