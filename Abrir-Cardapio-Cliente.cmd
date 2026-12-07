@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "modo="
if /i "%~1"=="--teste" set "modo=--teste"
".venv\Scripts\python.exe" -m temakeria.abrir_cliente %modo%
if errorlevel 1 pause
popd
