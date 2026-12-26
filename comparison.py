from __future__ import annotations

import re
import unicodedata
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from typing import Any, Literal

from procurement import Offer, OffersDocument

Relation = Literal["comparable", "conflict", "abstain"]

STOP_WORDS = {
    "a",
    "article",
    "au",
    "aux",
    "avec",
    "d",
    "de",
    "des",
    "du",
    "en",
    "et",
    "l",
    "la",
    "le",
    "les",
    "lot",
    "lots",
    "pack",
    "paquet",
    "par",
    "produit",
    "ref",
    "reference",
    "un",
    "une",
    "x",
    "cl",
    "g",
    "kg",
    "ml",
}
VARIANT_ALIASES = {
    "classic": "original",
    "classique": "original",
    "nature": "original",
    "original": "original",
    "zero": "zero",
    "sans sucre": "zero",
    "light": "light",
    "leger": "light",
}


def fold_text(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    without_accents = "".join(
        character for character in decomposed if not unicodedata.combining(character)
    )
    return " ".join(re.findall(r"[a-z0-9]+", without_accents.casefold()))


def canonical_variant(value: str) -> str:
    normalized = fold_text(value)
    return VARIANT_ALIASES.get(normalized, normalized)


def product_tokens(offer: Offer) -> set[str]:
    brand_tokens = set(fold_text(offer.brand).split())
    variant_tokens: set[str] = set()
    for alias in VARIANT_ALIASES:
        variant_tokens.update(alias.split())
    variant_tokens.update(fold_text(offer.variant).split())
    return {
        token
        for token in fold_text(offer.name).split()
        if token not in STOP_WORDS
        and token not in brand_tokens
        and token not in variant_tokens
        and not token.isdigit()
    }


def citation(offer: Offer) -> dict[str, str]:
    return {"offer_id": offer.id, "supplier": offer.supplier, "source": offer.source}


def _decimal_ratio(numerator: int, denominator: int, places: int = 4) -> str:
    quantum = Decimal(1).scaleb(-places)
    value = (Decimal(numerator) / Decimal(denominator)).quantize(quantum, rounding=ROUND_HALF_UP)
    return format(value, "f").rstrip("0").rstrip(".") or "0"


def pricing(offer: Offer) -> dict[str, str | int]:
    total_quantity = offer.pack * offer.quantity
    per_100_numerator = offer.price_cents * 100
    return {
        "pack_price_cents": offer.price_cents,
        "item_price_cents": _decimal_ratio(offer.price_cents, offer.pack),
        "item_price_fraction": f"{offer.price_cents}/{offer.pack}",
        "price_per_100_cents": _decimal_ratio(per_100_numerator, total_quantity),
        "price_per_100_fraction": f"{per_100_numerator}/{total_quantity}",
    }


def assess_pair(reference: Offer, candidate: Offer) -> dict[str, Any]:
    reasons: list[str] = []
    if fold_text(reference.brand) != fold_text(candidate.brand):
        reasons.append("brand_conflict")
    if canonical_variant(reference.variant) != canonical_variant(candidate.variant):
        reasons.append("variant_conflict")
    if reference.unit != candidate.unit:
        reasons.append("unit_conflict")

    reference_tokens = product_tokens(reference)
    candidate_tokens = product_tokens(candidate)
    if reference_tokens and candidate_tokens and reference_tokens.isdisjoint(candidate_tokens):
        reasons.append("product_conflict")

    from ml_matching import get_runtime_matcher

    matcher = get_runtime_matcher()
    probability = matcher.probability(reference, candidate)
    hybrid_prediction = matcher.hybrid_predict(reference, candidate)

    if reasons:
        relation: Relation = "conflict"
        decision_source = "hard_constraints"
    elif hybrid_prediction == 1:
        relation = "comparable"
        decision_source = "hybrid"
        reasons.append("structured_identity_match")
    elif hybrid_prediction == 0:
        relation = "conflict"
        decision_source = "hybrid"
        reasons.append("model_non_match")
    else:
        relation = "abstain"
        decision_source = "hybrid_abstention"
        reasons.append("insufficient_product_identity")

    return {
        "relation": relation,
        "reason_codes": reasons,
        "reference_product_tokens": sorted(reference_tokens),
        "candidate_product_tokens": sorted(candidate_tokens),
        "matching": {
            "model": "logistic_regression",
            "probability": round(probability, 6),
            "hybrid_prediction": hybrid_prediction,
            "decision_source": decision_source,
            "training_families": matcher.training_families,
        },
    }


def comparable_item(
    reference: Offer, candidate: Offer, assessment: dict[str, Any]
) -> dict[str, Any]:
    return {
        "offer": candidate.model_dump(mode="json"),
        "relation": assessment["relation"],
        "review_required": assessment["relation"] == "comparable",
        "reason_codes": assessment["reason_codes"],
        "matching": assessment["matching"],
        "pack_price_delta_cents": candidate.price_cents - reference.price_cents,
        "pricing": pricing(candidate),
        "citations": [citation(reference), citation(candidate)],
    }


def compare_offers(document: OffersDocument, reference_id: str) -> dict[str, Any] | None:
    by_id = {offer.id.casefold(): offer for offer in document.offers}
    reference = by_id.get(reference_id.casefold())
    if reference is None:
        return None

    comparables: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for candidate in document.offers:
        if candidate.id == reference.id:
            continue
        assessment = assess_pair(reference, candidate)
        item = comparable_item(reference, candidate, assessment)
        if assessment["relation"] == "comparable":
            comparables.append(item)
        else:
            excluded.append(item)

    def unit_price(item: dict[str, Any]) -> Fraction:
        offer = item["offer"]
        return Fraction(offer["price_cents"], offer["pack"] * offer["quantity"])

    comparables.sort(key=lambda item: (unit_price(item), item["offer"]["id"].casefold()))
    minimum = unit_price(comparables[0]) if comparables else None
    best_ids = [item["offer"]["id"] for item in comparables if unit_price(item) == minimum]
    best_id = best_ids[0] if len(best_ids) == 1 else None
    status = "comparable_found" if comparables else "no_comparable_offer"
    return {
        "status": status,
        "reference": reference.model_dump(mode="json"),
        "reference_pricing": pricing(reference),
        "best_comparable_id": best_id,
        "best_comparable_ids": best_ids,
        "comparables": comparables,
        "excluded": excluded,
        "citations": [citation(reference)],
    }


def find_offer(document: OffersDocument, identifier: str) -> Offer | None:
    return next(
        (offer for offer in document.offers if offer.id.casefold() == identifier.casefold()), None
    )
