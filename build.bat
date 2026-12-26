@echo off
setlocal
cd /d "%~dp0"
rem  build.bat nopause   do not wait for a key at the end (update.bat uses this)
set "PAUSE=1"
if /i "%~1"=="nopause" set "PAUSE="
if not exist .venv-build\Scripts\python.exe py -3 -m venv .venv-build || goto fail
.venv-build\Scripts\python.exe -m pip install --upgrade pip || goto fail
.venv-build\Scripts\python.exe -m pip install -r requirements-gui.txt || goto fail
.venv-build\Scripts\python.exe -m PyInstaller --noconfirm --clean --onedir --windowed --icon app.ico --name Suba ^
  --collect-data whisper --collect-all tiktoken --hidden-import tiktoken_ext.openai_public ^
  --collect-all av app_gui.py || goto fail
if exist ffmpeg.exe copy /y ffmpeg.exe dist\Suba\ >nul
if exist ffprobe.exe copy /y ffprobe.exe dist\Suba\ >nul
echo.
echo Built: %~dp0dist\Suba\Suba.exe
if defined PAUSE pause
exit /b 0
:fail
echo.
echo BUILD FAILED
if defined PAUSE pause
exit /b 1
