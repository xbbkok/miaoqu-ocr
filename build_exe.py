"""Build 秒取 OCR with PyInstaller, with the OCR models bundled.

    python build_exe.py               # fast-start folder build + zip
    python build_exe.py --onefile     # single portable exe (slower first start)
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENTRY = ROOT / "miaoqu_ocr.py"
ASSETS = ROOT / "screen_ocr" / "assets"
ICON = ASSETS / "app.ico"
MODEL_DIRS = (ROOT / "models", ROOT / "datalab-to" / "indra-ocr")
STAGE_MODELS = ROOT / "build" / "models_stage"
NAME = "MiaoQuOCR"
LICENSE_FILES = (
    "LICENSE",
    "NOTICE",
    "THIRD_PARTY_LICENSES.md",
    "LICENSE-INDRA-MODELS.txt",
)

# Only what the screenshot pipeline loads: no math models, no PDF renderer.
MODEL_FILES = (
    "det.onnx",
    "rec.onnx",
    "order.onnx",
    "orient.onnx",
    "script.onnx",
    "rec_cjk.onnx",
    "rec_rtl.onnx",
    "rec_world.onnx",
    "mask.onnx",
    "meta.json",
    "lm.npz",
    "lm_cjk.npz",
    "lm_world.npz",
)


def models_source() -> Path:
    for path in MODEL_DIRS:
        if (path / "det.onnx").exists():
            return path
    raise SystemExit(
        "model folder not found. Put the Indra OCR files (det.onnx, rec.onnx, "
        "meta.json, ...) in ./models, or set up ./datalab-to/indra-ocr. "
        "See README.md."
    )


def stage_models() -> None:
    source_dir = models_source()
    STAGE_MODELS.mkdir(parents=True, exist_ok=True)
    copied = 0
    for name in MODEL_FILES:
        source = source_dir / name
        if not source.exists():
            continue
        target = STAGE_MODELS / name
        if not target.exists() or target.stat().st_size != source.stat().st_size:
            shutil.copy2(source, target)
            copied += 1
    total = sum(p.stat().st_size for p in STAGE_MODELS.iterdir()) / 2**20
    print(f"models staged: {STAGE_MODELS} ({total:.1f} MB, {copied} updated)")


def copy_licenses() -> None:
    target = ROOT / "dist" / NAME / "licenses"
    target.mkdir(parents=True, exist_ok=True)
    for name in LICENSE_FILES:
        source = ROOT / name
        if source.exists():
            shutil.copy2(source, target / name)
    for name in ("README.md", "README_EN.md"):
        source = ROOT / name
        if source.exists():
            shutil.copy2(source, ROOT / "dist" / NAME / name)


def build(onefile: bool) -> None:
    if not ICON.exists():
        raise SystemExit(f"icon not found: {ICON}")
    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        NAME,
        "--icon",
        str(ICON),
        "--add-data",
        f"{ASSETS}{os.pathsep}assets",
        "--add-data",
        f"{STAGE_MODELS}{os.pathsep}models",
    ]
    # These modules are imported lazily inside the overlay; make sure
    # PyInstaller includes them in the frozen application.
    for module in (
        "screen_ocr.overlay",
        "screen_ocr.selection",
        "screen_ocr.toolbar",
        "screen_ocr.icons",
        "screen_ocr.panels",
        "screen_ocr.annotations",
        "screen_ocr.longshot",
        "screen_ocr.redact",
        "screen_ocr.translate",
    ):
        args += ["--hidden-import", module]
    args += [
        "--exclude-module",
        "pypdfium2",
        "--exclude-module",
        "huggingface_hub",
        "--exclude-module",
        "matplotlib",
        "--exclude-module",
        "torch",
        "--exclude-module",
        "IPython",
        "--distpath",
        str(ROOT / "dist"),
        "--workpath",
        str(ROOT / "build"),
        "--specpath",
        str(ROOT / "build"),
    ]
    if onefile:
        args.append("--onefile")
    args.append(str(ENTRY))
    print(" ".join(args))
    subprocess.run(args, cwd=ROOT, check=True)


def make_zip() -> None:
    folder = ROOT / "dist" / NAME
    if not folder.is_dir():
        return
    zip_path = ROOT / "dist" / f"{NAME}-win64.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in folder.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(folder.parent))
    print(f"zip: {zip_path} ({zip_path.stat().st_size / 2**20:.1f} MB)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--onefile",
        action="store_true",
        help="build one portable exe (unpacks itself on every launch)",
    )
    args = parser.parse_args()
    stage_models()
    build(args.onefile)
    if args.onefile:
        exe = ROOT / "dist" / f"{NAME}.exe"
        print(f"exe: {exe} ({exe.stat().st_size / 2**20:.1f} MB)")
    else:
        copy_licenses()
        make_zip()


if __name__ == "__main__":
    main()
