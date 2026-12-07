@echo off
setlocal
cd /d "%~dp0.."

echo ==================================================================
echo   CETAK LABEL KOMBINASI REGULER (BULK)
echo ==================================================================
echo   Mencari folder sesi label-pengiriman TERBARU, menyaring label
echo   kombinasi J^&T dan SPX (Kombinasi Reguler per lantai rak), lalu
echo   mencetak J^&T dulu baru SPX (masing-masing nomor PICK terkecil
echo   dulu) ke printer yang anda pilih.
echo ==================================================================
echo.

".venv\Scripts\python.exe" src\print_spesial.py --jenis kombinasi %*

echo.
pause
