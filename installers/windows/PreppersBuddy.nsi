; Prepper's Buddy - Windows setup wizard (build on Linux or Windows with: makensis PreppersBuddy.nsi)
; Per-user install, so no admin password is needed.

Unicode true
!include "MUI2.nsh"
!include "LogicLib.nsh"

!define APPNAME "Prepper's Buddy"
!define VERSION "1.0"
!define UNINSTKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\PreppersBuddy"

Name "${APPNAME}"
OutFile "PreppersBuddy-Setup-Windows.exe"
InstallDir "$LOCALAPPDATA\Programs\PreppersBuddy"
InstallDirRegKey HKCU "Software\PreppersBuddy" "InstallDir"
RequestExecutionLevel user
SetCompressor /SOLID lzma
ShowInstDetails show
BrandingText "${APPNAME} ${VERSION}"
VIProductVersion "1.0.0.0"
VIAddVersionKey "ProductName" "${APPNAME}"
VIAddVersionKey "FileDescription" "${APPNAME} setup"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "CompanyName" "Prepper's Buddy"
VIAddVersionKey "LegalCopyright" "Prepper's Buddy"

!define MUI_ICON "icon.ico"
!define MUI_UNICON "icon.ico"
!define MUI_ABORTWARNING
!define MUI_COMPONENTSPAGE_SMALLDESC

!define MUI_WELCOMEPAGE_TITLE "Set up ${APPNAME}"
!define MUI_WELCOMEPAGE_TEXT "${APPNAME} answers survival and first aid questions with no internet.$\r$\n$\r$\nThis setup needs internet once, to download the AI (0.5 to 1.6 GB). After that everything works offline.$\r$\n$\r$\nClick Next to continue."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES

!define MUI_FINISHPAGE_TITLE "${APPNAME} is ready"
!define MUI_FINISHPAGE_TEXT "You'll find it on your desktop and in the Start menu.$\r$\n$\r$\nTo use it on your phone, open Start menu > ${APPNAME} for phone (Wi-Fi)."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchApp
!define MUI_FINISHPAGE_RUN_TEXT "Open ${APPNAME} now"
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "English"

Var Models
Var Curl
Var Tar

Function LaunchApp
  SetOutPath "$INSTDIR\app"
  Exec '"$INSTDIR\python\pythonw.exe" "$INSTDIR\app\buddy.py"'
FunctionEnd

Function .onInit
  StrCpy $Models ""
  ; Windows' own curl.exe and tar.exe. This setup is a 32-bit program, so look in the
  ; real 64-bit system folder first.
  StrCpy $Curl "$WINDIR\Sysnative\curl.exe"
  IfFileExists $Curl +2
    StrCpy $Curl "$SYSDIR\curl.exe"
  StrCpy $Tar "$WINDIR\Sysnative\tar.exe"
  IfFileExists $Tar +2
    StrCpy $Tar "$SYSDIR\tar.exe"
  IfFileExists $Curl +3
    MessageBox MB_ICONSTOP "This setup needs Windows 10 (version 1803 or newer) or Windows 11."
    Abort
FunctionEnd

; Close a copy that's already open, so its files can be replaced.
!macro CloseRunningApp
  nsExec::Exec '"$SYSDIR\curl.exe" --silent --max-time 2 http://127.0.0.1:8090/api/quit'
  Pop $0
  Sleep 1000
!macroend

Section "!${APPNAME} (required)" SecApp
  SectionIn RO
  !insertmacro CloseRunningApp

  SetOutPath "$INSTDIR"
  File "icon.ico"
  File "README.txt"
  SetOutPath "$INSTDIR\app"
  File /r /x "__pycache__" /x "*.gguf" /x "bin" "..\..\app\*.*"

  ; Shortcuts
  SetOutPath "$INSTDIR\app"
  CreateShortcut "$DESKTOP\${APPNAME}.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\app\buddy.py"' "$INSTDIR\icon.ico"
  CreateDirectory "$SMPROGRAMS\${APPNAME}"
  CreateShortcut "$SMPROGRAMS\${APPNAME}\${APPNAME}.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\app\buddy.py"' "$INSTDIR\icon.ico"
  CreateShortcut "$SMPROGRAMS\${APPNAME}\${APPNAME} for phone (Wi-Fi).lnk" "$INSTDIR\python\python.exe" '"$INSTDIR\app\buddy.py" --lan --no-window' "$INSTDIR\icon.ico"
  CreateShortcut "$SMPROGRAMS\${APPNAME}\Uninstall ${APPNAME}.lnk" "$INSTDIR\Uninstall.exe"

  ; Add/Remove Programs entry
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\PreppersBuddy" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayName" "${APPNAME}"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayIcon" "$INSTDIR\icon.ico"
  WriteRegStr HKCU "${UNINSTKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${UNINSTKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTKEY}" "NoRepair" 1
  ; Python plus the AI engine, in KB
  AddSize 60000
SectionEnd

Section "Smart AI (better answers, 1.1 GB download)" SecSmart
  StrCpy $Models "$Models,smart"
  AddSize 1100000
SectionEnd

Section /o "Fast AI (for slow PCs, 0.5 GB download)" SecFast
  StrCpy $Models "$Models,fast"
  AddSize 480000
SectionEnd

; Runs last. Gets Python, then the AI engine and the AI you picked, with progress in the box above.
; Uses only Windows' own curl.exe and tar.exe (built into Windows 10 and 11), no scripts.
Function GetPython
  IfFileExists "$INSTDIR\python\python.exe" got
  CreateDirectory "$INSTDIR\python"
  StrCpy $1 "$TEMP\preppers-buddy-python.zip"
  DetailPrint "Getting Python 3.12 from python.org (11 MB)..."
  nsExec::ExecToLog '"$Curl" -L --fail --silent --show-error -o "$1" https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip'
  Pop $0
  ${If} $0 != "0"
    nsExec::ExecToLog '"$Curl" -L --fail --silent --show-error -o "$1" https://www.python.org/ftp/python/3.12.8/python-3.12.8-embed-amd64.zip'
    Pop $0
  ${EndIf}
  ${If} $0 != "0"
    Return
  ${EndIf}
  nsExec::ExecToLog '"$Tar" -xf "$1" -C "$INSTDIR\python"'
  Pop $0
  Delete "$1"
  ; Let this Python find the app's files that sit next to buddy.py.
  FindFirst $2 $3 "$INSTDIR\python\python3*._pth"
  ${If} $3 != ""
    FileOpen $4 "$INSTDIR\python\$3" a
    FileSeek $4 0 END
    FileWrite $4 "$\r$\n..\app$\r$\n"
    FileClose $4
  ${EndIf}
  FindClose $2
  got:
FunctionEnd

Section "-Download" SecDownload
  retry:
  DetailPrint "Downloading. Keep this window open."
  Call GetPython
  IfFileExists "$INSTDIR\python\python.exe" +4
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Python couldn't be downloaded, and ${APPNAME} needs it to run.$\r$\n$\r$\nCheck the internet connection, then click Retry." IDRETRY retry
    Abort "Setup stopped: Python couldn't be downloaded."
  DetailPrint "Python: done"
  DetailPrint "Getting the AI engine and the AI you picked. The AI is a big download, so this can take a while..."
  nsExec::ExecToLog '"$INSTDIR\python\python.exe" -u "$INSTDIR\app\buddy.py" --setup "$Models"'
  Pop $0
  ${If} $0 == "0"
    DetailPrint "All set."
  ${Else}
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "The AI didn't finish downloading.$\r$\n$\r$\nClick Retry to try again, or Cancel to finish now and download it later from the app's welcome screen (the field guide works without it)." IDRETRY retry
  ${EndIf}
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecApp} "The app, the field guide and the offline encyclopedia."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecSmart} "Better answers. Best for most laptops."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecFast} "Quicker answers on slow or old PCs."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Section "Uninstall"
  !insertmacro CloseRunningApp
  Delete "$DESKTOP\${APPNAME}.lnk"
  RMDir /r "$SMPROGRAMS\${APPNAME}"
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\python"
  Delete "$INSTDIR\icon.ico"
  Delete "$INSTDIR\README.txt"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UNINSTKEY}"
  DeleteRegKey HKCU "Software\PreppersBuddy"
SectionEnd
