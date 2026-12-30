@echo off
rem Build KanTanJi and install it on the connected phone; options and settings are in phone.sh.
rem Runs it with Git for Windows' bash, found next to git on PATH, or with PHONE_BASH if set.
rem Not just any bash on PATH: C:\Windows\System32\bash.exe is WSL, which has no Windows tools.
setlocal
if defined PHONE_BASH goto run
for /f "delims=" %%g in ('where git 2^>nul') do (
  if exist "%%~dpg..\bin\bash.exe" (set "PHONE_BASH=%%~dpg..\bin\bash.exe" & goto run)
  if exist "%%~dpg..\..\bin\bash.exe" (set "PHONE_BASH=%%~dpg..\..\bin\bash.exe" & goto run)
)
echo Git for Windows was not found on PATH. Install it, or set PHONE_BASH to its bin\bash.exe. 1>&2
exit /b 2

:run
"%PHONE_BASH%" "%~dp0phone.sh" %*
exit /b %ERRORLEVEL%
