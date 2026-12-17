from fastapi.testclient import TestClient

from app import app


def test_get_offers_exposes_the_contract_fixture() -> None:
    response = TestClient(app).get("/offers")

    assert response.status_code == 200
    payload = response.json()
    assert payload["version"] == 1
    assert [offer["id"] for offer in payload["offers"]] == ["a1", "b1", "c1"]
    assert payload["offers"][0] == {
        "id": "a1",
        "supplier": "Atlas",
        "name": "Cola Original 6 x 330 ml",
        "brand": "Nova",
        "variant": "original",
        "pack": 6,
        "quantity": 330,
        "unit": "ml",
        "price_cents": 450,
        "source": "atlas.csv:2",
    }
