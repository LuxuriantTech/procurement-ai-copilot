from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_OFFERS_FILE = PROJECT_ROOT / "data" / "offers.json"
MAX_OFFERS_FILE_BYTES = 2_000_000

Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]


class Offer(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: Identifier
    supplier: ShortText
    name: ShortText
    brand: ShortText
    variant: ShortText
    pack: int = Field(strict=True, gt=0, le=100_000)
    quantity: int = Field(strict=True, gt=0, le=10_000_000)
    unit: Literal["ml", "g"]
    price_cents: int = Field(strict=True, ge=0, le=1_000_000_000)
    source: ShortText

    @field_validator("id")
    @classmethod
    def id_must_be_safe(cls, value: str) -> str:
        if not value.isascii() or not all(
            character.isalnum() or character in "-_" for character in value
        ):
            raise ValueError("id must contain only letters, numbers, '-' or '_'")
        return value


class OffersDocument(BaseModel):
    version: Literal[1]
    offers: list[Offer] = Field(max_length=10_000)

    @field_validator("version", mode="before")
    @classmethod
    def integer_version(cls, value: object) -> object:
        if type(value) is not int:
            raise ValueError("version must be an integer")
        return value

    @field_validator("offers")
    @classmethod
    def offer_ids_must_be_unique(cls, offers: list[Offer]) -> list[Offer]:
        identifiers = [offer.id.casefold() for offer in offers]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("offer ids must be unique")
        return offers


def configured_offers_file(explicit_path: Path | None = None) -> Path:
    if explicit_path is not None:
        return explicit_path.expanduser().resolve()
    configured = os.environ.get("OFFERS_FILE")
    return Path(configured).expanduser().resolve() if configured else DEFAULT_OFFERS_FILE


def _unique_keys(items: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(items)
    if len(result) != len(items):
        raise ValueError("duplicate key in offers JSON")
    return result


def load_offers(path: Path | None = None) -> OffersDocument:
    offers_path = configured_offers_file(path)
    stat = offers_path.stat()
    if not offers_path.is_file():
        raise ValueError(f"OFFERS_FILE is not a regular file: {offers_path}")
    if stat.st_size > MAX_OFFERS_FILE_BYTES:
        raise ValueError(f"OFFERS_FILE exceeds {MAX_OFFERS_FILE_BYTES} bytes")

    with offers_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle, object_pairs_hook=_unique_keys)
    return OffersDocument.model_validate(payload)
