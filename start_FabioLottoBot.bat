@echo off
REM === FabioLottoBot (Desktop) — Windows Launcher ===
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo Python 3 non trovato. Scaricalo da https://www.python.org/downloads/
  pause
  exit /b 1
)
if not exist .venv (
  python -m venv .venv
)
call .venv\Scripts\activate
python -m pip install --upgrade pip >nul
pip install -r requirements.txt
if not exist token.txt (
  set /p TOKEN=Incolla qui il BOT TOKEN di @BotFather: 
  if "%TOKEN%"=="" (
    echo Nessun token inserito.
    pause
    exit /b 1
  )
  > token.txt echo %TOKEN%
)
set BOT_TOKEN=
for /f "usebackq delims=" %%A in ("token.txt") do set BOT_TOKEN=%%A
echo Avvio FabioLottoBot (polling). Chiudi la finestra per fermarlo.
python FabioLottoBot_auto.py
pause
