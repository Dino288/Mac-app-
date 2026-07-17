@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
    py -3 --version >nul 2>nul
    if %errorlevel%==0 (
        py -3 flow_math_app.py
        exit /b %errorlevel%
    )
)

where python >nul 2>nul
if %errorlevel%==0 (
    for /f "delims=" %%P in ('where python') do (
        echo %%P | findstr /i "\\WindowsApps\\python.exe" >nul
        if errorlevel 1 (
            "%%P" --version >nul 2>nul
            if !errorlevel!==0 (
                "%%P" flow_math_app.py
                exit /b !errorlevel!
            )
        )
    )
)

if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" (
    "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" flow_math_app.py
    exit /b %errorlevel%
)

echo Python 3 was not found.
echo Install Python from https://www.python.org/downloads/windows/ and tick "Add python.exe to PATH".
pause
exit /b 1
