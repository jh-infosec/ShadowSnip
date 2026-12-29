@echo off
setlocal
cd /d "%~dp0"
title Updating ShadowSnip
echo Building ShadowSnip. This takes a minute or two.
echo You can keep using it until the new one is ready.
echo.

if exist ".venv\Scripts\python.exe" goto haveenv
set "PY=py -3"
%PY% --version >nul 2>&1
if errorlevel 1 set "PY=python"
%PY% --version >nul 2>&1
if errorlevel 1 goto nopython
%PY% -m venv .venv
if errorlevel 1 goto failed
:haveenv
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt pyinstaller
if not errorlevel 1 goto build
rem No internet, say. What is installed already is enough for most updates.
".venv\Scripts\python.exe" -c "import PyInstaller, PySide6"
if errorlevel 1 goto failed
echo Could not check for newer parts, so building with the ones already here.

:build
rem 1.6.0: the folder version (ShadowSnip.spec). ShadowSnip.exe stays where it
rem was, and what used to be packed inside it is in ShadowSnip-files beside it,
rem so it opens sooner.
set "SHADOWSNIP_FOLDER=1"
set "NEW=build\new\ShadowSnip"
if exist "build\new" rmdir /s /q "build\new"
".venv\Scripts\python.exe" -m PyInstaller ShadowSnip.spec --noconfirm --clean --log-level ERROR --distpath build\new
if errorlevel 1 goto failed
if not exist "%NEW%\ShadowSnip.exe" goto failed
if not exist "%NEW%\ShadowSnip-files" goto failed

rem The new one is ready, so only now is the old one asked to close. The new
rem one does the asking, which also shows that it starts.
rem 0: closing, or none was running. 3: busy. 4: a version from before 1.3.0,
rem which cannot be asked. Anything else: the new one does not work.
rem (ping is the wait: timeout refuses to run without a keyboard.)
set "SAID="
:ask
start "" /wait "%NEW%\ShadowSnip.exe" --quit
if %errorlevel%==0 goto swap
if %errorlevel%==4 goto force
if not %errorlevel%==3 goto broken
if not defined SAID echo Ready. ShadowSnip is busy: finish the snip, recording, note or question it has open.
set "SAID=1"
ping -n 5 127.0.0.1 >nul
goto ask

:force
taskkill /F /IM ShadowSnip.exe >nul 2>&1

:swap
rem Two things have to change together, so the old ones are set aside first and
rem put back if anything is in the way. (ping between tries: a virus scanner may
rem still be looking at the new files.)
if not exist dist mkdir dist
if exist "build\old" rmdir /s /q "build\old"
if not exist "build\old" mkdir "build\old"
set TRIES=0
:aside
if exist "dist\ShadowSnip-files" move "dist\ShadowSnip-files" "build\old\ShadowSnip-files" >nul 2>&1
if not exist "dist\ShadowSnip-files" if exist "dist\ShadowSnip.exe" move /y "dist\ShadowSnip.exe" "build\old\ShadowSnip.exe" >nul 2>&1
if not exist "dist\ShadowSnip-files" if not exist "dist\ShadowSnip.exe" goto bringin
set /a TRIES+=1
if %TRIES% geq 10 goto putback
ping -n 3 127.0.0.1 >nul
goto aside

:bringin
set TRIES=0
:move
if exist "%NEW%\ShadowSnip-files" move "%NEW%\ShadowSnip-files" "dist\ShadowSnip-files" >nul 2>&1
if not exist "%NEW%\ShadowSnip-files" if exist "%NEW%\ShadowSnip.exe" move /y "%NEW%\ShadowSnip.exe" "dist\ShadowSnip.exe" >nul 2>&1
if not exist "%NEW%\ShadowSnip-files" if not exist "%NEW%\ShadowSnip.exe" goto done
set /a TRIES+=1
if %TRIES% geq 10 goto putback
ping -n 3 127.0.0.1 >nul
goto move

:putback
if exist "build\old\ShadowSnip-files" if exist "dist\ShadowSnip-files" rmdir /s /q "dist\ShadowSnip-files" >nul 2>&1
if exist "build\old\ShadowSnip-files" move "build\old\ShadowSnip-files" "dist\ShadowSnip-files" >nul 2>&1
if exist "build\old\ShadowSnip.exe" move /y "build\old\ShadowSnip.exe" "dist\ShadowSnip.exe" >nul 2>&1
goto locked

:done
if exist "build\old" rmdir /s /q "build\old" >nul 2>&1

echo.
echo Done. Opening the new ShadowSnip. You can close this window.
if exist release.bat echo To publish it on GitHub as well, double-click release.bat.
explorer "%~dp0dist\ShadowSnip.exe"
ping -n 7 127.0.0.1 >nul
exit /b 0

:nopython
echo Python was not found. Install it from python.org, then run this again.
pause
exit /b 1

:broken
echo.
echo The new ShadowSnip was built but does not start, so the one you have was left as it is.
pause
exit /b 1

:locked
echo.
echo Windows would not let go of the old ShadowSnip, so it was not replaced.
echo Quit every ShadowSnip from the tray, then run build.bat again.
explorer "%~dp0dist\ShadowSnip.exe"
pause
exit /b 1

:failed
echo.
echo The build stopped. The message above says why.
echo The ShadowSnip you already had has not been changed.
pause
exit /b 1
