# 秒取 OCR v1.2.9

置顶后原地二次编辑，编辑结果可整体移动与等比缩放；标注调整、双击复制与长截图继续改进。

## 本次更新

- **置顶窗口增强**：置顶截图可拖动位置、拖边/角等比缩放；悬停按钮与右键菜单全部改为图标（二次编辑、重新截图、新建截图、取消置顶），去掉窗口黑边。
- **原地二次编辑**：点击铅笔进入编辑时不再重新截图、不再黑屏，直接在置顶窗口当前移动/缩放后的位置和尺寸编辑上一次置顶的截图内容。
- **移动与缩放编辑结果**：在选区内拖动可整体移动编辑后的图像，拖动 8 个手柄可等比缩放；底图与所有标注（矩形、横线、箭头、文字、画笔、马赛克）同步移动/缩放，旧位置不残留画面；重新置顶后保持新位置和尺寸。
- **重新截图 / 新建截图**：二次编辑时可回到最初冻结的原始截图画面；也可按变化后的当前界面重新截屏。
- **标注可自由调整**：矩形/马赛克四角缩放与内部移动、横线与箭头端点拖动及整体移动、文字内部移动与四角按比例缩放、画笔/马赛克内部移动；新建标注后立即显示蓝色虚线手柄，长图预览同样支持。
- **交互优化**：编辑后双击选区可直接复制成品到剪贴板；文字与绘图工具单次生效，画完后在空白处拖动会移动图像/选区，不会继续画框；画笔与马赛克误点不落笔。
- **长截图继续改进**：处理快速跳帧、平滑/亚像素滚动、页面动画区域和固定顶栏/输入栏，实时预览与最终拼接同步，减少重复、错位与重影。

## 已知限制

- 页面在截图过程中**自己往回滚动**（如 AI 回答边生成边自动跟底）、或单次滚动超过画面高度 88% 的快速滚动，对应帧会被跳过，长图可能留下空隙。
- 半透明或含动画的固定区域仍可能识别不到。

## 下载文件

| 文件 | 说明 |
|---|---|
| `MiaoQuOCR-1.2.9-Setup.exe` | 安装包（推荐）：按用户安装，开始菜单/桌面快捷方式，可选开机启动 |
| `MiaoQuOCR-1.2.9-portable.exe` | 单文件便携版：复制一个 exe 即可离线运行；启动时先解压，稍慢 |
| `MiaoQuOCR-1.2.9-win64.zip` | 免安装文件夹版：解压后双击 `MiaoQuOCR.exe`，启动最快 |
| `MiaoQuOCR-1.2.9-source.zip` | 源码包（不含模型权重） |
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

# MiaoQu OCR v1.2.9 (English)

In-place re-editing of pinned screenshots with move/scale of the edited result, plus annotation editing, double-click copy and long-capture improvements.

## What's new

- **Pinned window upgrades**: move the pinned screenshot and resize it proportionally from any edge/corner; hover buttons and context menu are icon-only (re-edit, reopen original, new capture, close) with no black border.
- **In-place re-edit**: clicking the pencil edits the pinned screenshot at its current moved/resized position and size — no new capture and no black backdrop.
- **Move and scale the edited result**: drag inside the selection to move the edited image, or use the 8 handles to scale it proportionally. The base image and all annotations (rectangles, lines, arrows, text, pen, mosaic) transform together, with no ghost left behind; re-pinning keeps the new position and size.
- **Reopen original / new capture**: return to the original frozen screenshot, or capture the current screen again.
- **Editable annotations**: corner-resize and move rectangles/mosaics, drag line/arrow endpoints or move them, move and proportionally scale text, and move pen/mosaic strokes; new annotations immediately show blue dashed handles, including in the long-image preview.
- **Interaction fixes**: double-click the selection to copy the finished result; drawing tools are one-shot so dragging a blank area moves the image/selection instead of drawing another shape; stray pen/mosaic clicks leave no mark.
- **Long-capture improvements**: better handling of fast frame jumps, smooth/fractional scrolling, animated page regions and fixed headers/input bars, with live preview matching the final stitch and fewer duplicates, misalignments and ghosting.

## Known limitations

- If the page scrolls itself backwards during capture (an AI answer auto-following the bottom) or a single scroll exceeds 88 % of the frame height, that frame is skipped and the long image may have a gap.
- Translucent or animated fixed bars may still be missed.

## Downloads

| File | Description |
|---|---|
| `MiaoQuOCR-1.2.9-Setup.exe` | Installer (recommended), per-user, shortcuts, optional autostart |
| `MiaoQuOCR-1.2.9-portable.exe` | Single-file portable exe; slower start |
| `MiaoQuOCR-1.2.9-win64.zip` | Portable folder; unzip and run `MiaoQuOCR.exe` |
| `MiaoQuOCR-1.2.9-source.zip` | Source archive (models not included) |
| `SHA256SUMS.txt` | SHA-256 checksums |

## Requirements

Windows 10/11 64-bit. No Python, GPU, or network required for screenshots/OCR. Translation is optional and off by default.

## Privacy

OCR is fully local; screenshots and text are never uploaded. No telemetry. Text is sent to a translation service only when configured and requested.

## Licensing

- Application and Indra OCR code: Apache-2.0; see `NOTICE`.
- OCR model weights: from https://huggingface.co/datalab-to/indra-ocr, modified **OpenRAIL-M**; not in the source archive, bundled in release binaries. Full text: `LICENSE-INDRA-MODELS.txt`. Free for research, personal use and startups under $20M funding/revenue; may not compete with the Datalab API. Commercial licensing: https://datalab.to/pricing. Not affiliated with Datalab.
