"""Rassemble la version en ligne dans un dossier, à publier tel quel sur un hébergement statique.

    pip install -r requirements.txt
    python online/build.py dossier

L'app est reprise telle quelle, avec ses bibliothèques déjà installées. Python pour le navigateur (Pyodide) et Pydantic, compilé
pour lui, sont téléchargés ici et servis avec le reste : le visiteur ne demande rien à un autre site.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import re
import shutil
import sys
import tarfile
import urllib.request
import zipfile
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

ROOT, HERE = Path(__file__).resolve().parents[1], Path(__file__).resolve().parent
PYODIDE = "314.0.8"
CORE = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json")
LIBRARIES = ("fastapi", "segno")  # versions installées, avec ce dont elles dépendent, en Python pur
COMPILED = "pydantic"  # avec son noyau compilé, pris chez Pyodide


def download(url):
    with urllib.request.urlopen(url, timeout=120) as answer:
        return answer.read()


def python(out):
    """Pyodide et les paquets compilés, contrôlés par l'empreinte de sa liste. Renvoie leurs noms de fichiers."""
    out.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(download(f"https://registry.npmjs.org/pyodide/-/pyodide-{PYODIDE}.tgz"))) as tar:
        for name in CORE:
            (out / name).write_bytes(tar.extractfile(f"package/{name}").read())
    known, todo, files = json.loads((out / "pyodide-lock.json").read_text(encoding="utf-8"))["packages"], [COMPILED], {}
    while todo:
        package = known[todo.pop().lower().replace("_", "-")]
        if package["name"] not in files:
            files[package["name"]] = package["file_name"]
            data = download(f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE}/full/{package['file_name']}")
            assert hashlib.sha256(data).hexdigest() == package["sha256"], package["file_name"]
            (out / package["file_name"]).write_bytes(data)
            todo += package["depends"]
    return sorted(files.values())


def libraries():
    """Ce que l'app utilise, d'après les paquets installés, sans ce qui vient de Pyodide."""
    todo, found = list(LIBRARIES), {}
    while todo:
        name = re.sub(r"[-_.]+", "-", todo.pop().lower())
        if name in found or name in (COMPILED, f"{COMPILED}-core"):
            continue
        try:
            found[name] = distribution(name)
        except PackageNotFoundError:  # pour un autre système ou une autre version de Python
            continue
        todo += [re.match(r"[\w.-]+", line)[0] for line in found[name].requires or () if "extra ==" not in line]
    return found.values()


def app(target):
    """L'app, son adaptation et ses bibliothèques en Python pur, dans une seule archive."""
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for path in [*(ROOT / "app").rglob("*"), HERE / "server.py"]:
            if path.is_file() and "__pycache__" not in path.parts:
                out.write(path, path.relative_to(ROOT).as_posix())
        for library in libraries():
            for file in library.files:
                if ".." not in file.parts and "__pycache__" not in file.parts:
                    assert file.suffix not in (".so", ".pyd"), f"{file} est compilé"
                    out.write(file.locate(), file.as_posix())


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    assert not any(out.iterdir()), f"{out} n'est pas vide"
    packages = python(out / "python")
    (out / "python/packages.json").write_text(json.dumps(packages))
    app(out / "python/app.zip")
    size = sum(sent(p) for p in (out / "python").iterdir())
    print({p.name: p.stat().st_size for p in (out / "python").iterdir()}, "transmis :", size)
    mark = hashlib.sha256(b"".join(hashlib.sha256(p.read_bytes()).digest() for p in [*sorted((out / "python").iterdir()), *sorted(HERE.iterdir())] if p.is_file())).hexdigest()[:12]
    for name in ("index.html", "404.html", "shell.js", "worker.js", "sw.js", "manifest.webmanifest"):
        text = (HERE / name).read_text(encoding="utf-8").replace("/*BUILD*/", mark).replace("/*SIZE*/", str(round(size / 1e6)))
        (out / name).write_text(text, encoding="utf-8")
    (out / "logo").mkdir()
    for path in (ROOT / "app/web").glob("icon*"):
        shutil.copy(path, out / "logo")


def sent(path):
    """Taille transmise : l'hébergement compresse ce qu'il envoie."""
    return len(gzip.compress(path.read_bytes(), 6))


if __name__ == "__main__":
    build(Path(sys.argv[1]))
