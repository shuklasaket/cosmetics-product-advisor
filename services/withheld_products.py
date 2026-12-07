"""Bound public withheld-product presentation to the assessed catalog snapshot."""

from schemas.catalog import CatalogEnvelope
from schemas.ranking import CandidateEligibility, WithheldProduct
from services.source_references import safe_https_reference


def withheld_product_links(
    catalog: CatalogEnvelope, candidates: tuple[CandidateEligibility, ...]
) -> tuple[WithheldProduct, ...]:
    """Take five stable excluded IDs; prefer verified manufacturer product evidence."""
    products = {p.product_id: p for p in catalog.products}
    sources = {s.source_id: s for s in catalog.sources}
    selected = {
        eid for r in catalog.resolutions if r.status == "selected" for eid in r.evidence_ids
    }
    priority = {"manufacturer": 0, "retailer": 1, "dataset": 2, "document": 3}
    result = []
    excluded = sorted((c for c in candidates if c.status == "excluded"), key=lambda c: c.product_id)
    for candidate in excluded[:5]:
        product = products[candidate.product_id]
        references = sorted(
            (
                o
                for o in catalog.observations
                if o.product_id == product.product_id
                and o.validation_status == "verified"
                and sources[o.source_id].enabled
                and safe_https_reference(o.source_reference) is not None
            ),
            key=lambda o: (
                priority[sources[o.source_id].source_type],
                o.evidence_id not in selected,
                o.field_name not in {"name", "brand", "variant"},
                o.source_reference,
                o.evidence_id,
            ),
        )
        result.append(
            WithheldProduct(
                product_id=product.product_id,
                brand=product.brand,
                name=product.name,
                url=references[0].source_reference if references else None,
            )
        )
    return tuple(result)
