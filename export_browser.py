"""Rebuild the public demo's numerical model from the local synthetic examples."""

import json
from pathlib import Path

from comparison import STOP_WORDS, VARIANT_ALIASES
from ml_matching import train_matcher


def parameters():
    pipeline = train_matcher().pipeline
    scaler = pipeline.named_steps["scale"]
    model = pipeline.named_steps["classifier"]
    return {
        "mean": scaler.mean_.tolist(),
        "scale": scaler.scale_.tolist(),
        "weights": model.coef_[0].tolist(),
        "bias": model.intercept_[0].item(),
        "stop": sorted(STOP_WORDS),
        "aliases": VARIANT_ALIASES,
    }


if __name__ == "__main__":
    target = Path(__file__).parent / "docs" / "model.mjs"
    target.write_text("export default " + json.dumps(parameters(), indent=2) + ";\n")
