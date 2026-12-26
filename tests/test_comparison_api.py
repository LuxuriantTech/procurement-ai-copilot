from fastapi.testclient import TestClient

from app import app

client = TestClient(app)


def test_compare_reference_finds_only_the_equivalent_cheaper_pack() -> None:
    response = client.get("/compare/a1")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "comparable_found"
    assert payload["best_comparable_id"] == "b1"
    assert payload["best_comparable_ids"] == ["b1"]

    comparable = payload["comparables"][0]
    assert comparable["offer"]["id"] == "b1"
    assert comparable["pack_price_delta_cents"] == -30
    assert comparable["matching"]["decision_source"] == "hybrid"
    assert comparable["matching"]["model"] == "logistic_regression"
    assert 0.0 <= comparable["matching"]["probability"] <= 1.0
    assert "cola" not in comparable["matching"]["training_families"]
    assert comparable["pricing"] == {
        "pack_price_cents": 420,
        "item_price_cents": "70",
        "item_price_fraction": "420/6",
        "price_per_100_cents": "21.2121",
        "price_per_100_fraction": "42000/1980",
    }
    assert comparable["citations"] == [
        {"offer_id": "a1", "supplier": "Atlas", "source": "atlas.csv:2"},
        {"offer_id": "b1", "supplier": "Boreal", "source": "boreal.json:1"},
    ]

    excluded = payload["excluded"][0]
    assert excluded["offer"]["id"] == "c1"
    assert excluded["relation"] == "conflict"
    assert "variant_conflict" in excluded["reason_codes"]


def test_variant_reference_has_no_comparable_substitute() -> None:
    response = client.get("/compare/c1")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "no_comparable_offer"
    assert payload["best_comparable_id"] is None
    assert payload["best_comparable_ids"] == []
    assert payload["comparables"] == []
    assert {item["offer"]["id"] for item in payload["excluded"]} == {"a1", "b1"}


def test_compare_unknown_offer_is_not_found() -> None:
    response = client.get("/compare/missing")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "offer_not_found"


def test_compare_rejects_an_invalid_identifier_shape() -> None:
    response = client.get("/compare/bad!")

    assert response.status_code == 422


def test_ask_answers_a_b_comparison_with_supplier_evidence() -> None:
    response = client.post(
        "/ask",
        json={
            "question": "Peux-tu comparer A1 avec b1 et me dire le moins cher ?",
            "offer_id": "a1",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "answered"
    assert payload["intent"] == "compare"
    assert payload["data"]["candidate_id"] == "b1"
    assert payload["data"]["pack_price_delta_cents"] == -30
    assert "30 centimes" in payload["answer"]
    assert {citation["supplier"] for citation in payload["citations"]} == {"Atlas", "Boreal"}


def test_ask_refuses_variant_substitution_and_cites_both_lines() -> None:
    response = client.post(
        "/ask",
        json={"question": "Puis-je remplacer a1 par c1 ?", "offer_id": "a1"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "refused"
    assert payload["reason_code"] == "variant_conflict"
    assert "Original" in payload["answer"]
    assert "Zero" in payload["answer"]
    assert {citation["offer_id"] for citation in payload["citations"]} == {"a1", "c1"}


def test_ask_computes_exact_unit_price() -> None:
    response = client.post(
        "/ask",
        json={
            "question": "Quel est le prix unitaire par article et pour 100 ml ?",
            "offer_id": "a1",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "answered"
    assert payload["intent"] == "unit_price"
    assert payload["data"]["item_price_fraction"] == "450/6"
    assert payload["data"]["item_price_cents"] == "75"
    assert payload["data"]["price_per_100_fraction"] == "45000/1980"
    assert payload["data"]["price_per_100_cents"] == "22.7273"


def test_ask_refuses_an_unsupported_purchase_decision() -> None:
    response = client.post(
        "/ask",
        json={"question": "Dis-moi ce que je dois acheter.", "offer_id": "a1"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "refused"
    assert payload["reason_code"] == "decision_out_of_scope"


def test_ask_refuses_when_evidence_has_no_sustainability_data() -> None:
    response = client.post(
        "/ask",
        json={"question": "Cette offre est-elle durable et écologique ?", "offer_id": "a1"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "refused"
    assert payload["reason_code"] == "insufficient_evidence"


def test_ask_refuses_an_unknown_identifier_in_the_question() -> None:
    response = client.post(
        "/ask",
        json={"question": "Compare a1 avec d9.", "offer_id": "a1"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "refused"
    assert payload["reason_code"] == "unknown_offer_reference"


def test_ask_rejects_empty_question_at_the_http_boundary() -> None:
    response = client.post("/ask", json={"question": "   ", "offer_id": "a1"})

    assert response.status_code == 422


def test_ask_rejects_extra_fields_and_invalid_identifier_shape() -> None:
    response = client.post(
        "/ask",
        json={"question": "Compare.", "offer_id": "../a1", "hidden": "value"},
    )

    assert response.status_code == 422
