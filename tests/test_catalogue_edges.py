import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import create_app
from procurement import DEFAULT_OFFERS_FILE, load_offers


@pytest.mark.parametrize(
    "change", [{"id": "A1"}, {"price_cents": True}, {"pack": 1.5}, {"quantity": "330"}]
)
def test_bad_row_cannot_alias_valid_offer_or_coerce_types(tmp_path: Path, change):
    document = json.loads(DEFAULT_OFFERS_FILE.read_text())
    document["offers"][1].update(change)
    source = tmp_path / "invalid.json"
    source.write_text(json.dumps(document))
    with pytest.raises(ValueError):
        load_offers(source)


def test_duplicate_json_key_is_not_silently_overwritten(tmp_path: Path):
    source = tmp_path / "invalid.json"
    raw = DEFAULT_OFFERS_FILE.read_text().replace('"version":', '"version":0,"version":', 1)
    source.write_text(raw)
    with pytest.raises(ValueError):
        load_offers(source)


@pytest.mark.parametrize(
    ("pack", "price", "relation"),
    [(1, 110, "plus cher"), (12, 720, "moins cher"), (1, 75, "au même prix")],
)
def test_normalized_price_overrides_misleading_sticker(tmp_path: Path, pack, price, relation):
    document = json.loads(DEFAULT_OFFERS_FILE.read_text())
    document["offers"][1].update(pack=pack, price_cents=price, name=f"Cola classic {pack} x 330 ml")
    source = tmp_path / "compare.json"
    source.write_text(json.dumps(document))
    client = TestClient(create_app(source))
    response = client.post("/ask", json={"offer_id": "a1", "question": "Comparer a1 et b1"})
    answer = response.json()
    assert answer["status"] == "answered"
    assert relation in answer["answer"]
    assert "100 ml" in answer["answer"]
    assert {row["offer_id"] for row in answer["citations"]} == {"a1", "b1"}


def test_specific_source_is_not_silently_replaced_by_selected_offer():
    client = TestClient(create_app(DEFAULT_OFFERS_FILE))
    for question in ("Quelle est la source de b1 ?", "Prix unitaire de b1 ?"):
        result = client.post("/ask", json={"offer_id": "a1", "question": question}).json()
        assert result["status"] == "answered"
        assert [x["offer_id"] for x in result["citations"]] == ["b1"]


@pytest.mark.parametrize("version", [True, 1.0])
def test_version_is_an_integer(version, tmp_path):
    doc = json.loads(DEFAULT_OFFERS_FILE.read_text())
    doc["version"] = version
    raw = tmp_path / "catalog.json"
    raw.write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        load_offers(raw)


def test_reference_must_be_reachable_in_the_api(tmp_path):
    doc = json.loads(DEFAULT_OFFERS_FILE.read_text())
    doc["offers"][0]["id"] = "réf"
    raw = tmp_path / "catalog.json"
    raw.write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        load_offers(raw)


def test_even_a_high_scoring_match_requires_human_review():
    client = TestClient(create_app(DEFAULT_OFFERS_FILE))
    result = client.post(
        "/ask", json={"offer_id": "a1", "question": "Puis-je remplacer a1 par b1 ?"}
    ).json()
    assert result["status"] == "refused"
    assert result["reason_code"] == "human_review_required"
    assert {row["offer_id"] for row in result["citations"]} == {"a1", "b1"}
    assert client.get("/compare/a1").json()["comparables"][0]["review_required"] is True


@pytest.mark.parametrize("reverse", [True, False])
def test_equal_unit_prices_do_not_pick_a_supplier_by_file_order(tmp_path: Path, reverse):
    document = json.loads(DEFAULT_OFFERS_FILE.read_text())
    offers = document["offers"]
    offers.append(
        {
            **offers[1],
            "id": "d1",
            "supplier": "Delta",
            "source": "delta.csv:2",
            "pack": 12,
            "price_cents": 840,
            "name": "Cola Classic 12 x 330 ml",
        }
    )
    if reverse:
        offers.reverse()
    source = tmp_path / "offers.json"
    source.write_text(json.dumps(document))
    client = TestClient(create_app(source))
    report = client.get("/compare/a1").json()
    assert report["status"] == "comparable_found"
    assert report["best_comparable_id"] is None
    assert report["best_comparable_ids"] == ["b1", "d1"]
    answer = client.post("/ask", json={"offer_id": "a1", "question": "Qui est moins cher ?"}).json()
    assert answer["reason_code"] == "equal_unit_price"
    assert answer["data"] == {"candidate_ids": ["b1", "d1"], "review_required": True}
    assert {row["offer_id"] for row in answer["citations"]} == {"a1", "b1", "d1"}
    specific = client.post("/ask", json={"offer_id": "a1", "question": "Comparer a1 et d1"}).json()
    assert specific["status"] == "answered"
    assert specific["data"]["candidate_id"] == "d1"
