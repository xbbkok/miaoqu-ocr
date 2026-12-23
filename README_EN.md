# MiaoQu OCR · 秒取 OCR

[中文](README.md) | **English**

A screenshot OCR and annotation tool for Windows: double-click the tray icon or press a hotkey, drag a screen region, and read the text locally while keeping the original row/column layout. v1.2 defaults to WeChat-style capture: the toolbar sticks to the selection for annotations, scrolling capture, redaction and text extraction.

![OCR result](docs/screenshot.png)

![Screenshot editor](docs/editor.png)

## Features

- **Screenshot to text**: lives in the system tray; double-click the icon or press `F4` (configurable).
- **Fully local**: bundled Indra OCR models, ONNX Runtime CPU inference. No GPU, no network, no telemetry.
- **Layout preserved**: one output line per visual row; table/file-list columns are rebuilt from their original x positions and shown in a monospace font.
- **Three after-capture modes** (Settings, WeChat-style by default):
  - **WeChat-style**: stay in the overlay; the toolbar sticks to the selection, which can be moved and resized in 8 directions.
  - **OCR result**: show an editable result window; it can open the same WeChat-style editor.
  - **Screenshot only**: skip OCR and copy the image directly.
- **Annotation tools**: rectangle, horizontal line, arrow, pen, mosaic brush, rectangular redaction, text; mosaic offers blur/pixel/solid styles; color, width, undo/redo; save PNG/JPG, copy image, pin to desktop.
- **WeChat-style shortcuts**: `Enter` / `Ctrl+C` copy and exit, `Esc` exit, `Ctrl+S` save, `Ctrl+Z/Y` undo/redo.
- **Scrolling capture**: click “滚动截图”; the selection updates live while the page scrolls, with a live stitched preview next to it. The direction locks on the first notch and cannot scroll back. Then click “完成 (Enter)” or press `F8`; the long-image preview can be annotated and scrolled with the wheel.
- **One-click redaction**: detects phone numbers, ID cards, bank cards, emails and faces; names and custom content can be masked manually.
- **Text extraction and translation**: “提取文字” opens a floating panel with copy and optional translation to Chinese/English/Japanese/Korean.
- **Pinned window**: right-drag to move and left-drag any edge/corner to resize proportionally; hover icons (re-edit, reopen original, new capture, `×`) and context menu; re-edit happens in place and the edited image can be moved with right-drag or scaled proportionally.
- **Two copy buttons** in the result window: **Copy screenshot** and **Copy text**.
- **Bilingual documentation**, Chinese first.
- **Portable**: single-file exe, portable zip, and installer.

## Download

Get the [latest release](https://github.com/xbbkok/miaoqu-ocr/releases/latest):

| File | Description |
|---|---|
| `MiaoQuOCR-1.2.10-Setup.exe` | Installer (recommended), per-user, Start Menu/desktop shortcuts, optional autostart |
| `MiaoQuOCR-1.2.10-portable.exe` | Single-file portable exe; extracts on each launch, slower start |
| `MiaoQuOCR-1.2.10-win64.zip` | Portable folder; unzip and run `MiaoQuOCR.exe` |
| `MiaoQuOCR-1.2.10-source.zip` | Source archive (model weights not included) |
| `SHA256SUMS.txt` | Release file checksums |

**Requirements**: Windows 10/11 64-bit. The installer installs for the current user and does not need admin rights.

## Usage

1. The app stays in the system tray. Double-click the tray icon or press the global hotkey (`F4` by default).
2. Drag to select a region; `Esc` or right-click to cancel.
3. On release:
   - **WeChat-style (default)**: stay in the overlay; the toolbar appears next to the selection. `Enter` copies and exits; `Esc` exits.
   - **OCR**: a result window appears; text may be copied automatically; click “标注编辑” to open the same WeChat-style editor.
   - **Screenshot only**: the image is copied to the clipboard immediately.
4. WeChat-style toolbar:
   - **Rectangle / Horizontal line / Arrow / Pen / Mosaic brush / Rectangular redaction / Text**: select, then drag inside the selection. After one mark the tool returns to move mode; mosaic tools offer Blur / Pixel / Solid styles; hold the **right mouse button** and drag to move the whole image/selection (left-dragging a blank area does not move it); click the active tool again to deselect it.
   - **Undo / Redo**, color swatches, width `2/4/6`.
   - **Save** (PNG/JPG), **Pin** (the top-right `×` closes it), **Copy and exit** (green ✓).
   - **Scrolling capture**: the selection refreshes live and a stitched preview follows next to it; scroll the wheel inside it (the direction locks, no scrolling back), then click “完成 (Enter)” or press `F8`; `Esc`/`F9` cancels; the long preview can still be annotated.
   - **One-click redaction**: auto-detect phone/ID/bank/email/face and add mosaics.
   - **Extract text**: open the floating text panel, copy or translate.
5. Result window: **Copy screenshot**, **Copy text**, **Edit annotations**, capture again, close.
6. Tray menu: Start capture / Settings / About / Exit.

### Settings

Tray icon → Settings:

- **Hotkey**: click and press a new combination; F1–F12 can be used alone.
- **After capture**:
  - `WeChat-style`: default; the toolbar appears right after selection; `Enter` copies, `Esc` exits.
  - `OCR result`: run OCR immediately; optionally auto-copy the text.
  - `Screenshot only`: copy the image directly.
- **Translation service (optional)**: a LibreTranslate-compatible URL and API key; leave blank to stay fully offline. Translated text is sent to the service you configure.
- Config: `%APPDATA%\MiaoQuOCR\config.json`
- Log: `%APPDATA%\MiaoQuOCR\app.log`

### Notes

- The tray icon may be in the taskbar overflow; pin it to the taskbar.
- The single-file exe extracts to `%TEMP%` on every launch; use the zip or installer for a faster start.
- The exe is unsigned. If SmartScreen appears, choose “More info → Run anyway”.
- The default hotkey is `F4`; change it in Settings if it conflicts.
- Scrolling capture assumes downward scrolling. Repeating table stripes, changing sticky headers or very small overlaps can cause alignment issues; retry or use a normal screenshot.
- One-click redaction masks the whole line/box containing a detected number/ID/email and may hide nearby text; mask names or custom content manually.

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

> Without local models, the first run downloads them from Hugging Face into the cache. For offline machines, put the model files in `models/` beforehand.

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
  annotations.py         annotation model and PIL renderer
  editor.py              editor, pin, scrolling capture, redaction, OCR panel
  longshot.py            scrolling-frame stitcher
  redact.py              phone/ID/bank/email/face detection
  translate.py           LibreTranslate-compatible client
  layout.py              row/column layout reconstruction
  ui.py                  DPI, fonts, clipboard (text/image)
  tray.py                native Win32 tray icon
  capture.py             full-screen region selector
  result_window.py       result window
  settings.py            settings window
indra_ocr/               Indra OCR library (locally patched)
build_exe.py             PyInstaller build
installer/miaoqu.nsi     NSIS installer script
docs/                    documentation screenshots (synthetic data)
```

## Privacy

- Recognition is fully local; screenshots and text never leave the machine.
- No accounts, telemetry, or network requests; models are shipped with the binaries.
- Translation is off by default; only when you configure a service and click translate is the text sent to that service.
- Documentation screenshots use synthetic data only: no usernames, absolute paths, keys, or personal information.
- Config and logs stay on your machine under `%APPDATA%\MiaoQuOCR\`.

## Licensing and model notice

- **Application code**: Apache-2.0, see [LICENSE](LICENSE).
- **Indra OCR code**: Apache-2.0, from [datalab-to/indra](https://github.com/datalab-to/indra). This repository modifies `indra_ocr/pipeline.py` to expose token x positions for column layout; see [NOTICE](NOTICE).
- **OCR model weights**: from [datalab-to/indra-ocr](https://huggingface.co/datalab-to/indra-ocr), under a modified **OpenRAIL-M** license. The weights are not included in the source archive but are bundled in the release installer/portable builds. Full text: [LICENSE-INDRA-MODELS.txt](LICENSE-INDRA-MODELS.txt).
  - Per upstream: the weights are free for research, personal use, and startups under $20M in funding/revenue; they may not be used competitively with the Datalab API. For commercial licensing, see [datalab.to/pricing](https://www.datalab.to/pricing).
  - Read the full OpenRAIL-M terms and use restrictions before using or redistributing the weights. The installer includes a license page with this notice.
- Other dependencies: see [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

## Known limitations

- OCR accuracy depends on screenshot quality; handwriting, low-resolution text, and complex merged table cells can still be wrong.
- Scrolling capture only supports downward scrolling; repeating stripes, changing sticky headers or very small overlaps may misalign.
- One-click redaction does not detect personal names; auto-detected faces/numbers may mask an entire line or box. Review before sharing.
- Translation needs a LibreTranslate-compatible service; the app stays offline by default.
- Windows 10/11 64-bit only.
- The single-file build extracts on every launch and starts slower.
- The default `F4` hotkey may conflict with other software.
- Executables are unsigned; SmartScreen/antivirus may warn.

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

