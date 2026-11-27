# 更新日志 / Changelog

## v1.0.0 — 2026-11-27

### 中文

首个公开版本。

- Windows 托盘截图识字：双击图标或按全局快捷键框选屏幕区域。
- 本地离线 OCR（Indra OCR / ONNX Runtime CPU），内置模型，不需要 GPU 或网络。
- 保留原图行结构：同一视觉行合并，表格/列表按原始列位置对齐，等宽字体展示。
- 结果窗支持“复制截图”和“复制文本”两个按钮。
- 设置支持“识别文字（OCR）”和“仅截图”两种模式；仅截图模式直接复制图片。
- 单实例运行：再次双击 exe 会唤起已运行实例截图。
- 中英双语文档，中文优先。
- 提供安装包、单文件便携版、免安装 zip 和源码包。

### English

First public release.

- Windows tray screenshot OCR: double-click the icon or press the global hotkey and drag a region.
- Fully local OCR (Indra OCR / ONNX Runtime CPU) with bundled models; no GPU or network required.
- Preserves the image's row structure; table/list columns are rebuilt from their original x positions and shown in a monospace font.
- Result window offers both **Copy screenshot** and **Copy text**.
- Settings offer **OCR** and **Screenshot only** modes; screenshot-only mode copies the image directly.
- Single instance: double-clicking the exe again wakes the running instance and starts a capture.
- Bilingual documentation, Chinese first.
- Installer, single-file portable exe, portable zip, and source archive.
