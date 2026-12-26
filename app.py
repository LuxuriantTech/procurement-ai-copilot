import re
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, StringConstraints

from comparison import (
    assess_pair,
    citation,
    comparable_item,
    compare_offers,
    find_offer,
    fold_text,
    pricing,
)
from procurement import load_offers

Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
OfferIdentifier = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9_-]+$",
    ),
]


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Question
    offer_id: OfferIdentifier


def _refusal(
    answer: str,
    reason_code: str,
    citations: list[dict[str, str]] | None = None,
    *,
    intent: str = "refusal",
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "status": "refused",
        "intent": intent,
        "answer": answer,
        "reason_code": reason_code,
        "citations": citations or [],
        "data": data or {},
    }


def _format_cents(value: int) -> str:
    return f"{abs(value)} centime" + ("s" if abs(value) != 1 else "")


def answer_question(document: Any, request: AskRequest) -> dict[str, Any]:
    reference = find_offer(document, request.offer_id)
    if reference is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "offer_not_found", "offer_id": request.offer_id},
        )

    normalized = fold_text(request.question)
    known_ids = {offer.id.casefold(): offer for offer in document.offers}
    # Keep duplicate references visible so a self-comparison cannot select a third offer.
    words = re.findall(r"(?<![\w-])[a-z0-9_-]+(?![\w-])", request.question.casefold())
    references = [
        word
        for word in words
        if word in known_ids
        or re.fullmatch(r"[a-z][a-z0-9_-]*[0-9][a-z0-9_-]*", word)
        or re.fullmatch(r"sku[-_][a-z0-9_-]+", word)
    ]
    mentioned_tokens = set(references)
    if len(references) != len(mentioned_tokens):
        return _refusal(
            "Précisez deux références distinctes.",
            "ambiguous_offer_reference",
            [citation(reference)],
        )
    # Explicit comparisons are closed pairs. Never replace a missing side with the best match.
    pair = re.search(
        r"\b(?:compare[rz]?|remplace[rz]?|substitue[rz]?)\s+([\w-]+)"
        r"\s+(?:et|avec|vs|contre|par|à)\s+([\w-]+)",
        request.question.casefold(),
    )
    if pair:
        mentioned_tokens.update(pair.groups())
    unknown_partner = re.search(
        r"\b(?:et|avec|vs|contre|par|à)\s+([\w-]+)\s*[?!.]*$",
        request.question.casefold(),
    )
    if unknown_partner and references and not pair:
        mentioned_tokens.add(unknown_partner[1])
    unknown_ids = sorted(token for token in mentioned_tokens if token not in known_ids)
    if unknown_ids:
        return _refusal(
            f"Je ne trouve pas l'offre {unknown_ids[0]} dans les données chargées.",
            "unknown_offer_reference",
            [citation(reference)],
        )

    candidates = [
        known_ids[token]
        for token in mentioned_tokens
        if token in known_ids and token != reference.id.casefold()
    ]
    if len(candidates) > 1:
        return _refusal(
            "La question cite plusieurs offres candidates ; indiquez-en une seule à comparer.",
            "ambiguous_offer_reference",
            [citation(reference)],
        )

    if any(phrase in normalized for phrase in ("dois acheter", "choisis", "commande pour moi")):
        return _refusal(
            "Je peux comparer des preuves de prix, pas décider ni passer une "
            "commande à votre place.",
            "decision_out_of_scope",
            [citation(reference)],
        )

    unsupported_evidence = (
        "durable",
        "ecologique",
        "empreinte carbone",
        "qualite",
        "livraison",
        "stock",
    )
    if any(term in normalized for term in unsupported_evidence):
        return _refusal(
            "Les lignes chargées ne contiennent pas la preuve demandée ; je refuse de l'inférer.",
            "insufficient_evidence",
            [citation(reference)],
        )

    if any(
        term in normalized
        for term in (
            "prix unitaire",
            "par article",
            "100 ml",
            "100 g",
            "source",
            "preuve",
            "provenance",
        )
    ):
        if len(mentioned_tokens) > 1:
            return _refusal(
                "Précisez une seule référence pour ce calcul ou cette source.",
                "ambiguous_offer_reference",
                [citation(reference)],
            )
        if candidates:
            reference = candidates[0]

    if any(term in normalized for term in ("prix unitaire", "par article", "100 ml", "100 g")):
        price = pricing(reference)
        answer = (
            f"{reference.supplier} : {price['item_price_cents']} centimes par article "
            f"({price['item_price_fraction']}) et {price['price_per_100_cents']} centimes "
            f"pour 100 {reference.unit} ({price['price_per_100_fraction']})."
        )
        return {
            "status": "answered",
            "intent": "unit_price",
            "answer": answer,
            "reason_code": None,
            "citations": [citation(reference)],
            "data": price,
        }

    if any(term in normalized for term in ("source", "preuve", "provenance")):
        return {
            "status": "answered",
            "intent": "evidence",
            "answer": f"La ligne de {reference.supplier} est sourcée par {reference.source}.",
            "reason_code": None,
            "citations": [citation(reference)],
            "data": {"source": reference.source},
        }

    compare_terms = (
        "compar",
        "moins cher",
        "meilleur prix",
        "remplac",
        "equivalent",
        "substitu",
        "facture",
        "devis",
        "document",
    )
    if any(term in normalized for term in compare_terms):
        report = compare_offers(document, reference.id)
        assert report is not None
        candidate = candidates[0] if candidates else None
        if candidate is None:
            if not report["comparables"]:
                return _refusal(
                    "Aucune offre comparable n'est démontrée par les lignes chargées.",
                    "no_comparable_offer",
                    [citation(reference)],
                    intent="compare",
                )
            candidate_id = report["best_comparable_id"]
            if candidate_id is None:
                tied = report["best_comparable_ids"]
                return _refusal(
                    "Plusieurs offres ont le même prix unitaire. Indiquez la référence à comparer.",
                    "equal_unit_price",
                    [citation(reference)]
                    + [item["citations"][1] for item in report["comparables"][: len(tied)]],
                    intent="compare",
                    data={"candidate_ids": tied, "review_required": True},
                )
            candidate = find_offer(document, candidate_id)
            assert candidate is not None

        assessment = assess_pair(reference, candidate)
        item = comparable_item(reference, candidate, assessment)
        pair_citations = [citation(reference), citation(candidate)]
        if assessment["relation"] != "comparable":
            primary_reason = assessment["reason_codes"][0]
            if "variant_conflict" in assessment["reason_codes"]:
                answer = (
                    f"Je refuse cette substitution : {reference.supplier} décrit la variante "
                    f"{reference.variant.title()} et {candidate.supplier} la variante "
                    f"{candidate.variant.title()}. Les lots ne sont pas équivalents."
                )
                primary_reason = "variant_conflict"
            else:
                answer = "Je refuse la substitution : les preuves structurées signalent un conflit."
            return _refusal(
                answer,
                primary_reason,
                pair_citations,
                intent="compare",
                data={"candidate_id": candidate.id, "reason_codes": assessment["reason_codes"]},
            )

        if any(term in normalized for term in ("remplac", "equivalent", "substitu")):
            return _refusal(
                "Vérification humaine requise. Les prix peuvent être comparés, "
                "mais le modèle ne certifie ni la recette ni les ingrédients.",
                "human_review_required",
                pair_citations,
                intent="compare",
                data={"candidate_id": candidate.id, "review_required": True},
            )

        delta = candidate.price_cents - reference.price_cents
        if delta < 0:
            comparison = f"{_format_cents(delta)} moins cher"
        elif delta > 0:
            comparison = f"{_format_cents(delta)} plus cher"
        else:
            comparison = "au même prix"
        answer = (
            f"{candidate.supplier} est {comparison} par lot par rapport à {reference.supplier} "
            f"({candidate.price_cents} c contre {reference.price_cents} c)."
        )
        # Differently sized lots require an exact comparison on the same basis.
        ref_size = reference.pack * reference.quantity
        other_size = candidate.pack * candidate.quantity
        if ref_size != other_size:
            difference = candidate.price_cents * ref_size - reference.price_cents * other_size
            direction = "au même prix"
            if difference:
                direction = "moins cher" if difference < 0 else "plus cher"
            left = pricing(reference)["price_per_100_cents"]
            right = pricing(candidate)["price_per_100_cents"]
            answer = (
                f"Pour 100 {reference.unit}, {candidate.supplier} est {direction} "
                f"({right} centimes contre {left} chez {reference.supplier}). "
                f"Les lots ont des contenus différents ({other_size} et {ref_size} "
                f"{reference.unit})."
            )
        answer += " Vérifiez la composition avant toute substitution."
        return {
            "status": "answered",
            "intent": "compare",
            "answer": answer,
            "reason_code": None,
            "citations": pair_citations,
            "data": {
                "candidate_id": candidate.id,
                "pack_price_delta_cents": delta,
                "candidate_pricing": item["pricing"],
                "review_required": True,
            },
        }

    return _refusal(
        "La question est ambiguë pour ce copilote borné. Demandez un prix unitaire, "
        "une source ou une comparaison précise.",
        "ambiguous_question",
        [citation(reference)],
    )


def create_app(offers_file: Path | None = None) -> FastAPI:
    application = FastAPI(title="Procurement AI Copilot", version="0.1.0")
    offers_document = load_offers(offers_file)
    project_root = Path(__file__).resolve().parent
    application.mount("/static", StaticFiles(directory=project_root / "static"), name="static")

    @application.middleware("http")
    async def security_headers(request: Any, call_next: Any) -> Any:
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; font-src 'none'; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response

    @application.get("/", include_in_schema=False)
    def home() -> FileResponse:
        return FileResponse(project_root / "templates" / "index.html")

    @application.get("/offers")
    def list_offers() -> dict[str, object]:
        return offers_document.model_dump(mode="json")

    @application.get("/compare/{offer_id}")
    def compare_offer(offer_id: OfferIdentifier) -> dict[str, Any]:
        report = compare_offers(offers_document, offer_id)
        if report is None:
            raise HTTPException(
                status_code=404,
                detail={"code": "offer_not_found", "offer_id": offer_id},
            )
        return report

    @application.post("/ask")
    def ask(request: AskRequest) -> dict[str, Any]:
        return answer_question(offers_document, request)

    return application


app = create_app()
