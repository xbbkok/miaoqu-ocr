# 秒取 OCR v1.2.8

用滚轮格数做“先验”，减少周期性内容（表格、列表、聊天行）错开一整行的问题。

## 本次更新

- **记录滚轮格数**：滚动截图时，统计每帧之间滚了多少格，并在线标定“每格实际滚动多少像素”。这个值会写在日志里（`px_per_notch`）。
- **同分候选用预期位移裁决**：遇到表格、列表、重复聊天行这类内容，一个位移和它错开一整行时得分可能完全一样。此时优先选择接近预期位移的那个，减少整行重复/漏行。
- **仍然以图像测量为准**：滚轮格数不直接换算成像素——平滑滚动动画、页面缩放、不同程序每格滚动的像素数都不同；标定值只用于“同分时怎么选”，不会覆盖明确的匹配结果。
- 日志每帧新增 `notches`（格数）、`predicted`（预期位移）、`px_per_notch`（标定值），方便反馈问题时定位。

## 已知限制

- 页面在截图过程中**自己往回滚动**（如 AI 回答边生成边自动跟底）、或单次滚动超过画面高度 88% 的快速滚动，对应的帧会被跳过，长图可能留下空隙。
- 半透明或含动画的固定区域仍可能识别不到。

## 下载文件

| 文件 | 说明 |
|---|---|
| `MiaoQuOCR-1.2.8-Setup.exe` | 安装包（推荐）：按用户安装，开始菜单/桌面快捷方式，可选开机启动 |
| `MiaoQuOCR-1.2.8-portable.exe` | 单文件便携版：复制一个 exe 即可离线运行；启动时先解压，稍慢 |
| `MiaoQuOCR-1.2.8-win64.zip` | 免安装文件夹版：解压后双击 `MiaoQuOCR.exe`，启动最快 |
| `MiaoQuOCR-1.2.8-source.zip` | 源码包（不含模型权重） |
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

# MiaoQu OCR v1.2.8 (English)

Uses wheel notches as a hint to stop repetitive content (tables, lists, chat rows) from slipping by a whole row.

## What's new

- **Wheel notches are recorded**: the app counts how many notches happened between frames and learns the actual pixels per notch online. The value is logged as `px_per_notch`.
- **Ties are broken by the expected shift**: on repetitive content a shift and its one-row neighbour can score exactly the same. The candidate close to the expected shift wins, avoiding a duplicated or missing whole row.
- **Pixels are still measured from the images**: notches are not converted to pixels directly — smooth-scroll animation, page zoom and per-app notch sizes all differ. The learned value only decides between equally good matches and never overrides a clear one.
- Each frame now logs `notches`, `predicted` and `px_per_notch` for easier diagnosis.

## Known limitations

- If the page scrolls itself backwards during capture (an AI answer auto-following the bottom) or a single scroll exceeds 88 % of the frame height, that frame is skipped and the long image may have a gap.
- Translucent or animated fixed bars may still be missed.

## Downloads

| File | Description |
|---|---|
| `MiaoQuOCR-1.2.8-Setup.exe` | Installer (recommended), per-user, shortcuts, optional autostart |
| `MiaoQuOCR-1.2.8-portable.exe` | Single-file portable exe; slower start |
| `MiaoQuOCR-1.2.8-win64.zip` | Portable folder; unzip and run `MiaoQuOCR.exe` |
| `MiaoQuOCR-1.2.8-source.zip` | Source archive (models not included) |
| `SHA256SUMS.txt` | SHA-256 checksums |

## Requirements

Windows 10/11 64-bit. No Python, GPU, or network required for screenshots/OCR. Translation is optional and off by default.

## Privacy

OCR is fully local; screenshots and text are never uploaded. No telemetry. Text is sent to a translation service only when configured and requested.

## Licensing

- Application and Indra OCR code: Apache-2.0; see `NOTICE`.
- OCR model weights: from https://huggingface.co/datalab-to/indra-ocr, modified **OpenRAIL-M**; not in the source archive, bundled in release binaries. Full text: `LICENSE-INDRA-MODELS.txt`. Free for research, personal use and startups under $20M funding/revenue; may not compete with the Datalab API. Commercial licensing: https://datalab.to/pricing. Not affiliated with Datalab.
