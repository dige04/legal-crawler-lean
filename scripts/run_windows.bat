@echo off
setlocal enabledelayedexpansion

echo ===============================================
echo Legal Document Crawler - Windows Runner
echo ===============================================
echo.

:: Check Python installation
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python is not installed or not in PATH
    echo Please install Python 3.8+ from https://www.python.org
    pause
    exit /b 1
)

:: Create virtual environment if not exists
if not exist "venv" (
    echo Creating virtual environment...
    python -m venv venv
)

:: Activate virtual environment
echo Activating virtual environment...
call venv\Scripts\activate

:: Install/upgrade dependencies
echo Checking dependencies...
pip install -q --upgrade pip
pip install -q -r requirements.txt

:: Create necessary directories
if not exist "data\raw" mkdir data\raw
if not exist "data\processed" mkdir data\processed
if not exist "data\exports" mkdir data\exports
if not exist "logs" mkdir logs

:: Menu
:menu
echo.
echo Select operation:
echo 1. Run full pipeline
echo 2. Run test mode (limited data)
echo 3. Crawl URLs only
echo 4. Fetch documents only
echo 5. Process for RAG only
echo 6. Start Google Drive sync
echo 7. View logs
echo 8. Clean data
echo 9. Exit
echo.
set /p choice="Enter your choice (1-9): "

if "%choice%"=="1" goto full_pipeline
if "%choice%"=="2" goto test_mode
if "%choice%"=="3" goto crawl_only
if "%choice%"=="4" goto fetch_only
if "%choice%"=="5" goto rag_only
if "%choice%"=="6" goto gdrive_sync
if "%choice%"=="7" goto view_logs
if "%choice%"=="8" goto clean_data
if "%choice%"=="9" goto end

echo Invalid choice. Please try again.
goto menu

:full_pipeline
echo.
echo Starting full pipeline...
python src/run_pipeline.py
goto menu

:test_mode
echo.
echo Starting test mode...
python src/run_pipeline.py --test
goto menu

:crawl_only
echo.
set /p start_page="Enter start page (default 1): "
if "%start_page%"=="" set start_page=1
set /p end_page="Enter end page (default 100): "
if "%end_page%"=="" set end_page=100
echo Crawling pages %start_page% to %end_page%...
python src/crawler_ajax.py --start-page %start_page% --end-page %end_page%
goto menu

:fetch_only
echo.
echo Fetching documents...
python src/detail_fetcher_ajax.py
goto menu

:rag_only
echo.
echo Processing for RAG...
python src/rag_pipeline.py
goto menu

:gdrive_sync
echo.
echo Starting Google Drive sync...
start cmd /k python scripts/sync_gdrive.py --daemon
echo Sync started in new window.
goto menu

:view_logs
echo.
echo Recent log entries:
echo -------------------
if exist logs\pipeline.log (
    type logs\pipeline.log | more
) else (
    echo No logs found.
)
pause
goto menu

:clean_data
echo.
set /p confirm="Are you sure you want to clean all data? (y/n): "
if /i "%confirm%"=="y" (
    echo Cleaning data...
    if exist data\raw\*.json del /q data\raw\*.json
    if exist data\processed\*.json del /q data\processed\*.json
    if exist data\exports\*.* del /q data\exports\*.*
    if exist logs\*.log del /q logs\*.log
    echo Data cleaned.
) else (
    echo Cancelled.
)
goto menu

:end
echo.
echo Goodbye!
pause
exit /b 0
