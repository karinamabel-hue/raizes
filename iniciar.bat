@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
  py servidor.py --abrir
) else (
  python servidor.py --abrir
)
pause
