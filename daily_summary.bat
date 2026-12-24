@echo off
rem End of the day: cross-session summaries, confusion matrices and the PowerPoint decks
rem (one per animal + the cohort deck) for the animals listed in config\analysis.yaml.
cd /d "%~dp0"
set /p DAY=Summary date YYYYMMDD (press Enter for today): 
set DATEARG=
if not "%DAY%"=="" set DATEARG=--date %DAY%
".venv\Scripts\python.exe" -m labjack_photometry_gui.cli summary %DATEARG%
echo.
pause