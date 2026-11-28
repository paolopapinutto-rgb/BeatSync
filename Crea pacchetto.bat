@echo off
setlocal
title Crea il pacchetto di BeatSync
cd /d "%~dp0"
echo.
echo  Preparo il pacchetto da distribuire su altri PC...
echo.

if not exist "dist\BeatSync.exe" (
  echo  Manca dist\BeatSync.exe: prima lancia Crea EXE.bat.
  goto errore
)

set "PKG=..\BeatSync_pacchetto"
set "ZIP=..\BeatSync_Windows.zip"

if exist "%PKG%" rmdir /s /q "%PKG%"
mkdir "%PKG%"
if errorlevel 1 goto errore

copy /y "dist\BeatSync.exe" "%PKG%\BeatSync.exe" >nul || goto errore
if exist "LEGGIMI.txt" copy /y "LEGGIMI.txt" "%PKG%\LEGGIMI.txt" >nul
if exist "..\BeatSync_Guida.pdf" copy /y "..\BeatSync_Guida.pdf" "%PKG%\BeatSync_Guida.pdf" >nul
if exist "Installa Rubber Band.bat" copy /y "Installa Rubber Band.bat" "%PKG%\" >nul
mkdir "%PKG%\bin"
if exist "bin\rubberband.exe" copy /y "bin\rubberband*.*" "%PKG%\bin\" >nul
if exist "..\bin\rubberband.exe" copy /y "..\bin\rubberband*.*" "%PKG%\bin\" >nul

echo  Comprimo in BeatSync_Windows.zip...
if exist "%ZIP%" del /q "%ZIP%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Compress-Archive -Path '%PKG%\*' -DestinationPath '%ZIP%' -CompressionLevel Optimal -Force"
if errorlevel 1 goto errore

for %%d in ("%PKG%") do set "PKGFULL=%%~fd"
for %%z in ("%ZIP%") do set "ZIPFULL=%%~fz"
echo.
echo  FATTO:
echo    cartella:  %PKGFULL%
echo    zip:       %ZIPFULL%
echo  Copia la cartella o lo zip sull'altro PC e avvia BeatSync.exe.
echo.
if /i not "%~1"=="nopause" pause
exit /b 0

:errore
echo.
echo  Si e' verificato un errore: copia i messaggi qui sopra e mandali a Claude.
if /i not "%~1"=="nopause" pause
exit /b 1
