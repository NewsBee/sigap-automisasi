@echo off
setlocal
cd /d "%~dp0"
title Dokumen BII
if exist ".venv\Scripts\python.exe" goto ready
where py >nul 2>&1
if errorlevel 1 goto plain
py -3 -m venv .venv
if not errorlevel 1 goto ready
:plain
python -m venv .venv
if errorlevel 1 goto needpython
:ready
".venv\Scripts\python.exe" -c "import sys; assert sys.version_info >= (3,10)" >nul 2>&1
if errorlevel 1 goto needpython
".venv\Scripts\python.exe" -c "import openpyxl, lxml, reportlab, pypdf, defusedxml, PIL, sqlalchemy, pymysql, alembic, cryptography, argon2, fastapi, uvicorn" >nul 2>&1
if not errorlevel 1 goto run
echo Persiapan awal memerlukan internet. Memasang paket Python...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto error
:run
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto error
exit /b 0
:needpython
echo Pasang Python 3.12 dari python.org dan aktifkan Add Python to PATH.
echo Setelah itu ekstrak ulang aplikasi ke folder baru dan jalankan kembali.
:error
pause
exit /b 1
