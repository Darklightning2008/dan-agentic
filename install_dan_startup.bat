@echo off
setlocal

set "PYTHONW=C:\Users\desai\AppData\Local\Programs\Python\Python314\pythonw.exe"
set "DAN=%~dp0dan.py"
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "LAUNCHER=%STARTUP%\Dan.bat"

if not exist "%PYTHONW%" (
    echo Python was not found: "%PYTHONW%"
    pause
    exit /b 1
)

if not exist "%DAN%" (
    echo DAN was not found: "%DAN%"
    pause
    exit /b 1
)

if not exist "%STARTUP%" mkdir "%STARTUP%"
if errorlevel 1 (
    echo Could not access the Windows Startup folder.
    pause
    exit /b 1
)

> "%LAUNCHER%" echo @echo off
>> "%LAUNCHER%" echo start "" "%PYTHONW%" "%DAN%"
if errorlevel 1 (
    echo Could not write the DAN launcher to the Startup folder.
    pause
    exit /b 1
)

echo DAN is set to start automatically when you sign in to Windows.
echo Launcher: "%LAUNCHER%"
echo To disable startup, delete that Dan.bat file from the Startup folder.
pause
