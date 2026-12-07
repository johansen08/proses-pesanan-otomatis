@echo off
setlocal
cd /d "%~dp0.."

echo ==================================================================
echo   CETAK LABEL SATUAN / 1 QTY REGULER (BULK)
echo ==================================================================
echo   Mencari folder sesi label-pengiriman TERBARU, menyaring label
echo   satuan J^&T dan SPX (1 Qty Reguler per grup rak), lalu mencetak
echo   J^&T dulu baru SPX (masing-masing nomor PICK terkecil dulu) ke
echo   printer yang anda pilih.
echo ==================================================================
echo.

".venv\Scripts\python.exe" src\print_spesial.py --jenis satuan %*

echo.
pause
