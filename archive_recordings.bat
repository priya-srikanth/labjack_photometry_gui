@echo off
rem Copy one animal's H5 recording and camera files to the server (N:), check every
rem file (size + SHA-256), and only then delete the local copies.
rem First shows what it would do (dry run) and asks before doing it.
cd /d "%~dp0"
set /p ANIMAL=Animal ID (e.g. PS137): 
if "%ANIMAL%"=="" goto :eof
set /p DAY=Recording date YYYYMMDD (press Enter for today): 
set DATEARG=
if not "%DAY%"=="" set DATEARG=--date %DAY%
".venv\Scripts\python.exe" -m labjack_photometry_gui.cli archive %ANIMAL% %DATEARG% --dry-run
if errorlevel 1 goto end
echo.
set /p GO=Go ahead with the archive? (y/n): 
if /i not "%GO%"=="y" goto end
".venv\Scripts\python.exe" -m labjack_photometry_gui.cli archive %ANIMAL% %DATEARG%
:end
echo.
pause