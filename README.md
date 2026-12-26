# procurement-ai-copilot

[Try the browser demo](https://ardianmehaj.dev/projects/procurement-ai-copilot/)

Compare structured synthetic offers, inspect variant warnings, and edit a one-line invoice check in euros. A single CSV can include several suppliers. For the six-can example, the app identifies Boreal as 30 cents cheaper than Atlas and asks the buyer to review the comparison. It does not make an automatic substitution.

The French browser app needs no account. It includes synthetic examples, a downloadable CSV template, and in-tab parsing. Files are not uploaded. Import UTF-8 CSV files with commas or semicolons, matching the example headers, up to 1 MiB. Use non-sensitive data only.

The browser uses exported logistic-regression weights with stricter name and pack guards. Its scores are advisory only. It is designed to flag questions for human review, not to approve purchasing decisions.

## Run the local application

Use Python 3.12 or later with `uv`.

```bash
uv run --frozen uvicorn app:app --host 127.0.0.1 --port 8792
```

Open `http://127.0.0.1:8792/` and ask `Comparer a1 et b1`.

When several comparable offers share the lowest unit price, the comparison API lists their IDs in `best_comparable_ids` and returns `null` for `best_comparable_id`. If you ask for the cheapest option without naming a candidate, the assistant returns `equal_unit_price` and asks which pair to compare.

![Application preview](docs/preview.png)

The local application combines FastAPI, structured questions, a local logistic-regression model, and rules. It uses synthetic offers and does not call an external provider. The question `Puis-je remplacer a1 par c1 ?` is refused because it compares Original with Zero.

Run the local checks and evaluations.

```bash
uv run --frozen pytest -q
uv run --frozen python evaluate.py
uv run --frozen python challenge.py
```

The training set has 28 pairs. A hybrid evaluation on 24 synthetic pairs from four other families recorded zero false positives and two abstentions. A difficult synthetic set of 16 pairs recorded five false positives and three abstentions.

For an optional combined demo, clone `retail-data-platform` and `procurement-ai-copilot` side by side, install sibling prerequisites, then run `python3 paired/demo.py` from this repository. Open `http://127.0.0.1:8791/dossier` to compare a one-line invoice and view sample contract excerpts.

## License and disclosure

MIT License. AI coding assistance supported development.
