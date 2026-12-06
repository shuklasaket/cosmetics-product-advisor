# Cosmetic Product Advisor

A private, local Streamlit advisor compares sunscreen and moisturiser for India/INR.
It returns up to three products with price, comparative scores, source citations,
review coverage and explicit ingredient/evidence limitations. Fewer qualifying products
produce fewer results. It makes no guarantee of safety, allergy suitability, clinical
effectiveness or complete regulatory compliance. Genuine catalog/rule/review release
approval remains separate from passing software checks.

## How a recommendation works

One trusted Python/LangGraph controller owns exactly five fixed roles:

1. **Intake and Clarification** extracts bounded exact quotes, validates the same form
   schema, asks for required category/skin/budget or ambiguous exclusions, and retains
   explicit current-session corrections.
2. **Catalog Evidence** reads the local evidence repository and approved retrieval
   contracts; no arbitrary browsing or model-selected endpoint is permitted.
3. **Review Evidence** reuses validated public extraction caches or performs bounded
   local review extraction with supporting review IDs and coverage counts.
4. **Policy and Ranking** applies deterministic eligibility, ingredient/exclusion
   checks and versioned decimal scoring. Sponsorship cannot change eligibility/order.
5. **Explanation and Citation** selects supported claims through the local adapter;
   Python validates claims/citations and retains a factual fallback on failure.

Roles exchange immutable typed views only through the controller. They cannot delegate,
call each other, write preferences, choose arbitrary tools, or change routing/limits.
The structured Form uses the same deterministic services. The model never owns arithmetic,
policy, source truth or final publication. The execution panel reflects actual transitions,
not hidden reasoning. Cancellation prevents new calls and discards stale results.

## Evidence, memory and resource boundaries

SQLite stores attributed public facts, source/conflict/freshness history, permitted
review samples, validated request-independent analyses and redacted accounting. Imports
and migrations are transactional and preserve the last valid database on failure.
Production data access is source-allowlisted; retailer availability is not required for
the frozen demonstration. Missing/stale/conflicting critical evidence remains withheld.

One local profile optionally remembers only INR, India and matte/natural/dewy finish
through an explicit reviewed save. Enabling memory alone saves nothing. Current requests
override saved defaults without changing them; delete/disable removes saved values.
Session clear separately cancels/clears conversation, budget, exclusions and results.
Medical details, prompts, matching reasons, sensitive preferences and raw graph state
never enter persistent profiles, checkpoints, logs or exports.

Ollama runs on loopback; hosted inference is absent. The controller bounds tools,
nested calls, per-step output allowance and time. The Usage view groups actual attempts,
shows unknown tokens as unknown, separates cache reuse from dispatch and exports an
allowlisted JSON run report. Local API expenditure is $0; device/electricity cost is
unmeasured. Tiering and hosted comparisons are unbenchmarked.

## Verification, operation and limits

The offline suite covers schemas, SQLite rollback/recovery, eligibility, citations,
role capabilities/handoffs, cancellation, memory privacy and UI interactions. PRD 09's
[frozen replay](evaluation.md) adds five named scenarios, two edge cases, adversarial
boundaries, parity and an A/B over identical reviews. On the verified target Mac,
raw repeated extraction used 1,416 input tokens; cold creation plus validated warm reuse
used 708 (50% reduction), preserving supported findings/eligibility/scores. This is a
small repeated-workload measurement, not a universal savings or genuine-product claim.
See the [dated report](reports/prd-09-usage-report.md) for model/settings/results.

Start the production app using the [README](../README.md) and use
[SQLite recovery](catalog-storage.md) if migration/accounting is unavailable. Run the
separate labeled synthetic demo using [the evaluation guide](evaluation.md) and
[11-minute sequence](demo-guide.md). No live retailer or paid provider is needed.

There are no accounts, sync, multi-user hosting, clinical advice, autonomous purchases,
scheduled collectors, vector memory or general agent platform. MCP hosting remains an
optional future integration: it grants no present capability and is not needed for
this local release. The maintainer alone reviews and merges implementation PRs.
