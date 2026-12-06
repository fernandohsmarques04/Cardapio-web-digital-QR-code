@echo off
setlocal DisableDelayedExpansion
title Temakeria do Igor
pushd "%~dp0" || goto falha_pasta

if not exist "requirements.txt" goto pasta_incompleta
if not exist "temakeria\__main__.py" goto pasta_incompleta
if /i "%~1"=="--automatico" goto automatico
if exist ".venv\Scripts\python.exe" goto dependencias
py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))"
if errorlevel 1 goto falta_python
echo Preparando o ambiente da Temakeria...
py -3 -m venv .venv
if errorlevel 1 goto falha

:dependencias
".venv\Scripts\python.exe" -c "from importlib.metadata import version; from pathlib import Path; import sys; pins = (line.split('==') for line in Path('requirements.txt').read_text().splitlines() if line.strip()); sys.exit(any(version(package) != pin for package, pin in pins))" >nul 2>&1
if not errorlevel 1 goto iniciar
echo Instalando as dependencias da Temakeria...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto falha

:iniciar
if /i "%~1"=="--configurar-pedidos" goto configurar_pedidos
if /i "%~1"=="--teste-pedidos" goto testar_pedidos
if /i "%~1"=="--recuperar-catalogo" goto recuperar_catalogo
".venv\Scripts\python.exe" -m temakeria serve --setup-admin --local-access --open-panel
if errorlevel 1 goto falha
popd
exit /b 0

:configurar_pedidos
".venv\Scripts\python.exe" -m temakeria configurar-pedidos
if errorlevel 1 goto falha
popd
pause
exit /b 0

:testar_pedidos
".venv\Scripts\python.exe" -m temakeria serve --demo-orders --setup-admin --local-access --open-panel
if errorlevel 1 goto falha
popd
exit /b 0

:recuperar_catalogo
".venv\Scripts\python.exe" -m temakeria recuperar-catalogo
if errorlevel 1 goto falha
popd
pause
exit /b 0

:automatico
if not exist "data" mkdir "data"
if not exist "data\" goto falha_log
>> "data\inicio-automatico.log" echo [%date% %time%] Iniciando Temakeria.
if errorlevel 1 goto falha_log
".venv\Scripts\python.exe" -u -m temakeria serve --local-access >> "data\inicio-automatico.log" 2>&1
set "TEMAKERIA_EXIT=%errorlevel%"
>> "data\inicio-automatico.log" echo [%date% %time%] Processo encerrado com codigo %TEMAKERIA_EXIT%.
popd
exit /b %TEMAKERIA_EXIT%

:falha_log
echo Nao foi possivel gravar data\inicio-automatico.log. Confira as permissoes da pasta.
popd
exit /b 1

:falta_python
echo Instale o Python 3.11 ou mais recente com o comando py habilitado.
goto falha

:falha
echo.
echo A Temakeria parou. Confira a mensagem acima.
popd
pause
exit /b 1

:pasta_incompleta
echo A pasta do sistema esta incompleta.
echo Clique com o botao direito no arquivo ZIP e escolha "Extrair Tudo".
echo Na pasta extraida, abra Iniciar-Temakeria.cmd ao lado de requirements.txt.
popd
pause
exit /b 1

:falha_pasta
echo Nao foi possivel abrir a pasta do projeto. Extraia o ZIP antes de iniciar.
pause
exit /b 1
