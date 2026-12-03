# Panduan Instalasi di PC Baru

Panduan ini untuk memindahkan proyek **proses-pesanan-otomatis** ke PC/laptop lain
(Windows) agar `bat\proses-harian.bat` bisa langsung jalan.

> Jika Claude Code yang membaca file ini di PC baru: jalankan langkah-langkah di
> bagian **"Langkah instalasi"** secara berurutan lewat terminal (PowerShell/CMD),
> lalu verifikasi dengan bagian **"Cek hasil instalasi"** di paling bawah.

## 1. Ambil kode program

Kode program ini ada di GitHub: https://github.com/johansen08/proses-pesanan-otomatis
(repo **public**, jadi `git clone` tidak perlu login). Pilih salah satu cara:

**Cara A — `git clone` (disarankan, kalau Git sudah terpasang di PC baru)**

```bash
git clone https://github.com/johansen08/proses-pesanan-otomatis.git C:\proses-pesanan-otomatis
```

**Cara B — salin folder langsung dari PC lama** (USB/cloud, tanpa Git) — tetap bisa
dipakai kalau PC baru tidak ada akses internet/Git.

Kedua cara di atas **tidak** membawa file-file berikut, karena sengaja di-ignore git
(`.gitignore`) — berisi kredensial atau data operasional, bukan kode program — jadi
harus disiapkan/disalin manual sendiri di PC baru:

- `.env` — isi kredensial Jubelio (lihat langkah 5 kalau mau isi baru saja)
- `data/riwayat_picklist.xlsx` — riwayat semua picklist yang pernah dibuat (salin dari PC
  lama via USB/cloud kalau mau melanjutkan riwayat lama; kalau tidak, program akan
  membuat riwayat baru dari nol)
- `PICK LIST - EXCEL 2022 - 2024 - MASTER - TERBARU NEW.xlsx` — file master kerja tim, dikelola
  manual (tidak dibuka program). Program mencatat tiap picklist ke `PICKLIST.xlsx` di folder
  sesi label dari `data/template/picklist-form-kosong.xlsx` (ikut repo, tidak perlu disalin); tim
  copy-paste manual ke master.

Folder **`.venv`** dan **`__pycache__`** TIDAK perlu disalin — akan dibuat ulang
di PC baru (langkah 3). Folder `data/` (isi `laporan-siap-proses/`, `laporan-faktur/`, `laporan-sku-spesial/`, `riwayat_picklist.xlsx`), `label-pengiriman/`,
`logs/` boleh disalin kalau mau menyimpan histori file lama, tapi tidak wajib (dibuat
otomatis saat program pertama kali jalan).

## 2. Prasyarat: Install Python

Proyek ini dites dengan **Python 3.13** (versi persis di PC sumber: 3.13.7).
Gunakan Python **3.11 atau lebih baru** kalau 3.13 tidak tersedia — semua
library yang dipakai (`pandas`, `openpyxl`, `reportlab`, `requests`, `tzdata`,
`playwright`) kompatibel dengan versi-versi itu.

1. Unduh installer dari https://www.python.org/downloads/windows/
   (pilih "Windows installer (64-bit)" versi 3.13.x terbaru).
2. Jalankan installer, **wajib centang "Add python.exe to PATH"** di layar
   pertama, lalu klik "Install Now".
3. Verifikasi di terminal baru:

```bash
python --version
```

Harus muncul `Python 3.13.x` (atau minimal 3.11.x).

## 3. Buat virtual environment & install library

Buka terminal (PowerShell/CMD), masuk ke folder proyek, lalu jalankan:

```bash
cd C:\proses-pesanan-otomatis
python -m venv .venv
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt
```

Ini akan menginstall 6 library dari `requirements.txt`:

| Library | Kegunaan |
|---|---|
| `pandas` | Baca/olah data Excel laporan pesanan |
| `openpyxl` | Baca/tulis file `.xlsx` (Excel) |
| `reportlab` | Membuat PDF (label & laporan SKU spesial) |
| `requests` | Panggil API Jubelio |
| `tzdata` | Data zona waktu WIB (Windows tidak punya bawaan) — dipakai fitur Shopee Pagi |
| `playwright` | Hanya dipakai skrip perekam di folder `sniff/` (opsional, lihat langkah 4) |

## 4. (Opsional) Setup Playwright untuk folder `sniff/`

Hanya diperlukan jika Anda akan menjalankan `sniff\run_sniff_jubel.bat` (alat
perekam ulang alur Jubelio, dipakai kalau Jubelio mengubah tampilan/API-nya).
**Tidak diperlukan** untuk pemakaian normal lewat `bat\proses-harian.bat`.

```bash
.venv\Scripts\python -m playwright install chromium
```

## 5. Buat file `.env` (kredensial Jubelio)

Buat file bernama `.env` di root folder proyek (kalau belum ikut disalin dari
langkah 1) dengan isi:

```
JUBELIO_EMAIL=email_akun_jubelio_anda
JUBELIO_PASSWORD=password_akun_jubelio_anda
IRESIS_USERNAME=akun_iresis_khusus_bot
IRESIS_PASSWORD=password_akun_iresis
# opsional: IRESIS_URL=https://192.168.3.37/new-iresis  IRESIS_NAMA_PK=SRV-1  IRESIS_CA_BUNDLE=path\ke\sertifikat.pem
```

Ganti dengan email & password akun Jubelio yang sebenarnya. Baris
`JUBELIO_FID` dan `JUBELIO_CLIENT_KEY` opsional, boleh dikosongkan/dihapus
(default sudah diambil dari rekaman sniff di kode).

**Jangan bagikan file `.env` ini ke siapa pun** — isinya kredensial login.

## 6. Jalankan program

Klik dua kali `bat\proses-harian.bat`, atau dari terminal:

```bash
bat\proses-harian.bat
```

Program akan menampilkan menu 4 TIPE (TIPE 1-4) + Keluar seperti di
[README.md](../README.md)/[jadwal-proses.md](jadwal-proses.md).
Folder `data/` (isi `laporan-siap-proses/`, `laporan-faktur/`, `laporan-sku-spesial/`, `riwayat_picklist.xlsx`), `label-pengiriman/`, `logs/` akan dibuat
otomatis saat dibutuhkan.

**Disarankan**: coba dulu `bat\proses-harian-uji.bat` (mode uji, struktur menu sama seperti
`bat\proses-harian.bat` — tidak mengubah apa pun di Jubelio) untuk memastikan login &
koneksi API berhasil, sebelum menjalankan sesi di `bat\proses-harian.bat` yang membuat
picklist sungguhan.

## 7. (Opsional) Install SumatraPDF untuk fitur cetak bulk label

Hanya diperlukan jika akan memakai salah satu `cetak-label-*.bat` (cetak ulang bulk
label SPESIAL/GTL-SICEPAT/SATUAN/KOMBINASI lewat printer, tanpa buka PDF satu-satu).
**Tidak** diperlukan untuk alur `bat\proses-harian.bat`/`bat\jalankan.bat` biasa. Panduan
download, install, dan setup lengkap: [cetak-bulk-label.md](cetak-bulk-label.md)
bagian 2.

## 8. (Opsional) Jadwal otomatis via Windows Task Scheduler

Kalau di PC lama ada jadwal otomatis (Task Scheduler) yang menjalankan
`bat\jalankan.bat`, buat ulang di PC baru:

*Create Basic Task* → pilih jadwal → *Start a program*:
- Program: `C:\proses-pesanan-otomatis\jalankan.bat` (sesuaikan path)
- Start in: `C:\proses-pesanan-otomatis` (sesuaikan path)

---

## 8b. (Opsional) Zip hasil sesi otomatis ke Google Drive

Di akhir tiap TIPE, seluruh folder sesi (PDF label, Excel, `laporan-sesi-N.txt`) di-zip dan disalin ke
`<My Drive>/label-pengiriman/<tanggal>/<sesi>/label-pengiriman-<tanggal>-sesi-<N>.zip`. File `laporan-sesi-N.txt`
juga disalin polos di folder yang sama (di samping zip), jadi bisa dibaca dari Drive tanpa extract. Yang mengunggah ke internet
adalah aplikasi **Google Drive for Desktop** (tanpa API, tanpa login ulang, melanjutkan sendiri kalau internet putus).

1. Pasang **Drive for Desktop** (drive.google.com/drive/download), login dengan akun Gmail tujuan, biarkan berjalan
   saat Windows menyala (opsi "Launch Google Drive on system startup").
2. Folder "My Drive" dicari otomatis (`G:\My Drive`, `G:\Drive Saya`, `%USERPROFILE%\My Drive`, dst). Kalau tidak
   ketemu, isi `.env`: `GDRIVE_FOLDER=G:\My Drive`. Matikan upload: `GDRIVE_UPLOAD=0`.
3. Cek tanpa menulis apa pun: `.venv\Scripts\python src\unggah_gdrive.py --cek`.
4. Unggah ulang manual: `.venv\Scripts\python src\unggah_gdrive.py --sesi 2026-12-03/1` (atau `--tanggal 2026-12-03`).

Program hanya memastikan salinan ke folder Drive berhasil & utuh. Kalau Drive for Desktop tidak berjalan, laporan
sesi memberi `PERLU TINDAKAN` (zip belum tersinkron). Mode uji (`-uji.bat`) tidak mengunggah.

## 9. (Opsional) Dipakai bergantian di 2 perangkat (PC siang, laptop malam)

Kalau PC ini dipakai bergantian dengan perangkat lain, data kerja (`logs/`, `label-pengiriman/`,
`data/riwayat_picklist.xlsx`) disinkronkan lewat Google Drive dan perangkat diberi nama di `.env`
(`PERANGKAT=...`). Langkah lengkapnya ada di
[panduan-sinkron-google-drive.md](panduan-sinkron-google-drive.md).

---

## Cek hasil instalasi

Jalankan urutan berikut untuk memastikan semua terpasang benar:

```bash
python --version
.venv\Scripts\python -m pip list
.venv\Scripts\python -c "import pandas, openpyxl, reportlab, requests, tzdata; print('OK: semua library utama terbaca')"
```

Lalu jalankan semua uji offline (tanpa internet & tanpa menyentuh Jubelio sungguhan; server Jubelio ditiru di dalam test). Tiap file adalah skrip mandiri dan harus berakhir dengan `SEMUA UJI LULUS`:

```bash
.venv\Scripts\python tests\test_sku_spesial.py
.venv\Scripts\python tests\test_main.py
.venv\Scripts\python tests\test_jubelio.py
.venv\Scripts\python tests\test_proses_label.py
.venv\Scripts\python tests\test_print_spesial.py
.venv\Scripts\python tests\test_rekap_master_excel.py
.venv\Scripts\python tests\test_bat.py
```

`test_bat.py` memakai `cmd.exe` sungguhan, jadi hanya jalan di Windows. `test_rekap_master_excel.py` memakai folder sementara dan template di repo, tidak butuh file master tim.

Lalu pastikan file `.env` ada dan berisi `JUBELIO_EMAIL` + `JUBELIO_PASSWORD`
yang benar, baru jalankan `bat\proses-harian-uji.bat` (mode uji) sebagai tes akhir koneksi ke
Jubelio.
