# Local review sample import

The review importer loads one complete `reviews-v1` JSON sample into the current
catalog database. It does not contact retail sites. Prepare the sample from a
separately reviewed source, map every review to the exact catalog variant, remove
reviewer identifiers, and retain the source URL and review date.

## Prepare and import

Keep working samples under the ignored `data/local/` directory. The test sample
used during US-064 contains eight short Nykaa customer-review excerpts for four
catalog sunscreen variants. It is authorized for this private local test only and
is intentionally not committed or redistributed. General reuse permission remains
a release requirement.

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
