# 秒取 OCR v1.2.5

修复长图里固定区域被反复重复的问题。

## 本次修复

- **固定区域识别**：应用标题栏、吸顶日期/标签、聊天输入栏等不随页面滚动的区域，会在拼接前统一识别并剔除，不再每帧重复出现在长图里。
- 修复长图中间出现重复顶栏/输入栏、以及固定区域把正文割裂的问题。
- 启动日志记录版本号，便于排查问题。

## 验证

- 固定顶栏 + 固定输入栏 + 滚动正文的模拟页面：拼成长图中顶栏与输入栏出现次数为 **0**，高度与真实内容一致。
- 原有测试全部通过：真实字体中文页面（周期行、聊天）、彩色合成页面（匀速/不规则/大跳跃/极慢/向上滚动）。

## 下载文件

| 文件 | 说明 |
|---|---|
| `MiaoQuOCR-1.2.5-Setup.exe` | 安装包（推荐）：按用户安装，开始菜单/桌面快捷方式，可选开机启动 |
| `MiaoQuOCR-1.2.5-portable.exe` | 单文件便携版：复制一个 exe 即可离线运行；启动时先解压，稍慢 |
| `MiaoQuOCR-1.2.5-win64.zip` | 免安装文件夹版：解压后双击 `MiaoQuOCR.exe`，启动最快 |
| `MiaoQuOCR-1.2.5-source.zip` | 源码包（不含模型权重） |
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

# MiaoQu OCR v1.2.5 (English)

Fixes fixed UI being repeated through long images.

## Fixes

- **Fixed-UI detection**: app title bars, sticky headers/labels and chat input bars that never scroll are detected and cut out before stitching, so they no longer appear once per captured frame.
- Fixed repeated title/input bars in the middle of long images and the content breaks they caused.
- The startup log now records the app version for easier diagnosis.

## Downloads

| File | Description |
|---|---|
| `MiaoQuOCR-1.2.5-Setup.exe` | Installer (recommended), per-user, shortcuts, optional autostart |
| `MiaoQuOCR-1.2.5-portable.exe` | Single-file portable exe; slower start |
| `MiaoQuOCR-1.2.5-win64.zip` | Portable folder; unzip and run `MiaoQuOCR.exe` |
| `MiaoQuOCR-1.2.5-source.zip` | Source archive (models not included) |
| `SHA256SUMS.txt` | SHA-256 checksums |

## Requirements

Windows 10/11 64-bit. No Python, GPU, or network required for screenshots/OCR. Translation is optional and off by default.

## Privacy

OCR is fully local; screenshots and text are never uploaded. No telemetry. Text is sent to a translation service only when configured and requested.

## Licensing

- Application and Indra OCR code: Apache-2.0; see `NOTICE`.
- OCR model weights: from https://huggingface.co/datalab-to/indra-ocr, modified **OpenRAIL-M**; not in the source archive, bundled in release binaries. Full text: `LICENSE-INDRA-MODELS.txt`. Free for research, personal use and startups under $20M funding/revenue; may not compete with the Datalab API. Commercial licensing: https://datalab.to/pricing. Not affiliated with Datalab.
