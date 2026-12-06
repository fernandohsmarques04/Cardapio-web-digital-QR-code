@echo off
setlocal
if not exist "%~dp0Iniciar-Temakeria.cmd" (
    echo Clique com o botao direito no ZIP, escolha "Extrair Tudo" e abra o arquivo na pasta extraida.
    pause
    exit /b 1
)
call "%~dp0Iniciar-Temakeria.cmd" --configurar-pedidos
exit /b %errorlevel%
