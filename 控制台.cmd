@echo off
rem Double-click to open the arm console (a web page). Closing this window stops it.
cd /d "%~dp0"
".venv-win\Scripts\python.exe" ui.py
pause
