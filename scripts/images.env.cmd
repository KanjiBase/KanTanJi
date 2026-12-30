@echo off
rem Shared by build-images.cmd and push-images.cmd; called with their arguments.
rem
rem   IMAGE_VERSION   tag of both images (default below)
rem   IMAGE_REGISTRY  registry and owner (default ghcr.io/aiosa)
rem   IMAGE_PLATFORM  target platform (default linux/amd64)

if not defined IMAGE_VERSION set "IMAGE_VERSION=0.0.3"
if not defined IMAGE_REGISTRY set "IMAGE_REGISTRY=ghcr.io/aiosa"
if not defined IMAGE_PLATFORM set "IMAGE_PLATFORM=linux/amd64"

for %%i in ("%~dp0..") do set "REPO_ROOT=%%~fi"

rem No arguments means both images; anything else must name one.
set "IMAGES=%*"
if not defined IMAGES set "IMAGES=backend frontend"
for %%n in (%IMAGES%) do (
  if not "%%n"=="backend" if not "%%n"=="frontend" (
    echo Unknown image '%%n'. Use: backend, frontend 1>&2
    exit /b 2
  )
)
exit /b 0
