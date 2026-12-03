@echo off
setlocal
cd /d "%~dp0.." || exit /b 1
if not exist dados_locais mkdir dados_locais
if not exist dados_locais (
  echo Nao foi possivel criar dados_locais para o log.
  pause
  exit /b 1
)
set "ROBERTRON_PYTHON=%~1"
if not defined ROBERTRON_PYTHON if defined VIRTUAL_ENV set "ROBERTRON_PYTHON=%VIRTUAL_ENV%\Scripts\python.exe"
if not defined ROBERTRON_PYTHON if exist ".venv\Scripts\python.exe" set "ROBERTRON_PYTHON=.venv\Scripts\python.exe"
if not defined ROBERTRON_PYTHON set "ROBERTRON_PYTHON=python"
if not defined OPENBLAS_NUM_THREADS set "OPENBLAS_NUM_THREADS=1"
echo Painel: http://127.0.0.1:3000/painel/app/
echo Log: dados_locais\servidor_debug.log
powershell -NoProfile -Command "$ErrorActionPreference = 'Continue'; $global:LASTEXITCODE = 1; & $env:ROBERTRON_PYTHON -X faulthandler -u executavel/iniciar.py 2>&1 | ForEach-Object { $_.ToString() } | Tee-Object -FilePath 'dados_locais/servidor_debug.log' -Append; exit $LASTEXITCODE"
set "ROBERTRON_SAIDA=%errorlevel%"
echo Servidor encerrado. Codigo: %ROBERTRON_SAIDA%
pause
exit /b %ROBERTRON_SAIDA%
