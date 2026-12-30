@echo off
setlocal
cd /d "%~dp0"
echo Tutup aplikasi BII sebelum membuat cadangan. Pastikan tidak ada perubahan selama proses ini.
pause
".venv\Scripts\python.exe" cadangkan.py
if errorlevel 1 goto gagal
echo Cadangan MySQL dan arsip terstruktur sudah dibuat. Simpan salinan di tempat terpisah.
pause
exit /b 0
:gagal
echo Pembuatan cadangan gagal. Lihat pesan di atas.
pause
exit /b 1
