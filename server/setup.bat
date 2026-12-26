@echo off
setlocal
cd /d "%~dp0"
title Suba - first-time setup

rem  Run this once, from the folder that will hold the installed app (e.g. C:\Tools\Suba).
rem  It downloads the code into a "source" folder next to this file and creates the small update.bat
rem  you click from then on. Safe to run again: it just checks for updates and fills in anything missing.
rem  Optional: put the repo address between the quotes on the next line so it never asks.
set "REPO=https://github.com/Jason2877/suba"

echo ============================================================
echo  Suba - first-time setup
echo ============================================================
echo.

where git >nul 2>nul
if errorlevel 1 goto :nogit

if exist "source\.git" goto :already

if exist "source\" dir /b "source" 2>nul | findstr "^" >nul
if not errorlevel 1 if exist "source\" goto :notempty

if not defined REPO set /p "REPO=Paste the GitHub address of the repo (like https://github.com/Jason2877/REPO-NAME): "
if not defined REPO goto :norepo
set "REPO=%REPO:"=%"
if not defined REPO goto :norepo

echo.
echo Downloading the code into the "source" folder...
echo If a GitHub sign-in window opens, sign in with the account that owns the repo.
echo.
git clone "%REPO%" source
if errorlevel 1 goto :clonefail
goto :check

:already
echo The "source" folder is already downloaded. Checking for new code...
git -C source pull --ff-only
if errorlevel 1 goto :pullfail

:check
echo.
if not exist "source\build.bat" goto :missingfiles
if not exist "source\update.bat" goto :missingfiles

if exist "update.bat" goto :haveupdate
(
echo @echo off
echo call "%%~dp0source\update.bat" install "%%~dp0" %%*
echo exit /b %%errorlevel%%
) > "update.bat"
echo Created update.bat in this folder. This is the file you click to update the app.
goto :askrun

:haveupdate
echo update.bat already exists in this folder - left as it is.

:askrun
echo.
echo Setup is done. Next time, just double-click update.bat in this folder.
echo.
set "GO="
set /p "GO=Run the first build and install now? Close Suba first if it is open. [y/N] "
if /i not "%GO%"=="y" goto :end
call "%~dp0update.bat"
goto :end

:nogit
echo Git is not installed on this PC.
echo Install "Git for Windows" from https://git-scm.com/download/win
echo ^(the default options are fine^), then double-click setup.bat again.
goto :end

:notempty
echo A "source" folder already exists here and has files in it, but it is not a git download.
echo Rename or remove that folder, then double-click setup.bat again.
goto :end

:norepo
echo No address was entered, so nothing was downloaded. Run setup.bat again.
goto :end

:clonefail
echo.
echo The download failed. The usual reasons:
echo   - the address is wrong - copy it from the green Code button on the repo's GitHub page
echo   - you are not signed in to GitHub, or signed in with an account that cannot see the repo
echo   - no internet connection
echo Fix that and double-click setup.bat again.
goto :end

:pullfail
echo.
echo Checking for new code failed. Make sure you are online and signed in to GitHub, then run setup.bat again.
goto :end

:missingfiles
echo The download worked, but build.bat and/or update.bat are not in the repo yet.
echo Upload them to the repo on GitHub ^(Add file, then Upload files, then Commit^),
echo then double-click setup.bat again - it will pick them up.
goto :end

:end
echo.
pause
exit /b 0
