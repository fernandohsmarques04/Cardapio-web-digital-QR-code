@echo off
setlocal
pushd "%~dp0" || goto falha
if not exist ".venv\Scripts\python.exe" goto nao_iniciado
if /i "%~1"=="--teste" (
    set "TEMAKERIA_ADMIN_PORT=8181"
    ".venv\Scripts\python.exe" -m temakeria abrir-painel --demo-orders
) else (
    ".venv\Scripts\python.exe" -m temakeria abrir-painel
)
if errorlevel 1 goto erro
popd
exit /b 0
:nao_iniciado
echo Abra Iniciar-Temakeria.cmd primeiro.
:erro
popd
:falha
pause
exit /b 1
