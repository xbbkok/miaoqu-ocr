# MiaoQu OCR · 秒取 OCR

[中文](README.md) | **English**

A Tianruo-OCR-style screenshot OCR tool for Windows: double-click the tray icon or press a hotkey, drag a screen region, and read the text locally while keeping the original row/column layout.

![OCR result](docs/screenshot.png)

## Features

- **Screenshot to text**: lives in the system tray; double-click the icon or press `F4` (configurable) and drag a region.
- **Fully local**: bundled Indra OCR models, ONNX Runtime CPU inference. No GPU, no network, no telemetry.
- **Layout preserved**: one output line per visual row; table / file-list columns are rebuilt from their original x positions and shown in a monospace font.
- **Two modes**:
  - **OCR**: show an editable result window after selection.
  - **Screenshot only**: skip OCR and copy the selected image straight to the clipboard.
- **Two copy buttons**: `Copy screenshot` and `Copy text` in the result window.
- **Paste-ready image**: screenshots are written to the clipboard as a standard DIB, ready for Paint, Word, WeChat, QQ, etc.
- **Bilingual docs**, Chinese first.
- **Portable**: single-file exe, portable zip, and installer.

## Download

Get the [latest release](https://github.com/xbbkok/miaoqu-ocr/releases/latest):

| File | Description |
|---|---|
| `MiaoQuOCR-1.0.0-Setup.exe` | Installer (recommended), per-user, Start Menu/desktop shortcuts, optional autostart |
| `MiaoQuOCR-1.0.0-portable.exe` | Single-file portable exe; copy this one file and run offline (extracts on each launch, slower start) |
| `MiaoQuOCR-1.0.0-win64.zip` | Portable folder; unzip and run `MiaoQuOCR.exe` (fastest start) |
| `MiaoQuOCR-1.0.0-source.zip` | Source archive (model weights not included) |
| `SHA256SUMS.txt` | Release file checksums |

**Requirements**: Windows 10/11 64-bit. The installer installs for the current user and does not need admin rights.

## Usage

1. The app stays in the system tray. Double-click the tray icon or press the global hotkey (`F4` by default).
2. Drag to select a region; press `Esc` or right-click to cancel.
3. On release:
   - **OCR mode**: the result window appears; text is copied automatically if enabled.
   - **Screenshot-only mode**: the image is copied to the clipboard immediately, with a tray notification.
4. Result window:
   - **Copy screenshot** puts the original cropped image on the clipboard.
   - **Copy text** copies the recognized text; `Ctrl+Enter` copies and closes.
   - **Capture again**, **Close**.
5. Tray menu: Start capture / Settings / About / Exit.

### Settings

Tray icon → Settings:

- **Hotkey**: click and press a new combination; F1–F12 can be used alone.
- **After capture**:
  - `OCR`: enable text recognition; optionally copy text automatically when done.
  - `Screenshot only`: do not load the OCR engine; copy the selected image directly.
- Config: `%APPDATA%\MiaoQuOCR\config.json`
- Log: `%APPDATA%\MiaoQuOCR\app.log`

### Notes

- The tray icon may be in the taskbar overflow; drag it onto the taskbar to pin it.
- The single-file exe extracts to `%TEMP%` on every launch; use the zip or installer for a faster start.
- The exe is unsigned. If SmartScreen appears, choose “More info → Run anyway”.
- The default hotkey is `F4`; change it in Settings if it conflicts.

## Run from source

Python 3.10+ (developed and tested with Python 3.13).

```bash
git clone https://github.com/xbbkok/miaoqu-ocr.git
cd miaoqu-ocr
python -m pip install -r requirements.txt
```

Download the OCR models into `models/`:

```bash
huggingface-cli download datalab-to/indra-ocr --revision v1.1.0 --local-dir models --include "*.onnx" "meta.json" "*.npz"
```

Run:

```bash
python miaoqu_ocr.py
```

> If no local models are present, the first run lets Indra OCR download them from Hugging Face into its cache. For offline machines, put the model files in `models/` beforehand.

### Build

```bash
python build_exe.py            # folder build + zip (dist/MiaoQuOCR)
python build_exe.py --onefile  # single-file exe (dist/MiaoQuOCR.exe)
makensis installer\miaoqu.nsi  # installer (requires NSIS 3)
```

The installer requires [NSIS 3](https://nsis.sourceforge.io/) on Windows. Models can live in `models/` or `datalab-to/indra-ocr/`.

## Project layout

```text
miaoqu_ocr.py            entry point
screen_ocr/              capture, tray, result window, settings
  layout.py              row/column layout reconstruction
  ui.py                  DPI, fonts, clipboard (text/image)
  tray.py                native Win32 tray icon
  capture.py             full-screen region selector
  result_window.py       result window
  settings.py            settings window
indra_ocr/               Indra OCR library (locally patched)
build_exe.py             PyInstaller build
installer/miaoqu.nsi     NSIS installer script
docs/screenshot.png      documentation screenshot (synthetic data)
```

## Privacy

- Recognition is fully local; no screenshot or text is uploaded.
- No accounts, telemetry, or network requests; models are shipped with the binaries.
- Documentation screenshots use synthetic data only: no usernames, absolute paths, keys, or personal information.
- Config and logs stay on your machine under `%APPDATA%\MiaoQuOCR\`.

## Licensing and model notice

- **Application code**: Apache-2.0, see [LICENSE](LICENSE).
- **Indra OCR code**: Apache-2.0, from [datalab-to/indra](https://github.com/datalab-to/indra). This repository modifies `indra_ocr/pipeline.py` to expose token x positions for column layout; see [NOTICE](NOTICE).
- **OCR model weights**: from [datalab-to/indra-ocr](https://huggingface.co/datalab-to/indra-ocr), under a modified **OpenRAIL-M** license. The weights are not included in the source archive but are bundled in the release installer/portable builds. Full text: [LICENSE-INDRA-MODELS.txt](LICENSE-INDRA-MODELS.txt).
  - Per upstream: the weights are free for research, personal use, and startups under $20M in funding/revenue; they may not be used competitively with the Datalab API. For commercial licensing, see [datalab.to/pricing](https://www.datalab.to/pricing).
  - Read the full OpenRAIL-M terms and use restrictions before using or redistributing the weights. The installer includes a license page with this notice.
- Other dependencies (OpenCV, ONNX Runtime, NumPy, Pillow, Tcl/Tk, PyInstaller, etc.): see [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

## Known limitations

- OCR accuracy depends on screenshot quality; handwriting, low-resolution text, and complex merged table cells can still be wrong. Layout is aligned as far as possible, but individual characters may be misread.
- Windows 10/11 64-bit only; Windows 7/32-bit is not supported.
- The single-file build extracts on every launch and starts slower.
- The default global `F4` hotkey may conflict with other software; change it in Settings.
- The executables are not code-signed; SmartScreen or antivirus software may warn.

## Changelog

See [CHANGELOG.md](CHANGELOG.md).
