@echo off
rem Builds dist\Apollo LED.exe  (run from this folder; needs Python 3.9+ from python.org)
cd /d "%~dp0"
if not exist .venv (
    py -3 -m venv .venv || python -m venv .venv || goto :error
)
call .venv\Scripts\activate.bat || goto :error
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt || goto :error
python make_icon.py || goto :error
pyinstaller --noconfirm --clean --onefile --windowed --name "Apollo LED" ^
    --icon build_assets\app_icon.png --exclude-module tkinter --collect-submodules winrt ^
    apollo_led_app.py || goto :error
echo.
echo Built: %~dp0dist\Apollo LED.exe
goto :eof
:error
echo Build failed.
exit /b 1
