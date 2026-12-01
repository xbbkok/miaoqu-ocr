# 秒取 OCR v1.2.1

修复滚动截图的核心问题：完成后找不到确认按钮，也看不到拼接结果。

## 本次修复

- **确认按钮可见可点**：修复“完成/取消”提示条被全屏遮罩盖住的问题；现在提示条始终浮在遮罩和目标窗口之上。
- **实时拼接预览**：滚动时右侧新增“实时拼接预览”面板，同步显示已拼接的长图、帧数和像素尺寸。
- **更顺手的确认方式**：提示条提供“完成 (Enter)”和“取消 (Esc)”，同时保留 `F8` 完成、`F9` 取消。
- **置顶目标也不遮挡**：提示条和预览面板会周期性置顶，即使被截取的应用本身是置顶窗口也能操作。
- 点击“完成”后正常进入长图预览，可复制、保存或置顶。

## 下载文件

| 文件 | 说明 |
|---|---|
| `MiaoQuOCR-1.2.1-Setup.exe` | 安装包（推荐）：按用户安装，开始菜单/桌面快捷方式，可选开机启动 |
| `MiaoQuOCR-1.2.1-portable.exe` | 单文件便携版：复制一个 exe 即可离线运行；启动时先解压，稍慢 |
| `MiaoQuOCR-1.2.1-win64.zip` | 免安装文件夹版：解压后双击 `MiaoQuOCR.exe`，启动最快 |
| `MiaoQuOCR-1.2.1-source.zip` | 源码包（不含模型权重） |
| `SHA256SUMS.txt` | 发布文件校验值 |

## 滚动截图用法

1. 框选要截取的区域，点击工具条中的“滚动截图”。
2. 在选区内部滚动鼠标滚轮；选区显示实时画面，右侧面板显示实时拼接结果。
3. 点击“完成 (Enter)”或按 `F8` 生成完整长图；`Esc` 或 `F9` 取消。
4. 长图预览支持滚轮查看，可复制、保存或置顶。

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

# MiaoQu OCR v1.2.1 (English)

Fixes the scrolling-capture problems: no visible confirm button after finishing, and no stitched preview.

## Fixes

- **Confirm bar is visible and clickable**: the “完成/取消” bar is no longer hidden behind the full-screen overlay; it stays above both the overlay and the target window.
- **Live stitched preview**: a “实时拼接预览” panel next to the selection shows the growing long image, frame count and pixel size while scrolling.
- **Easier confirmation**: “完成 (Enter)” and “取消 (Esc)” buttons, plus global `Enter`/`Esc` and `F8`/`F9`.
- **Works with always-on-top targets**: the hint bar and preview panel are periodically raised above other windows.
- Clicking “完成” now reliably opens the long-image preview for copy, save or pin.

## Downloads

| File | Description |
|---|---|
| `MiaoQuOCR-1.2.1-Setup.exe` | Installer (recommended), per-user, shortcuts, optional autostart |
| `MiaoQuOCR-1.2.1-portable.exe` | Single-file portable exe; slower start |
| `MiaoQuOCR-1.2.1-win64.zip` | Portable folder; unzip and run `MiaoQuOCR.exe` |
| `MiaoQuOCR-1.2.1-source.zip` | Source archive (models not included) |
| `SHA256SUMS.txt` | SHA-256 checksums |

## Requirements

Windows 10/11 64-bit. No Python, GPU, or network required for screenshots/OCR. Translation is optional and off by default.

## Privacy

OCR is fully local; screenshots and text are never uploaded. No telemetry. Text is sent to a translation service only when configured and requested.

## Licensing

- Application and Indra OCR code: Apache-2.0; see `NOTICE`.
- OCR model weights: from https://huggingface.co/datalab-to/indra-ocr, modified **OpenRAIL-M**; not in the source archive, bundled in release binaries. Full text: `LICENSE-INDRA-MODELS.txt`. Free for research, personal use and startups under $20M funding/revenue; may not compete with the Datalab API. Commercial licensing: https://datalab.to/pricing. Not affiliated with Datalab.
