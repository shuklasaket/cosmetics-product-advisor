# Reproduce PRD 09 locally

Use the pinned Python 3.12.15 / uv 0.13.1 setup in the [README](../README.md), then:

```sh
make setup
uv run --frozen python -m scripts.verify_usage_release
make check
```

The first command emits a redacted JSON report and returns nonzero on a failed scenario.
It requires no retailer, internet, model or genuine user profile. Outbound source/model
responses are controlled synthetic fixtures. Offline token counts are fixture values,
not measured savings. Dates in the report distinguish actual execution UTC from the
fixed evidence assessment time. Never feed a real user's request to an evaluation export.

`data/evaluation/usage-v1.json` freezes fictional products, manufacturer claims, review
IDs/text, proposed rules, assessment time and separately labeled synthetic profiles.
It is project-authored public test evidence reusable with this repository. It contains
no genuine reviewer identities or clinical/regulatory approval. Its SHA-256 appears in
each report. Keep fixture changes versioned and inspect expected outcome changes; the
runner fails if an oracle changes to an incorrect result. Never refresh dates merely to
make tests pass or present fictional products as consumer recommendations.

The five scenarios are oily sunscreen ₹800, dry moisturiser ₹600, sensitive skin with
an explicit exclusion, a very limited budget, and sponsorship neutrality. Edge cases
cover missing ingredients and a recorded source/API failure (three bounded attempts,
then valid local evidence). The sensitive exclusion case returns zero recommendations:
one confirmed match is excluded and unmatched terms require clarification for others.
Zero/fewer results are correct outcomes; unknown evidence never becomes approval.

Twelve additional checks exercise tool/model/output ceilings, invalid handoffs,
unsupported capabilities/country, duplicates, conflicting prices, preference restart
reuse/deletion, invalid citations/injection, and missing required intake/cancellation.
The existing conversation/explanation verifiers are reused rather than maintaining a
second implementation of their adversarial cases. Every published recommendation must
match the direct deterministic service and retain supported claim-level citations.

## Installed local model A/B

Explicitly opt into an already installed loopback model; no download or hosted fallback:

```sh
uv run --frozen python -m scripts.verify_usage_release --live-model qwen3:4b
```

The same seven scenarios execute with genuine installed-model review/explanation calls.
The boundary matrix remains controlled/offline so failures are reproducible. The A/B
uses the same frozen review IDs and two identical workloads per arm:

| Arm | First workload | Second workload | Counted work |
| --- | --- | --- | --- |
| A | Bounded raw reviews, no summary cache | Bounded raw reviews, no summary cache | Every extraction/repair |
| B | Raw reviews → validated batched extraction/cache | Revalidate and reuse cache | All cold creation/repairs plus warm reuse |

Both arms use identical model/settings and supported-aspect validation. Review findings
are compared by supported benefits/complaints, sentiment and source IDs; eligibility and
numeric scores must also remain identical. B receives no answer unavailable to A. Model
memory is not forcibly unloaded; the summary cache starts empty, A precedes B, and elapsed
time is observational rather than randomized performance evidence. No inference is made
about unrelated datasets or all future shopper runs.

Reports include full attempt counts, measured/unknown tokens, summed-call durations,
wall time, cache phases, digest/settings, and local API expenditure $0 with unmeasured
device costs. Input reduction is `100*(A-B)/A` only if both totals are complete and A>0.
Zero/unknown denominators produce null; negative savings and missed 20% targets remain
results requiring tuning, never fabricated success. [Executed evidence](reports/prd-09-usage-report.md)
records this machine's observed values.

## Isolated visible demonstration

```sh
uv run --frozen streamlit run evaluation_demo.py --server.address 127.0.0.1
```

This explicitly labeled synthetic entry point uses only
`data/local/prd09-demo/synthetic.db`, fictional rules and a frozen assessment clock.
It never points at the consumer catalog. The normal `app.py` entry always uses current
time and reviewed production rules. The demo starts without a model; its form, evidence
and factual fallbacks work offline. For natural-language intake and live usage, configure
only the already installed local model:

```sh
ADVISOR_OLLAMA_MODEL=qwen3:4b uv run --frozen streamlit run evaluation_demo.py --server.address 127.0.0.1
```

Use “I need sunscreen for oily skin. My maximum is INR 800.” in Conversation. Inspect the
five-role execution panel, then select Usage and download the redacted report. Repeat
with the same request to see review cache coverage and no invented model call. The
[11-minute demo guide](demo-guide.md) supplies the remaining sequence.

A fixture/hash mismatch requires deliberate fixture review. A missing model uses factual
fallback in the form; conversation asks for configured local inference. A model timeout
or invalid output remains explicit. For corrupt demo data, stop this separate demo and
move its disposable directory aside, then relaunch to bootstrap it. Never apply that
procedure to production data. For production migration/recovery use the
[storage guide](catalog-storage.md). Reverting application changes preserves existing
schema-v9 databases and their last-valid evidence/preferences.
