@echo off
setlocal
cd /d "%~dp0.."

rem Proses MALAM harian: urgent + J&T dan SPX dipisah, tanpa menu, tanpa IRESIS. MODE UJI: tanpa --jalankan, tidak mengubah data di Jubelio.
rem Peluncur tipis: semua langkah/urutan/flag ada di src\alur.py (satu sumber, sama dengan UI),
rem menunya di src\menu_konsol.py. JANGAN menulis ulang daftar langkah di .bat ini.
".venv\Scripts\python.exe" src\menu_konsol.py malam --uji
if errorlevel 1 pause
