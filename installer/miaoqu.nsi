Unicode true
ManifestDPIAware true

!define APP_NAME "秒取 OCR (MiaoQu OCR)"
!define APP_EXE "MiaoQuOCR.exe"
!define APP_VERSION "1.2.10"
!define APP_PUBLISHER "xbbkok"
!define APP_URL "https://github.com/xbbkok/miaoqu-ocr"
!define APP_ID "MiaoQuOCR"
!define REG_UNINST "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_ID}"

Name "${APP_NAME}"
BrandingText "${APP_NAME}"
OutFile "..\dist\MiaoQuOCR-Setup-${APP_VERSION}.exe"
InstallDir "$LOCALAPPDATA\Programs\MiaoQuOCR"
InstallDirRegKey HKCU "${REG_UNINST}" "InstallLocation"
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 64
CRCCheck on
ShowInstDetails show
ShowUninstDetails show

!include "MUI2.nsh"

!define MUI_ABORTWARNING
!define MUI_ICON "..\screen_ocr\assets\app.ico"
!define MUI_UNICON "..\screen_ocr\assets\app.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_PARAMETERS "--background"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "INSTALL_LICENSE.txt"
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH

!insertmacro MUI_LANGUAGE "SimpChinese"
!insertmacro MUI_LANGUAGE "English"

VIProductVersion "1.2.10.0"
VIAddVersionKey /LANG=2052 "ProductName" "秒取 OCR"
VIAddVersionKey /LANG=2052 "CompanyName" "xbbkok"
VIAddVersionKey /LANG=2052 "FileDescription" "秒取 OCR 安装程序"
VIAddVersionKey /LANG=2052 "FileVersion" "1.2.10"
VIAddVersionKey /LANG=2052 "ProductVersion" "1.2.10"
VIAddVersionKey /LANG=2052 "LegalCopyright" "Apache-2.0; OCR model weights OpenRAIL-M"
VIAddVersionKey /LANG=1033 "ProductName" "MiaoQu OCR"
VIAddVersionKey /LANG=1033 "CompanyName" "xbbkok"
VIAddVersionKey /LANG=1033 "FileDescription" "MiaoQu OCR installer"
VIAddVersionKey /LANG=1033 "FileVersion" "1.2.10"
VIAddVersionKey /LANG=1033 "ProductVersion" "1.2.10"
VIAddVersionKey /LANG=1033 "LegalCopyright" "Apache-2.0; OCR model weights OpenRAIL-M"

Function .onInit
  SetShellVarContext current
  !insertmacro MUI_LANGDLL_DISPLAY
FunctionEnd

Function un.onInit
  SetShellVarContext current
FunctionEnd

Section "秒取 OCR (MiaoQu OCR)" SecMain
  SectionIn RO
  SetOutPath "$INSTDIR"
  File /r "..\dist\MiaoQuOCR\*.*"
  File /oname=$INSTDIR\README.md "..\README.md"
  File /oname=$INSTDIR\README_EN.md "..\README_EN.md"

  WriteUninstaller "$INSTDIR\Uninstall.exe"

  CreateDirectory "$SMPROGRAMS\秒取 OCR"
  CreateShortCut "$SMPROGRAMS\秒取 OCR\秒取 OCR.lnk" "$INSTDIR\${APP_EXE}"
  CreateShortCut "$SMPROGRAMS\秒取 OCR\卸载 秒取 OCR.lnk" "$INSTDIR\Uninstall.exe"

  WriteRegStr HKCU "${REG_UNINST}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKCU "${REG_UNINST}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKCU "${REG_UNINST}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKCU "${REG_UNINST}" "DisplayIcon" "$INSTDIR\${APP_EXE}"
  WriteRegStr HKCU "${REG_UNINST}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${REG_UNINST}" "URLInfoAbout" "${APP_URL}"
  WriteRegStr HKCU "${REG_UNINST}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${REG_UNINST}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKCU "${REG_UNINST}" "NoModify" 1
  WriteRegDWORD HKCU "${REG_UNINST}" "NoRepair" 1
SectionEnd

Section "桌面快捷方式 / Desktop shortcut" SecDesktop
  CreateShortCut "$DESKTOP\秒取 OCR.lnk" "$INSTDIR\${APP_EXE}"
SectionEnd

Section /o "开机启动（后台） / Start with Windows" SecStartup
  CreateShortCut "$SMSTARTUP\秒取 OCR.lnk" "$INSTDIR\${APP_EXE}" "--background"
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecMain} "主程序、开始菜单快捷方式和卸载程序 / Main application, Start Menu shortcuts and uninstaller."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesktop} "在桌面创建快捷方式 / Create a desktop shortcut."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecStartup} "登录 Windows 后以后台模式启动 / Start in the system tray at Windows sign-in."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Section "Uninstall"
  Delete "$SMPROGRAMS\秒取 OCR\秒取 OCR.lnk"
  Delete "$SMPROGRAMS\秒取 OCR\卸载 秒取 OCR.lnk"
  RMDir "$SMPROGRAMS\秒取 OCR"
  Delete "$DESKTOP\秒取 OCR.lnk"
  Delete "$SMSTARTUP\秒取 OCR.lnk"
  DeleteRegKey HKCU "${REG_UNINST}"
  RMDir /r "$INSTDIR"
SectionEnd


