@echo off
setlocal
pushd "%~dp0" || goto falha_pasta

if not exist ".venv\Scripts\python.exe" goto falta_instalacao
".venv\Scripts\python.exe" -m temakeria backup
if errorlevel 1 goto falha
popd
pause
exit /b 0

:falta_instalacao
echo Abra Iniciar-Temakeria.cmd e configure a senha antes de fazer backup.
:falha
popd
pause
exit /b 1

:falha_pasta
echo Nao foi possivel abrir a pasta do projeto.
pause
exit /b 1
