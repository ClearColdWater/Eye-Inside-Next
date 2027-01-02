@echo off
setlocal
cd /d "%~dp0..\.."
if defined JAVA_HOME set "PATH=%JAVA_HOME%\bin;%PATH%"
if not defined GRADLE_USER_HOME set "GRADLE_USER_HOME=%USERPROFILE%\.gradle"
if not exist "build\sight-tuner\game\.eye_inside_next\config.json" (
  python -B tools\build.py --bundled --minecraft-dir "build\sight-tuner\game"
  if errorlevel 1 exit /b 1
)
set "deck="
if /i "%~1"=="balanced" set "deck=-Pbalanced"
if /i "%~1"=="repeat" (
  set "deck=-PrepeatSight"
  if "%~2"=="1" set "deck=-PrepeatSight -PlabStart=1"
  if "%~2"=="2" set "deck=-PrepeatSight -PlabStart=17"
  if "%~2"=="3" set "deck=-PrepeatSight -PlabStart=33"
  if "%~2"=="4" set "deck=-PrepeatSight -PlabStart=49"
)
call StrongholdTrainer\gradlew.bat -p StrongholdTrainer --offline -PtargetPlatform=windows-x64 -I "%~dp0lab.init.gradle" %deck% runClient
if errorlevel 1 pause
