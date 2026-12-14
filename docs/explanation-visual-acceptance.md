# Explanation visual acceptance

Reproduce the target-Mac browser portion of [US-084](https://github.com/shuklasaket/cosmetics-product-advisor/issues/84)
with the locked environment and already-installed model. Keep production `app.py`,
genuine dates and databases separate from the labeled demo.

```sh
ADVISOR_OLLAMA_MODEL=qwen3:4b uv run --frozen streamlit run evaluation_demo.py \
  --server.address 127.0.0.1 --server.port 8542
uv run --frozen python -m scripts.verify_explanation_release
uv run --frozen python -m scripts.verify_explanation_release --live-model qwen3:4b
```

The demo warns that products/reviews/rules are fictional and assessment time is frozen.
It owns only ignored `data/local/prd09-demo/`. This never renews genuine facts, approves
real rules or establishes genuine findings. The verifier uses a separate frozen pack
and temporary usage store. No hosted provider or model download is needed.

1. Form: sunscreen/oily/₹800 gives three immediate factual cards. Before explicit
   generation, the unavailable-until-requested status is visible. Record selected
   IDs/order/price/components and the side-by-side fields.
2. Select Generate AI explanations once. Observe progress and actual validated or
   fallback outcome, calls/duration and local $0/device-unmeasured disclosure. Evidence
   inspection or ordinary reruns must not dispatch inference.
3. Check that each card groups fit, customer feedback, ingredient checks and score,
   with identity/price/pack shown once. Field labels must be bold and slightly larger
   than their normal-weight values. Main fields are numbered and detail sentences
   are bullets. Why this recommendation — Fit is one heading; Customer feedback
   contains ratings without a separate Source rating heading. Blank/missing values
   say Not Available, with relevant limitations retained; zero values remain visible.
   Check this hierarchy on desktop and narrow screens. No serialized records appear
   up front.
   Expand the single Original evidence section. Match claims to original ID/type/origin, date/reference/
   version, rule section and sample/counts when present. Manufacturer claims and
   unavailable customer findings remain distinguishable. Document references remain
   inert. Check long references in the narrow layout.
4. Moisturiser/dry/₹600 gives one factual card and invalidates prior generation. Zero
   budget gives no selected card/generation control. Clear removes inputs/results.
5. A separate disposable instance with an absent installed-model tag exercises the
   unavailable-model path without stopping Ollama/downloading a model. Factual cards
   and selection remain intact; the real failure stays visible.
6. Run offline and installed-model 3/1/0 verifiers. They check immutable facts, original
   citations/limitations and fabricated/unrelated citations, price/extra product,
   hostile content/polarity and timeout/unavailable fallback.

Record actual dates, model digest/parameters/counts/tokens/duration and screenshots
in the [dated report](reports/prd-06-explanation-report.md). Do not commit manifests,
prompts/output, private inputs or generated databases. Stop the demo to roll back;
production configuration/schema do not change. The maintainer alone reviews/merges.
