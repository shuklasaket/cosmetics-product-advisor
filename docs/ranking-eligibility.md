# Ranking eligibility boundary

[US-073](https://github.com/shuklasaket/cosmetics-product-advisor/issues/73)
implements RNK-01 and the withholding handoff for RNK-05 in
[PRD 05](requirements/05-ranking-and-comparison.md). The pure Python
[`evaluate_eligibility`](../services/ranking_eligibility.py) function accepts a
`UserRequirements`, complete immutable `CatalogEnvelope`, reviewed
`IngredientRuleSet`, and explicit timezone-aware assessment time. It revalidates
nested copies/constructed models before evaluating any candidate and raises only
fixed `EligibilityInputError` diagnostics. Never log raw validation exceptions.

The [`EligibilityResult`](../schemas/ranking.py) is session-only. It contains one
candidate per catalog product, sorted by stable product ID, plus policy, evidence,
rule versions/fingerprints and assessment time. Its disjoint `eligible`, `excluded`,
and `verification_required` properties account for every candidate. Confirmed
failures take partition precedence over uncertainty; all reasons remain visible.
There are no numeric scores, model calls, database writes, caches or UI integration
in this boundary. Source snapshots and rules are not modified.

## Hard checks and reasons

Category, exact India availability and inclusive integer-paise INR budget must
match. Verified zero price can qualify at zero budget. Missing values, unresolved
critical resolutions, conflicts, unverified evidence, and future verification dates
prevent eligibility. Source precedence from the existing catalog policy never
substitutes for an explicit resolution. Conflicting historical critical values remain
withheld under that policy, even when one observation has been selected.

The catalog window is inclusive from age zero through exactly 90 days;
the next instant is stale. Future-dated evidence is never current. Ingredient age does
not itself exclude complete sourced declarations: later scoring measures ingredient
evidence age separately. Missing/conflicting declarations or completeness and
unresolved relevant restriction conditions still require verification.

Screening and personal matching are recomputed with the existing
[ingredient evaluator](ingredient-screening.md). Confirmed prohibitions, failed
restrictions and exact/curated-alias personal matches exclude. Unmatched personal
terms require clarification and withhold recommendation without inventing a match.
These detailed personal findings and the request-derived fingerprint remain only
in session memory; do not persist or export the handoff, even its hash.

Optional `screening_inputs` supply already validated **public** condition/concentration
evidence through the existing `ScreeningInput` contract. Each must match the exact
catalog product, category, declaration, completeness, evidence ID and version;
duplicates, unknown products and mismatches are rejected. Upstream callers retain
responsibility for sourcing those condition measurements, as in PRD 03. With no
such evidence, conditions remain unknown; nothing is inferred from formulation
order or shopper preferences. Caller-supplied screening decisions are never accepted.

## Scoring consumer and recovery

Before scoring, call `validate_eligibility_result` with the current request, catalog,
rules, assessment time and optional public screening inputs. It revalidates the
handoff and compares it with recomputed eligibility, rejecting missing candidates,
forged statuses, changed requests or changed evidence/rules/time. A fingerprint
alone is not an authorization to score. Changed inputs require a new result.
Sponsorship is never consulted by hard checks.

The synthetic vectors in [`tests/test_ranking_eligibility.py`](../tests/test_ranking_eligibility.py)
cover budget/zero boundaries, missing evidence, freshness, exclusions, restrictions,
partitions, immutability, deterministic replay and tampered inputs/handoffs. They do
not establish genuine catalog freshness or release acceptance. Run
`uv run --frozen pytest tests/test_ranking_eligibility.py` and `make check`.
No migration or rollback is needed: callers can stop using this boundary while the
existing discovery, ingredient detail and review services continue independently.
The [scoring service](ranking-scoring.md) now consumes this boundary in #74;
comparison/UI and audit persistence remain dependent story #75.

The current policy identifier is `hard-eligibility-v2` ([US-130](https://github.com/shuklasaket/cosmetics-product-advisor/issues/130)); retained v1 audits describe the earlier seven/thirty-day policy.
