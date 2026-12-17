"""Run the browser checks against local services. npm supplies Playwright Core."""

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from socket import socket
from urllib.request import Request, urlopen

from demo import COPILOT, HERE, prepare, verify_provenance
from handoff import read_export


def browser(script, *args, timeout=60):
    # Keep third-party documentation and dependencies outside the project directory.
    with tempfile.TemporaryDirectory(prefix="cpl-browser-") as tmp:
        for name in ("package-lock.json", "package.json"):
            shutil.copyfile(HERE / name, Path(tmp) / name)
        subprocess.run(
            ["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund", "--prefer-offline"],
            cwd=tmp,
            check=True,
            timeout=60,
        )
        subprocess.run(
            ["node", str(HERE / script), *args],
            check=True,
            timeout=timeout,
            env=dict(os.environ, NODE_PATH=str(Path(tmp) / "node_modules")),
        )


def query(url, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    with urlopen(
        Request(url, data=data, headers={"Content-Type": "application/json"}), timeout=10
    ) as res:
        return json.load(res)


@contextmanager
def serve(offers):
    with socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [
            str(COPILOT / ".venv/bin/python"),
            str(HERE / "demo.py"),
            "--port",
            str(port),
            "--serve-export",
            str(offers),
        ],
        cwd=COPILOT,
    )
    try:
        until = time.monotonic() + 35
        while proc.poll() is None and time.monotonic() < until:
            try:
                query(url + "/offers")
                break
            except OSError:
                time.sleep(0.15)
        else:
            raise RuntimeError("Le service ne répond pas")
        yield url
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=12)


def reference_contract(rows):
    sample = (COPILOT / "CONTRACT.md").read_text().split("```json")[1].split("```")[0]
    for key, row in read_export(sample).items():
        assert rows[key] == row, f"Contrat non respecté pour {key}"


def run(offers, both, screens):
    expected = read_export(offers.read_text())
    reference_contract(expected)
    if both:
        verify_provenance(offers, len(expected))
    with serve(offers) as url:
        actual = {row["id"]: row for row in query(url + "/offers")["offers"]}
        assert actual == expected
        assert (
            query(url + "/dossier/facture", dict(offer_id="b1", packs=12, total_cents=5400))[
                "delta_cents"
            ]
            == 360
        )
        if both:
            comp = query(url + "/compare/a1")
            assert comp["best_comparable_id"] == "b1"
            assert "c1" in {row["offer"]["id"] for row in comp["excluded"]}
            ans = query(url + "/ask", dict(offer_id="a1", question="Puis-je remplacer a1 par c1 ?"))
            assert ans["status"] == "refused"
            print("Source, comparison and refusal", comp["best_comparable_id"], ans["reason_code"])
        browser(
            "browser.cjs", url, *(["--both"] if both else []), *(["--screens"] if screens else [])
        )
    with tempfile.TemporaryDirectory() as tmp:
        mutated = Path(tmp) / "offers.json"
        expected["b1"]["price_cents"] = 480
        mutated.write_text(json.dumps({"version": 1, "offers": list(expected.values())}))
        if both:
            mutated.with_name("provenance.json").write_bytes(
                offers.with_name("provenance.json").read_bytes()
            )
            try:
                verify_provenance(mutated, len(expected))
            except ValueError:
                print("Edited b1 rejected against the original receipt")
            else:
                raise AssertionError("Undetected price mutation")
            # Deliberately test the downstream calculation with a new synthetic source.
            expected["b1"]["source"] = "synthetic-price-change.json:1"
            mutated.write_text(json.dumps({"version": 1, "offers": list(expected.values())}))
        with serve(mutated) as url:
            assert (
                query(url + "/dossier/facture", dict(offer_id="b1", packs=12, total_cents=5400))[
                    "delta_cents"
                ]
                == -360
            )
            if both:
                row = next(
                    row
                    for row in query(url + "/compare/a1")["comparables"]
                    if row["offer"]["id"] == "b1"
                )
                assert row["pack_price_delta_cents"] == 30
    print("Price mutation 420 -> 480, billed minus expected 360 -> -360 cents")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", action="store_true")
    parser.add_argument("--screens", action="store_true")
    parser.add_argument("--export", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        export = (
            (COPILOT / "data/offers.json") if args.fixture else args.export or prepare(Path(folder))
        )
        run(export.resolve(), not args.fixture, args.screens)
