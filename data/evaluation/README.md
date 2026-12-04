# Explanation acceptance fixtures

`explanations-v1.json` is **synthetic**, frozen as `explanation-acceptance-v1`.
All products, manufacturer claims, review observations and rule cases are fictional
test vectors, generated from the existing synthetic acceptance builders. They are
not genuine consumer evidence, production rules, or permission to fetch sources.
Original references retain the synthetic fixtures' example/document values.

The fixed assessment time is 19 October 2026 at 12:00 UTC. Replaying this timestamp
checks controlled freshness boundaries; it does not claim facts are current today.
The fixture combines three variants, manufacturer-origin claims, a mixed positive/
negative two-review sample on the first variant and missing reviews on the others.
No user data, private preference, raw conversation or genuine review sample is used.

Run `uv run --frozen python -m scripts.verify_explanation_release`; add
`--live-model qwen3:4b` only for an explicit installed-model evaluation. The report
includes this file's SHA-256 and redacted metrics, never the raw model output.
See the [explanation guide](../../docs/explanation-claims.md) and
[executed report](../../docs/reports/prd-06-explanation-report.md).
