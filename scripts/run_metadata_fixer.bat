@echo off
setlocal
cd /d "%~dp0.."

echo ==================================================
echo   Google Takeout Metadata Fixer Launcher (Windows)
echo ==================================================
echo.

:: Detect Python
where py >nul 2>nul
if %errorlevel%==0 (
    set "PY_CMD=py"
) else (
    where python >nul 2>nul
    if %errorlevel%==0 (
        set "PY_CMD=python"
    ) else (
        echo [ERROR] Python was not found on your PATH.
        echo Please install Python from https://www.python.org/ and check "Add Python to PATH".
        pause
        exit /b 1
    )
)

:: Check ExifTool
where exiftool >nul 2>nul
if %errorlevel% neq 0 (
    echo [ERROR] exiftool.exe was not found on your PATH.
    echo Place exiftool.exe in this folder or add it to your Windows PATH.
    pause
    exit /b 1
)

:: Ensure PyExifTool is installed
%PY_CMD% -c "import exiftool" >nul 2>nul
if %errorlevel% neq 0 (
    echo Installing PyExifTool...
    %PY_CMD% -m pip install PyExifTool
    if %errorlevel% neq 0 (
        echo [ERROR] Failed to install PyExifTool.
        pause
        exit /b 1
    )
)

:: Prompt for inputs
set /p "INPUT_DIR=Enter or drag-and-drop your Takeout folder (with .zip files or extracted folders): "
set "INPUT_DIR=%INPUT_DIR:"=%"

set /p "IS_ZIPS=Does this folder contain .zip files to extract and merge? (Y/N) [Default: Y]: "
if "%IS_ZIPS%"=="" set "IS_ZIPS=Y"

set /p "OUTPUT_DIR=Enter or drag-and-drop your CLEAN OUTPUT folder (or press Enter for in-place): "
set "OUTPUT_DIR=%OUTPUT_DIR:"=%"

set "EXTRA_ARGS="
if /i "%IS_ZIPS%"=="Y" (
    if "%OUTPUT_DIR%"=="" (
        set "BASE=%INPUT_DIR%"
        if "%BASE:~-1%"=="\" set "BASE=%BASE:~0,-1%"
        set "OUTPUT_DIR=%BASE%_Clean_Output"
        echo No output folder entered. Defaulting to: %OUTPUT_DIR%
    )
    set "EXTRA_ARGS=--from-zips --output "%OUTPUT_DIR%""
) else (
    if not "%OUTPUT_DIR%"=="" (
        set "EXTRA_ARGS=--output "%OUTPUT_DIR%""
    )
)

echo.
echo Running metadata-fixer...
echo --------------------------------------------------
set "PYTHONPATH=%CD%\src"
%PY_CMD% -m metadata_fixer.main "%INPUT_DIR%" %EXTRA_ARGS%
echo --------------------------------------------------
echo.
pause
