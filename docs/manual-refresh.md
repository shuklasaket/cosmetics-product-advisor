# Manual refresh and operator status

[US-037](https://github.com/shuklasaket/cosmetics-product-advisor/issues/37) connects
PRD 02's approved source, reviewed mapping, transactional commit, and evidence policy
to the local Streamlit app. No source is enabled or mapping supplied by this change.

## Prepare an approved product

1. Stop the app and importer, back up the catalog, and follow the
   [schema-v3 migration procedure](catalog-storage.md). The UI never migrates or
   creates storage.
2. Review source access/reuse conditions and attribution. Register the same enabled
   Open Beauty Facts dataset source in the catalog and
   [approved-source registry](approved-source-registry.md).
3. Review the exact barcode, brand, name, pack, and ingredient declaration against the
   existing stable formulation variant. Follow the
   [reviewed mapping and commit handoff](approved-source-registry.md#reviewed-variant-and-refresh-commit-handoff)
   outside the browser to persist the first successful reviewed mapping. Do not infer
   mappings from similar names or import synthetic test mappings as genuine evidence.
4. The structured results no longer expose **View details** discovery-card navigation
   ([US-134](https://github.com/shuklasaket/cosmetics-product-advisor/issues/134)).
   The retained detail component can refresh an already selected product; the operator
   can also invoke `ManualRefreshService.refresh(product_id)` through the reviewed
   service handoff or the disposable acceptance check below. It requires an approved
   source, current schema and unique reviewed mapping. Multiple external IDs for one
   product need operator review; the service will not guess a barcode.

## Refresh and interpret the result

**Refresh product** runs one synchronous lookup for the selected mapped product. The
spinner reports work in progress, with up to three attempts and the adapter's
10-second per-attempt timeout. Opening details, changing search inputs, and the retained
operator-status view never trigger source requests. There is no batch, schedule,
background job, arbitrary URL input, or browser mapping editor.

The result distinguishes source execution from storage:

| Outcome | Meaning and next action |
| --- | --- |
| `fetched` | Validated candidate fields were retrieved. Check storage status; retrieval alone does not mean evidence was saved or verified. |
| `cached` | Public candidates were reused from this browser session's fresh adapter cache; no new retrieval date is invented. |
| `partial` | Some allowlisted fields are missing/rejected. Missing identity/formulation evidence requires review and is not committed. |
| `missing` | The source did not find the mapped product. Check its barcode mapping. |
| `invalid` | Payload validation failed. Keep dated local evidence and investigate the source contract. |
| `unavailable` | Check the safe error code (`timeout`, `rate_limited`, etc.); retry later or check approved configuration. |
| `stale` | A failed request retained previously cached candidates with their original dates. Review dated local evidence before relying on it. |

Storage reports `committed` or `unchanged` separately. `review_required` never writes
candidate facts or a reusable mapping, but it does retain the payload-free outcome and
returned/missing/rejected field statuses so an operator can review the failed exact
variant check after restart. `rejected` or `failed` means the attempt was not saved;
check the source, mapping, or storage before retrying. The UI compares completion times
to show the latest session or stored outcome, including safe errors, cache state,
attempts, field statuses, and actual retrieval/completion dates. An error never becomes
a successful refresh merely because its failure outcome was stored.

The adapter's public candidate cache lasts for the session (30-day freshness window),
resets when the source registration changes, and contains no raw HTTP payload or
shopper requirements. Owned HTTP clients close after each request. Source approval
and the product mapping are checked again when the button is used; the repository
rechecks the source and exact mapping in its write transaction.

## Evidence and operator attention

Product details retain the explicitly selected value and its original verification
date. They show policy freshness and conflict counts, source attribution/references,
retrieval dates, and validation state. Additional evidence appears under an expander;
unverified candidates are labeled **Evidence date (unverified)**. A fresh observation
is not necessarily verified or suitable. The policy's proposed fallback does not
replace an unresolved displayed fact, which remains **Unknown**.

**Show operator status** is temporarily hidden and disabled
([US-138](https://github.com/shuklasaket/cosmetics-product-advisor/issues/138)).
The internal `OPERATOR_STATUS_UI_ENABLED = False` switch in `ui/refresh_status.py`
returns before rendering the toggle or reading storage, even for previously enabled
sessions. The implementation and enabled-mode tests remain available for a future
code change to re-enable it; this adds no runtime setting. Manual refresh is unaffected.

When enabled, **Show operator status** reads the whole public catalog independently of search filters.
For every stable product ID it reports fresh/stale/conflicting facts, unknown or absent
facts, unresolved recorded facts, latest refresh/error, and recovery guidance. Conflict
counts follow the deterministic policy; ambiguous unresolved selections are also
counted separately. Review stale, missing, conflicting, or unverified observations
against permitted sources. Use the existing manual import/review process for explicit
resolution changes; refresh does not resolve conflicts or promote candidates.

Timeouts, rate limits, malformed/missing payloads, and rejected commits leave selected
local facts browsable. For storage errors, stop writers and use the
[backup/restore procedure](catalog-storage.md#back-up-and-restore). To disable network
refresh, disable the approved registration; browsing remains available. Rolling back
the UI does not delete evidence, mappings, or outcomes; use a schema-v3-compatible
application or restore the corresponding pre-migration backup when downgrading further.

## Verification boundary

`uv run --frozen pytest tests/test_refresh_ui.py tests/test_open_beauty_facts.py -q`
uses synthetic public evidence, real temporary SQLite storage, AppTest, and mocked HTTP
transport with routine outbound sockets disabled. It covers explicit action, cached and
stale paths, failures, storage rejection, approval revocation, provenance/conflicts,
operator recovery, and payload/private-input exclusion. Detail-component tests seed
the selected product directly, independently of the removed discovery navigation.
These checks do not satisfy
[US-035's genuine catalog and live release evidence](https://github.com/shuklasaket/cosmetics-product-advisor/issues/35).

## Five-product live acceptance check

On a disposable catalog loaded with the reviewed seed and release mappings, run:

```sh
uv run --frozen python -m scripts.verify_refresh_journey \
  data/local/acceptance/catalog.db --live-source
```

Initialize/migrate this copy using the [catalog storage guide](catalog-storage.md),
then import the seed and mappings using the [seed guide](../data/seed/README.md).
The explicit flag permits bounded requests only to the approved mapped endpoint.
The check uses the same manual service as the button, fetches five distinct products,
replays each cache, inspects stored field/outcome provenance and checks unchanged
selections and historical observations. Failure exits nonzero; no source body or
candidate value enters its JSON report. It writes public evidence/outcomes to the
disposable database. It does not reverify selected prices or availability.

Empty English name/ingredient fields use a populated default text field when present;
the chosen original text still has to pass the exact reviewed mapping before storage.
All empty/invalid fields remain rejected. See the [dated acceptance evidence](reports/prd-02-catalog-release-report.md).
