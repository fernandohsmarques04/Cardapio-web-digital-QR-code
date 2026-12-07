@echo off
setlocal DisableDelayedExpansion
title Temakeria do Igor
pushd "%~dp0" || goto falha_pasta

if not exist "requirements.txt" goto pasta_incompleta
if not exist "temakeria\__main__.py" goto pasta_incompleta
if /i "%~1"=="--automatico" goto automatico
if not exist ".venv\Scripts\python.exe" goto preparar
".venv\Scripts\python.exe" -c "import sys; sys.exit(sys.version_info < (3, 11) or sys.prefix == sys.base_prefix)" >nul 2>&1
if not errorlevel 1 goto dependencias

:preparar
py -3 -c "import sys; sys.exit(sys.version_info < (3, 11))"
if errorlevel 1 goto falta_python
echo Preparando o ambiente da Temakeria...
py -3 -m venv .venv
if errorlevel 1 goto falha

:dependencias
call :conferir >nul 2>&1
if not errorlevel 1 goto iniciar
echo Instalando as dependencias da Temakeria...
".venv\Scripts\python.exe" -m pip --version >nul 2>&1
if errorlevel 1 ".venv\Scripts\python.exe" -m ensurepip --upgrade
if errorlevel 1 goto falha
".venv\Scripts\python.exe" -m pip --disable-pip-version-check install --no-input -r requirements.txt
if errorlevel 1 goto falha
call :conferir
if errorlevel 1 goto falha

:iniciar
if /i "%~1"=="--instalar" (
    echo Dependencias verificadas. Para trazer o catalogo abra Recuperar-Catalogo.cmd antes do primeiro inicio.
    popd
    exit /b 0
)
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
".venv\Scripts\python.exe" -m temakeria serve --demo-orders --public-port 8180 --admin-port 8181 --setup-admin --local-access --open-panel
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
call :servir_automatico >> "data\inicio-automatico.log" 2>&1
set "TEMAKERIA_EXIT=%errorlevel%"
>> "data\inicio-automatico.log" echo [%date% %time%] Processo encerrado com codigo %TEMAKERIA_EXIT%.
popd
exit /b %TEMAKERIA_EXIT%

:conferir
".venv\Scripts\python.exe" temakeria\verificar_dependencias.py
exit /b %errorlevel%

:servir_automatico
call :conferir
if errorlevel 1 (
    echo Dependencias ausentes ou desatualizadas. Abra Iniciar-Temakeria.cmd manualmente com internet.
    exit /b 1
)
if not exist "data\temakeria.sqlite3" (
    echo Catalogo ausente. Use Recuperar-Catalogo.cmd ou abra Iniciar-Temakeria.cmd para preparar o painel.
    exit /b 1
)
".venv\Scripts\python.exe" -u -m temakeria serve --local-access
exit /b %errorlevel%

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
