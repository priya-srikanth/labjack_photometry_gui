@echo off
rem Launch the photometry GUI from this repo's environment (.venv).
rem Close any other photometry GUI first: two GUIs cannot share the LabJack.
cd /d "%~dp0"
call ".venv\Scripts\photometry-gui.exe"
