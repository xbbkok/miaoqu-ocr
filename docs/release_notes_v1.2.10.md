# 秒取 OCR v1.2.10

右键拖动整体移动、矩形打码与可选马赛克样式，并修复移动截图时标注不跟随的问题。

## 本次更新

- **整体移动统一改为右键拖动**：普通截图编辑、置顶后的悬浮窗、置顶后的二次编辑都支持按住**鼠标右键**拖动来整体移动截图；左键在空白处或置顶图片内部拖动不再移动（置顶窗左键拖动边缘/角仍可等比缩放）。
- **标注随截图移动**：移动截图/选区时，矩形、文字、横线、箭头、画笔、马赛克等标注同步平移，保持相对位置；撤销/重做历史同步更新。修复普通截图编辑中移动截图时已画标注不跟随的问题。
- **新增矩形打码工具**：工具栏新增带框线的打码按钮，拖动即可拉出矩形区域进行打码，与马赛克画笔并存；长图预览同样可用。
- **马赛克样式可选**：选中马赛克画笔或矩形打码后，可在工具栏选择样式：**模糊**（柔和磨砂）、**马赛克**（均匀方块像素）、**纯色**（不透明色块，未手动选色时默认黑色，也可用色板选择其他颜色）。
- 样式与颜色会随标注保存，在撤销/重做、置顶二次编辑和缩放后保持不变；一键打码同样使用当前样式。

## 已知限制

- 页面在截图过程中**自己往回滚动**（如 AI 回答边生成边自动跟底）、或单次滚动超过画面高度 88% 的快速滚动，对应帧会被跳过，长图可能留下空隙。
- 半透明或含动画的固定区域仍可能识别不到。

## 下载文件

| 文件 | 说明 |
|---|---|
| `MiaoQuOCR-1.2.10-Setup.exe` | 安装包（推荐）：按用户安装，开始菜单/桌面快捷方式，可选开机启动 |
| `MiaoQuOCR-1.2.10-portable.exe` | 单文件便携版：复制一个 exe 即可离线运行；启动时先解压，稍慢 |
| `MiaoQuOCR-1.2.10-win64.zip` | 免安装文件夹版：解压后双击 `MiaoQuOCR.exe`，启动最快 |
| `MiaoQuOCR-1.2.10-source.zip` | 源码包（不含模型权重） |
| `SHA256SUMS.txt` | 发布文件校验值 |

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
  - 上游说明：研究、个人使用以及融资/营收低于 2000 万美元的初创公司免费；不得用于与 Datalab API 竞争的场景；商业授权见 [datalab.to/pricing](https://datalab.to/pricing)。
  - 本项目与 Datalab 无关联，也未获得其背书。

---

# MiaoQu OCR v1.2.10 (English)

Right-drag moving, rectangular redaction and selectable mosaic styles, plus a fix for annotations not following the screenshot when moved.

## What's new

- **Right-drag overall move everywhere**: normal screenshot editing, the pinned floating window and in-place re-editing all move the whole screenshot by holding the **right mouse button** and dragging. Left-dragging a blank area or the interior of a pinned window no longer moves it (left-dragging a pinned window's edge/corner still resizes proportionally).
- **Annotations follow the screenshot**: moving the screenshot/selection translates rectangles, text, lines, arrows, pen and mosaic annotations together, keeping their relative positions. Undo/redo history is translated too. Fixed annotations not following the screenshot when moving the selection in normal screenshot editing.
- **New rectangular redaction tool**: a new toolbar button lets you drag a box to redact a rectangular area, alongside the mosaic brush; also works in the long-image preview.
- **Selectable mosaic styles**: with the mosaic brush or rectangular redaction selected, choose **Blur** (soft frosted blur), **Pixel** (even square blocks) or **Solid** (opaque fill, black by default unless another palette color is chosen).
- Styles and colors are preserved through undo/redo, pinned re-editing and scaling; one-click redaction uses the current style too.

## Known limitations

- If the page scrolls itself backwards during capture (an AI answer auto-following the bottom) or a single scroll exceeds 88 % of the frame height, that frame is skipped and the long image may have a gap.
- Translucent or animated fixed bars may still be missed.

## Downloads

| File | Description |
|---|---|
| `MiaoQuOCR-1.2.10-Setup.exe` | Installer (recommended), per-user, shortcuts, optional autostart |
| `MiaoQuOCR-1.2.10-portable.exe` | Single-file portable exe; slower start |
| `MiaoQuOCR-1.2.10-win64.zip` | Portable folder; unzip and run `MiaoQuOCR.exe` |
| `MiaoQuOCR-1.2.10-source.zip` | Source archive (models not included) |
| `SHA256SUMS.txt` | SHA-256 checksums |

## Requirements

Windows 10/11 64-bit. No Python, GPU, or network required for screenshots/OCR. Translation is optional and off by default.

## Privacy

OCR is fully local; screenshots and text are never uploaded. No telemetry. Text is sent to a translation service only when configured and requested.

## Licensing

- Application and Indra OCR code: Apache-2.0; see `NOTICE`.
- OCR model weights: from https://huggingface.co/datalab-to/indra-ocr, modified **OpenRAIL-M**; not in the source archive, bundled in release binaries. Full text: `LICENSE-INDRA-MODELS.txt`. Free for research, personal use and startups under $20M funding/revenue; may not compete with the Datalab API. Commercial licensing: https://datalab.to/pricing. Not affiliated with Datalab.
