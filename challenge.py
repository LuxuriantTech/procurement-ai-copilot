"""Small independent stress set. No tuning on this set and no population estimates."""

import json

from ml_matching import EVALUATION_FAMILIES, TRAINING_FAMILIES, baseline_predict, train_matcher
from procurement import Offer

# Same product across distinct presentations is positive; product type, recipe or
# packaging safety variants are negative. Costs play no part in product identity.
cases = [
    ("pates", "Pâtes penne blé dur", "Penne de blé dur, pâtes", 1),
    ("pates", "Pâtes penne blé dur", "Pâtes spaghetti blé dur", 0),
    ("chocolat", "Chocolat noir 70 %", "Tablette chocolat noir 70 %", 1),
    ("chocolat", "Chocolat noir 70 %", "Chocolat noir 90 %", 0),
    ("chocolat", "Chocolat lait amandes", "Chocolat lait noisettes", 0),
    ("yaourt", "Yaourt grec nature", "Nature · yaourt grec", 1),
    ("yaourt", "Yaourt grec entier", "Yaourt grec écrémé", 0),
    ("lentilles", "Lentilles vertes bio", "BIO lentilles vertes", 1),
    ("lentilles", "Lentilles vertes bio", "Lentilles corail bio", 0),
    ("cereales", "Flocons avoine fine", "Avoine fine en flocons", 1),
    ("cereales", "Granola miel et noix", "Granola miel sans noix", 0),
    ("biscuits", "Biscuits sablés au beurre", "Sablés beurre biscuits", 1),
    ("biscuits", "Biscuits beurre sans gluten", "Biscuits beurre avec gluten", 0),
    ("cacao", "Poudre de cacao pur", "Cacao pur en poudre", 1),
    ("cacao", "Poudre de cacao pur", "Sucre en poudre", 0),
    ("miel", "Miel fleurs sauvages", "Miel de fleurs sauvages", 1),
]
assert not {c[0] for c in cases} & (TRAINING_FAMILIES | EVALUATION_FAMILIES)
matcher = train_matcher()
summary = {}
for method, predict in [
    ("rules", baseline_predict),
    ("ml", matcher.predict),
    ("hybrid", matcher.hybrid_predict),
]:
    result = {"tp": 0, "tn": 0, "fp": 0, "fn": 0, "abstain": 0, "errors": []}
    for i, (_, a, b, y) in enumerate(cases):

        def sample(name, code):
            return Offer(
                id=code,
                supplier=code,
                name=name,
                variant="standard",
                brand="Alizé",
                unit="g",
                quantity=250,
                pack=1,
                price_cents=300,
                source="synthetic-" + code,
            )

        pred = predict(sample(a, "one"), sample(b, "two"))
        key = "abstain" if pred is None else ("t" if pred == y else "f") + ("p" if pred else "n")
        result[key] += 1
        if key in ["fp", "fn", "abstain"]:
            result["errors"].append([i + 1, key])
    summary[method] = result
print(json.dumps(summary, ensure_ascii=False))
