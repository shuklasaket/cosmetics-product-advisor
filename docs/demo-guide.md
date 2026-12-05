# Eleven-minute local demonstration

Use the [startup and recovery guide](evaluation.md) and the pinned environment. Keep a
copy of the [executed evidence](reports/prd-09-usage-report.md) available. Launch the
explicit synthetic demo, not a consumer database. All demonstration products, profiles,
rules and review text are fictional. The frozen assessment date is visible; no stale
fact has been renewed. Ollama must already contain qwen3:4b for the conversational part.
Without it, demonstrate Form/factual fallback and the offline replay rather than claim
that conversation inference ran.

| Time | Action | Observable evidence |
| --- | --- | --- |
| 0:00–1:00 | Open `evaluation_demo.py`; identify synthetic banner and local-only scope | Separate demo database, supported India/INR/categories; explain no safety guarantee |
| 1:00–2:00 | Form: sunscreen, oily, ₹800; Find products | Three eligible IDs with deterministic prices/scores and citations; no live retailer |
| 2:00–3:00 | Form: moisturiser, dry, ₹600; then sunscreen with ₹1 | One moisturiser supported by dry-skin source claim; zero cheap sunscreen with actual withholding reasons |
| 3:00–4:00 | Sensitive sunscreen, ₹800, exclusion `Synthetic A`; inspect withheld list | Confirmed match excluded; unresolved others require clarification; constraints preserved |
| 4:00–5:30 | Conversation: “I need sunscreen for oily skin.”; answer “My maximum is INR 800.” | Required-budget clarification, five real role transitions, validated shortlist/factual fallback; no hidden reasoning |
| 5:30–6:30 | Submit complete sunscreen/oily/₹800 request again; inspect Execution then Usage | Cache products visible, fewer fresh calls, exact model/prompt/protocol, actual measured/unknown totals |
| 6:30–7:15 | Download redacted JSON | Inspect run/product/version/usage/status fields; no prompts/budget/exclusion/medical/matching details |
| 7:15–8:15 | Enable memory, review INR/India/matte, explicitly save; reload; override finish in a request | Three visible saved defaults; request-only change does not write; explain separate session clear/delete |
| 8:15–9:30 | Run `uv run --frozen python -m scripts.verify_usage_release` | Seven cases and twelve boundary checks pass; offline responses explicitly synthetic; missing ingredients/source outage/citations/injection/ceilings/role denial covered |
| 9:30–10:30 | Inspect dated live A/B report; optionally rerun `--live-model qwen3:4b` afterward | A 1,416 vs B 708 input tokens; B includes creation; findings/scores preserved; $0 local API, device unmeasured; no hosted comparison |
| 10:30–11:00 | Recap limitations/recovery and show project overview | Genuine evidence approvals remain separate; no MCP server or paid routing; local startup and backup restoration documented |

Allow local-model calls to finish under their actual bounds; do not relabel elapsed
waiting as completed work. The optional full live replay takes longer than the timed
presentation and should be prepared beforehand. Use the dated report during the timed
slot rather than inventing a new benchmark. If a call times out, show the truthful
fallback/status and continue with frozen offline evidence.

After the demo, stop its server. Keep/delete its disposable directory according to local
needs; never clear the production catalog to reset a demo. Preference deletion within
the demo affects only that local demo profile. Normal `app.py` continues with current
time and reviewed production rules.
