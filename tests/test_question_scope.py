import pytest
from fastapi.testclient import TestClient

from app import app

client = TestClient(app)


@pytest.mark.parametrize(
    "question",
    [
        "Comparer a1 et SKU-X",
        "Quelle est la source de SKU-X ?",
        "Compare a1 avec 404.",
        "Compare a1 avec a1",
        "Compare a1 et introuvable",
        "Comparer introuvable avec a1",
        "Comparer a1 à 404",
        "Comparer a1 avec b1 et SKU-X",
    ],
)
def test_unresolved_comparison_never_picks_an_unrelated_offer(question):
    result = client.post("/ask", json={"question": question, "offer_id": "a1"}).json()
    assert result["status"] == "refused"
    assert "candidate_id" not in result["data"]


@pytest.mark.parametrize(
    "question",
    [
        "Prix unitaire pour 100 ml ?",
        "Comparer a1 et b1",
        "Quelle offre comparable est la moins chère ?",
    ],
)
def test_legitimate_comparisons_and_quantities_remain_valid(question):
    result = client.post("/ask", json={"question": question, "offer_id": "a1"}).json()
    assert result["status"] == "answered"
