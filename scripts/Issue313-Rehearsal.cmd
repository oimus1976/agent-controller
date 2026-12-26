@echo off
setlocal
set "PSModulePath="
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -STA -ExecutionPolicy RemoteSigned -File "%~dp0Issue313-Rehearsal.ps1"
if errorlevel 1 (
  echo Unable to open the rehearsal. No automatic retry.
  pause
  exit /b 1
)
