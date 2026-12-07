# Frozen ranking policy review

Current reconciliation (7 December 2026): the implementation/acceptance PRs below
were subsequently maintainer-merged. Historical pending statements describe the
recorded observation, not today's merge state. See the
[MVP acceptance audit](mvp-acceptance-reconciliation.md) for verified merges, reruns,
current issue/board status and the final PRD 09 documentation review boundary.

Engineering/data evidence review for [US-075](https://github.com/shuklasaket/cosmetics-product-advisor/issues/75), 6 December 2026.
The maintainer's final PR review includes acceptance of this unchanged baseline for
the bounded comparative demo. This review does not claim the maintainer has already
approved it, and does not change `ranking-proposed-v1` or its uncalibrated status.

| Requirement | Reviewed contract and evidence | Finding |
| --- | --- | --- |
| RNK-01 | Eligibility runs before scoring; unknown/conflicting/stale critical facts, exclusion matches and unresolved ingredient checks withheld. `tests/test_ranking_eligibility.py` and genuine recheck expiry/exclusion integration. | Retain unchanged; no score can waive a hard check. |
| RNK-02 | Decimal arithmetic at precision 50, weights .35/.30/.20/.15, components bounded 0–100, stable ID tie-break. `tests/test_ranking_scores.py`. | Matches PRD formula; reproducible, no model call. |
| RNK-03 S | Percentage of requested attributes explicitly supported by source claims or validated positive findings; absent support zero. | Claims measure declared fit, not clinical suitability. No inferred synonyms. |
| RNK-03 R | Compatible exact-product 1–5 aggregate/count, m=50, same-category compatible C, fallback C=3; coverage factors .5/.75/1. No compatible rating or analyzed reviews gives R=0. | Retain conservative fallback; missing evidence cannot gain a positive review score. |
| RNK-03 I | Current complete declarations score 100, stale complete 50, critical unresolved/missing evidence withheld. | Evidence completeness only, not ingredient safety or legal certification. |
| RNK-03 P | Integer-paise budget and price, 100*(1-price/budget), inclusive ceiling and explicit verified-zero-price/zero-budget rule. | Affordability only; not pack-normalized value. |
| RNK-04 | Sponsorship excluded from eligibility, arithmetic and tie-break. Synthetic sponsorship-only regression vectors. | 100% tested numeric/order neutrality. Unknown stays unknown. |
| RNK-05/06 | At most three; no padding; separate verification group; source/date/count/unknown/limitation and component disclosures. | Genuine one-result examples and synthetic 0/1/2/3/5 UI vectors cover boundaries. |
| RNK-07 | Recompute at each assessment; allowlisted schema-v7 audit; private reasons/inputs excluded; failed review retains R=0 factual fallback. | Existing migration/fault/privacy tests and actual UI fallback support the contract. |

Recommendation: accept this exact policy as an **uncalibrated comparative baseline**
for the local demo, with the existing visible caveats. Calibration is not required
to reproduce the proposed baseline and is not represented as measured consumer or
clinical performance. No new rule or regulatory approval is introduced. The existing
limited CDSCO rule manifest and its disclosed coverage remain unchanged.

The two rechecked Foxtale variants establish current positive factual examples, not
full catalog or review-dataset certification. Reviews/ratings/counts were not collected;
unknowns remain unknown. Genuine review permission and complete earlier-PRD acceptance
remain in their parent issues; a synthetic review or a model's memory cannot fill them.
The policy decision is concrete and reviewable in this PR; maintainer final review and
merge remain required under CONTRIBUTING.md.
