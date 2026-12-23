# 更新日志 / Changelog

## v1.2.10 — 2026-12-23

### 中文

- **整体移动统一改为右键拖动**：普通截图编辑、置顶后的悬浮窗、置顶后的二次编辑都支持按住**鼠标右键**拖动整体移动；左键在空白处或置顶图片内部拖动不再移动（置顶窗左键拖动边缘/角仍可等比缩放）。
- **标注随截图移动**：移动截图/选区时，矩形、文字、横线、箭头、画笔、马赛克等标注同步平移，保持相对位置；撤销/重做历史同步更新。
- **新增矩形打码工具**：工具栏新增带框线的打码按钮，拖动即可拉出矩形区域进行打码，与马赛克画笔并存；长图预览也可使用。
- **马赛克样式可选**：选中马赛克画笔或矩形打码后，可在工具栏选择样式：**模糊**（柔和磨砂）、**马赛克**（均匀方块像素）、**纯色**（不透明色块，未手动选色时默认黑色，也可用色板选择其他颜色）。
- 样式与颜色会随标注保存，在撤销/重做、置顶二次编辑和缩放后保持不变；一键打码同样使用当前样式。
- 修复普通截图编辑中移动截图时已画标注不跟随的问题。

### English

- **Right-drag overall move everywhere**: normal screenshot editing, the pinned floating window and in-place re-editing all move the whole screenshot by holding the **right mouse button** and dragging. Left-dragging a blank area or the interior of a pinned window no longer moves it (left-dragging a pinned window's edge/corner still resizes proportionally).
- **Annotations follow the screenshot**: moving the screenshot/selection translates rectangles, text, lines, arrows, pen and mosaic annotations together, keeping their relative positions; undo/redo history is translated as well.
- **New rectangular redaction tool**: a new toolbar button lets you drag a box to redact a rectangular area, alongside the mosaic brush; also works in the long-image preview.
- **Selectable mosaic styles**: with the mosaic brush or rectangular redaction selected, choose **Blur** (soft frosted blur), **Pixel** (even square blocks) or **Solid** (opaque fill, black by default unless another palette color is chosen).
- Styles and colors are preserved through undo/redo, pinned re-editing and scaling; one-click redaction uses the current style too.
- Fixed annotations not following the screenshot when moving the selection in normal screenshot editing.

## v1.2.9 — 2026-12-17

### 中文

- **置顶窗口增强**：支持拖动位置和拖边/角等比缩放；悬停按钮与右键菜单全部改为图标（二次编辑、重新截图、新建截图、取消置顶），去掉窗口黑边。
- **原地二次编辑**：编辑时不再重新截图、背景不再黑屏，直接在置顶窗口当前移动/缩放后的位置和尺寸编辑上一次置顶的截图内容。
- **编辑结果可移动/缩放**：在选区内拖动可整体移动编辑后的图像，拖动 8 个手柄可等比缩放，底图与所有标注（矩形、线、文字、画笔等）同步变换；重新置顶后保持新位置和尺寸。
- **重新截图 / 新建截图**：二次编辑时可回到最初冻结的原始截图画面，或按变化后的当前界面重新截屏。
- **标注可自由调整**：矩形/马赛克四角缩放与内部移动、横线/箭头端点拖动与整体移动、文字内部移动与四角按比例缩放、画笔/马赛克内部移动；新建标注后立即显示蓝色虚线手柄，长图预览同样支持。
- **交互优化**：编辑后双击选区可直接复制成品到剪贴板；文字与绘图工具单次生效，画完后在空白处拖动不会继续画框，而是移动图像/选区；画笔与马赛克误点不落笔。
- **长截图继续改进**：处理快速跳帧、平滑/亚像素滚动、页面动画区域和固定顶栏/输入栏，实时预览与最终拼接同步，减少重复、错位与重影。

### English

- **Pinned window upgrades**: drag to move and resize proportionally from any edge/corner; hover buttons and context menu are now icons only (re-edit, reopen original, new capture, close) with no black border.
- **In-place re-edit**: editing no longer re-captures the screen or dims to black; the pinned screenshot is edited directly at its current moved/resized position and size.
- **Move and scale the edited result**: drag inside the selection to move the edited image and use the 8 handles to scale it proportionally, with the base image and all annotations (rectangles, lines, text, pen, etc.) transformed together; re-pinning keeps the new position and size.
- **Reopen original / new capture**: return to the original frozen screenshot, or capture the current screen again.
- **Editable annotations**: corner-resize and move rectangles/mosaics, drag line/arrow endpoints or move them, move and proportionally scale text, and move pen/mosaic strokes; new annotations immediately show blue dashed handles, including in the long-image preview.
- **Interaction fixes**: double-click the selection to copy the finished result; drawing tools are one-shot so dragging a blank area moves the image/selection instead of drawing another shape; stray pen/mosaic clicks leave no mark.
- **Long-capture improvements**: better handling of fast frame jumps, smooth/fractional scrolling, animated page regions and fixed headers/input bars, with live preview matching the final stitch and fewer duplicates, misalignments and ghosting.

## v1.2.8 — 2026-12-07

### 中文

- 新增**滚轮先验**：滚动截图时记录每帧之间的滚轮格数，并在线标定“每格实际滚动多少像素”。遇到内容周期性重复（表格、列表、聊天行）导致多个位移得分相同时，用预期位移挑选正确的那一个，减少错开一整行的情况。
- 滚轮格数只作为提示，不当作标尺：像素距离仍以图像测量为准（平滑滚动、缩放、不同程序每格像素数都不一样），标定值只用于同分候选的取舍。
- 日志新增 `px_per_notch`（标定结果）和每帧的 `notches/predicted`，便于排查。

### English

- Added a **wheel prior**: while scrolling, the app records how many wheel notches happened between frames and learns the actual pixels per notch online. When repetitive content (tables, lists, chat rows) makes several shifts score the same, the expected shift picks the right one and avoids slipping by a whole row.
- Notches are only a hint, never a ruler: the pixel distance is still measured from the images (smooth scrolling, zoom and per-app notch size all differ); the learned value is only used to choose between equally good candidates.
- The log now records `px_per_notch` and per-frame `notches/predicted`.

## v1.2.7 — 2026-12-04

### 中文

- 修复长图里**文字重影、整行表格重复、末尾内容错位**的问题：
  - 对齐打分只统计**有内容的行**（白底页面上的空白行不再稀释分数），表格行、列表行不再错开一整行；
  - 亚像素滚动（125% / 150% 缩放）导致接缝多贴一行时，自动识别并**裁掉重复行**，文字不再"双描"；
  - 重叠区几乎没有内容（大片空白）时不再强行"对齐"，宁可跳过该帧，避免把内容贴到错误位置；
  - 固定顶栏/输入栏识别更严格，只剔除真正密集的固定区域，不会再误删正文。
- 新增基于真实网页（README、文件列表、表格、代码块、亚像素滚动）的拼接测试。

### English

- Fixed **ghosted text, duplicated table rows and misplaced content at the end** of long images:
  - Alignment now scores only rows that carry ink, so blank areas of a white page no longer dilute the score and table/list rows cannot slip by one row;
  - When fractional scrolling (125 % / 150 % scaling) makes a seam repeat one row, the repeated band is detected and trimmed instead of double-drawing text;
  - An overlap with next to no content is no longer "verified" — the frame is skipped rather than pasted at a wrong offset;
  - Fixed-UI removal is stricter about dense bars, so body content is not cut by mistake.
- Added a regression test based on a real web page (README, file list, table, code block, fractional scrolling).

## v1.2.6 — 2026-12-04

### 中文

- 修复长图里**整段对话/内容被复制一遍**的问题：以前两帧对不上时会整帧追加，现在改为跳过该帧；对不上通常发生在页面自己滚动（聊天/AI 流式输出自动滚到底部）或用户快速滚动时。
- 拼接只比对画面上部 88%，避开聊天/AI 回答正在流式改写的底部，避免底部的实时变化把对齐带偏。
- 去掉整个重叠区的渐变融合，改为直接接缝，避免把重复内容"糊"得看不出来，也消除重影。
- 固定区域识别放宽判定并降低投票门槛，应用标题栏、吸顶标签、输入栏更容易被剔除。
- 日志新增每帧拼接的 `frames/skipped/height`，便于定位问题。

### English

- Fixed whole blocks of chat/text being duplicated in long images: a frame that cannot be aligned is now skipped instead of being appended whole. Misalignment happens when the page scrolls itself (chats/AI answers auto-follow the bottom) or during fast flicks.
- Alignment only compares the top 88% of each frame, so live-updating streaming text at the bottom cannot bias the match.
- Removed the blanket overlap crossfade: a hard seam avoids hiding duplicated content behind a blur and removes ghosting.
- Fixed-UI detection is more tolerant and has a lower vote threshold, so title bars, sticky labels and input bars are removed more reliably.
- The log now records `frames/skipped/height` per stitch for easier diagnosis.

## v1.2.5 — 2026-12-02

### 中文

- 新增固定区域识别：应用标题栏、吸顶日期/标签、聊天输入栏等**不随页面滚动**的区域会在拼接前统一剔除，不再每帧重复印在长图里。
- 修复长图中间出现重复的顶栏/输入栏、以及固定区域把内容割裂的问题。
- 启动日志新增版本号，便于排查。

### English

- Added fixed-UI detection: app title bars, sticky headers/labels and chat input bars that never scroll are cut out before stitching, so they are no longer stamped once per captured frame.
- Fixed repeated title/input bars and the content breaks they caused in the middle of long images.
- The startup log now records the app version for easier diagnosis.

## v1.2.4 — 2026-12-02

### 中文

- 重写长截图对齐核心：逐行穷举扫描 + 加权截断差值打分，修复文字/表格/聊天等**周期性内容**匹配到相邻重复行、导致长图错位与接缝的问题。
- 拼接点重叠区渐变融合，减小亚像素误差造成的横线接缝。
- 抓帧间隔从 250ms 缩短到 150ms，并在每次滚轮事件后立即补抓一帧，避免快速滚动超过一帧高度造成漏拼。
- 方向锁定与长图编辑保持不变。

### English

- Rewrote the long-capture alignment core: exhaustive one-row scanning plus a weighted clipped-difference score, fixing misalignment on **periodic content** such as text lines, tables and chats (where matching used to land one repeated line off).
- Crossfaded overlap at every join removes sub-pixel seams.
- Frame grabbing is now every 150 ms and an extra grab fires right after each wheel notch, so a fast flick cannot jump beyond one frame height.
- Direction lock and editable long preview are unchanged.

## v1.2.3 — 2026-12-02

### 中文

- 重写长截图拼接算法：优先按相邻帧对齐（重叠区逐行差值校验 + 相位相关 + 多条纹模板），重叠区渐变融合，修复长图内容重复、错位、接缝明显的问题。
- 修复新帧落位用错基准（写到画布末尾而非重叠起点）导致的重复段落。
- 支持大跳跃滚动（接近半屏以上）：底部条纹优先匹配，逐行差值挑选真正重叠位置。
- 周期性内容（表格、列表、分隔线）不再匹配到错误的重复行。
- 向上滚动方向同样正确拼接。
- 修复 toolbar.py 文件头多余 BOM 导致的启动失败。

### English

- Rewrote the long-capture stitching: consecutive frames are aligned first (row-difference validation + phase correlation + multi-stripe templates), with a crossfaded overlap, fixing duplicated/misaligned content and visible seams.
- Fixed new frames being placed at the canvas end instead of the overlap start, which produced repeated blocks.
- Large scroll jumps (near half a screen or more) now stitch correctly: the bottom-most stripe is matched first and row differences pick the true overlap.
- Periodic content (tables, lists, separators) no longer matches the wrong repeated rows.
- Upward scrolling now stitches correctly as well.
- Removed a stray BOM at the top of `toolbar.py` that broke startup.

## v1.2.2 — 2026-12-01

### 中文

- 滚动截图新增方向锁定：第一次滚动后锁定方向（向上或向下），反向滚轮会被拦截，页面无法往回滚。
- 长图生成后可继续编辑：预览界面支持矩形、横线、箭头、画笔、马赛克、文字标注，以及撤销/重做；标注在保存、复制、置顶时渲染进长图。
- 预览界面光标随工具切换；提示条滚动时显示“方向已锁定：向下 ↓ / 向上 ↑”。

### English

- Scrolling capture now locks the scroll direction on the first wheel notch; wheel input in the opposite direction is blocked, so the page cannot scroll back.
- The long-image preview is now editable: rectangle, horizontal line, arrow, pen, mosaic brush, text and undo/redo work on the preview; annotations are rendered into the long image on save/copy/pin.
- Cursor follows the selected tool in the preview; the hint bar shows “方向已锁定：向下 ↓ / 向上 ↑” while scrolling.

## v1.2.1 — 2026-12-01

### 中文

- 修复滚动截图时“完成/取消”提示条被全屏遮罩盖住、看不见也点不到的问题。
- 滚动截图新增实时拼接预览面板：滚动时同步显示已拼接的长图、帧数和尺寸。
- 提示条按钮改为“完成 (Enter)”和“取消 (Esc)”，并支持全局 `Enter`/`Esc` 与 `F8`/`F9`。
- 提示条和预览面板会周期性置顶，避免被置顶的目标窗口遮挡。
- 点击“完成”后正常进入长图预览，可复制、保存或置顶。

### English

- Fixed the scrolling-capture confirm bar being hidden behind the full-screen overlay (invisible and unclickable).
- Added a live stitched preview panel: the growing long image, frame count and size update while scrolling.
- The bar now offers “完成 (Enter)” and “取消 (Esc)”, with global `Enter`/`Esc` and `F8`/`F9` support.
- The hint bar and preview panel are periodically raised above always-on-top target windows.
- Clicking “完成” now reliably opens the long-image preview for copy, save or pin.

## v1.2.0 — 2026-11-30

### 中文

- 默认截图流程改为微信式：框选后工具条贴着选区，不再跳出独立编辑窗口。
- 选区支持拖动移动、8 向手柄缩放，并可调整大小后再标注。
- 深色图标工具条：矩形、横线、箭头、画笔、马赛克笔刷、文字、撤销/重做、保存、置顶、滚动截图、一键打码、提取文字、绿色 ✓、关闭。
- `Enter`/`Ctrl+C` 复制并退出，`Esc` 逐级退出，`Ctrl+S` 保存，`Ctrl+Z/Y` 撤销重做，右键取消当前绘制。
- 滚动截图时选区内部实时显示目标页面滚动画面；按选区中心确定滚动目标，避免滚到下一层窗口。
- 长截图性能与提示优化：拼接期间显示进度，长图预览支持滚轮查看。
- 置顶窗口右上角新增 `×` 关闭按钮；右键和 `Esc` 仍可关闭。
- 修正撤销/重做图标同向的问题。
- OCR 结果窗的“标注编辑”复用同一套微信式遮罩；微信式模式下 OCR 模型按需加载。
- 设置中仍可切回“截图后直接 OCR”和“仅截图复制”。

### English

- The default flow is now WeChat-style: the toolbar sticks to the selection instead of opening a separate editor window.
- The selection can be moved and resized with eight handles, then annotated.
- Dark icon toolbar: rectangle, horizontal line, arrow, pen, mosaic brush, text, undo/redo, save, pin, scrolling capture, one-click redaction, extract text, green ✓ and close.
- `Enter`/`Ctrl+C` copy and exit, `Esc` exits step by step, `Ctrl+S` saves, `Ctrl+Z/Y` undo/redo, right-click cancels the current drawing.
- During scrolling capture the selection updates live; the scroll target is chosen from the selection centre, not the cursor, so it no longer scrolls the window below.
- Long-capture progress and preview improvements; the long image preview scrolls with the wheel.
- Pinned windows now have a top-right `×` close button; right-click and `Esc` still work.
- Fixed the undo/redo icons pointing in the same direction.
- The OCR result window's “Edit annotations” reopens the same overlay; OCR loads on demand in WeChat mode.
- Settings still allow “OCR immediately” and “Screenshot only”.

## v1.1.0 — 2026-11-30

### 中文

- 新增微信式截图编辑器：矩形、横线、箭头、画笔、文字、马赛克。
- 支持颜色、线宽、撤销/重做、保存 PNG/JPG、复制图片、置顶到桌面。
- 结果窗新增“标注编辑”入口；设置新增三种截图后模式：OCR 结果 / 标注编辑 / 仅截图。
- 新增长截图：滚动目标窗口，自动捕获并拼接；编辑器提示条提供完成/取消。
- 新增一键打码：自动识别手机号、身份证、银行卡、邮箱、人脸并打马赛克。
- 编辑器内置 OCR 侧栏，可识别/复制文字；可选 LibreTranslate 兼容翻译服务。
- 表格类 OCR 文本在编辑器中同样使用等宽字体，保持列对齐。
- 文档截图更新，加入编辑器示例。

### English

- Added a WeChat-style screenshot editor: rectangle, horizontal line, arrow, pen, text, mosaic.
- Color, line width, undo/redo, save PNG/JPG, copy image, pin to desktop.
- The result window now has an “Edit annotations” button; Settings offers three after-capture modes: OCR result / editor / screenshot only.
- Added scrolling capture: scroll the target window; frames are captured and stitched; the editor hint has Finish/Cancel.
- Added one-click redaction for phone numbers, ID cards, bank cards, emails and faces.
- The editor has an OCR panel with copy and optional LibreTranslate-compatible translation.
- Table-like OCR text also uses a monospace font in the editor.
- Updated documentation screenshots with an editor example.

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
