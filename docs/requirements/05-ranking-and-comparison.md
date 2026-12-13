# PRD 05 — Deterministic Ranking and Product Comparison

Status: Implemented; scoped local acceptance reconciled 7 December 2026 · Dependencies: [PRD 01](01-catalog-and-search.md), [PRD 03](03-ingredient-screening.md), [PRD 04](04-review-analysis.md) · Source: report §§1, 7–8, 15, 17

See the [dated acceptance reconciliation](../reports/mvp-acceptance-reconciliation.md)
for maintainer merges, verification evidence and continuing data/model limits.

Current availability — [US-140](https://github.com/shuklasaket/cosmetics-product-advisor/issues/140):
the results-level **Analyze reviews for these results** action and its guidance are
temporarily hidden. Preserve its implementation, compatible cached findings, review
filters and coverage audit; rendering must not dispatch action inference.
Use dark, readable general text and distinguish headings, helper text, editable
fields, read-only values and actions through a consistent visual hierarchy.

## Problem and outcome

Shoppers need a comparable shortlist that respects their hard constraints before considering preferences or ratings. A transparent calculation makes the selection reproducible and exposes where evidence is weak.

**Minimum deployable increment:** a “Find products” action that returns up to five eligible products, score breakdowns, separate withheld/verification groups, and a side-by-side comparison in Streamlit.

**Smallest delivery path:** implement one pure-Python Policy and Ranking role over the
existing catalog, PRD 03 screening outcome, and PRD 04 validated findings. The current
structured form calls the same typed service directly. Freeze and version the proposed
weights and component definitions before release; do not add a second recommendation
engine or model call for the later conversation.

## Goals and scope

- Satisfy every tested hard requirement before scoring.
- Return identical eligibility, scores, and ordering for identical versioned inputs.
- Explain fewer-than-five and zero-result outcomes without relaxing constraints.

Include deterministic selection and factual evidence labels. AI-written explanations belong to PRD 06. Do not introduce purchase/checkout, sponsored boosts, multi-country ranking, or unsupported medical suitability claims.

## Must-have requirements

| ID | Requirement and acceptance condition |
| --- | --- |
| RNK-01 | The Policy and Ranking role alone filters category, India availability, inclusive INR budget, confirmed user-exclusion matches, applicable prohibition/failed restriction, and unresolved critical ingredient checks before scoring. It consumes immutable validated snapshots. Unknown/conflicting price or availability prevents eligibility; once PRD 02 exists, stale critical facts do too. Catalog evidence is current at an inclusive age of 0–90 days; future evidence cannot establish eligibility or positive scoring support. Return reason codes for every withheld candidate in the session-only policy handoff; the compact withheld UI follows RNK-08. |
| RNK-02 | Calculate `0.35S + 0.30R + 0.20I + 0.15P`, each component on 0–100, using Python and a versioned policy. This role makes no model call. Show component values, weights, total, and evidence references. Unknown evidence contributes zero to its component rather than receiving an invented positive value. |
| RNK-03 | Use the proposed initial component definitions below and record policy parameters with each run. Do not merge ratings/counts from incompatible variants or sources. A score means comparative fit within the catalog, not effectiveness or safety probability. |
| RNK-04 | Keep sponsorship outside eligibility and scoring. Display verified yes/no or unknown sponsorship metadata. Changing only sponsorship must leave scores and order identical. Resolve equal scores using stable product ID. |
| RNK-05 | Return at most five eligible candidates in score order; show fewer when that is all that qualifies. For zero results, state that no products qualify and offer editable inputs without automatically relaxing them. Detailed limiting reason codes stay in the session-only policy handoff; the withheld display follows RNK-08. Verification-required products appear separately, unscored, with navigation-only numbering as specified in RNK-08. |
| RNK-06 | Cards and comparison table show product/pack, sourced INR price and date, relevant claims, rating/scale, total versus analyzed review counts, benefits/drawbacks, ingredient status, sponsorship, and score breakdown. Unknown facts remain visible as unknown. |
| RNK-07 | Recompute when requirements or evidence versions change. Keep a non-sensitive audit record of role, product/evidence/rule/policy versions and component scores; sensitive request fields and detailed personal exclusion reasons stay session-only. Preserve a factual results view if review analysis is unavailable. |
| RNK-08 | In structured search, show one summary table with Catalog Discovery, Ranked Shortlist, Withheld Products and Requires verification columns in that order. Catalog Discovery contains all existing category/India-availability/budget-filtered products in product-name then stable-ID order; it is unscored and is not an eligibility endorsement. Ranked Shortlist shows up to five eligible products in score order with their total comparative scores. Withheld Products and Requires verification each contain at most the first five products from their eligibility group in stable product-ID order and remain unscored. Keep all four headers visible, show None for empty groups and blank trailing cells for shorter groups. Positions across columns are independent lists. The hidden conversation retains separate Withheld products and Requires verification sections with the same five-product limits. Number products from 1 for navigation (shortlist products follow recommendation rank); each shows brand, product name and one sourced HTTPS product URL. Prefer verified manufacturer product evidence, otherwise another verified product reference; show URL unavailable when absent. Omit technical IDs, reason codes and detail controls from the summary table and compact sections; scores appear only in Ranked Shortlist. Explain all four result groups briefly before the table, with comparative-score limitations. Omit the duplicate Ranked shortlist heading and introductory paragraph below the table; place Side-by-side comparison immediately after the table, followed by Recommendation details with the detailed cards and explanation controls. Show Catalog Discovery only in the summary table; remove the separate bottom discovery cards and their detail-navigation buttons. Detailed reasons stay in the session-only policy handoff. |
| RNK-09 | Offer an optional minimum of 1–60 unique collected or validated analyzed customer reviews (default minimum five). Show an immediate plain-language one-line explanation of the selected review basis: saved source reviews versus reviews already analyzed locally for benefits/drawbacks. Selection alone starts neither search nor analysis. Apply after hard eligibility; do not relax budget/category/ingredient constraints or pad reviewed-only results. Show fewer/zero matches and coverage-filtered counts. Keep source-wide aggregates, sample means/counts, analysis findings and ranking basis distinct on cards/comparison. |
| RNK-10 | Under explicit policy `ranking-reviews-v3`, use conservative sample-star or supported-sentiment R when the compatible aggregate-plus-analysis path is unavailable. Unknown sentiment contributes no invented positivity. If the normal top five have no imported reviews but other eligible reviewed products exist, order by review availability, R, analyzed count, unique collected count, total, stable ID and disclose the fallback. Otherwise retain normal total/ID order. No eligible reviewed product means an honest gap, never an ineligible substitute. Sponsorship remains outside all ordering. |

## Proposed initial scoring policy

- **S — suitability:** percentage of requested attributes supported by sourced claims or validated review findings. Skin type counts as one attribute and each selected finish/texture preference as one. Missing support scores zero; label claims and review observations by origin.
- **R — review evidence:** smooth a compatible 1–5 aggregate rating as `(n*r + m*C)/(n+m)`, with proposed `m=50` and `C` the mean valid rating for that category in the catalog snapshot. Normalize as `100*(adjusted-1)/4` and multiply by analyzed-coverage factor low `0.5`, medium `0.75`, high `1.0`. Policy v3 falls back to real sample stars, then validated non-unknown sentiment: `100*(k*x+2.5)/(k+5)*coverage`, with `x` the normalized 1–5 sample mean or mean positive=1/mixed=0.5/negative=0, and coverage based on usable unique observations with the same 10/30 bands and repetition downgrade. No usable observations gives zero; unknown facts are never a positive prior. Sample means/counts are not source aggregates. Record the basis/IDs and `C`; no peer average uses `C=3`. See the [complete v3 contract](../customer-review-coverage.md#review-scoring-and-fallback).
- **I — ingredient evidence:** proposed 100 for a complete, sourced, current declaration with resolved relevant checks; 50 for a complete sourced declaration whose age is unknown/stale; 0 for missing evidence. Ineligible products never reach scoring. This measures evidence completeness, not ingredient safety.
- **P — price/value:** proposed `100*(1-price/budget)`, bounded to 0–100, for eligible products. For a zero budget and verified zero price, use `P=100`. Label this an affordability proxy, not pack-normalized value.

## Release verification and measures

Run the deployed shortlist with the two source example budgets, an exclusion match, and a budget yielding fewer than five results. Repeat unchanged inputs and verify byte-equivalent numeric score/order fields. Use fixed vectors for component arithmetic, the zero-budget boundary, missing reviews, ties, and stale/conflicting critical evidence.

Release targets: 100% hard-rule compliance; 100% score reproducibility; 100% sponsorship-only comparisons leave ranking unchanged; all recommended products expose provenance and limitations. Product/data reviews the proposed scoring policy before release; weight calibration is an evaluation activity, not proof of clinical suitability.
