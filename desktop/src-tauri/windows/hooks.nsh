!macro NSIS_HOOK_PREINSTALL
  nsExec::ExecToLog 'taskkill /F /IM brosnap-backend.exe'
  Sleep 500
!macroend

!macro NSIS_HOOK_POSTINSTALL
  CreateShortCut "$DESKTOP\BroSnap.lnk" "$INSTDIR\BroSnap.exe"
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  nsExec::ExecToLog 'taskkill /F /IM brosnap-backend.exe'
  Delete "$DESKTOP\BroSnap.lnk"
!macroend
