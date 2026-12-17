import json
import shutil
import subprocess
from pathlib import Path

import pytest

from ml_matching import build_evaluation_examples, build_training_examples, train_matcher


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is required for browser parity")
def test_exported_predictions_match_local_pipeline():
    examples = build_training_examples() + build_evaluation_examples()
    pairs = [[p.left.model_dump(), p.right.model_dump()] for p in examples]
    script = """
        import {predict} from './docs/engine.mjs';
        import fs from 'node:fs';
        const pairs = JSON.parse(fs.readFileSync(0,'utf8'));
        console.log(JSON.stringify(pairs.map(([a,b])=>predict(a,b))));
    """
    browser = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=Path(__file__).resolve().parents[1],
        input=json.dumps(pairs),
        text=True,
        check=True,
        capture_output=True,
    )
    model = train_matcher()
    expected = [model.probability(p.left, p.right) for p in examples]
    assert json.loads(browser.stdout) == pytest.approx(expected, abs=1e-8)
