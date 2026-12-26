#!/usr/bin/env python3
"""
Build public/engine/: everything the page needs to read a score without any server.

  pyodide-<v>/   Python for the browser and its compiled packages
  ort-<v>/       ONNX Runtime for WebAssembly
  pdfium-<v>/    the PDF engine
  models/        the recognition models
  python.<hash>.zip   the transcription pipeline (reader/app/services + reader/engine + homr)
  manifest.json  names, sizes and hashes of the above

Every download is pinned by version and checked against a SHA-256. Nothing is fetched from
another site when the page runs. Usage: python3 scripts/build_engine.py [--full-models]
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.request
import venv
import zipfile

BROWSER = Path(__file__).resolve().parent.parent
REPO = BROWSER.parent
CACHE = BROWSER / ".cache"
OUT = BROWSER / "public" / "engine"
MODULES = BROWSER / "node_modules"

# The modules in reader/ that turn a file into MusicXML
PIPELINE = [
    "autobeamer",
    "lyrics_extractor",
    "musicxml_sanitizer",
    "page_text",
    "preprocessor",
    "score_consistency",
    "score_layout",
    "score_pipeline",
    "stitcher",
    "voice_autotagger",
    "volta_detector",
]

PYODIDE_PACKAGES = ["numpy", "opencv-python", "pillow", "pyclipper", "pyyaml", "shapely", "six", "tqdm", "typing-extensions"]

HOMR_RELEASE = "https://github.com/liebharc/homr/releases/download/onnx_checkpoints/"
HOMR_MODELS = {
    "segnet_308-3296ccd40960f90ca6ab9c035cca945675d30a0f": "6ed36640db4ef5d223098b6d5efe4eda97c66b24a2c72faab8a018c749003a8d",
    "encoder_pytorch_model_396-f6feedb42ff90087d898b0941a55d040fa6b2903": "4c16df852b3789f2676b0d49f0545dab0740e4005f7b472c5252add642f5d5eb",
    "decoder_pytorch_model_396-f6feedb42ff90087d898b0941a55d040fa6b2903": "3e10fd5ae52d0b86792721922fcd954c283a7ed365de7446425bdabe38f3e57d",
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def download(url: str, digest: str | None = None) -> bytes:
    """Fetch a URL once; the cached copy is reused while its hash still matches."""
    cached = CACHE / "downloads" / url.rsplit("/", 1)[-1]
    if not cached.exists():
        print("  downloading", url)
        cached.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url) as response:
            cached.write_bytes(response.read())
    data = cached.read_bytes()
    if digest and sha256(data) != digest:
        cached.unlink()
        sys.exit(f"SHA-256 mismatch for {url}: got {sha256(data)}")
    return data


def package_version(name: str) -> str:
    return json.loads((MODULES / name / "package.json").read_text())["version"]


def copy(files: list[Path], folder: Path) -> None:
    folder.mkdir(parents=True)
    for file in files:
        shutil.copy(file, folder / file.name)


def build_runtimes() -> dict[str, str]:
    pyodide, ort, pdfium = (package_version(n) for n in ("pyodide", "onnxruntime-web", "@embedpdf/pdfium"))
    folders = {"pyodide": f"pyodide-{pyodide}", "ort": f"ort-{ort}", "pdfium": f"pdfium-{pdfium}"}

    source = MODULES / "pyodide"
    names = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json")
    copy([source / name for name in names], OUT / folders["pyodide"])
    lock = json.loads((source / "pyodide-lock.json").read_text())["packages"]
    wanted, queue = set(), list(PYODIDE_PACKAGES)
    while queue:
        name = queue.pop()
        if name not in wanted:
            wanted.add(name)
            queue += lock[name]["depends"]
    for name in sorted(wanted):
        wheel = lock[name]
        data = download(f"https://cdn.jsdelivr.net/pyodide/v{pyodide}/full/{wheel['file_name']}", wheel["sha256"])
        (OUT / folders["pyodide"] / wheel["file_name"]).write_bytes(data)

    dist = MODULES / "onnxruntime-web" / "dist"
    copy([dist / f"ort-wasm-simd-threaded.{ext}" for ext in ("mjs", "wasm")], OUT / folders["ort"])
    copy([MODULES / "@embedpdf/pdfium/dist/pdfium.wasm"], OUT / folders["pdfium"])
    return folders


def install_python_packages() -> Path:
    """Unpack the pure-Python packages; nothing in them is run on this machine."""
    requirements = BROWSER / "python" / "requirements.txt"
    site = CACHE / f"site-{sha256(requirements.read_bytes())[:12]}"
    if not site.exists():
        partial = site.with_suffix(".partial")
        shutil.rmtree(partial, ignore_errors=True)
        pip = [str(build_python()), "-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
        subprocess.run([*pip, "--no-deps", "--no-compile", "--target", str(partial), "-r", str(requirements)], check=True)
        partial.rename(site)
    return site


def build_python() -> Path:
    """Python environment used only while building (it shrinks the models)."""
    requirements = BROWSER / "python" / "requirements-build.txt"
    env = CACHE / f"venv-{sha256(requirements.read_bytes())[:12]}"
    python = env / "bin" / "python"
    if not python.exists():
        venv.create(env, with_pip=True, clear=True)
        subprocess.run([str(python), "-m", "pip", "install", "--quiet", "-r", str(requirements)], check=True)
    return python


def check_app_imports(files: dict[str, bytes]) -> None:
    """Fail if a module of the pipeline needs one that is missing from PIPELINE."""
    for name, data in files.items():
        if not name.startswith("app/") or not name.endswith(".py"):
            continue
        for node in ast.walk(ast.parse(data)):
            modules = []
            if isinstance(node, ast.ImportFrom) and node.module:
                modules = [node.module]
            elif isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            for module in modules:
                if module.split(".")[0] == "app" and module.replace(".", "/") + ".py" not in files:
                    sys.exit(f"{name} imports {module}, which is not part of the browser build")


def build_python_bundle(site: Path) -> str:
    files: dict[str, bytes] = {"app/__init__.py": b"", "app/services/__init__.py": b""}

    def add(root: Path, folder: Path, prefix: str = "") -> None:
        for path in sorted(folder.rglob("*")):
            relative = path.relative_to(root)
            unwanted = {"__pycache__", "bin", "models", "tests"} & set(relative.parts) or any(p.endswith(".dist-info") for p in relative.parts)
            if path.is_file() and not unwanted and path.suffix in {".py", ".yaml", ".json", ".txt", ".xsd"}:
                files[prefix + relative.as_posix()] = path.read_bytes()

    add(site, site)
    # RapidOCR checks that its models are on disk. The real ones are in models/, loaded by the
    # models worker, so empty files with the same names are enough here.
    for path in (site / "rapidocr" / "models").glob("*.onnx"):
        files[path.relative_to(site).as_posix()] = b""
    engine = REPO / "reader" / "engine" / "src"
    add(engine, engine / "notesight_omr_engine")
    for name in PIPELINE:
        files[f"app/services/{name}.py"] = (REPO / "reader" / "app" / "services" / f"{name}.py").read_bytes()
    add(BROWSER / "python", BROWSER / "python")
    for name in ("requirements.txt", "requirements-build.txt"):
        files.pop(name)
    check_app_imports(files)

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(files):
            archive.writestr(zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0)), files[name], zipfile.ZIP_DEFLATED)
    name = f"python.{sha256(buffer.getvalue())[:12]}.zip"
    (OUT / name).write_bytes(buffer.getvalue())
    return name


def build_models(site: Path, full: bool) -> dict[str, dict]:
    originals = CACHE / "models"
    originals.mkdir(parents=True, exist_ok=True)
    for name, digest in HOMR_MODELS.items():
        path = originals / f"{name}.onnx"
        if not path.exists():
            with zipfile.ZipFile(io.BytesIO(download(f"{HOMR_RELEASE}{name}.zip"))) as archive:
                path.write_bytes(archive.read(f"{name}.onnx"))
        if sha256(path.read_bytes()) != digest:
            path.unlink()
            sys.exit(f"SHA-256 mismatch for {name}")
    for path in (site / "rapidocr" / "models").glob("*.onnx"):
        shutil.copy(path, originals / path.name)

    recipe = b"".join((BROWSER / "scripts" / name).read_bytes() for name in ("pack_models.py", "lighter_models.py"))
    built = CACHE / f"models-{'full' if full else 'small'}-{sha256(recipe)[:12]}"
    built.mkdir(exist_ok=True)
    command = [str(build_python()), str(BROWSER / "scripts" / "pack_models.py"), str(originals), str(built)]
    subprocess.run(command + (["--full"] if full else []), check=True)

    models = {}
    (OUT / "models").mkdir()
    for path in sorted(built.glob("*.onnx")):
        data = path.read_bytes()
        file = f"models/{path.stem.split('-', 1)[0] if len(path.stem) > 40 else path.stem}.{sha256(data)[:12]}.onnx"
        (OUT / file).write_bytes(data)
        metadata = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
        models[path.name] = {"file": file, "bytes": len(data), "metadata": metadata}
    return models


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--full-models", action="store_true", help="ship the original models (about 75 MB more)")
    options = parser.parse_args()

    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    CACHE.mkdir(exist_ok=True)
    folders = build_runtimes()
    site = install_python_packages()
    manifest = {
        **folders,
        "pyodidePackages": PYODIDE_PACKAGES,
        "python": build_python_bundle(site),
        "models": build_models(site, options.full_models),
    }
    manifest["files"] = {
        path.relative_to(OUT).as_posix(): path.stat().st_size for path in sorted(OUT.rglob("*")) if path.is_file()
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    total = sum(manifest["files"].values())
    print(f"Engine ready in public/engine: {len(manifest['files'])} files, {total / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
