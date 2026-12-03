@echo off
setlocal
cd /d "%~dp0painel_app\celular"
set "IP=192.168.3.10:3000"
set /p "IP=IP e porta do servidor do robo [192.168.3.10:3000]: "
where node >nul 2>nul || (echo Instale o Node.js primeiro. & pause & exit /b 1)
if not defined JAVA_HOME if exist "C:\Robertron\ferramentas\jdk21" set "JAVA_HOME=C:\Robertron\ferramentas\jdk21"
if not defined ANDROID_HOME if exist "%LOCALAPPDATA%\Android\Sdk" set "ANDROID_HOME=%LOCALAPPDATA%\Android\Sdk"
if not defined ANDROID_HOME if exist "C:\Robertron\ferramentas\android-sdk" set "ANDROID_HOME=C:\Robertron\ferramentas\android-sdk"
if not defined JAVA_HOME (echo Configure JAVA_HOME para o JDK 21. & pause & exit /b 1)
if not defined ANDROID_HOME (echo Instale o Android SDK e configure ANDROID_HOME. & pause & exit /b 1)
call npm ci
if errorlevel 1 goto falha
node gerar_apk.mjs "%IP%"
if errorlevel 1 goto falha
echo APK gerado na pasta painel_app\celular\dist.
explorer "%CD%\dist"
pause
exit /b 0
:falha
echo A compilacao falhou. Leia o erro acima. Nenhum APK novo foi confirmado.
pause
exit /b 1
