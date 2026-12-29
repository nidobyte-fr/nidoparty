"""Page de l'organisateur installable comme une appli."""

import json
import struct

from app import main


def test_manifeste_et_icones_sans_connexion(anonymous):
    page = anonymous.get("/").text
    assert 'rel="manifest" href="api/manifest.webmanifest"' in page
    answer = anonymous.get("/api/manifest.webmanifest")
    assert answer.headers["content-type"].startswith("application/manifest+json") and "manifest-src 'self'" in answer.headers["content-security-policy"]
    data = json.loads(answer.text)
    assert data["display"] == "standalone" and data["start_url"] == "../"
    for icon in data["icons"]:
        raw = anonymous.get("/api/" + icon["src"])
        assert raw.headers["content-type"] == "image/png" and "%dx%d" % struct.unpack(">II", raw.content[16:24]) == icon["sizes"]
    assert {i["sizes"] for i in data["icons"]} == {"192x192", "512x512"}


def test_aucun_autre_fichier_servi(anonymous, host):
    for name in ("index.html", "..%2Fmain.py", "style.css"):
        assert host.get(f"/api/icon/{name}").status_code == 404
    assert all("icon" in name for name in main.ICONS)
