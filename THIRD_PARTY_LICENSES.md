# Third-party notices

秒取 OCR (MiaoQu OCR) is built on these open-source projects. This file is a
notice list, not a replacement for the full license texts shipped by each
project.

| Project | Use | License | Link |
|---|---|---|---|
| Indra OCR | OCR pipeline, model runtime | Apache-2.0 | https://github.com/datalab-to/indra |
| Indra OCR model weights | OCR recognizers / LM / layout | Modified OpenRAIL-M | https://huggingface.co/datalab-to/indra-ocr |
| ONNX Runtime | CPU inference | MIT | https://github.com/microsoft/onnxruntime |
| OpenCV | image preprocessing | Apache-2.0 | https://github.com/opencv/opencv |
| YuNet face detector (OpenCV Zoo) | optional face redaction | MIT | https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet |
| NumPy | arrays / clipboard image packing | BSD-3-Clause | https://github.com/numpy/numpy |
| Pillow | screenshots, image handling | HPND | https://github.com/python-pillow/Pillow |
| huggingface_hub | optional model download | Apache-2.0 | https://github.com/huggingface/huggingface_hub |
| Tcl/Tk | desktop UI | BSD-style | https://www.tcl.tk/software/tcltk/license.html |
| Python | runtime | PSF-2.0 | https://docs.python.org/3/license.html |
| PyInstaller | executable packaging | GPL-2.0-or-later with bootloader exception | https://pyinstaller.org/en/stable/license.html |
| NSIS | Windows installer | zlib/libpng-style | https://nsis.sourceforge.io/License |

The application source is licensed under Apache-2.0 (see LICENSE). The OCR
model weights are distributed under their own modified OpenRAIL-M license (see
LICENSE-INDRA-MODELS.txt); they are not covered by the application's Apache-2.0
license. The release installer includes a license page with this notice.

If you redistribute a build that contains the model weights, keep the model
license, attribution, and use restrictions with it.
