@echo off
setlocal
if not exist "%~dp0tools\local\make\bin\make.exe" goto missing
if not exist "%~dp0.venv\env\Scripts\python.exe" goto missing
pushd "%~dp0" || exit /b 1
"tools\local\make\bin\make.exe" %*
set "BUILD_EXIT=%errorlevel%"
popd
exit /b %BUILD_EXIT%

:missing
echo Run scripts\setup-dev.ps1 before building Arcade3. 1>&2
exit /b 1
