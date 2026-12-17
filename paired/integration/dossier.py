"""Contrôle d'une facture et recherche extractive sur des extraits de contrats fictifs."""

import re
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict
from sklearn.feature_extraction.text import TfidfVectorizer


@dataclass(frozen=True)
class Clause:
    supplier: str
    topic: str
    days: int
    source: str
    text: str


DEFAULT_CLAUSES = [
    Clause(
        "Atlas",
        "payment",
        30,
        "ATL-24 · p. 2",
        "Règlement des factures à 30 jours après réception.",
    ),
    Clause(
        "Boreal",
        "payment",
        45,
        "BOR-17 · p. 4",
        "Le délai de paiement est de 45 jours après réception de la facture.",
    ),
    Clause(
        "Cedar",
        "payment",
        30,
        "CED-03 · p. 1",
        "Le paiement intervient sous 30 jours après réception de la facture.",
    ),
    Clause(
        "Atlas",
        "delivery",
        3,
        "ATL-24 · p. 5",
        "Livraison dans les 3 jours ouvrés suivant la commande.",
    ),
    Clause(
        "Boreal", "delivery", 5, "BOR-17 · p. 2", "Livraison sous 5 jours ouvrés après commande."
    ),
]


def normalize(text):
    return "".join(
        c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c)
    )


class Terms:
    """Rank evidence within an explicit supplier and topic boundary."""

    def __init__(self, clauses):
        self.rows = clauses
        self.vectors = TfidfVectorizer(
            analyzer="char_wb", ngram_range=(3, 5), strip_accents="unicode"
        )
        self.index = self.vectors.fit_transform([row.text for row in clauses])

    def search(self, question, suppliers):
        text = normalize(question)
        topics = [
            k
            for k, pat in [
                ("payment", r"\b(paier|payer|paiement|reglement|regler|echeance)\b"),
                ("delivery", r"\b(livrer|livraison|livrent)\b"),
            ]
            if re.search(pat, text)
        ]
        if re.search(
            r"\b(prix|frais|penalite\w*|montant|cout\w*|remise\w*|adresse|tva|gratuit\w*|tarif\w*)\b",
            text,
        ):
            topics = []
        scores = (self.index @ self.vectors.transform([question]).T).toarray().ravel()
        results = []
        for supplier in suppliers:
            rows = [
                (float(scores[i]), row)
                for i, row in enumerate(self.rows)
                if row.supplier == supplier and topics == [row.topic]
            ]
            if not rows or len({row.days for _, row in rows}) != 1:
                reason = (
                    "Les clauses se contredisent."
                    if rows
                    else "Délai non documenté ou question hors périmètre."
                )
                results.append(dict(supplier=supplier, state="review", reason=reason))
            else:
                _, best = max(rows, key=lambda pair: pair[0])
                results.append({"state": "cited", **asdict(best)})
        return results


def invoice(offer, packs, total_cents):
    if (
        type(packs) is not int
        or type(total_cents) is not int
        or not 1 <= packs <= 1_000_000
        or not 0 <= total_cents <= 10**12
    ):
        raise HTTPException(422, "Quantité ou total hors limites.")
    expected = packs * offer["price_cents"]
    return dict(
        id=offer["id"],
        source=offer["source"],
        expected_cents=expected,
        delta_cents=total_cents - expected,
        total_cents=total_cents,
    )


class Line(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    offer_id: str
    packs: int
    total_cents: int


def mount(app: FastAPI, offers):
    terms = Terms(DEFAULT_CLAUSES)
    suppliers = sorted({offer["supplier"] for offer in offers.values()})

    @app.get("/dossier", include_in_schema=False)
    def home():
        return FileResponse(
            Path(__file__).with_name("dossier.html"),
            media_type="text/html",
            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
        )

    @app.get("/dossier/feuille.css", include_in_schema=False)
    def stylesheet():
        return FileResponse(Path(__file__).with_name("dossier.css"), media_type="text/css")

    @app.get("/dossier/achats.js", include_in_schema=False)
    def javascript():
        return FileResponse(Path(__file__).with_name("dossier.js"), media_type="text/javascript")

    @app.get("/dossier/clauses")
    def clauses(q: str = Query(min_length=2, max_length=250)):
        return terms.search(q, suppliers)

    @app.post("/dossier/facture")
    def check(line: Line):
        if line.offer_id not in offers:
            raise HTTPException(404, "Offre inconnue.")
        return invoice(offers[line.offer_id], line.packs, line.total_cents)
