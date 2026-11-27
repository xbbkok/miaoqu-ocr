# 秒取 OCR v1.0.0

天若 OCR 风格的 Windows 截图识字工具，本地离线运行，尽量保留原图的行列排版。

## 本次发布内容

- 截图取字：托盘常驻，双击图标或按 `F4`（可改）框选屏幕区域。
- 本地离线 OCR：内置 Indra OCR 模型，ONNX Runtime CPU 推理，无需 GPU、无需联网。
- 保留排版：同一视觉行合并；表格/文件列表按原图列位置对齐；表格结果使用等宽字体展示。
- 结果窗：**复制截图**、**复制文本**、重新截图、关闭。
- 两种模式：**识别文字（OCR）** / **仅截图（框选后直接复制图片）**。
- 单实例：程序已运行时再次双击 exe 会唤起截图。
- 中英双语文档，中文优先。

## 下载文件

| 文件 | 说明 |
|---|---|
| `MiaoQuOCR-1.0.0-Setup.exe` | 安装包（推荐）：按用户安装，开始菜单/桌面快捷方式，可选开机启动 |
| `MiaoQuOCR-1.0.0-portable.exe` | 单文件便携版：复制这一个 exe 即可离线运行；启动时先解压，稍慢 |
| `MiaoQuOCR-1.0.0-win64.zip` | 免安装文件夹版：解压后双击 `MiaoQuOCR.exe`，启动最快 |
| `MiaoQuOCR-1.0.0-source.zip` | 源码包（不含模型权重） |
| `SHA256SUMS.txt` | 发布文件校验值 |

## 安装 / 使用

1. 运行安装包，选择安装位置（默认当前用户目录，无需管理员权限）。
2. 安装完成后启动“秒取 OCR”；程序常驻托盘。
3. 双击托盘图标或按 `F4`，拖动框选区域。
4. OCR 模式下结果窗显示文本，并可按设置自动复制；仅截图模式下框选后直接复制图片。
5. 托盘右键 → 设置：修改快捷键、切换 OCR / 仅截图、开关自动复制文本。

配置文件：`%APPDATA%\MiaoQuOCR\config.json`
日志：`%APPDATA%\MiaoQuOCR\app.log`

## 系统要求

- Windows 10 / 11 64 位
- 安装包为当前用户安装，不需要管理员权限
- 不需要 Python、不需要 GPU、不需要网络

## 隐私

识别完全在本机完成，不上传截图或文字；没有账号、遥测或联网请求。模型随安装包/便携版一起分发。

## 许可与模型声明

- 应用代码：Apache-2.0。
- Indra OCR 代码：Apache-2.0，来自 [datalab-to/indra](https://github.com/datalab-to/indra)；本仓库修改了 `indra_ocr/pipeline.py` 以保留字符级横坐标、重建列排版。详见仓库 `NOTICE`。
- OCR 模型权重：来自 [datalab-to/indra-ocr](https://huggingface.co/datalab-to/indra-ocr)，采用修改版 **OpenRAIL-M** 许可，带有使用限制。权重不包含在源码包中，但包含在本发布安装包/便携版中。
  - 完整文本见仓库 `LICENSE-INDRA-MODELS.txt` 与上述 Hugging Face 页面。
  - 上游说明：权重对研究、个人使用以及融资/营收低于 2000 万美元的初创公司免费；不得用于与 Datalab API 竞争的场景；商业授权见 [datalab.to/pricing](https://www.datalab.to/pricing)。
  - 安装包内也包含许可页和许可文件。使用或再分发前请完整阅读并遵守 OpenRAIL-M。
- 本项目与 Datalab 无关联，也未获得其背书。

## 已知限制

- OCR 准确率受截图质量影响；手写、低分辨率、复杂合并单元格仍可能出错。排版已尽量对齐，但个别字符可能识别错误。
- 仅支持 Windows 10/11 64 位。
- 单文件版每次启动都要解压，启动较慢；追求速度请用安装包或 zip。
- 默认全局快捷键 `F4` 可能与其他软件冲突，可在设置中修改。
- exe 未签名，SmartScreen/杀软可能提示。

## 校验

下载后可用 `SHA256SUMS.txt` 校验文件完整性：

```powershell
Get-FileHash .\MiaoQuOCR-1.0.0-Setup.exe -Algorithm SHA256
```

---

# MiaoQu OCR v1.0.0 (English)

A Tianruo-OCR-style screenshot OCR tool for Windows. Fully local, with the
image's row/column layout preserved as far as possible.

## What's in this release

- Tray app: double-click the icon or press `F4` (configurable) and drag a region.
- Local OCR: bundled Indra OCR models on ONNX Runtime CPU; no GPU or network.
- Layout preserved: one line per visual row; table/file-list columns are rebuilt
  from their original x positions and shown in a monospace font.
- Result window: **Copy screenshot**, **Copy text**, capture again, close.
- Two modes: **OCR** / **Screenshot only** (copies the image directly).
- Single instance: double-clicking the exe again wakes the running instance.
- Bilingual documentation, Chinese first.

## Downloads

| File | Description |
|---|---|
| `MiaoQuOCR-1.0.0-Setup.exe` | Installer (recommended), per-user, shortcuts, optional autostart |
| `MiaoQuOCR-1.0.0-portable.exe` | Single-file portable exe; slower start because it extracts each time |
| `MiaoQuOCR-1.0.0-win64.zip` | Portable folder; unzip and run `MiaoQuOCR.exe` |
| `MiaoQuOCR-1.0.0-source.zip` | Source archive (model weights not included) |
| `SHA256SUMS.txt` | SHA-256 checksums |

## Install / use

1. Run the installer (per-user, no admin rights needed).
2. Launch MiaoQu OCR; it stays in the system tray.
3. Double-click the tray icon or press `F4`, then drag a region.
4. OCR mode shows the result window; screenshot-only mode copies the image.
5. Tray menu → Settings: hotkey, OCR / screenshot-only mode, auto-copy text.

Config: `%APPDATA%\MiaoQuOCR\config.json` — Log: `%APPDATA%\MiaoQuOCR\app.log`

## Requirements

Windows 10/11 64-bit. No Python, GPU, or network required.

## Privacy

Recognition is fully local; screenshots and text never leave the machine. No
accounts, telemetry, or network requests. Models are bundled with the binaries.

## Licensing and model notice

- Application code: Apache-2.0.
- Indra OCR code: Apache-2.0, from https://github.com/datalab-to/indra. This
  repository patches `indra_ocr/pipeline.py` to expose token x positions for
  column layout; see `NOTICE`.
- OCR model weights: from https://huggingface.co/datalab-to/indra-ocr under a
  modified **OpenRAIL-M** license with use restrictions. The weights are not in
  the source archive but are bundled in the release installer/portable builds.
  Read the full terms in `LICENSE-INDRA-MODELS.txt` or on Hugging Face.
  - Per upstream: free for research, personal use, and startups under $20M in
    funding/revenue; may not be used competitively with the Datalab API.
    Commercial licensing: https://www.datalab.to/pricing
  - The installer includes a license page and the license files.
- This project is not affiliated with or endorsed by Datalab.

## Known limitations

- OCR accuracy depends on screenshot quality; handwriting, low-resolution text,
  and complex merged table cells may still be wrong.
- Windows 10/11 64-bit only.
- The single-file build extracts on every launch and starts slower.
- The default `F4` hotkey may conflict with other software.
- Executables are unsigned; SmartScreen/antivirus may warn.

## Verify

Use `SHA256SUMS.txt` to verify the downloads:

```powershell
Get-FileHash .\MiaoQuOCR-1.0.0-Setup.exe -Algorithm SHA256
```
