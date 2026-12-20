@echo off
cd /d "%~dp0"
where.exe pythonw.exe >nul 2>&1
if errorlevel 1 (
    echo Python bulunamadi. Python 3.14 ve NumPy kurulumunu kontrol edin.
    pause
    exit /b 1
)
start "" pythonw.exe -B "%~dp0Start.pyw" %*
