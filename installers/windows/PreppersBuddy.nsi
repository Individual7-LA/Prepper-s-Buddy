Unicode true
!include "MUI2.nsh"

!define APPNAME "Prepper's Buddy"
!define VERSION "2.0"
!define UNINSTKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\PreppersBuddy"

Name "${APPNAME}"
OutFile "PreppersBuddy-Setup-Windows.exe"
InstallDir "$LOCALAPPDATA\Programs\PreppersBuddy"
RequestExecutionLevel user
SetCompressor /SOLID lzma
BrandingText "${APPNAME} ${VERSION}"
VIProductVersion "2.0.0.0"
VIAddVersionKey "ProductName" "${APPNAME}"
VIAddVersionKey "FileDescription" "${APPNAME} setup"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "CompanyName" "Prepper's Buddy"
VIAddVersionKey "LegalCopyright" "Prepper's Buddy"

!define MUI_ICON "icon.ico"
!define MUI_UNICON "icon.ico"
!define MUI_WELCOMEPAGE_TITLE "Install ${APPNAME}"
!define MUI_WELCOMEPAGE_TEXT "An offline survival helper for your PC.$\r$\n$\r$\nClick Install. The first time you open it, it offers to download Buddy AI (1.1 GB, one time)."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "${APPNAME} is installed"
!define MUI_FINISHPAGE_TEXT "It's in the Start menu and on your desktop."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchApp
!define MUI_FINISHPAGE_RUN_TEXT "Open ${APPNAME} now"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Function LaunchApp
  SetOutPath "$INSTDIR\app"
  Exec '"$INSTDIR\python\pythonw.exe" -s -E "$INSTDIR\app\desktop.py"'
FunctionEnd

Section "Install"
  CreateDirectory "$LOCALAPPDATA\PreppersBuddy\models"
  IfFileExists "$INSTDIR\app\models\prepperbuddy-1.7b-q4_k_m.gguf" 0 +3
    IfFileExists "$LOCALAPPDATA\PreppersBuddy\models\prepperbuddy-1.7b-q4_k_m.gguf" +2 0
      Rename "$INSTDIR\app\models\prepperbuddy-1.7b-q4_k_m.gguf" "$LOCALAPPDATA\PreppersBuddy\models\prepperbuddy-1.7b-q4_k_m.gguf"
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\bin"
  SetOutPath "$INSTDIR"
  File /r "payload\python"
  File /r "payload\app"
  File "icon.ico"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  Delete "$DESKTOP\${APPNAME} (phone over Wi-Fi).lnk"
  RMDir /r "$SMPROGRAMS\${APPNAME}"
  SetOutPath "$INSTDIR\app"
  CreateShortcut "$DESKTOP\${APPNAME}.lnk" "$INSTDIR\python\pythonw.exe" '-s -E "$INSTDIR\app\desktop.py"' "$INSTDIR\icon.ico" 0
  CreateShortcut "$SMPROGRAMS\${APPNAME}.lnk" "$INSTDIR\python\pythonw.exe" '-s -E "$INSTDIR\app\desktop.py"' "$INSTDIR\icon.ico" 0
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayName" "${APPNAME}"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTKEY}" "Publisher" "Prepper's Buddy"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayIcon" "$INSTDIR\icon.ico"
  WriteRegStr HKCU "${UNINSTKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${UNINSTKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTKEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\${APPNAME}.lnk"
  Delete "$SMPROGRAMS\${APPNAME}.lnk"
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\python"
  Delete "$INSTDIR\icon.ico"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  RMDir /r "$LOCALAPPDATA\PreppersBuddy"
  DeleteRegKey HKCU "${UNINSTKEY}"
SectionEnd
