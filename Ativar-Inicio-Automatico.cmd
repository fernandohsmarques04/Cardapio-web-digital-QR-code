@echo off
setlocal
if not exist "%~dp0.venv\Scripts\python.exe" goto falta_instalacao
if not exist "%~dp0data\temakeria.sqlite3" goto falta_instalacao

set "TEMAKERIA_INICIADOR=%~dp0Iniciar-Temakeria.cmd"
powershell.exe -NoLogo -NoProfile -Command "$ErrorActionPreference = 'Stop'; $startup = [Environment]::GetFolderPath('Startup'); if (-not $startup) { throw 'Pasta Inicializar indisponivel' }; New-Item -ItemType Directory -Path $startup -Force | Out-Null; $shell = New-Object -ComObject WScript.Shell; $link = $shell.CreateShortcut((Join-Path $startup 'Temakeria.lnk')); $link.TargetPath = $env:TEMAKERIA_INICIADOR; $link.Arguments = '--automatico'; $link.WorkingDirectory = Split-Path -LiteralPath $env:TEMAKERIA_INICIADOR; $link.WindowStyle = 7; $link.Save()"
if errorlevel 1 goto falha

echo Inicio automatico ativado para este usuario do Windows.
echo O cardapio sera iniciado no proximo login.
pause
exit /b 0

:falta_instalacao
echo Abra Iniciar-Temakeria.cmd e configure a senha antes de ativar.
pause
exit /b 1

:falha
echo Nao foi possivel criar o atalho de inicio automatico.
pause
exit /b 1
