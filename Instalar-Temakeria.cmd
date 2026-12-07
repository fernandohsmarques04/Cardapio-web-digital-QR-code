@echo off
setlocal
call "%~dp0Iniciar-Temakeria.cmd" --instalar
if errorlevel 1 exit /b 1
echo Inicie pelo arquivo Iniciar-Temakeria.cmd.
if /i not "%~1"=="--silencioso" pause
