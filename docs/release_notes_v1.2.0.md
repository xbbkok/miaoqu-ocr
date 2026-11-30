# 秒取 OCR v1.2.0

默认采用微信式截图交互：框选后工具条贴着选区，可移动/缩放选区并直接标注；保留本地离线 OCR、长截图、一键打码和可选翻译。

## 本次新增

- **微信式截图**：框选松开后留在同一遮罩内，深色图标工具条贴在选区旁。
- **选区调整**：拖动内部移动，8 个手柄缩放；左上角显示尺寸，鼠标位置显示坐标和色值。
- **标注工具**：矩形、横线、箭头、画笔、马赛克笔刷、文字；颜色、粗细、撤销/重做。
- **微信式快捷键**：`Enter` / `Ctrl+C` 复制并退出，`Esc` 逐级退出，`Ctrl+S` 保存，`Ctrl+Z/Y` 撤销重做，右键取消绘制。
- **滚动截图**：选区内部实时显示目标页面滚动画面；在选区内滚动滚轮，完成/取消提示条或 `F8`/`F9` 控制。
- **长图预览**：按工作区显示，可用滚轮查看，可复制、保存或置顶。
- **一键打码**：手机号、身份证、银行卡、邮箱、人脸自动马赛克；姓名可手动补框。
- **提取文字与翻译**：浮层显示 OCR 文本，可复制或翻译到中/英/日/韩。
- **置顶窗口**：右上角 `×` 关闭；右键和 `Esc` 也可关闭。
- 结果窗“标注编辑”复用同一套微信式遮罩。
- 设置中仍可切换“截图后直接 OCR”和“仅截图复制”。

## 下载文件

| 文件 | 说明 |
|---|---|
| `MiaoQuOCR-1.2.0-Setup.exe` | 安装包（推荐）：按用户安装，开始菜单/桌面快捷方式，可选开机启动 |
| `MiaoQuOCR-1.2.0-portable.exe` | 单文件便携版：复制一个 exe 即可离线运行；启动时先解压，稍慢 |
| `MiaoQuOCR-1.2.0-win64.zip` | 免安装文件夹版：解压后双击 `MiaoQuOCR.exe`，启动最快 |
| `MiaoQuOCR-1.2.0-source.zip` | 源码包（不含模型权重） |
| `SHA256SUMS.txt` | 发布文件校验值 |

## 使用

1. 启动后程序常驻托盘；双击图标或按 `F4`（可改）框选。
2. 松开鼠标后默认进入微信式工具条；`Enter` 复制并退出，`Esc` 退出。
3. 选区可拖动移动、8 向缩放；点击工具后在选区内拖动；再次点击当前工具可取消选中。
4. 滚动截图：点击工具条“滚动截图”，在选区内向下滚动滚轮，点“完成”或按 `F8`；长图预览可用滚轮查看。
5. 一键打码、提取文字、翻译均可从工具条进入；翻译默认关闭，需要配置 LibreTranslate 兼容服务。
6. 置顶后在桌面浮窗右上角点 `×` 关闭。

配置文件：`%APPDATA%\MiaoQuOCR\config.json`
日志：`%APPDATA%\MiaoQuOCR\app.log`

## 系统要求

- Windows 10 / 11 64 位
- 安装包为当前用户安装，不需要管理员权限
- 不需要 Python、不需要 GPU；OCR 与截图完全离线
- 翻译为可选联网功能，默认关闭

## 隐私

OCR 完全在本机完成；截图和文字不上传。默认无网络请求、无遥测。只有主动配置并点击翻译时，文字才会发送到所配置的翻译服务。

## 许可与模型声明

- 应用代码与 Indra OCR 代码：Apache-2.0；本仓库修改了 `indra_ocr/pipeline.py`，详见 `NOTICE`。
- OCR 模型权重：来自 [datalab-to/indra-ocr](https://huggingface.co/datalab-to/indra-ocr)，修改版 **OpenRAIL-M**；权重不包含在源码包中，但包含在本发布安装包/便携版中。
  - 完整许可：`LICENSE-INDRA-MODELS.txt`。
  - 上游说明：研究、个人使用以及融资/营收低于 2000 万美元的初创公司免费；不得用于与 Datalab API 竞争的场景；商业授权见 [datalab.to/pricing](https://www.datalab.to/pricing)。
  - 本项目与 Datalab 无关联，也未获得其背书。

## 已知限制

- OCR 准确率受截图质量影响；手写、低分辨率、复杂表格仍可能出错。
- 长截图只支持向下滚动；重复条纹、吸顶区域变化或重叠过小可能拼接错位。
- 一键打码不自动识别人名；自动打码可能整行遮挡，请检查后再分享。
- 翻译需要自备 LibreTranslate 兼容服务，默认不启用。
- 单文件版每次启动解压，启动较慢；exe 未签名，SmartScreen 可能提示。

## 校验

```powershell
Get-FileHash .\MiaoQuOCR-1.2.0-Setup.exe -Algorithm SHA256
```

---

# MiaoQu OCR v1.2.0 (English)

The default flow is now WeChat-style: the toolbar sticks to the selection, which can be moved, resized and annotated in place. Local offline OCR, scrolling capture, one-click redaction and optional translation are kept.

## What's new

- **WeChat-style capture**: stay in the overlay after selection; a dark icon toolbar appears next to it.
- **Selection editing**: drag inside to move; eight handles resize; size at the top-left and coordinates/colour under the cursor.
- **Tools**: rectangle, horizontal line, arrow, pen, mosaic brush, text; colour, width, undo/redo.
- **Shortcuts**: `Enter` / `Ctrl+C` copy and exit, `Esc` exits step by step, `Ctrl+S` save, `Ctrl+Z/Y` undo/redo, right-click cancels.
- **Scrolling capture**: the selection updates live while scrolling; scroll inside it, then use the hint buttons or `F8`/`F9`.
- **Long-image preview**: scaled to the work area, wheel-scrollable, copy/save/pin.
- **One-click redaction**: phones, IDs, bank cards, emails and faces; names can be masked manually.
- **Text extraction and translation** to Chinese/English/Japanese/Korean (off by default).
- **Pinned windows** have a top-right `×`; right-click and `Esc` also close.
- The OCR result window's “Edit annotations” reopens the same overlay.
- Settings still offer “OCR immediately” and “Screenshot only”.

## Downloads

| File | Description |
|---|---|
| `MiaoQuOCR-1.2.0-Setup.exe` | Installer (recommended), per-user, shortcuts, optional autostart |
| `MiaoQuOCR-1.2.0-portable.exe` | Single-file portable exe; slower start |
| `MiaoQuOCR-1.2.0-win64.zip` | Portable folder; unzip and run `MiaoQuOCR.exe` |
| `MiaoQuOCR-1.2.0-source.zip` | Source archive (models not included) |
| `SHA256SUMS.txt` | SHA-256 checksums |

## Requirements

Windows 10/11 64-bit. No Python, GPU, or network required for screenshots/OCR. Translation is optional and off by default.

## Privacy

OCR is fully local; screenshots and text are never uploaded. No telemetry. Text is sent to a translation service only when configured and requested.

## Licensing

- Application and Indra OCR code: Apache-2.0; see `NOTICE`.
- OCR model weights: from https://huggingface.co/datalab-to/indra-ocr, modified **OpenRAIL-M**; not in the source archive, bundled in release binaries. Full text: `LICENSE-INDRA-MODELS.txt`. Free for research, personal use and startups under $20M funding/revenue; may not compete with the Datalab API. Commercial licensing: https://www.datalab.to/pricing. Not affiliated with Datalab.

## Known limitations

- OCR accuracy depends on image quality; handwriting, low resolution and complex tables may still be wrong.
- Scrolling capture only supports downward scrolling; repeated stripes or sticky headers may misalign.
- One-click redaction does not detect names; review the result before sharing.
- Translation requires a LibreTranslate-compatible service and is off by default.
- The single-file build extracts on each launch; executables are unsigned.
