@echo off
rem Analyse one animal's recording (already archived to the server): session figures,
rem signal QC, spike count, decoding and findings. Takes about 15-25 minutes.
cd /d "%~dp0"
set /p ANIMAL=Animal ID (e.g. PS137): 
if "%ANIMAL%"=="" goto :eof
set /p DAY=Recording date YYYYMMDD (press Enter for today): 
set /p NOTE=Power/gain note for the deck (press Enter to use the default in config\analysis.yaml): 
set DATEARG=
if not "%DAY%"=="" set DATEARG=--date %DAY%
if "%NOTE%"=="" (
  ".venv\Scripts\python.exe" -m labjack_photometry_gui.cli analyze %ANIMAL% %DATEARG%
) else (
  ".venv\Scripts\python.exe" -m labjack_photometry_gui.cli analyze %ANIMAL% %DATEARG% --power-note "%NOTE%"
)
echo.
pause