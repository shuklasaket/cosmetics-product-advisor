# Shortlist relevance on four public shopper profiles

On 7 December 2026, the production ranking and an ascending-price baseline
returned identical orders in all four profiles. The first product matched the
preferred evidence in two profiles. Both ranked the documented matte sunscreen
and oil-control gel-cream second. This makes missing structured preference
evidence a concrete issue in the frozen catalog.

## Judgments and frozen evidence

The assessment clock is 26 November 2026 at 06:00 UTC. The
[25-variant catalog](../../data/seed/catalog-v1.json) supplies exact product
identities, dated regular prices, ingredient declarations and source references.
Profiles are authored examples. Candidate relevance was assigned from the
documented product positioning before running the scorer. Grade 2 means that the
name or source declares the requested property. Grade 1 means eligible, with no
equally direct support for the preference. These judgments concern stated
shopping preferences and do not measure individual outcomes.

| Profile | Grade 2 and rationale | Grade 1 |
| --- | --- | --- |
| Oily, matte sunscreen, ₹800 | La Shield Fisico Matte 50 g explicitly declares a matte finish. | Minimalist Light Fluid 50 ml |
| Normal, fluid sunscreen, ₹800 | Minimalist Light Fluid 50 ml explicitly identifies the fluid variant. | La Shield Fisico Matte 50 g |
| Oily, gel-cream moisturiser, ₹1,500 | CeraVe Oil Control 52 ml identifies both the gel-cream form and oil-control positioning. | Bioderma Atoderm Cream Ultra 200 ml and CeraVe Moisturising Lotion 236 ml |
| Dry, moisturiser, ₹1,500 | Bioderma Atoderm Cream Ultra 200 ml and CeraVe Moisturising Lotion 236 ml both identify dry skin in their exact product references. | CeraVe Oil Control 52 ml |

The relevant product evidence is linked in the seed. See the [La Shield listing](https://www.kunchals.in/products/la-shield-fisico-matte-sunscreen-gel-spf-50-50g),
[Minimalist listing](https://beminimalist.co/products/light-fluid-spf-50-sunscreen?variant=45875483115681),
[CeraVe Oil Control listing](https://www.1mg.com/otc/cerave-oil-control-moisturising-gel-cream-otc1090621),
[CeraVe lotion listing](https://www.1mg.com/otc/cerave-moisturising-lotion-for-normal-to-dry-skin-otc910895)
and [Bioderma manufacturer page](https://www.bioderma-india.in/our-products/atoderm/creme-ultra).

Both arms use the same hard-eligible pool. The baseline sorts verified regular
price in paise, then stable ID. Every eligible set fits within three items and
has full judgment coverage. The comparison uses nDCG@3, which gives more credit
for placing a preferred product higher in the shortlist. See the [NIST ranked
retrieval methodology](https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=932336).

| Profile | Eligible | Policy nDCG@3 | Price nDCG@3 | First product |
| --- | ---: | ---: | ---: | --- |
| Matte sunscreen | 2 | 0.797 | 0.797 | Minimalist Light Fluid |
| Fluid sunscreen | 2 | 1.000 | 1.000 | Minimalist Light Fluid |
| Gel-cream moisturiser | 3 | 0.821 | 0.821 | Bioderma Atoderm Cream Ultra |
| Dry-skin moisturiser | 3 | 0.951 | 0.951 | Bioderma Atoderm Cream Ultra |
| Mean | | 0.892 | 0.892 | |

The frozen seed contains no typed comparison claims or analyzed review handoff
for these cases. The two misses identify evidence to capture and re-evaluate.
The four judgments come from one assessor, so retain the existing weights and
reserve independent judgments for a later calibration exercise.

## Reproduce

```sh
uv run --frozen python -m scripts.verify_ranking_relevance
uv run --frozen pytest -q tests/test_ranking_scores.py tests/test_ranking_eligibility.py
```

The evaluator uses only the repository seed and active rule manifest. It runs
each profile twice and verifies that eligible IDs equal the fixed judgment
set. The focused tests separately exercise exclusions, incomplete evidence,
stable tie ordering and sponsorship neutrality. The frozen assessment describes
the dated fixture. Use the current-time verifier and reviewed offer batches
for current catalog qualification.
