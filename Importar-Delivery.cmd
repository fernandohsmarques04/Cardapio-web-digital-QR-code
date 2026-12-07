@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" goto falta_instalacao

echo Encerre o sistema antes de continuar.
echo A importacao cria um backup e adiciona os pratos como indisponiveis.
choice /C SN /N /M "Importar o cardapio do Delivery In Box agora? [S/N] "
if errorlevel 2 goto cancelar
if not errorlevel 1 goto cancelar

".venv\Scripts\python.exe" -m temakeria.importar_delivery
set "TEMAKERIA_STATUS=%errorlevel%"
popd
pause
exit /b %TEMAKERIA_STATUS%

:falta_instalacao
echo Abra Iniciar-Temakeria.cmd e configure o painel antes de importar.
popd
pause
exit /b 1

:cancelar
popd
exit /b 0
