@echo off
rem Push images built by build-images.cmd. Log in first, with a token that has the
rem write:packages scope (docker prompts for it as the password):
rem
rem   docker login ghcr.io -u aiosa
rem
rem   scripts\push-images.cmd                   both
rem   scripts\push-images.cmd frontend          one
setlocal

call "%~dp0images.env.cmd" %* || exit /b 2

rem Check them all first, so a missing build does not leave a half-done release.
for %%n in (%IMAGES%) do (
  call :check %%n || exit /b 1
)
for %%n in (%IMAGES%) do (
  call :push %%n || exit /b 1
)
exit /b 0

:check
set "IMAGE=%IMAGE_REGISTRY%/kantanji-%1:%IMAGE_VERSION%"
call docker image inspect "%IMAGE%" >nul 2>&1
if errorlevel 1 (
  echo %IMAGE% is not built. Run scripts\build-images.cmd first. 1>&2
  exit /b 1
)
exit /b 0

:push
set "IMAGE=%IMAGE_REGISTRY%/kantanji-%1:%IMAGE_VERSION%"
echo ==^> Pushing %IMAGE%
call docker push "%IMAGE%"
exit /b
