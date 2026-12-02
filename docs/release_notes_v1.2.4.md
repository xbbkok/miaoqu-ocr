# 秒取 OCR v1.2.4

修复长截图仍出现错位/接缝的问题：核心原因是文字、表格、聊天等周期性内容会让拼接匹配到相邻的重复行。

## 本次修复

- **逐行穷举对齐**：对相邻两帧的所有可能位移逐一打分，用加权截断差值选出真正重叠位置，周期性重复行不再匹配到错误行。
- **空白区域不会被误判**：打分按行的边缘信息加权，空白或纯色区域无法“凭空白对齐”拿高分。
- **重叠区渐变融合**：拼接点做渐变过渡，亚像素误差不再留下明显横线。
- **更快抓帧**：间隔从 250ms 缩短到 150ms，且每次滚轮后立即补抓，快速滚动也不容易超过一帧高度。
- 方向锁定、实时拼接预览、长图标注保持不变。

## 验证

- 真实字体中文页面（重复行、标题、时间戳、聊天气泡）与彩色合成页面：匀速、不规则、大跳跃、极慢、向上滚动场景，拼接高度均与真实内容一致，无新增重复段。
- 真实程序端到端：13 帧拼接 0.45 秒完成，长图可标注、可复制保存。

## 下载文件

| 文件 | 说明 |
|---|---|
| `MiaoQuOCR-1.2.4-Setup.exe` | 安装包（推荐）：按用户安装，开始菜单/桌面快捷方式，可选开机启动 |
| `MiaoQuOCR-1.2.4-portable.exe` | 单文件便携版：复制一个 exe 即可离线运行；启动时先解压，稍慢 |
| `MiaoQuOCR-1.2.4-win64.zip` | 免安装文件夹版：解压后双击 `MiaoQuOCR.exe`，启动最快 |
| `MiaoQuOCR-1.2.4-source.zip` | 源码包（不含模型权重） |
| `SHA256SUMS.txt` | 发布文件校验值 |

## 滚动截图用法

1. 框选要截取的区域，点击工具条中的“滚动截图”。
2. 在选区内部滚动鼠标滚轮——第一次滚动即锁定方向；选区显示实时画面，右侧面板显示实时拼接结果。
3. 点击“完成 (Enter)”或按 `F8` 生成完整长图；`Esc` 或 `F9` 取消。
4. 长图预览支持滚轮查看，可继续标注、撤销/重做，再复制、保存或置顶。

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

# MiaoQu OCR v1.2.4 (English)

Fixes long-capture misalignment and seams caused by period content (text lines, tables, chats) matching a neighbouring repeated line.

## Fixes

- **Exhaustive one-row alignment**: every possible shift between consecutive frames is scored; a weighted clipped difference picks the true overlap, so periodically repeated rows no longer win by accident.
- **Blank areas cannot cheat**: scores are weighted by row edge energy, so empty or solid regions cannot produce a perfect score.
- **Crossfaded joins**: the overlap is blended, removing sub-pixel horizontal seams.
- **Faster grabbing**: every 150 ms plus an immediate grab after each wheel notch, so fast flicks rarely exceed one frame height.
- Direction lock, live preview and editable long preview are unchanged.

## Downloads

| File | Description |
|---|---|
| `MiaoQuOCR-1.2.4-Setup.exe` | Installer (recommended), per-user, shortcuts, optional autostart |
| `MiaoQuOCR-1.2.4-portable.exe` | Single-file portable exe; slower start |
| `MiaoQuOCR-1.2.4-win64.zip` | Portable folder; unzip and run `MiaoQuOCR.exe` |
| `MiaoQuOCR-1.2.4-source.zip` | Source archive (models not included) |
| `SHA256SUMS.txt` | SHA-256 checksums |

## Requirements

Windows 10/11 64-bit. No Python, GPU, or network required for screenshots/OCR. Translation is optional and off by default.

## Privacy

OCR is fully local; screenshots and text are never uploaded. No telemetry. Text is sent to a translation service only when configured and requested.

## Licensing

- Application and Indra OCR code: Apache-2.0; see `NOTICE`.
- OCR model weights: from https://huggingface.co/datalab-to/indra-ocr, modified **OpenRAIL-M**; not in the source archive, bundled in release binaries. Full text: `LICENSE-INDRA-MODELS.txt`. Free for research, personal use and startups under $20M funding/revenue; may not compete with the Datalab API. Commercial licensing: https://datalab.to/pricing. Not affiliated with Datalab.
