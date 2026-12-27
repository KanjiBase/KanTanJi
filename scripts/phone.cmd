@echo off
rem Build KanTanJi and install it on the connected phone; options are in phone.sh.
"%ProgramFiles%\Git\bin\bash.exe" "%~dp0phone.sh" %*
exit /b %ERRORLEVEL%
