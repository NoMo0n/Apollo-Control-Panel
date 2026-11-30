@echo off
rem Builds dist\Apollo LED.exe   (needs Python 3.10+ from python.org)
rem Run from anywhere: it works in the folder this script is in.
cd /d "%~dp0"
if not exist .venv (
    rem Prefer the "python" on PATH (the one CI sets up); fall back to the py launcher.
    python -m venv .venv || py -3 -m venv .venv || goto :error
)
call .venv\Scripts\activate.bat || goto :error
python --version
python -m pip install --upgrade pip >nul
python -m pip install -r requirements-dev.txt || goto :error
python scripts\make_icon.py || goto :error
pyinstaller --noconfirm --clean --onefile --windowed --name "Apollo LED" ^
    --paths src --icon build_assets\app_icon.png --exclude-module tkinter ^
    --collect-submodules winrt src\apollo_led_app.py || goto :error
echo.
echo Built: %~dp0dist\Apollo LED.exe
goto :eof
:error
echo Build failed.
exit /b 1
