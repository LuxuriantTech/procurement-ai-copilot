"""Contract checks shared by the demo and the independent integration test."""

import json


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"Clé JSON répétée ({key})")
        result[key] = value
    return result


def read_export(text):
    return validate(json.loads(text, object_pairs_hook=_unique))


def validate(data):
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("Version de catalogue incompatible")
    rows = data.get("offers")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Aucune offre exploitable")
    offers = {}
    known_ids = set()
    for pos, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"Offre {pos} illisible")
        for field in ("id", "source", "supplier", "brand", "name", "variant", "unit"):
            if not isinstance(row.get(field), str) or not row[field].strip():
                raise ValueError(f"Offre {pos}, champ {field} manquant")
        for field in ("price_cents", "pack", "quantity"):
            if type(row.get(field)) is not int or row[field] <= 0:
                raise ValueError(f"Offre {pos}, valeur {field} invalide")
        if row["unit"] not in ("ml", "g") or row["id"].casefold() in known_ids:
            raise ValueError(f"Offre {pos}, unité inconnue ou identifiant en double")
        known_ids.add(row["id"].casefold())
        offers[row["id"]] = row
    return offers
