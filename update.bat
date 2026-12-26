@echo off
setlocal
cd /d "%~dp0"

rem  update.bat                      pull the latest code and rebuild (only when something is new)
rem  update.bat install "<folder>"   ...then install the new build into <folder>
rem  update.bat force                rebuild / reinstall even if nothing is new
rem  update.bat nopause              do not wait for a key at the end
rem  Normally you run the small update.bat in the install folder, which calls this one.

set "FORCE="
set "PAUSE=1"
set "INSTALL="

:args
if "%~1"=="" goto :argsdone
if /i "%~1"=="force" set "FORCE=1"
if /i "%~1"=="nopause" set "PAUSE="
if /i "%~1"=="install" goto :arginstall
shift
goto :args

:arginstall
if "%~2"=="" goto :badargs
for %%I in ("%~2.") do set "INSTALL=%%~fI"
shift
shift
goto :args

:argsdone
set "TICK_START="
set "TICK_LAST="
call :tick
echo Pulling the latest code...
git pull --ff-only || goto :fail
call :tick "git pull"

for /f %%H in ('git rev-parse HEAD') do set "HEAD=%%H"
set "SRC=dist\Suba"
set "EXE=Suba.exe"

set "BUILT="
set "INSTALLED="
if exist ".build_cache\built_commit.txt" set /p BUILT=<".build_cache\built_commit.txt"
if exist ".build_cache\installed_commit.txt" set /p INSTALLED=<".build_cache\installed_commit.txt"

set "NEED_BUILD=1"
if not defined FORCE if "%HEAD%"=="%BUILT%" set "NEED_BUILD="
if not exist "%SRC%\_internal\" set "NEED_BUILD=1"
set "NEED_INSTALL="
if defined INSTALL set "NEED_INSTALL=1"
if defined INSTALL if not defined FORCE if "%HEAD%"=="%INSTALLED%" set "NEED_INSTALL="
if not defined NEED_BUILD if not defined NEED_INSTALL goto :uptodate

rem ---- build (safe while the installed app is running: it builds in this source folder, not in the install folder) ----
if not defined NEED_BUILD goto :built

call build.bat nopause || goto :fail
if not exist ".build_cache" mkdir ".build_cache"
>".build_cache\built_commit.txt" echo %HEAD%
:built
call :tick "build"

if not defined NEED_INSTALL goto :done

rem ---- install ----
if not exist "%INSTALL%\" goto :noinstall
if not exist "%SRC%\%EXE%" goto :nodist
if not exist "%SRC%\_internal\" goto :nodist

tasklist /fi "imagename eq %EXE%" 2>nul | find /i "%EXE%" >nul
if not errorlevel 1 goto :running

echo.
echo Installing into %INSTALL% ...
set "R_INT="
set "R_EXE="
set "NEWFILES="

rem  recover from an interrupted earlier install, then clear leftovers
if not exist "%INSTALL%\_internal" if exist "%INSTALL%\_internal.old" ren "%INSTALL%\_internal.old" "_internal"
if not exist "%INSTALL%\%EXE%" if exist "%INSTALL%\%EXE%.old" ren "%INSTALL%\%EXE%.old" "%EXE%"
if exist "%INSTALL%\_internal.old" rd /s /q "%INSTALL%\_internal.old"
if exist "%INSTALL%\%EXE%.old" del /q "%INSTALL%\%EXE%.old"

rem  move the current version aside (nothing is deleted yet)
ver >nul
if exist "%INSTALL%\_internal" ren "%INSTALL%\_internal" "_internal.old"
if errorlevel 1 goto :rollback
if exist "%INSTALL%\_internal.old" set "R_INT=1"
ver >nul
if exist "%INSTALL%\%EXE%" ren "%INSTALL%\%EXE%" "%EXE%.old"
if errorlevel 1 goto :rollback
if exist "%INSTALL%\%EXE%.old" set "R_EXE=1"

rem  copy the new version in
set "NEWFILES=1"
robocopy "%SRC%\_internal" "%INSTALL%\_internal" /E /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 goto :rollback
copy /y "%SRC%\%EXE%" "%INSTALL%\%EXE%" >nul
if errorlevel 1 goto :rollback

rem  installed - the previous version is no longer needed
if exist "%INSTALL%\_internal.old" rd /s /q "%INSTALL%\_internal.old"
if exist "%INSTALL%\%EXE%.old" del /q "%INSTALL%\%EXE%.old"
>".build_cache\installed_commit.txt" echo %HEAD%
echo Installed %EXE%.
call :tick "install"

:done
call :tick_total
echo.
echo Update complete.
goto :ok

:uptodate
call :tick_total
echo.
echo Already up to date - nothing to do. (use "update.bat force" to rebuild and reinstall anyway)

:ok
if defined PAUSE pause
exit /b 0

:badargs
echo "install" needs a folder, e.g.  update.bat install "C:\Tools\MyApp"
goto :fail

:noinstall
echo Install folder not found: %INSTALL%
goto :fail

:nodist
echo Build output not found in %SRC% - expected %EXE% and an _internal folder.
goto :fail

:running
echo.
echo The build is ready, but %EXE% is running, so it can't be replaced.
echo Close it and run update.bat again - it will only do the install step.
goto :fail

:rollback
echo.
echo Install failed - restoring the previous version...
rem  Only remove what THIS run copied in, and only put back what THIS run moved aside.
if defined NEWFILES if exist "%INSTALL%\_internal" rd /s /q "%INSTALL%\_internal"
if defined NEWFILES if exist "%INSTALL%\%EXE%" del /q "%INSTALL%\%EXE%"
if defined R_INT if exist "%INSTALL%\_internal.old" ren "%INSTALL%\_internal.old" "_internal"
if defined R_EXE if exist "%INSTALL%\%EXE%.old" ren "%INSTALL%\%EXE%.old" "%EXE%"
goto :fail

:fail
echo.
echo UPDATE FAILED - see the messages above.
if defined PAUSE pause
exit /b 1

rem ---- timing helpers: "call :tick label" prints the seconds since the previous tick ----
:tick
set "T=%TIME: =0%"
set /a "NOW=(1%T:~0,2%-100)*3600+(1%T:~3,2%-100)*60+(1%T:~6,2%-100)"
if not defined TICK_START set "TICK_START=%NOW%"
if not defined TICK_LAST set "TICK_LAST=%NOW%"
set /a "DELTA=NOW-TICK_LAST"
if %DELTA% lss 0 set /a "DELTA+=86400"
set "TICK_LAST=%NOW%"
if not "%~1"=="" echo   [time] %~1: %DELTA%s
exit /b 0

:tick_total
call :tick
set /a "TOTAL=NOW-TICK_START"
if %TOTAL% lss 0 set /a "TOTAL+=86400"
echo   [time] total: %TOTAL%s
exit /b 0
