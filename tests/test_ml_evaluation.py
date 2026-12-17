from ml_matching import (
    EVALUATION_FAMILIES,
    TRAINING_FAMILIES,
    build_evaluation_examples,
    build_training_examples,
    evaluate,
    train_matcher,
)


def test_training_and_evaluation_families_are_disjoint() -> None:
    training = build_training_examples()
    evaluation = build_evaluation_examples()

    assert TRAINING_FAMILIES.isdisjoint(EVALUATION_FAMILIES)
    assert training
    assert evaluation
    assert set().union(*(example.families for example in training)) <= TRAINING_FAMILIES
    assert set().union(*(example.families for example in evaluation)) <= EVALUATION_FAMILIES


def test_local_matcher_trains_and_scores_an_unseen_family() -> None:
    matcher = train_matcher()
    positive = next(example for example in build_evaluation_examples() if example.label == 1)

    probability = matcher.probability(positive.left, positive.right)

    assert matcher.training_sample_count == len(build_training_examples())
    assert 0.0 <= probability <= 1.0
    assert matcher.training_families == sorted(TRAINING_FAMILIES)


def test_evaluation_compares_baseline_model_and_hybrid_with_honest_failures() -> None:
    result = evaluate(latency_iterations=5)

    assert result["split"]["leakage_detected"] is False
    assert result["split"]["shared_offer_ids"] == []
    assert result["split"]["wording_templates"] == "distinct_train_and_evaluation_generators"
    assert result["split"]["training_families"] == sorted(TRAINING_FAMILIES)
    assert result["split"]["evaluation_families"] == sorted(EVALUATION_FAMILIES)
    assert result["sample_counts"]["training_pairs"] == len(build_training_examples())
    assert result["sample_counts"]["evaluation_pairs"] == len(build_evaluation_examples())
    assert set(result["strategies"]) == {"baseline", "ml", "hybrid"}

    for metrics in result["strategies"].values():
        assert 0.0 <= metrics["precision"] <= 1.0
        assert 0.0 <= metrics["recall"] <= 1.0
        assert metrics["false_matches"] >= 0
        assert metrics["abstentions"] >= 0
        assert metrics["mean_latency_ms"] >= 0.0
        assert metrics["external_cost_eur"] == 0.0

    total_negative_outcomes = sum(
        metrics["false_matches"] + metrics["false_non_matches"] + metrics["abstentions"]
        for metrics in result["strategies"].values()
    )
    assert total_negative_outcomes > 0
    assert (
        result["strategies"]["hybrid"]["false_matches"]
        <= result["strategies"]["ml"]["false_matches"]
    )
    assert result["negative_cases"]


def test_evaluation_decisions_are_deterministic() -> None:
    first = evaluate(latency_iterations=1)
    second = evaluate(latency_iterations=1)

    assert first["decisions"] == second["decisions"]
    assert first["strategies"]["hybrid"]["precision"] == second["strategies"]["hybrid"]["precision"]
