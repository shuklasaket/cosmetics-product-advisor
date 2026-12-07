# Catalog evidence recheck on 7 December 2026

The optional [dated batch](../../data/seed/catalog-recheck-20261207.json) appends
46 observations across 19 of 25 existing variants. It records 18 regular prices,
ten availability observations and nine full ingredient declarations with matching
completeness observations. The product IDs, pack identities and earlier
observations keep their original dates. Direct brand storefronts are attributed
as manufacturer sources, and third-party shops as retailer sources. No ratings, review counts, promotions,
images or marketing claims enter this batch.

| Variant | Selected offer or evidence outcome |
| --- | --- |
| Minimalist Light Fluid SPF 50, 50 ml | Official India storefront ₹349 and cart action, full declaration. The older ₹499 Nykaa offer remains separate history. |
| Mamaearth Vitamin C Daily Glow SPF 50, 50 g | ₹399. Page showed inconsistent stock signals, so availability retains its previous date. |
| Aqualogica Glow+ Dewy SPF 50, 50 g | ₹449 and explicitly out of stock on the selected pack. |
| Foxtale Glow SPF 50, 50 ml | ₹375 displayed again. The accepted 6 December main-panel observations remain selected. |
| Re'equil Ultra Matte SPF 50, 50 g | ₹645 and cart action, full declaration. |
| Minimalist Vitamin B5 Moisturizer, 50 g | ₹349 and cart action, full declaration. |
| Re'equil Ceramide and Hyaluronic Acid, 100 g | Full declaration on the reviewed official listing. The offer snapshot was last week and was left at its earlier date. |
| Foxtale Hydrating Ceramide, 50 ml | ₹335 displayed again. The accepted 6 December main-panel observations remain selected. |
| Mamaearth Beetroot Hydraful, 50 g | Promotional pricing and conflicting availability signals. Prior observations retained. |
| Mamaearth Cocoa Rich, 50 g | ₹149. Mixed stock indicators, so availability retains its previous date. |
| Minimalist Multi-Vitamin SPF 50, 50 g | ₹399 and cart action, full declaration. |
| Foxtale Dewy Finish SPF 50, 50 ml | ₹495 and full declaration. Main-panel availability was unconfirmed. |
| Re'equil Oxybenzone Free SPF 50, 50 g | ₹395 and cart action, full declaration. |
| Aqualogica Hydrate+ Dewy, 50 g | ₹449. Availability was unconfirmed. |
| Aqualogica Illuminate+ Dewy, 50 g | ₹449. Availability was unconfirmed. |
| Minimalist Marula Moisturizer, 50 g | ₹299 and cart action, full declaration. |
| Re'equil Oil Free Moisturiser, 50 g | ₹245 and cart action, full declaration. |
| Foxtale Oil Balancing Moisturizer, 50 ml | ₹445. Main-panel availability was unconfirmed. |
| Foxtale Brightening Moisturizer, 50 ml | ₹345. Main-panel availability was unconfirmed. |
| Aqualogica Glow+ JellO, 50 g | ₹499. Availability was unconfirmed. |
| La Shield Fisico Matte, 50 g | Only an old cached approved offer was accessible. Prior observations retained. |
| CeraVe Oil Control Gel-Cream, 52 ml | ₹1,200 and purchase action from the approved India retailer. |
| CeraVe Moisturising Lotion, 236 ml | ₹1,250 and purchase action from the approved India retailer. Previous regular price was ₹1,300. |
| Bioderma Atoderm Cream Ultra, 200 ml | Offer snapshot was last week. Prior observations retained. |
| CeraVe AM SPF 30, 52 ml | Only a past approved offer snapshot was accessible. Prior observations retained. |

The batch was accepted into an isolated SQLite database with explicit resolution
approval. Import without approval rejected atomically and repeating the accepted
batch was unchanged. Total product count stayed at 25 and all 269 pre-existing
observations remained. The assessment used current time on 7 December 2026.
The oily sunscreen example at ₹800 rose from one eligible variant to four,
and the dry moisturiser example at ₹600 rose from one to four. Both shortlists
display up to three results. The eligibility check retained all existing
freshness limits and did not qualify products with unverified critical facts.

Follow the [seed runbook](../../data/seed/README.md) for ordered import and
backup. The evidence refresh was source-by-source, with no live retail connector.
