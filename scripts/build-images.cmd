@echo off
rem Build the images locally.
rem
rem   scripts\build-images.cmd                  both
rem   scripts\build-images.cmd backend          one
rem   set "IMAGE_VERSION=0.0.2"                 then either of the above
setlocal

call "%~dp0images.env.cmd" %* || exit /b 2

for %%n in (%IMAGES%) do (
  call :build %%n || exit /b 1
)
exit /b 0

:build
rem Backend uses the root context: the image takes the shared data\ and kanjibase\ directories.
set "CONTEXT=%REPO_ROOT%\%1"
if "%1"=="backend" set "CONTEXT=%REPO_ROOT%"
set "IMAGE=%IMAGE_REGISTRY%/kantanji-%1:%IMAGE_VERSION%"
echo ==^> Building %IMAGE%
call docker build --platform "%IMAGE_PLATFORM%" -t "%IMAGE%" -f "%REPO_ROOT%\%1\Dockerfile" "%CONTEXT%"
exit /b
