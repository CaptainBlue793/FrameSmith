@echo off
echo ============================================
echo   FrameSmith - RTX 5070 Ti
echo   Agentic GPU settings optimizer
echo ============================================
echo.

:: ── Check Administrator ───────────────────────────────────
net session >nul 2>&1
if %errorLevel% == 0 (
    echo [OK] Running as Administrator
) else (
    echo Requesting Administrator privileges...
    powershell -Command "Start-Process '%~f0' -Verb RunAs"
    exit /b
)

:: ── Paths ─────────────────────────────────────────────────
set PROJECT_DIR=C:\Users\StarBlue\OneDrive\Desktop\Software Development\FrameSmith
set CONDA_ACTIVATE=C:\Users\StarBlue\anaconda3\Scripts\activate.bat
set CONDA_ENV=starGPU

:: ── Game paths ────────────────────────────────────────────
set GAME_cyberpunk2077=C:\GAMES\Cyberpunk 2077\bin\x64\Cyberpunk2077.exe
set GAME_eldenring=
set GAME_witcher3=

:: ── Activate conda ────────────────────────────────────────
echo.
echo Activating %CONDA_ENV% environment...
call "%CONDA_ACTIVATE%" %CONDA_ENV%

:: ── Navigate to project ───────────────────────────────────
cd /d "%PROJECT_DIR%"

:: ── Game selection menu ───────────────────────────────────
echo.
echo ============================================
echo   Select Game
echo ============================================
echo   1. Cyberpunk 2077
echo   2. Elden Ring
echo   3. The Witcher 3
echo   4. No game (optimizer only)
echo.
set /p game_choice="Enter choice (1/2/3/4): "

if "%game_choice%"=="1" (
    set game_key=cyberpunk2077
    set game_exe=%GAME_cyberpunk2077%
    set game_name=Cyberpunk 2077
    set game_load_time=120
)
if "%game_choice%"=="2" (
    set game_key=eldenring
    set game_exe=%GAME_eldenring%
    set game_name=Elden Ring
    set game_load_time=120
)
if "%game_choice%"=="3" (
    set game_key=witcher3
    set game_exe=%GAME_witcher3%
    set game_name=The Witcher 3
    set game_load_time=120
)
if "%game_choice%"=="4" (
    set game_key=cyberpunk2077
    set game_exe=
    set game_name=No game
    set game_load_time=0
)

:: ── Trial count ───────────────────────────────────────────
echo.
set /p trials="Enter number of trials (default: 30): "
if "%trials%"=="" set trials=10

:: ── Confirm ───────────────────────────────────────────────
echo.
echo ============================================
echo   Ready to launch!
echo   Game:    %game_name%
echo   Trials:  %trials%
echo ============================================
echo.
pause

:: ── Launch game ───────────────────────────────────────────
if not "%game_exe%"=="" (
    if exist "%game_exe%" (
        echo [1/4] Launching %game_name%...
        start "" "%game_exe%"
        echo.
        echo [2/4] Waiting %game_load_time% seconds for game to load...
        echo       Alt+Tab to the game, load into gameplay, then come back!
        timeout /t %game_load_time% /nobreak
    ) else (
        echo [!] Game executable not found at: %game_exe%
        echo     Skipping game launch...
    )
) else (
    echo [!] No game path set. Skipping game launch.
)

:: ── Launch dashboard ──────────────────────────────────────
echo.
echo [3/4] Starting Streamlit dashboard...
start "" cmd /k "call "%CONDA_ACTIVATE%" %CONDA_ENV% && cd /d "%PROJECT_DIR%" && streamlit run dashboard/app.py"
echo       Dashboard starting at http://localhost:8501
timeout /t 5 /nobreak >nul

:: ── Launch optimizer ──────────────────────────────────────
echo.
echo [4/4] Starting optimizer for %game_key% with %trials% trials...
echo.
echo ============================================
echo   Optimizer is running!
echo   Switch to your game and play normally.
echo   The agent optimizes in the background.
echo ============================================
echo.
python direct_optimizer.py --game %game_key% --trials %trials%

:: ── Done ──────────────────────────────────────────────────
echo.
echo ============================================
echo   Optimization Complete!
echo   Check dashboard for results.
echo   Check data/profiles/ for best settings.
echo ============================================
echo.
pause