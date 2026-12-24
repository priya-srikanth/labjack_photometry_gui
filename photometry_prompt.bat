@echo off
rem Opens a command window where the "photometry" command works.
rem Type:  photometry --help   (or  photometry archive --help, etc.)
cd /d "%~dp0"
doskey photometry=".venv\Scripts\python.exe" -m labjack_photometry_gui.cli $*
echo Photometry analysis commands. Examples:
echo   photometry archive PS137 --dry-run
echo   photometry analyze PS137
echo   photometry summary
echo   photometry note --who PS137 "what happened"
echo   photometry settings
echo   photometry --help
cmd /k