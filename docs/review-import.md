# Local review sample import

The review importer loads one complete `reviews-v1` JSON sample into the current
catalog database. It does not contact retail sites. Prepare the sample from a
separately reviewed source, map every review to the exact catalog variant, remove
reviewer identifiers, and retain the source URL and review date.

## Prepare and import

Keep working samples under the ignored `data/local/` directory. The test sample
used during US-064 contained eight short Nykaa customer-review excerpts for four
catalog sunscreen variants. It is authorized for this private local test only and
is intentionally not committed or redistributed. General reuse permission remains
a release requirement for distribution outside that private boundary. On 6 December
2026, the maintainer confirmed continued **private work** for US-105. The expanded
sample contains 20 genuine excerpts, five per existing sunscreen variant, at
`data/local/prd04/reviews-v1.json`. Both that file and the private intake receipts
remain ignored; the original eight-row file is preserved. This authorization does
not grant third-party redistribution rights.

The text-free [acceptance manifest](../data/seed/prd04-review-evidence-v1.json)
binds the exact private file by SHA-256, attributes the source, records the permission
reference and explicitly disallows redistribution. Twelve added reviews were checked
against their source review IDs and child/pack IDs: Re'equil `528137` (50 g),
Mamaearth `9279640` (50 g), and Aqualogica `5009759` (50 g). The parent review page
mixes packs; its URL alone is insufficient. Do not import 20/30/80 g reviews under
these 50 g identities. Source ratings/counts covering multiple packs remain unknown.
See the [executed acceptance report](reports/prd-04-review-evidence-report.md).

From the repository root, import a local sample with:

```sh
uv run --frozen python -m scripts.import_reviews data/local/reviews-v1.json
```

The command upgrades the catalog database to schema v4 when needed, using the
existing validated backup path. It then validates the complete sample and exact
catalog product/variant mapping. A changed mapping, missing provenance, repeated
stable ID with conflicting content, or invalid field rejects the whole sample and
keeps the last valid sample. Repeating the same sample is reported as unchanged.

## Sample fields and count meanings

Each sample has `contract_version`, a stable `sample_id`, `collection_date`,
per-product `source_aggregates`, and review rows. A review contains a stable
`review_id`, `product_id`, `variant_id`, exact `variant_label`, `source_id`, source
URL, review date, allowed excerpt, optional rating, and explicitly supplied skin
types. The catalog currently represents one exact formulation/pack as one product
ID, so the variant ID must equal that product ID and the stored label must match.

Source totals are separate from the number of rows collected. If the source total
is not verified for the same product and source snapshot, enter `null`; the report
will leave source total and unprocessed counts unknown instead of showing zero.
Collected counts include input rows, unique counts exclude exact duplicate records,
and failed counts include invalid rows. Near-duplicate pairs are surfaced as a
repetitive-sample limitation and are never described as fraud.

Import reports contain one count row per product, including when reviews come from
multiple source references. A missing source total keeps the combined product total
unknown. Mirrored pages are not independent evidence; retain stable source review IDs
and do not collect the same review twice to increase support.

The report contains counts and sanitized field-level reasons only. It does not
repeat review text or reviewer identifiers. Recognized reviewer-name, profile, and
account fields are removed before contract validation; unsupported extra fields
reject the batch.

## Recover and verify

Keep the existing database and its `.backups/` directory if an import fails. The
import uses one SQLite transaction to replace the complete current sample; a
failed validation or write rolls back without deleting the prior sample. The
synthetic storage/import tests use temporary databases. The ignored genuine sample
is separate from those tests and cannot serve as general source permission.

## Expanded private sample

The 7 December 2026 sample adds three exact-pack moisturisers to the four
earlier sunscreens. The reviewed excerpts stay in the ignored private file
`data/local/prd04/reviews-v1-20261207.json`. The original sample remains
available for its dated acceptance run. The
[text-free manifest](../data/seed/prd04-review-evidence-20261207.json) records
exact source pack IDs and evidence hashes. See the
[verification report](reports/prd-04-december-review-expansion.md) for the
actual run and comparison limits.

Run the same verifier with
`--manifest data/seed/prd04-review-evidence-20261207.json` for this sample.
Import the expanded file after backing up the total previous sample. The
import replaces the local review dataset in a single transaction.

## Verify the private release sample

Run from a checkout containing the US-105 manifest, with the installed local model:

```sh
uv run --frozen python -m scripts.verify_review_release \
  data/local/prd04/reviews-v1.json --check-ui > /tmp/prd04-release-report.json
```

The command preflights permission scope, file/text hashes, exact catalog/pack mapping,
five unique reviews per product for at least four products, and supported expected
findings before model dispatch. It creates a temporary database, imports the catalog
and sample, analyzes each product under the existing bounds, then verifies zero-call
warm reuse and evidence/model/prompt/schema/role/protocol/policy cache misses. It
does not change the consumer database, fetch sources, or download a model. A missing,
invalid or incomplete input/model result exits nonzero. Reports contain hashes,
source references, review IDs, counts, versions and redacted attempts, never excerpts.
`--check-ui` additionally runs the existing Streamlit review view in AppTest over
the verified cache, checks displayed findings/counts/confidence/source URLs, and
forbids fresh model calls during that UI check. It does not inspect browser layout.

For a separate checkout, supply the absolute path to the retained ignored private
sample. A clean clone intentionally cannot recreate restricted excerpts from Git.
The manifest records an operator attestation, not machine-verifiable proof of source
authenticity or a redistribution license. Recheck permissions and provenance before
changing the sample, then update its manifest and repeat acceptance. Keep the last
valid local sample/database until that succeeds. To use the accepted sample in the
app, run the existing importer with its path and your intended `--database`; this
replaces the complete current review sample transactionally.

## Maintained collection and partial refresh

[US-132 coverage and intake](customer-review-coverage.md#maintained-intake-and-coverage-target)
adds an offline all-product target audit, a downloadable UI collection plan,
explicitly approved `--mode merge` and `--mode refresh`, and `--dry-run` preview.
Use these modes for continued private collection rather than replacing all products
with each incoming batch. Both require source-ID approval and a reviewed permission
reference. They retain unrelated evidence, reject stable-ID conflicts, and preserve
per-source collection dates. Optional source metadata remains compatible with
legacy reviews-v1 inputs; restricted text is still excluded from Git.
