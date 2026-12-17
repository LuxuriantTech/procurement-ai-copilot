from __future__ import annotations

import platform
import time
from collections.abc import Callable
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache

import numpy as np
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from comparison import canonical_variant, fold_text, product_tokens
from procurement import Offer

RANDOM_STATE = 17
TRAINING_FAMILIES = frozenset({"cafe", "eau", "lessive", "papier", "riz"})
EVALUATION_FAMILIES = frozenset({"cola", "farine", "huile", "savon"})


@dataclass(frozen=True)
class PairExample:
    case_id: str
    left: Offer
    right: Offer
    label: int
    families: frozenset[str]


def _offer(
    identifier: str,
    family: str,
    supplier: str,
    brand: str,
    variant: str,
    pack: int,
    quantity: int,
    unit: str,
    name: str,
) -> Offer:
    return Offer(
        id=identifier,
        supplier=supplier,
        name=name,
        brand=brand,
        variant=variant,
        pack=pack,
        quantity=quantity,
        unit=unit,
        price_cents=pack * 95,
        source=f"synthetic:{family}:{identifier}",
    )


def _family_examples(
    family: str,
    unit: str,
    variant: str,
    prefix: str,
) -> list[PairExample]:
    first = _offer(
        f"{prefix}-a",
        family,
        "Nord",
        "Maison Nord",
        variant,
        6,
        500,
        unit,
        f"{family.title()} {variant} 6 x 500 {unit}",
    )
    equivalent = _offer(
        f"{prefix}-b",
        family,
        "Sud",
        "Maison Nord",
        variant,
        12,
        250,
        unit,
        f"Lot de 12 {family} {variant} 250 {unit}",
    )
    equivalent_large = _offer(
        f"{prefix}-c",
        family,
        "Est",
        "Maison Nord",
        variant,
        4,
        750,
        unit,
        f"Pack {family} {variant}, quatre fois 750 {unit}",
    )
    equivalent_exact = _offer(
        f"{prefix}-d",
        family,
        "Nord-Est",
        "Maison Nord",
        variant,
        6,
        500,
        unit,
        f"Format six : {family.upper()} {variant}, 500 {unit}",
    )
    variant_conflict = _offer(
        f"{prefix}-v",
        family,
        "Ouest",
        "Maison Nord",
        f"{variant}-autre",
        6,
        500,
        unit,
        f"{family.title()} {variant} autre 6 x 500 {unit}",
    )
    brand_conflict = _offer(
        f"{prefix}-m",
        family,
        "Centre",
        "Maison Rivale",
        variant,
        6,
        500,
        unit,
        f"{family.title()} {variant} 6 x 500 {unit}",
    )
    families = frozenset({family})
    return [
        PairExample(f"{prefix}-positive-pack", first, equivalent, 1, families),
        PairExample(f"{prefix}-positive-wording", first, equivalent_large, 1, families),
        PairExample(f"{prefix}-positive-exact-pack", first, equivalent_exact, 1, families),
        PairExample(f"{prefix}-negative-variant", first, variant_conflict, 0, families),
        PairExample(f"{prefix}-negative-brand", first, brand_conflict, 0, families),
    ]


def _cross_family_example(
    left_family: str,
    right_family: str,
    unit: str,
    prefix: str,
) -> PairExample:
    left = _offer(
        f"{prefix}-left",
        left_family,
        "Alpha",
        "Collectif",
        "original",
        6,
        500,
        unit,
        f"{left_family.title()} original 6 x 500 {unit}",
    )
    right = _offer(
        f"{prefix}-right",
        right_family,
        "Beta",
        "Collectif",
        "original",
        6,
        500,
        unit,
        f"{right_family.title()} original 6 x 500 {unit}",
    )
    return PairExample(
        f"{prefix}-negative-family",
        left,
        right,
        0,
        frozenset({left_family, right_family}),
    )


def _evaluation_family_examples(
    family: str,
    unit: str,
    variant: str,
    prefix: str,
) -> list[PairExample]:
    first = _offer(
        f"{prefix}-a",
        family,
        "Horizon",
        "Repère Pro",
        variant,
        6,
        500,
        unit,
        f"Carton {family} {variant} : 6 unités de 500 {unit}",
    )
    equivalent = _offer(
        f"{prefix}-b",
        family,
        "Iris",
        "Repère Pro",
        variant,
        12,
        250,
        unit,
        f"{family.title()} {variant}, douze contenants à 250 {unit}",
    )
    equivalent_large = _offer(
        f"{prefix}-c",
        family,
        "Jade",
        "Repère Pro",
        variant,
        4,
        750,
        unit,
        f"Approvisionnement {family} {variant} - 4 unités de 750 {unit}",
    )
    equivalent_exact = _offer(
        f"{prefix}-d",
        family,
        "Kaki",
        "Repère Pro",
        variant,
        6,
        500,
        unit,
        f"{family.upper()} / {variant} / 500 {unit} / quantité 6",
    )
    variant_conflict = _offer(
        f"{prefix}-v",
        family,
        "Lilas",
        "Repère Pro",
        f"{variant}-autre",
        6,
        500,
        unit,
        f"Carton {family} autre variante : 6 unités de 500 {unit}",
    )
    brand_conflict = _offer(
        f"{prefix}-m",
        family,
        "Mauve",
        "Repère Rival",
        variant,
        6,
        500,
        unit,
        f"Carton {family} {variant} : 6 unités de 500 {unit}",
    )
    families = frozenset({family})
    return [
        PairExample(f"{prefix}-positive-pack", first, equivalent, 1, families),
        PairExample(f"{prefix}-positive-wording", first, equivalent_large, 1, families),
        PairExample(f"{prefix}-positive-exact-pack", first, equivalent_exact, 1, families),
        PairExample(f"{prefix}-negative-variant", first, variant_conflict, 0, families),
        PairExample(f"{prefix}-negative-brand", first, brand_conflict, 0, families),
    ]


def build_training_examples() -> list[PairExample]:
    specs = [
        ("eau", "ml", "plate", "train-eau"),
        ("cafe", "g", "arabica", "train-cafe"),
        ("riz", "g", "basmati", "train-riz"),
        ("lessive", "ml", "lavande", "train-lessive"),
        ("papier", "g", "blanc", "train-papier"),
    ]
    examples = [example for spec in specs for example in _family_examples(*spec)]
    examples.extend(
        [
            _cross_family_example("eau", "lessive", "ml", "train-cross-liquid"),
            _cross_family_example("cafe", "riz", "g", "train-cross-food"),
            _cross_family_example("riz", "papier", "g", "train-cross-dry"),
        ]
    )
    return examples


def build_evaluation_examples() -> list[PairExample]:
    specs = [
        ("cola", "ml", "original", "eval-cola"),
        ("farine", "g", "blanche", "eval-farine"),
        ("savon", "g", "neutre", "eval-savon"),
        ("huile", "ml", "olive", "eval-huile"),
    ]
    examples = [example for spec in specs for example in _evaluation_family_examples(*spec)]
    examples.extend(
        [
            _cross_family_example("cola", "huile", "ml", "eval-cross-liquid"),
            _cross_family_example("farine", "savon", "g", "eval-cross-solid"),
        ]
    )

    ambiguous_left = _offer(
        "eval-ambiguous-a",
        "cola",
        "Ambre",
        "Repere",
        "original",
        6,
        500,
        "ml",
        "Article 42 lot 6",
    )
    ambiguous_equivalent = _offer(
        "eval-ambiguous-b",
        "cola",
        "Bleu",
        "Repere",
        "original",
        6,
        500,
        "ml",
        "Référence 42 pack 6",
    )
    ambiguous_other_family = _offer(
        "eval-ambiguous-c",
        "huile",
        "Cyan",
        "Repere",
        "original",
        6,
        500,
        "ml",
        "Produit 42 lot 6",
    )
    examples.extend(
        [
            PairExample(
                "eval-ambiguous-positive",
                ambiguous_left,
                ambiguous_equivalent,
                1,
                frozenset({"cola"}),
            ),
            PairExample(
                "eval-ambiguous-negative",
                ambiguous_left,
                ambiguous_other_family,
                0,
                frozenset({"cola", "huile"}),
            ),
        ]
    )
    return examples


def _ratio(left: int, right: int) -> float:
    return min(left, right) / max(left, right)


def pair_features(left: Offer, right: Offer) -> list[float]:
    left_tokens = product_tokens(left)
    right_tokens = product_tokens(right)
    union = left_tokens | right_tokens
    product_jaccard = len(left_tokens & right_tokens) / len(union) if union else 0.0
    left_name = fold_text(left.name)
    right_name = fold_text(right.name)
    return [
        float(fold_text(left.brand) == fold_text(right.brand)),
        float(canonical_variant(left.variant) == canonical_variant(right.variant)),
        float(left.unit == right.unit),
        product_jaccard,
        SequenceMatcher(None, left_name, right_name).ratio(),
        _ratio(left.pack, right.pack),
        _ratio(left.quantity, right.quantity),
        _ratio(left.pack * left.quantity, right.pack * right.quantity),
        float(left.pack == right.pack),
        float(left.quantity == right.quantity),
    ]


@dataclass
class TrainedMatcher:
    pipeline: Pipeline
    training_sample_count: int
    training_families: list[str]

    def probability(self, left: Offer, right: Offer) -> float:
        features = np.asarray([pair_features(left, right)], dtype=float)
        return float(self.pipeline.predict_proba(features)[0, 1])

    def predict(self, left: Offer, right: Offer) -> int:
        return int(self.probability(left, right) >= 0.5)

    def hybrid_predict(self, left: Offer, right: Offer) -> int | None:
        if fold_text(left.brand) != fold_text(right.brand):
            return 0
        if canonical_variant(left.variant) != canonical_variant(right.variant):
            return 0
        if left.unit != right.unit:
            return 0
        left_tokens = product_tokens(left)
        right_tokens = product_tokens(right)
        if not left_tokens or not right_tokens:
            return None
        if left_tokens.isdisjoint(right_tokens):
            return 0
        probability = self.probability(left, right)
        if probability >= 0.45:
            return 1
        if probability <= 0.15:
            return 0
        return None


def train_matcher() -> TrainedMatcher:
    examples = build_training_examples()
    features = np.asarray([pair_features(example.left, example.right) for example in examples])
    labels = np.asarray([example.label for example in examples])
    pipeline = Pipeline(
        [
            ("scale", StandardScaler()),
            (
                "classifier",
                LogisticRegression(
                    class_weight="balanced",
                    max_iter=1_000,
                    random_state=RANDOM_STATE,
                    solver="lbfgs",
                ),
            ),
        ]
    )
    pipeline.fit(features, labels)
    return TrainedMatcher(
        pipeline=pipeline,
        training_sample_count=len(examples),
        training_families=sorted(TRAINING_FAMILIES),
    )


@lru_cache(maxsize=1)
def get_runtime_matcher() -> TrainedMatcher:
    return train_matcher()


def baseline_predict(left: Offer, right: Offer) -> int:
    same_structure = (
        fold_text(left.brand) == fold_text(right.brand)
        and canonical_variant(left.variant) == canonical_variant(right.variant)
        and left.unit == right.unit
    )
    name_similarity = SequenceMatcher(None, fold_text(left.name), fold_text(right.name)).ratio()
    return int(same_structure and name_similarity >= 0.62)


def _measure_latency(
    predictor: Callable[[Offer, Offer], int | None],
    examples: list[PairExample],
    iterations: int,
) -> float:
    start = time.perf_counter_ns()
    for _ in range(iterations):
        for example in examples:
            predictor(example.left, example.right)
    elapsed_ns = time.perf_counter_ns() - start
    calls = iterations * len(examples)
    return round(elapsed_ns / calls / 1_000_000, 6)


def _metrics(
    examples: list[PairExample],
    predictions: list[int | None],
    mean_latency_ms: float,
) -> dict[str, int | float]:
    true_positives = 0
    false_matches = 0
    false_non_matches = 0
    true_negatives = 0
    abstentions = 0
    for example, prediction in zip(examples, predictions, strict=True):
        if prediction is None:
            abstentions += 1
        elif prediction == 1 and example.label == 1:
            true_positives += 1
        elif prediction == 1 and example.label == 0:
            false_matches += 1
        elif prediction == 0 and example.label == 1:
            false_non_matches += 1
        else:
            true_negatives += 1
    positive_total = sum(example.label == 1 for example in examples)
    precision = (
        true_positives / (true_positives + false_matches) if true_positives + false_matches else 0.0
    )
    recall = true_positives / positive_total if positive_total else 0.0
    coverage = (len(examples) - abstentions) / len(examples)
    return {
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "false_matches": false_matches,
        "false_non_matches": false_non_matches,
        "true_positives": true_positives,
        "true_negatives": true_negatives,
        "abstentions": abstentions,
        "coverage": round(coverage, 6),
        "mean_latency_ms": mean_latency_ms,
        "external_cost_eur": 0.0,
    }


def evaluate(latency_iterations: int = 100) -> dict[str, object]:
    if latency_iterations < 1:
        raise ValueError("latency_iterations must be positive")
    if not TRAINING_FAMILIES.isdisjoint(EVALUATION_FAMILIES):
        raise RuntimeError("training/evaluation family leakage detected")

    training_examples = build_training_examples()
    evaluation_examples = build_evaluation_examples()
    training_offer_ids = {
        offer.id for example in training_examples for offer in (example.left, example.right)
    }
    evaluation_offer_ids = {
        offer.id for example in evaluation_examples for offer in (example.left, example.right)
    }
    shared_offer_ids = sorted(training_offer_ids & evaluation_offer_ids)
    if shared_offer_ids:
        raise RuntimeError("training/evaluation offer id leakage detected")

    training_started = time.perf_counter_ns()
    matcher = train_matcher()
    training_ms = (time.perf_counter_ns() - training_started) / 1_000_000
    examples = evaluation_examples
    predictors: dict[str, Callable[[Offer, Offer], int | None]] = {
        "baseline": baseline_predict,
        "ml": matcher.predict,
        "hybrid": matcher.hybrid_predict,
    }
    predictions = {
        name: [predictor(example.left, example.right) for example in examples]
        for name, predictor in predictors.items()
    }
    latencies = {
        name: _measure_latency(predictor, examples, latency_iterations)
        for name, predictor in predictors.items()
    }
    strategies = {
        name: _metrics(examples, predictions[name], latencies[name]) for name in predictors
    }
    decisions = [
        {
            "case_id": example.case_id,
            "label": example.label,
            **{name: predictions[name][index] for name in predictors},
        }
        for index, example in enumerate(examples)
    ]
    negative_cases = [
        decision
        for decision in decisions
        if any(decision[name] is None or decision[name] != decision["label"] for name in predictors)
    ]
    return {
        "protocol_version": 1,
        "random_state": RANDOM_STATE,
        "runtime": {
            "python": platform.python_version(),
            "scikit_learn": sklearn.__version__,
        },
        "split": {
            "training_families": sorted(TRAINING_FAMILIES),
            "evaluation_families": sorted(EVALUATION_FAMILIES),
            "leakage_detected": False,
            "shared_offer_ids": shared_offer_ids,
            "wording_templates": "distinct_train_and_evaluation_generators",
        },
        "sample_counts": {
            "training_pairs": matcher.training_sample_count,
            "evaluation_pairs": len(examples),
        },
        "training_latency_ms": round(training_ms, 6),
        "strategies": strategies,
        "negative_cases": negative_cases,
        "decisions": decisions,
        "notes": [
            "Données synthétiques uniquement.",
            "Une abstention sur un cas positif réduit le rappel mais ne compte pas "
            "comme faux match.",
            "Latence locale indicative, dépendante de la machine et du nombre d'itérations.",
            "Aucun appel réseau ou modèle payant : coût externe mesuré à 0 EUR.",
        ],
    }
