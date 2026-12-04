# 秒取 OCR v1.2.7

修复长图里文字重影、表格整行重复、末尾内容错位的问题，提升网页/文档类长截图的拼接准确度。

## 本次修复

- **只按有内容的行对齐**：白底网页、文件列表、README 大量行是空白，旧算法把这些空白行也算进分数，导致错开一整行（表格行、列表行）时分数仍然很接近。现在只统计有文字/图形的行，整行错位会被明确判为不匹配。
- **裁掉接缝处的重复行**：Windows 125% / 150% 缩放下页面滚动量可能是非整数像素，接缝会多贴一行，文字看起来"描了两遍"。现在会检测接缝上下重复的行并裁掉，文字恢复清晰。
- **空白重叠区不再强行对齐**：两帧重叠区域几乎全是空白时，以前用"中位数"校验会被空白"骗过"，把内容贴到错误位置（长图末尾常见）。现在这种对齐直接判为无效，宁可跳过该帧。
- **固定区域识别更严格**：只剔除真正密集的固定顶栏/输入栏，不再因为页面版式接近而误删正文。
- 新增真实网页回归测试（README + 文件列表 + 表格 + 代码块 + 亚像素滚动），并保留合成、真实字体、固定 UI、流式聊天四组测试。

## 已知限制

- 若页面在截图过程中**自身往回滚动**（例如 AI 回答还在生成并自动跟随底部），跳过的帧会丢失对应内容，长图会出现空隙；建议等内容生成完毕再滚动截图。
- 页面使用半透明或含动画的固定区域时，固定区域识别可能失效。

## 下载文件

| 文件 | 说明 |
|---|---|
| `MiaoQuOCR-1.2.7-Setup.exe` | 安装包（推荐）：按用户安装，开始菜单/桌面快捷方式，可选开机启动 |
| `MiaoQuOCR-1.2.7-portable.exe` | 单文件便携版：复制一个 exe 即可离线运行；启动时先解压，稍慢 |
| `MiaoQuOCR-1.2.7-win64.zip` | 免安装文件夹版：解压后双击 `MiaoQuOCR.exe`，启动最快 |
| `MiaoQuOCR-1.2.7-source.zip` | 源码包（不含模型权重） |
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

# MiaoQu OCR v1.2.7 (English)

Fixes ghosted text, duplicated table rows and misplaced content at the end of long images.

## Fixes

- **Align on rows that carry content only**: white pages, file lists and READMEs are mostly blank rows. The old scorer counted them, so a shift one table/list row off still looked almost as good. Only rows with text or graphics are scored now, so a whole-row slip is clearly rejected.
- **Trim the repeated band at a seam**: at 125 % / 150 % Windows scaling the page can scroll by a fractional number of pixels, leaving one repeated row at the seam and making text look double-drawn. Such rows are now detected and trimmed.
- **No more "aligning" empty overlaps**: when the overlap between two frames is almost entirely blank, the old median check was fooled by white-on-white and pasted content at a wrong offset (common at the end of a page). Such an alignment is now rejected and the frame is skipped.
- **Stricter fixed-UI removal**: only genuinely dense fixed bars are cut; body content is no longer removed by mistake.
- Added a regression test based on a real web page (README + file list + table + code block + fractional scrolling); the synthetic, real-font, fixed-UI and streaming tests are kept.

## Known limitations

- If the page scrolls itself backwards during capture (e.g. an AI answer still streaming and following the bottom), skipped frames leave gaps; wait for the answer to finish before capturing.
- Fixed-UI detection may miss translucent or animated fixed bars.

## Downloads

| File | Description |
|---|---|
| `MiaoQuOCR-1.2.7-Setup.exe` | Installer (recommended), per-user, shortcuts, optional autostart |
| `MiaoQuOCR-1.2.7-portable.exe` | Single-file portable exe; slower start |
| `MiaoQuOCR-1.2.7-win64.zip` | Portable folder; unzip and run `MiaoQuOCR.exe` |
| `MiaoQuOCR-1.2.7-source.zip` | Source archive (models not included) |
| `SHA256SUMS.txt` | SHA-256 checksums |

## Requirements

Windows 10/11 64-bit. No Python, GPU, or network required for screenshots/OCR. Translation is optional and off by default.

## Privacy

OCR is fully local; screenshots and text are never uploaded. No telemetry. Text is sent to a translation service only when configured and requested.

## Licensing

- Application and Indra OCR code: Apache-2.0; see `NOTICE`.
- OCR model weights: from https://huggingface.co/datalab-to/indra-ocr, modified **OpenRAIL-M**; not in the source archive, bundled in release binaries. Full text: `LICENSE-INDRA-MODELS.txt`. Free for research, personal use and startups under $20M funding/revenue; may not compete with the Datalab API. Commercial licensing: https://datalab.to/pricing. Not affiliated with Datalab.
