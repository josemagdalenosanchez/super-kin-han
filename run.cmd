@echo off
rem Abre la ventana de KINHAN Pad Manager
cd /d "%~dp0"
py -3 -m kinhan gui
if errorlevel 1 pause
