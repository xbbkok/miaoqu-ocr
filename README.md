# 秒取 OCR · MiaoQu OCR

**中文** | [English](README_EN.md)

Windows 截图识字与标注工具：双击图标或按快捷键框选屏幕区域，本地离线识别文字，并尽量保留原图的行列排版。v1.2 默认采用微信式截图交互：框选后工具条贴着选区，可直接标注、长截图、打码和提取文字。

![识别结果](docs/screenshot.png)

![截图编辑器](docs/editor.png)

## 功能

- **截图取字**：托盘常驻，双击图标或按 `F4`（可改）框选屏幕区域。
- **本地离线**：内置 Indra OCR 模型，ONNX Runtime CPU 推理，不需要 GPU、不联网、无遥测。
- **保留排版**：同一视觉行不会被拆成多行；表格、下载列表等按原图列位置对齐；表格结果用等宽字体显示。
- **三种截图后模式**（设置中切换，默认微信式）：
  - **微信式截图**：框选后留在遮罩内，工具条贴着选区；可移动、8 向缩放选区，直接标注。
  - **识别文字（OCR）**：框选后弹出结果窗，可编辑、复制文本；结果窗可进入同一套微信式编辑器。
  - **仅截图**：不识别文字，框选后直接把截图复制到剪贴板。
- **标注工具**：矩形、横线、箭头、画笔、马赛克画笔、矩形打码、文字；马赛克支持模糊/马赛克/纯色三种样式；颜色、粗细、撤销/重做；保存 PNG/JPG、复制图片、置顶到桌面。
- **微信式快捷键**：`Enter` / `Ctrl+C` 复制并退出，`Esc` 退出，`Ctrl+S` 保存，`Ctrl+Z/Y` 撤销重做。
- **长截图**：点击工具条“滚动截图”，选区内部实时显示滚动画面，旁边显示实时拼接预览；滚动方向一旦开始即锁定，不能往回滚；滚轮向下滚动后点“完成 (Enter)”或按 `F8` 拼接；长图预览可继续用工具条标注，滚轮查看。
- **一键打码**：自动识别手机号、身份证、银行卡、邮箱和人脸并打马赛克；姓名等可手动补框。
- **提取文字与翻译**：工具条“提取文字”打开浮层，可复制文本；可选翻译到中文/英文/日文/韩文。
- **置顶窗口**：按住右键拖动位置，左键拖边/角等比缩放；悬停图标（二次编辑、重新截图、新建截图、`×`）与右键菜单操作；二次编辑在原位置原地进行，可右键整体移动/等比缩放编辑后的图像。
- **双复制按钮**：结果窗同时提供“复制截图”和“复制文本”。
- **中英双语文档**，中文优先。
- **完全便携**：提供单文件 exe、免安装 zip 和安装包三种形式。

## 下载

请到 [最新 Release](https://github.com/xbbkok/miaoqu-ocr/releases/latest) 下载：

| 文件 | 说明 |
|---|---|
| `MiaoQuOCR-1.2.10-Setup.exe` | 安装包（推荐），可按用户安装，创建开始菜单/桌面快捷方式，可选开机启动 |
| `MiaoQuOCR-1.2.10-portable.exe` | 单文件便携版，复制这一个 exe 即可离线运行；每次启动先解压，启动稍慢 |
| `MiaoQuOCR-1.2.10-win64.zip` | 免安装文件夹版，解压后双击 `MiaoQuOCR.exe`，启动最快 |
| `MiaoQuOCR-1.2.10-source.zip` | 源码包（不含模型权重） |
| `SHA256SUMS.txt` | 发布文件校验值 |

**系统要求**：Windows 10 / 11 64 位。安装包为当前用户安装，不需要管理员权限；便携版不需要安装。

## 使用

1. 启动后程序常驻系统托盘。双击托盘图标，或按全局快捷键（默认 `F4`）开始截图。
2. 拖动鼠标框选区域；`Esc` 或右键取消。
3. 松开鼠标后：
   - **微信式截图（默认）**：留在遮罩内，工具条贴在选区旁；`Enter` 复制并退出，`Esc` 退出。
   - **OCR 模式**：弹出结果窗，显示识别文本，并按设置自动复制文本；点击“标注编辑”进入同一套微信式编辑器。
   - **仅截图模式**：直接把截图复制到剪贴板，并在托盘提示“截图已复制”。
4. 微信式工具条：
   - **矩形 / 横线 / 箭头 / 画笔 / 马赛克画笔 / 矩形打码 / 文字**：选择后在选区内拖动；画完一笔会自动回到移动模式；马赛克工具可选“模糊 / 马赛克 / 纯色”样式；**按住鼠标右键拖动**可整体移动图像/选区（左键空白处拖动不会移动）；再次点击当前工具可取消选中。
   - **撤销 / 重做**、颜色色块、粗细 `2/4/6`。
   - **保存**（PNG/JPG）、**置顶**（浮在桌面，右上角 `×` 关闭）、**复制并退出**（绿色 ✓）。
   - **滚动截图**：点击后选区内部实时刷新目标页面，旁边显示实时拼接预览；在选区内滚动鼠标滚轮（方向自动锁定，不能往回滚），点“完成 (Enter)”或按 `F8`，`Esc`/`F9` 取消；长图预览可继续标注。
   - **一键打码**：自动检测手机号/身份证/银行卡/邮箱/人脸并加马赛克。
   - **提取文字**：打开浮层，可复制文本或翻译。
5. 结果窗按钮：**复制截图**、**复制文本**、**标注编辑**、重新截图、关闭。
6. 托盘右键菜单：开始截图 / 设置 / 关于 / 退出。

### 设置

托盘右键 →“设置”：

- **截图快捷键**：点击后按下新组合键，`F1`–`F12` 可单独使用。
- **截图后处理**：
  - `微信式截图`：默认；框选后直接出现工具条，`Enter` 复制、`Esc` 退出。
  - `识别文字（OCR 结果窗）`：框选后直接识别，可选自动复制文本。
  - `仅截图`：不识别，直接复制图片。
- **翻译服务（可选）**：填写 LibreTranslate 兼容地址和 API Key；留空则完全离线。翻译会把识别文字发送到你配置的服务。
- 配置文件：`%APPDATA%\MiaoQuOCR\config.json`
- 日志：`%APPDATA%\MiaoQuOCR\app.log`

### 小提示

- 托盘图标可能被收进任务栏溢出区，可拖到任务栏固定。
- 单文件版每次启动会先解压到 `%TEMP%`，启动比文件夹版慢；追求启动速度请用 zip 或安装包。
- 安装包未签名，首次运行如遇 Windows SmartScreen，选择“更多信息 → 仍要运行”。
- 默认快捷键是 `F4`；如果与其他软件冲突，可在设置中修改。
- 长截图只假设向下滚动；表格重复条纹、吸顶区域变化或重叠太小时，拼接可能不完美，可重试或改用普通截图。
- 一键打码会整行遮挡命中的号码/证件/邮箱，可能连带遮住同一行的其他文字；姓名/自定义内容请手动框选。

## 从源码运行

需要 Python 3.10+（在 Python 3.13 上开发测试）。

```bash
git clone https://github.com/xbbkok/miaoqu-ocr.git
cd miaoqu-ocr
python -m pip install -r requirements.txt
```

下载 OCR 模型到 `models/`：

```bash
huggingface-cli download datalab-to/indra-ocr --revision v1.1.0 --local-dir models --include "*.onnx" "meta.json" "*.npz"
```

运行：

```bash
python miaoqu_ocr.py
```

> 不下载模型时，首次运行会由 Indra OCR 从 Hugging Face 自动下载到缓存；离线机器请提前把模型放进 `models/`。

### 打包

```bash
python build_exe.py            # 文件夹版 + zip（dist/MiaoQuOCR）
python build_exe.py --onefile  # 单文件版（dist/MiaoQuOCR.exe）
makensis installer\miaoqu.nsi  # 安装包（需要 NSIS 3）
```

安装包需要 Windows 上的 [NSIS 3](https://nsis.sourceforge.io/)；模型文件放在 `models/` 或 `datalab-to/indra-ocr/` 均可。

## 项目结构

```text
miaoqu_ocr.py            程序入口
screen_ocr/              截图、选区、托盘、结果窗、设置
  annotations.py         标注模型与 PIL 渲染
  editor.py              截图编辑器、置顶、长截图、打码、OCR 侧栏
  longshot.py            滚动帧拼接
  redact.py              手机号/证件/银行卡/邮箱/人脸检测
  translate.py           LibreTranslate 兼容客户端
  layout.py              行/列排版重建
  ui.py                  DPI、字体、剪贴板（文本/图片）
  tray.py                原生 Win32 托盘
  capture.py             全屏选区
  result_window.py       结果窗
  settings.py            设置窗
indra_ocr/               Indra OCR 库（本地修改版）
build_exe.py             PyInstaller 打包
installer/miaoqu.nsi     NSIS 安装脚本
docs/                    文档截图（合成数据）
```

## 隐私

- 识别完全在本机完成，不上传截图或文字。
- 没有账号、遥测、联网请求；模型随安装包/单文件 exe 一起分发。
- 翻译默认关闭；只有你在设置中填写服务地址并点击翻译时，识别文字才会发送到该服务。
- 文档和截图只使用合成数据，不包含用户名、绝对路径、密钥或个人信息。
- 配置文件与日志只保存在本机 `%APPDATA%\MiaoQuOCR\`。

## 许可与模型声明

- **本应用代码**：Apache-2.0，见 [LICENSE](LICENSE)。
- **Indra OCR 代码**：Apache-2.0，来自 [datalab-to/indra](https://github.com/datalab-to/indra)。本仓库对其 `indra_ocr/pipeline.py` 做了修改，用于保留字符级横坐标以重建列排版；修改说明见 [NOTICE](NOTICE)。
- **OCR 模型权重**：来自 [datalab-to/indra-ocr](https://huggingface.co/datalab-to/indra-ocr)，使用修改版 **OpenRAIL-M** 许可。模型权重不包含在源码包中，但包含在 Release 的安装包/便携版里。完整许可见 [LICENSE-INDRA-MODELS.txt](LICENSE-INDRA-MODELS.txt)。
  - 上游说明：模型权重对研究、个人使用以及融资/营收低于 2000 万美元的初创公司免费；不得用于与 Datalab API 竞争的场景。商业授权请参阅 [datalab.to/pricing](https://www.datalab.to/pricing)。
  - 使用或分发模型权重前，请完整阅读 OpenRAIL-M 许可及其使用限制。安装包中的“许可”页也包含该声明。
- 其他依赖（OpenCV、ONNX Runtime、NumPy、Pillow、Tcl/Tk、PyInstaller 等）的许可见 [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)。

## 已知限制

- OCR 准确率取决于截图质量；手写、低分辨率、复杂合并单元格表格仍可能出错。排版已尽量对齐，但个别字符可能识别错误。
- 长截图只支持向下滚动；重复条纹、吸顶区域变化或重叠过小时，拼接可能错位。
- 一键打码不自动识别人名；自动识别到的人脸/号码会按整行或检测框遮挡，请检查后再分享。
- 翻译需要自备 LibreTranslate 兼容服务；默认不联网。
- 仅支持 Windows 10/11 64 位；不支持 Windows 7/32 位。
- 单文件版每次启动都要解压，启动较慢。
- 默认全局快捷键 `F4` 可能与其他软件冲突，可在设置中更换。
- exe 未做代码签名，SmartScreen/杀软可能提示。

## 更新日志

见 [CHANGELOG.md](CHANGELOG.md)。

