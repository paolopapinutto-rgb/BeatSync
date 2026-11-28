@echo off
setlocal EnableDelayedExpansion
title Crea BeatSync.exe
cd /d "%~dp0"
echo.
echo  Creo BeatSync.exe - ci vogliono alcuni minuti.
echo.

if not exist "beatsync_app.py" (
  echo  Questo file va messo nella cartella del progetto, accanto a beatsync_app.py.
  goto errore
)

rem --- Trovo Python; se manca lo installo con winget ---
call :trovapython
if not defined PY (
  echo  Python non trovato: lo installo con winget...
  where winget >nul 2>&1
  if errorlevel 1 (
    echo  winget non e' disponibile. Installa Python da python.org e ripeti.
    goto errore
  )
  winget install --id Python.Python.3.13 -e --scope user --silent --accept-package-agreements --accept-source-agreements
  call :trovapython
)
if not defined PY (
  echo  Python non trovato neanche dopo l'installazione.
  echo  Chiudi questa finestra, riapri Crea EXE.bat e riprova.
  goto errore
)
echo  Uso Python: !PY!
echo.

echo [1/3] Installo PyInstaller e le librerie...
!PY! -m pip install --upgrade pip
!PY! -m pip install --upgrade pyinstaller -r requirements.txt
if errorlevel 1 goto errore

rem --- Icona: la uso solo se esiste ---
set "ICON="
if exist "beatsync.ico" set "ICON=--icon beatsync.ico"

rem --- ffmpeg: prima bin\ffmpeg.exe, poi ..\bin, poi quello nel PATH ---
set "FFPATH="
if exist "bin\ffmpeg.exe" set "FFPATH=%CD%\bin\ffmpeg.exe"
if not defined FFPATH if exist "..\bin\ffmpeg.exe" for %%f in ("..\bin\ffmpeg.exe") do set "FFPATH=%%~ff"
if not defined FFPATH for /f "delims=" %%i in ('where ffmpeg 2^>nul') do if not defined FFPATH set "FFPATH=%%i"
echo.
if defined FFPATH (
  echo [2/3] Includo ffmpeg nell'exe: !FFPATH!
  !PY! -m PyInstaller --noconfirm --clean --onefile --windowed --name BeatSync !ICON! --add-binary "!FFPATH!;." beatsync_app.py
) else (
  echo [2/3] ffmpeg non trovato: l'exe aprira' solo file WAV. Metti ffmpeg.exe nella cartella bin e ripeti per includerlo.
  !PY! -m PyInstaller --noconfirm --clean --onefile --windowed --name BeatSync !ICON! beatsync_app.py
)
if errorlevel 1 goto errore
if not exist "dist\BeatSync.exe" (
  echo  PyInstaller ha finito ma dist\BeatSync.exe non c'e'. Controlla se l'antivirus l'ha bloccato.
  goto errore
)

echo.
echo [3/3] Copio BeatSync.exe nella cartella sopra...
copy /y "dist\BeatSync.exe" "..\BeatSync.exe" >nul
if exist "Installa Rubber Band.bat" copy /y "Installa Rubber Band.bat" "..\Installa Rubber Band.bat" >nul
if exist "bin\rubberband.exe" xcopy /y /q /i "bin" "..\bin" >nul
echo.
for %%d in ("..") do echo  FATTO: trovi BeatSync.exe in %%~fd
echo.
if exist "Crea pacchetto.bat" call "Crea pacchetto.bat" nopause
echo  Puoi crearne un collegamento sul Desktop: tasto destro - Invia a - Desktop.
echo.
pause
exit /b 0

:errore
echo.
echo  Si e' verificato un errore: copia i messaggi qui sopra e mandali a Claude.
pause
exit /b 1

rem ---------------------------------------------------------------
rem Cerca un Python funzionante: py, python, poi le cartelle in AppData.
rem Ogni candidato viene provato davvero con --version.
:trovapython
set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3" && goto :eof
python --version >nul 2>&1 && set "PY=python" && goto :eof
for %%v in (315 314 313 312 311 310) do (
  if not defined PY (
    set "CAND=%LOCALAPPDATA%\Programs\Python\Python%%v\python.exe"
    if exist "!CAND!" (
      "!CAND!" --version >nul 2>&1 && set "PY="!CAND!""
    )
  )
)
goto :eof
