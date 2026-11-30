# 秒取 OCR v1.1.0

微信式截图编辑器：在保留本地离线 OCR 和原图行列排版的基础上，增加标注、长截图、一键打码、置顶和可选翻译。

## 本次新增

- **微信式编辑器**：矩形、横线、箭头、画笔、文字、马赛克；颜色、线宽、撤销/重做。
- **结果窗“标注编辑”**：OCR 结果窗可直接进入编辑器。
- **三种截图后模式**：OCR 结果窗 / 标注编辑 / 仅截图（设置中切换）。
- **保存与输出**：保存 PNG/JPG、复制标注图、置顶桌面。
- **长截图**：点击“长截图”后滚动目标窗口，自动逐帧捕获并拼接；提示条提供完成/取消，也支持 F8/F9。
- **一键打码**：自动识别手机号、身份证、银行卡、邮箱、人脸并打马赛克；姓名可手动补框。
- **OCR 侧栏与翻译**：编辑器内识别/复制文字；可选 LibreTranslate 兼容服务翻译到中/英/日/韩，默认关闭。
- 文档截图更新，加入编辑器示例。

## 下载文件

| 文件 | 说明 |
|---|---|
| `MiaoQuOCR-1.1.0-Setup.exe` | 安装包（推荐）：按用户安装，开始菜单/桌面快捷方式，可选开机启动 |
| `MiaoQuOCR-1.1.0-portable.exe` | 单文件便携版：复制一个 exe 即可离线运行；启动时先解压，稍慢 |
| `MiaoQuOCR-1.1.0-win64.zip` | 免安装文件夹版：解压后双击 `MiaoQuOCR.exe`，启动最快 |
| `MiaoQuOCR-1.1.0-source.zip` | 源码包（不含模型权重） |
| `SHA256SUMS.txt` | 发布文件校验值 |

## 安装 / 使用

1. 运行安装包，按用户安装（无需管理员）。
2. 启动后常驻托盘；双击图标或按 `F4`（可改）框选。
3. 在设置中选择截图后模式：
   - OCR 结果窗：识别文字，可进入标注编辑；
   - 标注编辑：直接进入编辑器；
   - 仅截图：直接复制图片。
4. 编辑器：选择矩形/横线/箭头/画笔/文字/马赛克后在图上拖动；可撤销、重做、保存、复制、置顶。
5. 长截图：点击“长截图”，滚动目标窗口，按 F8 或提示条“完成”拼接，F9 或“取消”退出。
6. 一键打码：自动检测敏感号码/证件/邮箱/人脸并加马赛克，检查后可再手动补框。
7. OCR 侧栏：识别文字、复制文本；如配置了翻译服务，可翻译成中/英/日/韩。

配置文件：`%APPDATA%\MiaoQuOCR\config.json`
日志：`%APPDATA%\MiaoQuOCR\app.log`

## 系统要求

- Windows 10 / 11 64 位
- 安装包为当前用户安装，不需要管理员权限
- 不需要 Python、不需要 GPU、不需要网络（翻译除外，且默认关闭）

## 隐私

OCR 完全在本机完成；截图和文字不上传。默认无网络请求、无遥测。只有你主动配置并点击翻译时，文字才会发送到所配置的 LibreTranslate 兼容服务。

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
Get-FileHash .\MiaoQuOCR-1.1.0-Setup.exe -Algorithm SHA256
```

---

# MiaoQu OCR v1.1.0 (English)

A WeChat-style screenshot editor on top of the local offline OCR and layout-preserving engine.

## What's new

- **Editor**: rectangle, horizontal line, arrow, pen, text, mosaic; color, width, undo/redo.
- **Edit annotations** from the OCR result window.
- **Three after-capture modes**: OCR result / annotation editor / screenshot only.
- **Output**: save PNG/JPG, copy the annotated image, pin to desktop.
- **Scrolling capture**: click “长截图”, scroll the target window; frames are captured and stitched. Finish/Cancel on the hint or F8/F9.
- **One-click redaction**: detects phone numbers, ID cards, bank cards, emails and faces; names can be masked manually.
- **OCR panel + optional translation**: copy recognized text; translate to Chinese/English/Japanese/Korean via a configured LibreTranslate-compatible service (off by default).
- Updated documentation screenshots with an editor example.

## Downloads

| File | Description |
|---|---|
| `MiaoQuOCR-1.1.0-Setup.exe` | Installer (recommended), per-user, shortcuts, optional autostart |
| `MiaoQuOCR-1.1.0-portable.exe` | Single-file portable exe; slower start |
| `MiaoQuOCR-1.1.0-win64.zip` | Portable folder; unzip and run `MiaoQuOCR.exe` |
| `MiaoQuOCR-1.1.0-source.zip` | Source archive (models not included) |
| `SHA256SUMS.txt` | SHA-256 checksums |

## Usage

1. Install or run the portable build; it stays in the tray.
2. Double-click the tray icon or press `F4` and drag a region.
3. Choose an after-capture mode in Settings: OCR result / editor / screenshot only.
4. In the editor use rectangle / horizontal line / arrow / pen / text / mosaic; undo, redo, save, copy, pin.
5. Scrolling capture: click “长截图”, scroll the target window, press F8 or “完成”; F9 or “取消” stops.
6. One-click redaction: auto-detect numbers/IDs/emails/faces; review and add manual mosaics.
7. OCR panel: recognize/copy text; translate if a LibreTranslate-compatible service is configured.

Config: `%APPDATA%\MiaoQuOCR\config.json` — Log: `%APPDATA%\MiaoQuOCR\app.log`

## Requirements

Windows 10/11 64-bit. No Python, GPU, or network required (translation is optional and off by default).

## Privacy

OCR is fully local; screenshots and text are never uploaded. No telemetry. Text is sent to a translation service only when you configure one and click translate.

## Licensing

- Application and Indra OCR code: Apache-2.0; see `NOTICE` for the local patch.
- OCR model weights: from https://huggingface.co/datalab-to/indra-ocr, modified **OpenRAIL-M**; not in the source archive, bundled in the release binaries. Full text: `LICENSE-INDRA-MODELS.txt`. Free for research, personal use, and startups under $20M funding/revenue; may not compete with the Datalab API. Commercial licensing: https://www.datalab.to/pricing. Not affiliated with or endorsed by Datalab.

## Known limitations

- OCR accuracy depends on image quality; handwriting, low resolution and complex tables may still be wrong.
- Scrolling capture only supports downward scrolling; repeated stripes/sticky headers may misalign.
- One-click redaction does not detect names; review the result before sharing.
- Translation requires a LibreTranslate-compatible service and is off by default.
- The single-file build extracts on each launch; executables are unsigned.
