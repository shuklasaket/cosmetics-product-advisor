# Changelog

Notable product and development-workflow changes are recorded here using the
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) format. See the
[maintenance policy](CONTRIBUTING.md#changelog) for when and how to update this file.

## Unreleased

No tagged or published releases have been recorded. The entries below describe the
implemented capabilities, requirements, and development workflow. PRD acceptance
evidence and genuine-data limitations remain recorded separately; no versioned release is implied.

### Changed

- Split oversized application, verification and test modules by responsibility,
  keeping all maintained Python files below 400 lines and preserving existing
  behavior/imports. Document the final-draft-1 feature inventory and GitHub/local
  backup recovery paths in the [baseline guide](docs/final-draft-1.md).

- Make recommendation field labels bold and slightly larger than their values,
  including separate sponsorship and source-rating labels, for easier scanning.
  ([US-144](https://github.com/shuklasaket/cosmetics-product-advisor/issues/144))

- Consolidate recommendation cards into fit, customer feedback, ingredient checks
  and score sections, with specific findings and related uncertainty together.
  Simplify comparison rows and place provenance/calculation records in one collapsed
  evidence section per product; preserve factual fallback and original source links.
  ([US-142](https://github.com/shuklasaket/cosmetics-product-advisor/issues/142))

- Hide Deploy in the header and place borderless Usage in its position, retaining
  deployment support. Temporarily hide the results-level review-analysis action
  and its guidance while preserving its implementation and cached review views.
  Improve readability with near-black text, stronger headings and labels, readable
  helper captions, distinct field treatments and teal primary actions.
  ([US-140](https://github.com/shuklasaket/cosmetics-product-advisor/issues/140))

- Show category-specific texture and finish examples and immediate plain-language
  explanations for collected/analyzed reviews. Keep search explicit and preserve
  draft preferences across guidance changes. Temporarily hide and disable operator
  status while retaining the feature for a later re-enable.
  ([US-138](https://github.com/shuklasaket/cosmetics-product-advisor/issues/138))

- Move Usage to a separate top-right control beside Deploy and restore Conversation
  as a disabled button next to Form. Preserve submitted form inputs across Usage visits.
  ([US-136](https://github.com/shuklasaket/cosmetics-product-advisor/issues/136))

- Show Side-by-side comparison immediately after the product results table and
  before Recommendation details. Keep Catalog Discovery in the table and remove
  its repeated bottom cards and detail-navigation buttons.
  ([US-134](https://github.com/shuklasaket/cosmetics-product-advisor/issues/134))

- Use genuine customer-review coverage in recommendations, with collected/analyzed
  minimum filters, persisted validated findings, explicit results-level analysis,
  conservative sample-based scoring and a disclosed customer-review fallback.
  Add catalog-wide collection planning and approved atomic merge/refresh imports;
  keep sample statistics separate from unknown source-wide ratings/counts.
  ([US-132](https://github.com/shuklasaket/cosmetics-product-advisor/issues/132))

- Use an inclusive 0–90-day freshness window for catalog evidence, return up to five
  eligible recommendations, and remove the duplicate Matching products column.
  Preserve historical audit policies and document recovery of legacy local catalogs.
  ([US-130](https://github.com/shuklasaket/cosmetics-product-advisor/issues/130))

- Explain all five result groups before the summary table and remove the duplicate
  Ranked shortlist heading and paragraph below it, retaining recommendation cards,
  comparison and explanation controls.
  ([US-128](https://github.com/shuklasaket/cosmetics-product-advisor/issues/128))

- Show search results in the order Catalog Discovery, Ranked Shortlist, Matching
  products, Withheld Products and Requires verification. Include filtered discovery
  and shortlist total scores alongside the existing compact product groups;
  retain detailed recommendations and discovery controls.
  ([US-126](https://github.com/shuklasaket/cosmetics-product-advisor/issues/126))

### Fixed

- Number recommendation fields, combine the recommendation/fit heading and bullet
  detail sentences. Show Not Available for missing values and group ratings with
  Customer feedback across normal explanations, fallback cards and comparison.
  ([US-146](https://github.com/shuklasaket/cosmetics-product-advisor/issues/146))

- Send compact references to supported explanation options and resolve them against
  trusted manifest claims in Python, avoiding model-side copies of claim and citation
  details. ([#120](https://github.com/shuklasaket/cosmetics-product-advisor/issues/120))

### Added

- Add a [beginner visual folder guide](docs/beginner-project-guide.md) with three
  architecture diagrams, a searchable source-file explorer and a Python learning
  order, distinguishing enabled Form behavior from the disabled Conversation UI.

- Compare eligible matches, withheld products and products requiring verification
  in one three-column search summary with sourced product links and explicit empty
  groups; retain detailed recommendations and separate catalog discovery.
  ([US-124](https://github.com/shuklasaket/cosmetics-product-advisor/issues/124))

- Private local review evidence for three exact-pack moisturisers and a text-free
  verifier manifest, extending the earlier four sunscreen variants.
  ([#112](https://github.com/shuklasaket/cosmetics-product-advisor/issues/112))

- Verify the privately authorized 20-review/four-product genuine sample with
  hash-bound permission/provenance metadata, supported recurring complaints and
  benefits, local model/cache acceptance and text-free reports. Restricted excerpts
  remain in ignored local storage
  ([US-105](https://github.com/shuklasaket/cosmetics-product-advisor/issues/105)).

- Add a dated factual recheck of two existing Foxtale variants for genuine positive
  ranking examples, preserving source history and review unknowns; record policy
  assessment and native Mac comparison evidence
  ([US-075](https://github.com/shuklasaket/cosmetics-product-advisor/issues/75)).

- Inspect role-attributed local model usage, explicit partial/unknown totals, cache
  coverage and redacted JSON run reports without retaining consumer inputs
  ([US-099](https://github.com/shuklasaket/cosmetics-product-advisor/issues/99)).
- Rerun seven frozen evaluation scenarios and measured raw/cache A/B, with an isolated
  synthetic demo, startup/recovery guide, project overview and timed demonstration
  ([US-100](https://github.com/shuklasaket/cosmetics-product-advisor/issues/100)).

- Review, save, reuse, edit and delete the three allowed preferences from a local
  sidebar. Attribute defaults in Form and Conversation, preserve explicit request
  overrides, and separate private session clearing from memory deletion/disable.
  Report storage failures truthfully and add fresh-process restart/privacy checks.
  Uses the existing schema-v9 store without new settings or dependencies.
  ([#95](https://github.com/shuklasaket/cosmetics-product-advisor/issues/95))

- Store one reviewed local profile containing only INR, India and matte/natural/dewy
  finish through a session-authorized, one-use save action outside every role.
  Reject sensitive/unknown fields, preserve prior values on failure and support
  deletion with truthful corrupt/unavailable status. Requires explicit schema-v9
  migration; catalog backups omit preferences to prevent deletion replay.
  Preferences panel and default reuse follow separately.
  ([#94](https://github.com/shuklasaket/cosmetics-product-advisor/issues/94))

- Converse privately with the five-role controller, correct requirements, ask for
  cheaper options, inspect actual execution/coverage and cancel or reset without
  waiting for inference. Suppress obsolete results, keep the form available and
  add frozen paired replay plus installed-model/Mac visual acceptance evidence.
  Strengthen exact budget quoting in intake prompt v2; old redacted v1 attempts
  remain readable. No new settings, dependencies or database migration.
  ([#89](https://github.com/shuklasaket/cosmetics-product-advisor/issues/89))

- Orchestrate the five fixed recommendation roles through in-process LangGraph,
  preserving deterministic eligibility/scores with shared nested call/token/deadline
  bounds, stable five-product fresh review coverage and valid-cache reuse. Suppress
  cancelled/superseded output and persist only redacted controller events. Requires
  explicit backed-up schema-v8 migration and updated locked dependencies; conversation
  UI/release verification follows in US-089.
  ([#88](https://github.com/shuklasaket/cosmetics-product-advisor/issues/88))

- Validate private conversational intake against the form's requirements with
  exact current-message quotes, missing-field/exclusion clarification, session
  corrections and cheaper-budget handling. Bound local extraction/repair and keep
  sensitive drafts in memory with monotonic reset/cancellation and redacted usage.
  Add installed-model replay evidence; graph and conversation UI follow separately.
  ([#87](https://github.com/shuklasaket/cosmetics-product-advisor/issues/87))

- Explain each ranked recommendation with supported fit/benefit/drawback claims,
  ingredient limitations and original claim-level citations. Explicit bounded local
  AI generation preserves factual cards on failure; changed searches/evidence discard
  session explanations. Compact the model handoff for an 8 GB Mac, default context
  to 12,288 tokens and timeout to 60 seconds; retain two calls and 1,500 tokens/call.
  Add frozen adversarial replay and target-Mac model evidence.
  ([#84](https://github.com/shuklasaket/cosmetics-product-advisor/issues/84))

- Generate constrained explanation choices through local Ollama with two-call/one
  authorized repair limits, 1,500 output tokens per call, shared budgets, timeout
  and cancellation checks, useful factual fallback, and redacted role-specific usage.
  Explanation payloads stay in memory; card integration remains subsequent work.
  ([#82](https://github.com/shuklasaket/cosmetics-product-advisor/issues/82))

- Validate constrained explanation choices against an immutable selected-product
  evidence manifest, preserve mixed-review drawbacks and original citations, and
  render truthful factual fallback in Python. This session-only service rejects
  unrelated citations and changed facts; model dispatch and card integration
  remain subsequent work.
  ([#80](https://github.com/shuklasaket/cosmetics-product-advisor/issues/80))

- Find up to three eligible products with sourced cards, side-by-side comparison,
  explicit verification/withholding groups and model-free factual fallback.
  Recompute rankings on reruns; share submitted exclusions with detail screening.
  Schema v7 adds only public score/version audit artifacts, with explicit backup
  and recovery. Current genuine evidence and proposed-policy release approval
  remain pending. ([#75](https://github.com/shuklasaket/cosmetics-product-advisor/issues/75))

- Rank eligible products with a frozen proposed Decimal scoring policy, inspectable
  evidence/components, stable top-three selection and a separate allowlisted audit
  handoff. Missing review analysis contributes zero; sponsorship never affects
  scores. Policy calibration and the comparison UI remain release work.
  ([#74](https://github.com/shuklasaket/cosmetics-product-advisor/issues/74))

- Add a session-only hard eligibility handoff before ranking, with inclusive INR
  budgets, critical freshness/conflict checks, ingredient/personal exclusions and
  separate verification reasons. Forged or outdated handoffs are rejected before
  scoring. ([#73](https://github.com/shuklasaket/cosmetics-product-advisor/issues/73))

- Show linked review findings, recurring/single observations, explicit skin-type feedback and honest coverage/confidence limits in product details ([US-067](https://github.com/shuklasaket/cosmetics-product-advisor/issues/67)).

- Validate review findings against supported evidence, allow one authorized bounded repair, and cache only versioned public extraction in SQLite schema v6 ([US-066](https://github.com/shuklasaket/cosmetics-product-advisor/issues/66)).

- Add bounded local Ollama review extraction, optional health controls, raw review access,
  and schema-v5 redacted attempt accounting ([US-065](https://github.com/shuklasaket/cosmetics-product-advisor/issues/65)).
  Evidence validation and findings display remain dependent work.


- A typed, source-linked local review sample contract and transactional importer with
  exact-variant mapping, identifier removal, duplicate/count reconciliation, and
  repetitive-sample limits. The genuine eight-review test sample remains ignored
  local data and is not redistributed. ([#64](https://github.com/shuklasaket/cosmetics-product-advisor/issues/64))

- A bounded, source-reviewed India ingredient rule manifest and product-detail
  screening panel. It shows exact regulatory citations and limitations, recomputes
  session-only personal exclusions, keeps malformed rule updates from replacing the
  last valid set, and never presents screening as a safety or compliance assurance.
  ([#57](https://github.com/shuklasaket/cosmetics-product-advisor/issues/57))

- Scoped category and use-condition checks, explicit failed restrictions and exact
  concentration limits, conflicting-evidence withholding, and public evidence/rule
  fingerprints complete the deterministic PRD 03 evaluator. Findings retain the
  checked conditions, rule version and date; genuine India rules remain pending.
  ([#56](https://github.com/shuklasaket/cosmetics-product-advisor/issues/56))

- Deterministic, synthetic-first PRD 03 ingredient-rule contracts and evaluator with
  provenance-required rules, curated alias matching, conservative incomplete-evidence
  handling, and versioned eligibility outcomes. No genuine regulatory rules or personal
  exclusions are persisted. (Refs #56)

- Five exact, reviewed Open Beauty Facts mappings and accepted payload-free refresh
  outcomes for a bounded set of complete-formulation, exact-pack India variants. The
  release-evidence importer registers only the reviewed source metadata and allowlisted
  factual fields; records with missing, corrupted, or mismatched formulation data remain
  excluded. The PRD 02 release gate deliberately remains incomplete until legacy selected
  facts are refreshed and final release evidence is recorded. (Refs #35)

- Ten reviewed official-storefront variants expand the permitted India catalog to
  20 products, split evenly across sunscreen and moisturiser. Fact-level identity,
  pack, regular INR price, India availability, attribution and verification metadata
  remain explicit; unreviewed ingredients and Open Beauty Facts mappings stay unknown.
  (Refs #35)

- Payload-free persistence of returned, missing, and rejected field statuses when a
  PRD 02 exact-variant review requires further work. Candidate facts and mappings remain
  uncommitted, so last-valid catalog evidence is preserved while operators retain the
  genuine retrieval outcome for review. (Refs #35)

- A strict, read-only PRD 02 release verifier for the approved 20–30-variant catalog,
  reviewed refresh mappings, source permission/attribution, and the accepted 7-day
  price/availability and 30-day other-fact freshness limits. It fails closed and
  remains payload-free until genuine evidence is complete. (Refs #35)

- Explicit per-product Open Beauty Facts refresh controls, evidence freshness/conflict
  and validation details, and a read-only operator status view. Approved sources and
  reviewed mappings are required; failures retain dated local facts, and retrieved
  candidates remain unverified. Owned HTTP clients now close after each request.
  ([#37](https://github.com/shuklasaket/cosmetics-product-advisor/issues/37))

- Review-gated, transactional PRD 02 refresh commits with exact variant mappings,
  append-only unverified observations, durable payload-free outcomes, schema-v3 backup
  migration, unchanged last-valid catalog facts on rejected or failed input, and
  qualification withheld for unresolved critical conflicts.
  ([#39](https://github.com/shuklasaket/cosmetics-product-advisor/issues/39))
- Deterministic source-precedence, conflict-retention, freshness, and critical-evidence
  qualification policy for future recommendation inputs; catalog browsing remains unchanged.
  ([#38](https://github.com/shuklasaket/cosmetics-product-advisor/issues/38))
- A bounded, read-only Open Beauty Facts adapter with allowlisted v3 barcode lookups,
  10-second per-attempt limits, retry/backoff limits, payload-free validated candidates,
  explicit missing/partial/invalid outcomes, and a public-evidence-only fresh/stale
  in-memory cache. Exact catalog mapping and transactional commits remain separate work.
  ([#36](https://github.com/shuklasaket/cosmetics-product-advisor/issues/36))
- Approved-source registry persistence and strict HTTPS destination/redirect authorization,
  with disabled-by-default registrations, schema-v2 backup migration, external-ID mapping,
  and typed payload-free refresh outcomes with bounded attempts and sanitized error codes.
  ([#34](https://github.com/shuklasaket/cosmetics-product-advisor/issues/34))
- A reproducible offline PRD 01 release runbook and read-only verifier for the genuine
  India catalog, with target-Mac launch/restart evidence, genuine UI provenance checks,
  and validated backup/restore acceptance coverage.
  ([#20](https://github.com/shuklasaket/cosmetics-product-advisor/issues/20))
- A permitted, versioned India-online starter catalog with five genuine sunscreens and
  five genuine moisturisers, fact-level manufacturer/retailer provenance, documented
  non-commercial source boundaries, repeatable import and budget-search verification.
  ([#19](https://github.com/shuklasaket/cosmetics-product-advisor/issues/19))
- Sourced Streamlit catalog results and product details with stable ordering,
  field-level attribution and verification timestamps, explicit unknown/sponsorship
  states, declared-claim wording, inert external text, and recoverable empty or
  unavailable-catalog states. Genuine starter data remains pending.
  ([#18](https://github.com/shuklasaket/cosmetics-product-advisor/issues/18))
- A private Streamlit search form for supported category and skin-type choices,
  India/INR defaults, exact budget validation, optional exclusions/preferences,
  sanitized recovery errors, and complete session clearing. Catalog result display
  remains pending. ([#17](https://github.com/shuklasaket/cosmetics-product-advisor/issues/17))
- Read-only catalog search and detail services with exact category/India availability
  and inclusive integer-paise budget filters, stable case-sensitive name/ID ordering,
  field evidence/history, and distinct empty/unavailable outcomes. Catalog UI and
  genuine seed remain pending.
  ([#16](https://github.com/shuklasaket/cosmetics-product-advisor/issues/16))
- A local `catalog-v1` JSON import command with whole-batch validation, sanitized row
  reports, explicit resolution replacements, repeat-import handling, and atomic writes
  that reject stale snapshots while preserving evidence history.
  ([#15](https://github.com/shuklasaket/cosmetics-product-advisor/issues/15))
- SQLite catalog evidence storage with immutable observation history, explicit resolutions,
  integrity constraints, atomic schema initialization/upgrades, and validated backup/restore
  into a new path. Import/search/catalog UI and genuine seed remain pending.
  ([#14](https://github.com/shuklasaket/cosmetics-product-advisor/issues/14))
- Pydantic shopper-request and `catalog-v1` evidence contracts with exact integer-paise
  conversion, explicit unknowns, field-level provenance and conflict resolution, variant
  and rating-snapshot checks, and sanitized validation messages. Storage, imports and
  the catalog UI remain pending.
  ([#13](https://github.com/shuklasaket/cosmetics-product-advisor/issues/13))
- A `prd-to-stories` repository skill for drafting PRD story plans and creating or
  updating GitHub backlogs when requested, with requirement coverage, acceptance
  scenarios, verification, dependencies, and documented chat prompts.
  ([#11](https://github.com/shuklasaket/cosmetics-product-advisor/pull/11))
- A curated changelog and same-PR changelog review in the development completion process.
  ([#7](https://github.com/shuklasaket/cosmetics-product-advisor/pull/7))
- GitHub story and PRD tracking forms, managed labels and backlog views, readiness and
  ownership rules, dependency and parallel-work planning, and live story-issue verification
  in PR checks. ([#6](https://github.com/shuklasaket/cosmetics-product-advisor/pull/6))
- TDD guidance covering Red/Green/Refactor, test boundaries, evidence, and justified
  exemptions in PRs. ([#5](https://github.com/shuklasaket/cosmetics-product-advisor/pull/5))
- Seven project development skills with pinned provenance, local integration boundaries,
  and offline integrity checks. ([#4](https://github.com/shuklasaket/cosmetics-product-advisor/pull/4))
- A local Streamlit development preview, validated configuration, pinned Python/uv
  dependencies, offline quality checks and CI, data-intake templates, and setup/recovery
  guidance. The preview does not implement catalog search or recommendations.
  ([9046596](https://github.com/shuklasaket/cosmetics-product-advisor/commit/90465964e6278b811c35e011a35660d03c87b9b0))
- Nine incremental PRDs, shared technical requirements, editable architecture diagrams,
  and a proposed architecture decision record.
  ([862bef8](https://github.com/shuklasaket/cosmetics-product-advisor/commit/862bef8013150930b343b84418adaac9a6dc989b))

### Changed

- Temporarily hide the nonworking Conversation option from the UI while retaining
  its implementation and tests. Form and Usage remain available; existing
  Conversation selections return to Form.
  ([#122](https://github.com/shuklasaket/cosmetics-product-advisor/issues/122))

- A dated India catalog recheck with 46 observations for 19 existing variants,
  including nine full ingredient declarations and explicit gaps where availability
  could not be confirmed. ([#115](https://github.com/shuklasaket/cosmetics-product-advisor/issues/115))

- Reconciled the local MVP's merged acceptance evidence, PRD lifecycle and Kanban
  projections; recorded fresh genuine-source, private-review, controller and usage
  checks while preserving evidence dates, private-use limits and uncalibrated scoring.
  Aligned USE-04 with the already implemented AGT-01/TR-17 tool-free local intake
  extraction boundary. Final documentation review remains tracked in
  [PRD 09](https://github.com/shuklasaket/cosmetics-product-advisor/issues/98).

- Match **Requires verification** to the compact **Withheld products** layout in
  search and conversation: at most five numbered brand/name/product-link rows,
  with safe URL fallbacks and same-snapshot identities. Verification products remain
  separate and unscored; detailed reasons stay in the session-only policy handoff
  ([US-109](https://github.com/shuklasaket/cosmetics-product-advisor/issues/109)).

- Simplify withheld products in search and conversation to at most five numbered
  rows with brand, product name and a sourced product URL; keep links bound to
  the assessed snapshot and show an honest fallback when unavailable
  ([US-107](https://github.com/shuklasaket/cosmetics-product-advisor/issues/107)).

- Align the isolated synthetic demo's post-generation configuration so validated
  explanations publish; preserve production freshness checks and add native Mac
  citation/fallback acceptance evidence
  ([US-084](https://github.com/shuklasaket/cosmetics-product-advisor/issues/84)).

- Rechecked all ten original India catalog products with append-only source and fact
  history. Selected regular prices now reflect ₹449 for Aqualogica Glow+ Dewy 50 g
  and ₹395 for Re'equil Ceramide & Hyaluronic Acid 100 g. The maintainer confirmed
  the Mamaearth Vitamin C Daily Glow 50 g PA++++ correction for the same exact
  variant; the new selected evidence lets the strict PRD 02 gate pass on a fresh
  catalog while the earlier PA+++ history remains inspectable. (Refs #35)

- Story PR issue validation now falls back to the repository's fixed public GitHub
  issue endpoint if the local `gh` credential is unavailable or expired. The fallback
  is read-only, bounded, and fails closed, while authenticated `gh` remains preferred.
  PRD 02 freshness checks now evaluate explicitly selected facts so immutable,
  superseded provenance remains auditable without being mistaken for current evidence.
  (Refs #35)

- Replanned the remaining PRD 02–09 work around a trusted LangGraph controller and
  exactly five fixed, least-privilege roles for intake/clarification, catalog evidence,
  review evidence, policy/ranking, and explanation/citation. The revision adds typed
  role handoffs, central limits/redaction, and role-attributed verification while keeping
  existing catalog behavior unchanged.

- Replanned the remaining PRD 02–09 work around the implemented catalog and
  source contracts, with smaller per-release delivery paths, a single editable
  architecture view, and a proposed incremental architecture decision. No runtime
  behavior or completed PRD 01 requirement changed.

- Defined the developer agent story lifecycle and linked the shared Kanban project,
  with required issue-label/Project Status updates and read-back verification,
  readiness and ownership gates, rework/blocker handling, and completion only after
  the user's merge and verified acceptance evidence.

- Reserved final PR review and merging for the user. Agents hand off open PRs with
  verification results and must not merge, enable auto-merge, or use merge queues,
  including for documentation and maintenance work.

- Added five PlantUML sequence diagrams for evidence refresh, bounded
  review analysis, conversational recommendation, cancellation, and opt-in preference
  memory, with requirement traceability in the architecture guide.
- Redesigned the architecture documentation into three editable views with inline
  previews: local system boundaries, recommendation decisions and fallback paths,
  and evidence/preference/session-data separation. The diagrams retain the planned
  MVP scope and proposed decision status.
- Standardized user stories on As a / I want / so that outcomes and stable numbered
  Given/When/Then acceptance scenarios, with explicit PRD requirement traceability and
  criterion-to-verification mapping in issue and PR guidance.
  ([#8](https://github.com/shuklasaket/cosmetics-product-advisor/pull/8))
- Standardized numbered story branches, PR titles and traceability, and required PR
  evidence/checklist validation.
  ([#3](https://github.com/shuklasaket/cosmetics-product-advisor/pull/3))
- Required the branch/PR/CI review workflow, an up-to-date base, resolved review
  conversations, and protected squash merges into `main`.
  ([#2](https://github.com/shuklasaket/cosmetics-product-advisor/pull/2))
- Updated the CI uv setup action from 9.0.0 to 10.3.0.
  ([#1](https://github.com/shuklasaket/cosmetics-product-advisor/pull/1))

### Fixed

- Reject a negative review finding when its only support negates the complaint
  with a spaced or typographic `non` prefix. Reanalyze previously cached results
  under the new support policy. ([#112](https://github.com/shuklasaket/cosmetics-product-advisor/issues/112))

- Reconcile one product-count row across multiple review sources and keep missing
  source totals unknown. Constrain review prompt v4 to supplied sentiment/aspect
  options after genuine evidence exposed inferred synonyms; invalidate prior prompt
  caches while retaining historical usage
  ([US-105](https://github.com/shuklasaket/cosmetics-product-advisor/issues/105)).

- Use populated default Open Beauty Facts text when localized fields are empty,
  retaining exact formulation review. Add five-product live/cache provenance and
  unchanged-selection verification with dated Mac evidence
  ([US-035](https://github.com/shuklasaket/cosmetics-product-advisor/issues/35)).
