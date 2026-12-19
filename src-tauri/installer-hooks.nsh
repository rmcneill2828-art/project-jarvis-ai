; JARVIS installer hooks (ESR-0063 WP7, EIP-ESR0063-007 F3, EBG-0202).
;
; On Windows the backend is a PyInstaller folder build: jarvis-backend.exe
; beside a folder of its files named for the version, _internal-<version>.
; Tauri's installer overwrites files but never clears a folder, and its
; uninstaller deletes only the files of its own version, so these hooks:
;
;  * before installing or uninstalling, close JARVIS (Tauri's own check),
;    then wait up to 10 s for jarvis-backend.exe to be free. The backend
;    also runs on its own as the PIN reset command, which Tauri's check does
;    not see. If it is still in use, stop before anything is changed.
;  * after installing, delete other versions' _internal-* folders. An
;    install interrupted before this point leaves the old program working
;    with its own folder, or the new one with its own. (A click-through
;    upgrade may first run the old uninstaller; stopping after that leaves
;    JARVIS uninstalled until the installer is run again.)
;  * after uninstalling, delete every _internal-* folder.
;
; Only a real folder (not a link or junction) holding PyInstaller's
; base_library.zip is ever deleted.

!macro JARVIS_BACKEND_FUNCTIONS UN

Function ${UN}JarvisWaitForBackend
  Push $0
  Push $1
  StrCpy $1 0
  check:
    IfFileExists "$INSTDIR\jarvis-backend.exe" 0 free
    ; Windows refuses to open a running program's file for writing.
    ClearErrors
    FileOpen $0 "$INSTDIR\jarvis-backend.exe" a
    IfErrors busy
    FileClose $0
    Goto free
  busy:
    IntOp $1 $1 + 1
    IntCmp $1 20 stop 0 stop
    Sleep 500
    Goto check
  stop:
    Pop $1
    Pop $0
    ; Plain "JARVIS": this file is included before Tauri defines PRODUCTNAME
    ; (implementation review, Antigravity L1).
    MessageBox MB_ICONSTOP "Part of JARVIS is still running, such as the PIN reset command in a Command Prompt or PowerShell window. Close it, then run this again. If nothing is open, wait a minute first: a virus scan can hold the file for a short time." /SD IDOK
    Abort "Part of JARVIS is still running."
  free:
  Pop $1
  Pop $0
FunctionEnd

; Input on the stack: the folder name to keep, or "" to delete them all.
Function ${UN}JarvisRemoveBackendFolders
  Exch $2
  Push $0
  Push $1
  Push $3
  ClearErrors
  FindFirst $0 $1 "$INSTDIR\_internal-*"
  loop:
    StrCmp $1 "" done
    StrCmp $1 $2 next
    ; A real folder only: FILE_ATTRIBUTE_DIRECTORY set, REPARSE_POINT not.
    System::Call 'kernel32::GetFileAttributesW(w "$INSTDIR\$1") i .r3'
    IntCmp $3 -1 next
    IntOp $3 $3 & 0x410
    IntCmp $3 0x10 0 next next
    IfFileExists "$INSTDIR\$1\base_library.zip" 0 next
    RMDir /r "$INSTDIR\$1"
  next:
    FindNext $0 $1
    Goto loop
  done:
  FindClose $0
  Pop $3
  Pop $1
  Pop $0
  Pop $2
FunctionEnd

!macroend

!insertmacro JARVIS_BACKEND_FUNCTIONS ""
!insertmacro JARVIS_BACKEND_FUNCTIONS "un."

!macro NSIS_HOOK_PREINSTALL
  ; Tauri runs this same check again straight after; it is needed here too,
  ; so that closing JARVIS also ends its backend before the wait below.
  !insertmacro CheckIfAppIsRunning "$INSTDIR\${MAINBINARYNAME}.exe" "${PRODUCTNAME}"
  Call JarvisWaitForBackend
!macroend

!macro NSIS_HOOK_POSTINSTALL
  Push "_internal-${VERSION}"
  Call JarvisRemoveBackendFolders
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro CheckIfAppIsRunning "$INSTDIR\${MAINBINARYNAME}.exe" "${PRODUCTNAME}"
  Call un.JarvisWaitForBackend
!macroend

!macro NSIS_HOOK_POSTUNINSTALL
  Push ""
  Call un.JarvisRemoveBackendFolders
  RMDir "$INSTDIR"
!macroend
