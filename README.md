# procurement-ai-copilot

For `a1` and `b1`, the French interface identifies Boreal as 30 cents less per six-pack. It presents the comparison as a question for a buyer, not an automatic substitution. Human review is necessary before any decision.

The application combines FastAPI, structured questions, a local logistic-regression model, and rules. It does not call an external provider. It works with synthetic offers only.

## Quick start

Use Python 3.12 or later with `uv`.

```bash
uv run --frozen uvicorn app:app --host 127.0.0.1 --port 8792
```

Open `http://127.0.0.1:8792/` and ask `Comparer a1 et b1`.

![Application preview](docs/preview.png)

The question `Puis-je remplacer a1 par c1 ?` is refused because it compares Original with Zero.

## Checks and evaluation

```bash
uv run --frozen pytest -q
uv run --frozen python evaluate.py
uv run --frozen python challenge.py
```

The training set has 28 pairs. A hybrid run on 24 synthetic pairs from four other families recorded zero false positives and two abstentions. A separate set of 16 difficult synthetic pairs recorded five false positives and three abstentions.

For an optional combined demonstration, clone `retail-data-platform` and `procurement-ai-copilot` side by side, install the sibling prerequisites, then run `python3 paired/demo.py` from this repository and open `http://127.0.0.1:8791/dossier`. It compares a one-line invoice and shows sample contract excerpts.

AI coding assistance supported development.
