# Frozen evaluation packs

## Usage and final demonstration

`usage-v1.json` is project-authored fictional public test evidence, reusable with this
repository, not genuine reviews or regulatory rules. It freezes four product variants,
two review IDs, a fixed assessment time and seven separately labeled synthetic profiles.
It extends the explanation fixture with a moisturiser and exclusion/edge cases; no source
collection or date renewal is implied. The runner reports its SHA-256 and actual pass/fail.

Run `uv run --frozen python -m scripts.verify_usage_release`; add `--live-model qwen3:4b`
only to explicitly measure an already installed local model. Both arms use identical
review IDs, include cold summary creation and validate warm reuse. Offline token counts
are controlled response values, never measured savings. See [evaluation](../../docs/evaluation.md)
and [dated evidence](../../docs/reports/prd-09-usage-report.md). The separate synthetic
Streamlit entry point and 11-minute demo never use the consumer database.


## Conversation acceptance

`conversation-v1.json` freezes five synthetic complete requests and six follow-up
turns with controlled exact-quote responses. It reuses `explanations-v1.json` public
fictional catalog/review/rule evidence and the fixed assessment time below. The
five requests cover all supported skin types; shared catalog peers preserve the
structured ranking mean. This is acceptance test data, never genuine shopper data.

Run `uv run --frozen python -m scripts.verify_conversation_release` for controlled
offline replay, or add `--live-model qwen3:4b` for an installed local-model replay.
Both reports include SHA-256 identities and redacted outcomes; the live replay
must derive real extraction artifacts, never substitute the recorded quote map.
Optional `--database PATH` reads genuine catalog evidence with fixed synthetic
requirements. See [PRD 07 report](../../docs/reports/prd-07-conversation-report.md).

## Explanation evidence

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
