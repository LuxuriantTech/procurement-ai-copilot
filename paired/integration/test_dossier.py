import json
import unittest
from pathlib import Path

from dossier import DEFAULT_CLAUSES, Clause, Terms, invoice
from fastapi import HTTPException

ROOT = Path(__file__).resolve().parents[2]
OFFERS = json.loads((ROOT / "CONTRACT.md").read_text().split("```json")[1].split("```")[0])[
    "offers"
]


class SupplierTests(unittest.TestCase):
    def test_compare_payment_terms_with_sources(self):
        result = Terms(DEFAULT_CLAUSES).search(
            "À quel délai faut-il payer les factures ?", ["Atlas", "Boreal"]
        )
        self.assertEqual([x["days"] for x in result], [30, 45])
        self.assertIn("p. 2", result[0]["source"])
        self.assertIn("45", result[1]["text"])

    def test_missing_off_topic_and_conflict(self):
        db = Terms(
            [
                *DEFAULT_CLAUSES,
                Clause(
                    "Atlas",
                    "payment",
                    60,
                    "Contradiction p. 1",
                    "Paiement des factures à 60 jours.",
                ),
            ]
        )
        for question in (
            "Comment payer les factures ?",
            "Quelle est la prime du directeur ?",
            "Combien coûte la livraison ?",
            "Quel est le délai de paiement et de livraison ?",
        ):
            with self.subTest(question=question):
                self.assertEqual(db.search(question, ["Atlas"])[0]["state"], "review")
        self.assertEqual(
            db.search("Combien de jours pour la livraison ?", ["Inconnu"])[0]["state"], "review"
        )
        self.assertEqual(db.search("Quel délai de livraison ?", ["Atlas"])[0]["days"], 3)

    def test_overcharged_invoice_and_new_price(self):
        b = OFFERS[1]
        x = invoice(b, 12, 5400)
        self.assertEqual(x["delta_cents"], 360)
        self.assertEqual(x["source"], "boreal.json:1")
        self.assertEqual(invoice(dict(b, price_cents=450), 12, 5400)["delta_cents"], 0)
        self.assertEqual(invoice(b, 1, 410)["delta_cents"], -10)

    def test_invalid_invoice(self):
        for quantity, total in [(0, 420), (2, -30), (True, 1), (3, 3.8)]:
            with self.assertRaises(HTTPException):
                invoice(OFFERS[0], quantity, total)


if __name__ == "__main__":
    unittest.main()
