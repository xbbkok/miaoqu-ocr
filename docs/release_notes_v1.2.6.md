# 秒取 OCR v1.2.6

修复长图里整段内容被复制一遍的问题，并参考 ShareX 等工具的做法加固滚动截图。

## 本次修复

- **不再整帧追加**：两帧对不上时（页面自己滚动、聊天/AI 流式输出自动滚到底、快速滚动），旧逻辑会把整帧接上去，导致整段对话重复。现在直接跳过该帧，长图不会再出现整段复制。
- **只比对画面上部 88%**：聊天和 AI 回答正在流式改写底部文字，底部实时变化不再干扰对齐。
- **去掉整个重叠区的渐变融合**：改为清晰接缝，避免把重复内容"糊"得看不出来，也消除重影。
- **固定区域更稳**：标题栏、吸顶标签、输入栏的识别阈值放宽、投票门槛降低，更容易被整体剔除。
- 日志新增 `frames/skipped/height`，便于排查。

## 参考实现

主流工具的做法（ShareX 开源实现公开可查）：

- 自动发送滚轮/按键滚动，每次间隔 300ms，等页面动画结束再截图；
- 每帧只搜索与已拼结果的**重叠行**，只追加新行；
- 提供 `AutoIgnoreBottomEdge`，专门处理底部固定 UI；
- 选区高亮用透明穿透 + 透明色抠洞，不把遮罩内容截进画面。

秒取对应做了：固定区域剔除、只追加新行、跳过无法对齐的帧、流式区域保护。

## 已知限制

- 若页面在截图过程中**自身往回滚动**（例如 AI 回答还在生成并自动跟随底部），跳过的帧会丢失对应内容，长图会出现空隙；建议等内容生成完毕再滚动截图。
- 固定区域识别基于多帧一致性的自动判断，极端情况下（固定区域半透明、含动画）可能识别不到。

## 下载文件

| 文件 | 说明 |
|---|---|
| `MiaoQuOCR-1.2.6-Setup.exe` | 安装包（推荐）：按用户安装，开始菜单/桌面快捷方式，可选开机启动 |
| `MiaoQuOCR-1.2.6-portable.exe` | 单文件便携版：复制一个 exe 即可离线运行；启动时先解压，稍慢 |
| `MiaoQuOCR-1.2.6-win64.zip` | 免安装文件夹版：解压后双击 `MiaoQuOCR.exe`，启动最快 |
| `MiaoQuOCR-1.2.6-source.zip` | 源码包（不含模型权重） |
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

# MiaoQu OCR v1.2.6 (English)

Fixes whole blocks being duplicated in long images, hardening scrolling capture with ideas from ShareX and similar tools.

## Fixes

- **No more whole-frame appends**: when two frames cannot be aligned (the page scrolls itself, a chat/AI answer auto-follows the bottom, or a fast flick), the old logic appended the entire frame and duplicated a whole block. Such frames are now skipped.
- **Only the top 88% of each frame is compared**, so streaming text at the bottom cannot bias alignment.
- **Removed the blanket overlap crossfade**: a hard seam avoids hiding duplicated content behind a blur and removes ghosting.
- **More reliable fixed-UI removal**: looser thresholds and a lower vote requirement for title bars, sticky labels and input bars.
- The log records `frames/skipped/height` per stitch.

## Known limitations

- If the page scrolls itself backwards during capture (e.g. an AI answer still streaming and following the bottom), skipped frames leave gaps; wait for the answer to finish before capturing.
- Fixed-UI detection relies on multi-frame consistency and may miss translucent or animated fixed bars.

## Downloads

| File | Description |
|---|---|
| `MiaoQuOCR-1.2.6-Setup.exe` | Installer (recommended), per-user, shortcuts, optional autostart |
| `MiaoQuOCR-1.2.6-portable.exe` | Single-file portable exe; slower start |
| `MiaoQuOCR-1.2.6-win64.zip` | Portable folder; unzip and run `MiaoQuOCR.exe` |
| `MiaoQuOCR-1.2.6-source.zip` | Source archive (models not included) |
| `SHA256SUMS.txt` | SHA-256 checksums |

## Requirements

Windows 10/11 64-bit. No Python, GPU, or network required for screenshots/OCR. Translation is optional and off by default.

## Privacy

OCR is fully local; screenshots and text are never uploaded. No telemetry. Text is sent to a translation service only when configured and requested.

## Licensing

- Application and Indra OCR code: Apache-2.0; see `NOTICE`.
- OCR model weights: from https://huggingface.co/datalab-to/indra-ocr, modified **OpenRAIL-M**; not in the source archive, bundled in release binaries. Full text: `LICENSE-INDRA-MODELS.txt`. Free for research, personal use and startups under $20M funding/revenue; may not compete with the Datalab API. Commercial licensing: https://datalab.to/pricing. Not affiliated with Datalab.
