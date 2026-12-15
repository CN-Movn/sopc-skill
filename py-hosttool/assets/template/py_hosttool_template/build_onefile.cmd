@echo off
setlocal
cd /d "%~dp0"
if not defined PYTHON_EXE set "PYTHON_EXE=python"
"%PYTHON_EXE%" -m pytest -q -p no:cacheprovider
if errorlevel 1 exit /b 1
"%PYTHON_EXE%" tools\build_release.py --onefile
if errorlevel 1 exit /b 1
"%PYTHON_EXE%" verification\smoke_release.py --exe "release\{{EXE_NAME}}.exe"
if errorlevel 1 exit /b 1
endlocal
