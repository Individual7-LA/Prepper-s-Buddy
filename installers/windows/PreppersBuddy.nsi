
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
!define MUI_WELCOMEPAGE_TEXT "Offline survival AI.$\r$\n$\r$\nSetup needs internet once to download the AI."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES

!define MUI_FINISHPAGE_TITLE "${APPNAME} is ready"
!define MUI_FINISHPAGE_TEXT "It's on your desktop and in the Start menu."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchApp
!define MUI_FINISHPAGE_RUN_TEXT "Open it now"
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

!macro CloseRunningApp
  IfFileExists "$INSTDIR\app\quit.token" 0 +7
    FileOpen $1 "$INSTDIR\app\quit.token" r
    FileRead $1 $2
    FileClose $1
    nsExec::Exec '"$SYSDIR\curl.exe" --silent --max-time 2 -X POST -H "X-Buddy-Token: $2" http://127.0.0.1:8090/api/quit'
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
  SetOutPath "$INSTDIR\app\lib"
  File /r /x "__pycache__" "lib\*.*"

  SetOutPath "$INSTDIR\app"
  CreateShortcut "$DESKTOP\${APPNAME}.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\app\buddy.py"' "$INSTDIR\icon.ico"
  CreateDirectory "$SMPROGRAMS\${APPNAME}"
  CreateShortcut "$SMPROGRAMS\${APPNAME}\${APPNAME}.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\app\buddy.py"' "$INSTDIR\icon.ico"
  CreateShortcut "$SMPROGRAMS\${APPNAME}\${APPNAME} for phone (Wi-Fi).lnk" "$INSTDIR\python\python.exe" '"$INSTDIR\app\buddy.py" --lan --no-window' "$INSTDIR\icon.ico"
  CreateShortcut "$SMPROGRAMS\${APPNAME}\Uninstall ${APPNAME}.lnk" "$INSTDIR\Uninstall.exe"

  WriteUninstaller "$INSTDIR\Uninstall.exe"
  WriteRegStr HKCU "Software\PreppersBuddy" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayName" "${APPNAME}"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayIcon" "$INSTDIR\icon.ico"
  WriteRegStr HKCU "${UNINSTKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${UNINSTKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTKEY}" "NoRepair" 1
  AddSize 60000
SectionEnd

Section "Buddy AI (1.1 GB)" SecBuddy
  StrCpy $Models "$Models,buddy"
  AddSize 1100000
SectionEnd

Function GetPython
  IfFileExists "$INSTDIR\python\python.exe" got
  CreateDirectory "$INSTDIR\python"
  StrCpy $1 "$TEMP\preppers-buddy-python.zip"
  DetailPrint "Getting Python..."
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
  DetailPrint "Downloading..."
  Call GetPython
  IfFileExists "$INSTDIR\python\python.exe" +4
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Couldn't download Python. Check the internet and click Retry." IDRETRY retry
    Abort "Setup stopped: Python couldn't be downloaded."
  DetailPrint "Python: done"
  DetailPrint "Getting the AI (this can take a while)..."
  nsExec::ExecToLog '"$INSTDIR\python\python.exe" -u "$INSTDIR\app\buddy.py" --setup "$Models"'
  Pop $0
  ${If} $0 == "0"
    DetailPrint "All set."
  ${Else}
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "The AI didn't finish downloading. Retry, or Cancel to get it later in the app." IDRETRY retry
  ${EndIf}
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecApp} "The app and offline guide."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecBuddy} "The AI trained on the field guide. Answers offline."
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
