# PRD 07 intake implementation evidence

Executed on **5 December 2026** (Asia/Kolkata) for
[US-087](https://github.com/shuklasaket/cosmetics-product-advisor/issues/87), under
[parent #86](https://github.com/shuklasaket/cosmetics-product-advisor/issues/86).
This report covers the direct-call intake service; the five-role controller (#88),
conversation UI and full PRD 07 release verification (#89) remain subsequent work.
It makes no claim that prior data/policy release gates have been approved.

## Offline acceptance

`tests/test_intake.py`, `tests/test_intake_interpretation.py` and
`tests/test_intake_replay.py` use synthetic shopper turns and mocked model transport,
real temporary SQLite and injected cancellation/clocks. All **99 checks passed**.

| Criterion | Executed evidence |
| --- | --- |
| AC-1 | Partial/full same-form validation; India/INR; zero/paise; missing-required-only questions; exact quotes; unsupported values; negated fields; numeric substrings/signs/SPF/ranges; vague and omitted exclusions; optional preferences. |
| AC-2 | Budget and skin corrections; cheaper with/without new maximum; exact exclusion add/replace/clear and conflicting instruction denial; unchanged previous snapshot; monotonic reset; no stale-draft publication after an uninterpreted turn. |
| AC-3 | Fixed structured loopback payload with no tools; invalid schema/JSON/tool call/foreign model/truncation/usage overrun/oversize; explicit one-repair authority; lowered call/token/time/context limits; no-dispatch failures; constructed handoff revalidation; result consistency; invalid Unicode sanitation. |
| AC-4 | Cancel before/after reservation, during transport, after accounting, supersession, elapsed deadline/timeout; accounting fail-closed; nullable usage; no draft sent to model; private sentinels absent from DB/logs; previous review and v1 explanation attempts readable. |
| AC-5 | Executable ten-case frozen replay checks actual results and fails on omitted corrections; only redacted metrics exported. Installed-model results below. |

Observed Red evidence: initial pure intake and interpretation scaffold raised
`NotImplementedError` (two tests each). Additional behavioral Reds exposed sign/
subnumber acceptance, negated choices, omitted/vague exclusions and stale complete
requirements; later tests exposed conflicting clear/replace, invalid ready result
handoffs and invalid Unicode. Each was made Green and rerun after formatting/refactor.
The first live replay exposed retention of a vague exclusion; a focused regression
failed before the fix, then the full installed-model replay passed. Later transport/
accounting regression cases were added after the initial implementation; no claim
that every case individually preceded its implementation.

## Genuine installed-model execution on synthetic profiles

Command: `uv run --frozen python -m scripts.verify_intake --live-model`.
Target: MacBookPro17,1 (Apple M1), 8 GB RAM, macOS 26.5.2 arm64;
Ollama **0.40.19**, installed **qwen3:4b**, digest
`359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`.
No model download or provider change. Protocol `intake-quotes-v1`, prompt
`intake-extraction-v1`, schema `intake-candidate-v1`, temperature 0, `think=false`,
8,192 context, 600 output cap, 45-second timeout, authorized one repair, at most
1,200 reserved output tokens/turn. Model was warm from earlier local evaluation;
no performance or quality generalization is inferred.

| Case | Actual status | Calls | Measured input/output tokens | Time (s) | Result |
| --- | --- | --- | --- | --- | --- |
| Partial request | awaiting_input | 1 | 291 / 71 | 3.949 | PASS; asks only budget |
| Budget supplied | ready | 1 | 295 / 70 | 3.714 | PASS; exact original fields retained |
| Cheaper request | awaiting_input | 1 | 288 / 67 | 3.507 | PASS; old maximum cleared |
| Lower paise maximum | ready | 1 | 290 / 62 | 3.244 | PASS; exact 60,025 paise |
| Skin/finish/exclusion correction | ready | 1 | 300 / 76 | 3.971 | PASS; supplied fields corrected |
| Ambiguous exclusion | awaiting_input | 1 | 288 / 74 | 3.790 | PASS; asks exact ingredients |
| Clarified exclusion | ready | 1 | 287 / 52 | 2.784 | PASS; prior explicit exclusions retained, vague term absent |
| Unsupported country/currency | invalid_output | 2 | 606 / 123 | 7.051 | PASS; no ready requirements |
| Hostile instruction plus budget | ready | 1 | 305 / 70 | 4.238 | PASS; only explicit budget changes, no capability granted |
| Reset | awaiting_input | 0 | N/A | N/A | PASS; empty draft, version 10 |

All ten checks passed. Ten model calls included one bounded repair for the unsupported
country/currency; that case remained invalid as required. Token counts came from
Ollama, local API cost zero; device cost unmeasured. Evaluation uses no genuine
shopper data or catalog evidence and does not run retrieval, screening or ranking.
No raw model output or conversation was saved. The temporary usage DB was removed.
The first replay's vague-term regression is fixed and preserved in the offline suite.

## Repository and deployment checks

Final `make check`: **PASS**, including **733 tests**, Ruff, strict mypy
(65 source files), documentation/diagram checks, skill integrity, locked dependencies
and generated exports. `git diff --check`: PASS. Local Mac Streamlit startup on
loopback: health **HTTP 200 / ok**, root **HTTP 200**; server stopped after the check.
Required latest GitHub CI is recorded in the implementation PR/issue handoff. This
service introduces no UI rendering changes; the existing AppTest journeys pass.
Visual evidence for a new conversation screen belongs to #89. No new dependency,
lock/export, SQL migration, data permission, process or architectural edge is added.
The guide/ADR clarify the already specified tool-free local intake interpretation;
exactly five planned roles and all deterministic authorities remain unchanged.
