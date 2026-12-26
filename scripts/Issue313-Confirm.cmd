@echo off
setlocal
set "PSModulePath="
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -NonInteractive -STA -ExecutionPolicy RemoteSigned -File "%~dp0Issue313-Confirm.ps1"
if not "%errorlevel%"=="0" (
  echo The confirmation did not finish normally. Check the run records before another attempt.
  pause
  exit /b 1
)
