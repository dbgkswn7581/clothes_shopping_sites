@echo off
setlocal
cd /d "%~dp0"
set "DJANGO_SETTINGS_MODULE=market.settings"
".venv\Scripts\python.exe" manage.py runserver 127.0.0.1:8000 --insecure

