"""Lance les deux dépôts locaux avec le même export, sur une adresse de bouclage."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from handoff import read_export

HERE = Path(__file__).resolve().parent
COPILOT = HERE.parent
RETAIL = COPILOT.parent / "retail-data-platform"


def prepare(folder: Path) -> Path:
    os.environ["DBT_SEND_ANONYMOUS_USAGE_STATS"] = "false"
    os.environ["DBT_PARTIAL_PARSE"] = "false"
    if not (RETAIL / "demo.sh").is_file():
        raise SystemExit(f"Clonez retail-data-platform dans {RETAIL} pour la démo commune.")
    target = folder / "retail"
    subprocess.run(["bash", "demo.sh", str(target)], cwd=RETAIL, check=True)
    file = target / "offers.json"
    rows = read_export(file.read_text(encoding="utf-8"))
    verify_provenance(file, len(rows))
    if not (target / "index.html").is_file():
        raise FileNotFoundError("Le tableau de bord n'a pas été généré.")
    print(f"{len(rows)} offres validées pour l'assistant.", flush=True)
    return file


def verify_provenance(file: Path, count: int) -> None:
    report = json.loads(file.with_name("provenance.json").read_text(encoding="utf-8"))
    for name in ("boreal.json", "atlas.csv", "cedar.csv"):
        original = report["synthetic_sources"][name].encode("utf-8")
        if hashlib.sha256(original).hexdigest() != report["source_sha256"][name]:
            raise ValueError(f"Empreinte invalide pour {name}")
    digest = hashlib.sha256(file.read_bytes()).hexdigest()
    if report["verified_offers"] != count or digest != report["export_sha256"]:
        raise ValueError("Le fichier ne correspond plus aux offres vérifiées")


def dashboard_policy() -> str:
    """Only trust executable blocks shipped with the local dashboard template."""
    source = (RETAIL / "src/retail_data_platform/exports.py").read_text(encoding="utf-8")

    def hashes(tag):
        blocks = re.findall(f"<{tag}>(.*?)</{tag}>", source, re.S)
        if len(blocks) != 1:
            raise ValueError(f"Gabarit {tag} inattendu")
        digest = base64.b64encode(hashlib.sha256(blocks[0].encode()).digest()).decode()
        return f"'sha256-{digest}'"

    return (
        f"default-src 'none'; script-src {hashes('script')}; style-src-elem {hashes('style')}; "
        "style-src-attr 'unsafe-inline'; img-src 'self' data:; base-uri 'none'; "
        "frame-ancestors 'none'; form-action 'none'"
    )


def serve(file: Path, port: int) -> None:
    import uvicorn
    from fastapi.middleware.trustedhost import TrustedHostMiddleware
    from fastapi.responses import FileResponse

    os.environ["OFFERS_FILE"] = str(file)
    sys.path.insert(0, str(COPILOT))
    from integration.dossier import mount

    from app import app

    mount(app, read_export(file.read_text(encoding="utf-8")))

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def allow_dashboard_template(request, call_next):
        response = await call_next(request)
        if request.url.path == "/retail" and response.status_code == 200:
            response.headers["Content-Security-Policy"] = dashboard_policy()
        return response

    @app.get("/favicon.ico", include_in_schema=False)
    def icon():
        return FileResponse(COPILOT / "static/favicon.svg", media_type="image/svg+xml")

    @app.get("/retail", include_in_schema=False)
    def retail():
        return FileResponse(file.with_name("index.html"), media_type="text/html")

    print(
        f"Achats      http://127.0.0.1:{port}/\n"
        f"Données     http://127.0.0.1:{port}/retail\n"
        f"Factures    http://127.0.0.1:{port}/dossier",
        flush=True,
    )
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8791)
    parser.add_argument("--serve-export", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("Port attendu entre 1024 et 65535")
    if args.serve_export:
        serve(args.serve_export.resolve(), args.port)
        return
    with tempfile.TemporaryDirectory(prefix="cpl-offers-") as name:
        offers = prepare(Path(name))
        subprocess.run(
            [
                "uv",
                "run",
                "--frozen",
                "python",
                str(Path(__file__).resolve()),
                "--port",
                str(args.port),
                "--serve-export",
                str(offers),
            ],
            cwd=COPILOT,
            check=True,
        )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Démonstration arrêtée.")
