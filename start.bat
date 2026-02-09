@echo off
chcp 65001 >nul
title OCR-Notion Server

set PROJECT_DIR=%~dp0
set VENV_PYTHON=%PROJECT_DIR%.venv\Scripts\python.exe
set ENTRY=%PROJECT_DIR%src\paper_ocr_notion\web\__main__.py
set PORT=8083

echo [1/3] Stopping existing server on port %PORT%...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%PORT% " ^| findstr "LISTENING"') do (
    echo       Killing PID %%a
    taskkill /F /PID %%a >nul 2>&1
)

echo [2/3] Starting server...
echo       Python: %VENV_PYTHON%
echo       Entry:  %ENTRY%
echo.

start "" "%VENV_PYTHON%" "%ENTRY%"

timeout /t 2 /nobreak >nul

echo [3/3] Opening browser...
start http://127.0.0.1:%PORT%

echo.
echo Server running at http://127.0.0.1:%PORT%
echo Press any key to stop the server...
pause >nul

echo Stopping server...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%PORT% " ^| findstr "LISTENING"') do (
    taskkill /F /PID %%a >nul 2>&1
)
echo Done.
