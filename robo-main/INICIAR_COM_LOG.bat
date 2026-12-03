@echo off
setlocal
cd /d "%~dp0"
if not exist dados_locais mkdir dados_locais
where python >nul 2>&1
if errorlevel 1 (
  echo Python nao encontrado. Ative o ambiente Python que voce ja usa no robo.
  pause
  exit /b 1
)
echo Iniciando Robertron. Log: dados_locais\servidor_debug.log
powershell -NoProfile -Command "& python -X faulthandler -u iniciar_servidor.py 2>&1 | Tee-Object -FilePath 'dados_locais\servidor_debug.log' -Append; exit $LASTEXITCODE"
echo Servidor encerrado. Codigo: %errorlevel%
echo Consulte dados_locais\servidor_debug.log antes de fechar.
pause
