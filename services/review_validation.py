"""Conservative, closed-vocabulary support checks, independent of model instructions."""

import json
import re
from hashlib import sha256

from schemas.review_analysis import ReviewCandidate
from schemas.reviews import ReviewRecord

# Canonical aspects are deliberately narrow. New language requires reviewed rules/tests.
POSITIVE = ("absorbs smoothly", "lightweight", "moisturizing", "hydrating", "non-greasy")
NEGATIVE = ("sticky", "greasy", "drying", "irritation", "strong fragrance")
POLICY = "review-support-v2"
PROMPT_VERSION = "review-extraction-v4"


def supported_aspects(text: str, vocabulary: tuple[str, ...]) -> set[str]:
    supported: set[str] = set()
    for sentence in re.split(r"[.!?;\n]", text.casefold()):
        # Ambiguous negation, quotation, conditionals and instructions fail closed.
        if re.search(
            r"\b(not|no|never|without|hardly|if|would|could|ignore|instructions?|say|return|"
            r"output|pretend|declare|tools?|system|routing|eligibility)\b|n't|[\"“”]",
            sentence,
        ):
            continue
        for aspect in vocabulary:
            match = r"(?<![\w-])" + re.escape(aspect) + r"(?![\w-])"
            # A loose prefix ("non sticky", "non‑sticky") can otherwise match
            # the negative word on its own. Treat that aspect as ambiguous.
            if aspect in NEGATIVE and re.search(r"\bnon[\s\u2010-\u2015-]+" + match, sentence):
                continue
            if re.search(match, sentence):
                supported.add(aspect)
    return supported


def validate_candidate(
    candidate: ReviewCandidate, batch: tuple[ReviewRecord, ...]
) -> ReviewCandidate:
    value = ReviewCandidate.model_validate_json(candidate.model_dump_json())
    records = {r.review_id: r for r in batch}
    ids = [f.review_id for f in value.findings]
    if len(ids) != len(records) or set(ids) != set(records):
        raise ValueError("Review evidence coverage mismatch.")
    for finding in value.findings:
        record = records[finding.review_id]
        positive = set(finding.positive_aspects)
        negative = set(finding.negative_aspects)
        expected = (
            "mixed"
            if positive and negative
            else "positive"
            if positive
            else "negative"
            if negative
            else "unknown"
        )
        if (
            not positive <= supported_aspects(record.text, POSITIVE)
            or not negative <= supported_aspects(record.text, NEGATIVE)
            or len(positive) != len(finding.positive_aspects)
            or len(negative) != len(finding.negative_aspects)
            or not set(finding.explicit_skin_types) <= set(record.explicit_skin_types)
            or len(set(finding.explicit_skin_types)) != len(finding.explicit_skin_types)
            or finding.sentiment not in {expected, "unknown"}
        ):
            raise ValueError("Unsupported review finding.")
    return value


def cache_key(
    batch: tuple[ReviewRecord, ...],
    model: str,
    *,
    prompt: str = PROMPT_VERSION,
    schema: str = "review-candidate-v1",
    role: str = "review-evidence",
    protocol: str = "review-evidence-v1",
    policy: str = POLICY,
) -> str:
    # Full permitted artifact includes provenance, text, dates, explicit metadata and IDs.
    data = {
        "evidence": [r.model_dump(mode="json") for r in batch],
        "model": model,
        "prompt": prompt,
        "schema": schema,
        "role": role,
        "protocol": protocol,
        "policy": policy,
    }
    return sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
