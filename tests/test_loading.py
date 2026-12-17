import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import create_app
from procurement import load_offers


def test_create_app_loads_an_explicit_contract_file_and_preserves_extra_evidence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    custom_file = tmp_path / "invoice-lines.json"
    custom_file.write_text(
        json.dumps(
            {
                "version": 1,
                "offers": [
                    {
                        "id": "inv-1",
                        "supplier": "Factice SA",
                        "name": "Farine blanche 10 x 1 kg",
                        "brand": "Moulin",
                        "variant": "blanche",
                        "pack": 10,
                        "quantity": 1000,
                        "unit": "g",
                        "price_cents": 1390,
                        "source": "facture-17.pdf:p2:l8",
                        "document_ref": "FACT-17",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("OFFERS_FILE", str(custom_file))
    response = TestClient(create_app()).get("/offers")

    assert response.status_code == 200
    offer = response.json()["offers"][0]
    assert offer["source"] == "facture-17.pdf:p2:l8"
    assert offer["document_ref"] == "FACT-17"


def test_loader_rejects_duplicate_ids(tmp_path: Path) -> None:
    duplicate_file = tmp_path / "duplicates.json"
    offer = {
        "id": "same",
        "supplier": "Supplier",
        "name": "Produit",
        "brand": "Brand",
        "variant": "original",
        "pack": 1,
        "quantity": 100,
        "unit": "g",
        "price_cents": 100,
        "source": "file.json:1",
    }
    duplicate_file.write_text(
        json.dumps({"version": 1, "offers": [offer, offer]}), encoding="utf-8"
    )

    with pytest.raises(ValidationError, match="offer ids must be unique"):
        load_offers(duplicate_file)
