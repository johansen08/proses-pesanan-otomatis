# Standar Struktur & Penamaan Project

Aturan ini dipakai supaya nama folder/file di project ini konsisten dan langsung
menjelaskan isinya tanpa perlu buka dulu. Berlaku untuk penamaan **baru** ke depan.

## 0. Isi root project

Supaya root tidak berantakan, hanya boleh berisi:

- **Folder** (semua kode, dokumentasi, dan data ada di dalam folder masing-masing,
  lihat bagian 7)
- `.env`, `.gitignore` — file konfigurasi
- `proses-pesanan.bat` — satu-satunya `.bat` di root (tombol buka app, dulu `buka-app.bat`).
  SEMUA `.bat` lain (`proses-harian`, `proses-malam`, `cetak-label`, `jalankan` — juga dipanggil
  Windows Task Scheduler —, `instalasi`, varian `-uji`, `proses-event*`, pintasan `cetak-label-*`, `rekam-jubelio`)
  ada di folder **`bat/`**; barisnya `cd /d "%~dp0.."` (naik ke root), bukan
  `cd /d "%~dp0"` seperti `proses-pesanan.bat`
- `README.md` — halaman utama
- `requirements.txt` — daftar library Python
- `data/` — semua data hasil program yang bukan label/log: `laporan-siap-proses/`, `laporan-faktur/`,
  `laporan-sku-spesial/`, dan `riwayat_picklist.xlsx` (+ `.csv` fallback-nya) — TIDAK dikomit.
  Dua sub-folder lain DIKOMIT (dikecualikan di `.gitignore` lewat `data/*` + `!data/...`):
  `data/prototype-desktop/` (UI desktop, `index.html`) dan `data/template/`.
  Juga ada (tidak dikomit): `operator.json` (operator per PC), `cache-rak-bundle.json` (cache rak SKU
  bundle), `gdrive-zip/` (zip sementara sebelum disalin ke Google Drive).
- `data/template/picklist-form-kosong.xlsx` — template PICKLIST per sesi (dikomit; dibuat ulang lewat
  `src/buat_template_picklist.py`). Hasilnya `PICKLIST.xlsx` (+ `.menulis` sementara) ada di
  folder sesi `label-pengiriman/YYYY-MM-DD/N/`, bukan di root.

Kode Python (`.py`) **tidak** ikut di root — semua dikumpulkan dalam folder **`src/`**
(lihat bagian 2). File scratch/hasil uji manual yang menumpuk di root (mis. transkrip
`bat\proses-harian-uji.bat` yang di-redirect ke `.txt`) sebaiknya dihapus setelah selesai dipakai, bukan
dibiarkan menumpuk.

## 1. Folder

- **Huruf kecil semua**, kata dipisah tanda hubung `-` (kebab-case): `laporan-siap-proses`,
  bukan `Laporan_Siap_Proses` atau `LaporanSiapProses`.
- **Tidak pernah pakai spasi** di nama folder — spasi bermasalah di path Windows,
  command line, dan git.
- **Nama harus menjelaskan ISI**, bukan format filenya. Contoh yang diperbaiki:
  - `excel/` → **`laporan-siap-proses/`** (isinya laporan Siap Proses dari Jubelio,
    kebetulan formatnya `.xlsx` — nama folder tidak perlu menyebut format file)
  - `laporan/` → **`laporan-sku-spesial/`** (isinya PDF ringkasan SKU spesial, dipisah
    jelas dari `laporan-siap-proses/` supaya tidak tertukar)
  - `label/` → **`label-pengiriman/`** (isinya PDF label pengiriman per picklist)
- Folder 1 kata (`docs`, `logs`, `tests`, `sniff`) tidak butuh tanda hubung — aturan
  kebab-case otomatis terpenuhi kalau cuma 1 kata.

## 2. File kode Python (`.py`)

- Semua kode dikumpulkan dalam folder **`src/`** (bukan di root — lihat bagian 0),
  supaya root cuma berisi entry point (`.bat`) dan folder.
- **snake_case** (huruf kecil + garis bawah `_`): `src/sku_spesial.py`,
  `src/proses_label.py`. Ini mengikuti konvensi resmi bahasa Python (PEP 8), bukan
  pilihan bebas seperti folder — jangan diubah ke kebab-case meski aturan folder di
  atas pakai `-`.
- **Penting kalau menambah file baru di `src/`**: `main.py` menghitung folder root
  project lewat `ROOT = Path(__file__).resolve().parent.parent` (naik 1 level dari
  `src/`), supaya folder data (`data/`, `label-pengiriman/`, dst) tetap
  dibuat di root, bukan di dalam `src/`. Modul lain (`jubelio.py`, `sku_spesial.py`,
  `proses_label.py`) tidak punya `ROOT` sendiri — cukup taruh di `src/` yang sama
  supaya `import` antar modul (mis. `from proses_label import durasi` di `main.py`)
  tetap jalan tanpa perubahan, karena Python otomatis menambahkan folder skrip yang
  dijalankan (`src/`) ke `sys.path`.

## 3. File dokumentasi (`.md`)

- Dikumpulkan dalam folder **`docs/`**, kecuali `README.md` yang tetap di root (huruf
  besar semua) — itu konvensi universal supaya editor/GitHub/file explorer menampilkannya
  otomatis sebagai halaman utama project.
- Nama file dalam `docs/`: huruf kecil, kebab-case, mis. `docs/jadwal-proses.md`,
  `docs/panduan-sku-spesial.md`. Tidak perlu awalan/angka urut — nama sudah cukup
  jelas menjelaskan isinya.

## 4. Skrip batch (`.bat`)

- Huruf kecil, kebab-case, nama menjelaskan FUNGSI (bukan istilah teknis generik):
  - `bat\instalasi.bat` — setup sekali di awal (buat venv, install library, buat `.env`)
  - `bat\jalankan.bat` — wrapper generik ke `src/main.py` (terima semua opsi CLI lewat `%*`,
    dipakai juga oleh Windows Task Scheduler untuk jadwal otomatis)
  - `bat\proses-harian.bat` — menu interaktif **SUNGGUHAN** (4 TIPE: TIPE 1-4), mengubah data
    sungguhan di Jubelio
  - `bat\proses-harian-uji.bat` — kembaran `bat\proses-harian.bat` dalam **MODE UJI** (akhiran
    `-uji` menandai tidak ada perubahan apa pun di Jubelio); sengaja disamakan awalan
    nama dengan `bat\proses-harian.bat` supaya terlihat jelas keduanya sepasang
  - Sebelumnya bernama `setup.bat`/`run.bat`/`menu.bat`/`uji.bat` — dua nama pertama
    diganti karena bahasa Inggris (tidak konsisten dengan sisa project yang berbahasa
    Indonesia), dua terakhir diganti karena "menu"/"uji" saja belum menjelaskan ini
    menu proses **harian** yang mana.

## 5. File yang dibuat OTOMATIS oleh program saat runtime

Nama file laporan/label yang di-generate `src/main.py`/`src/jubelio.py`/
`src/proses_label.py` (mis. `laporan_siap_proses_2026-09-30_065510.xlsx`,
`SKU_Spesial_2026-09-30_0654.pdf`, `PICK-000155300_1QTY-REGULER_...pdf`, folder sesi
`label-pengiriman/2026-09-30/5/`, DAN subfolder di dalamnya seperti `SPESIAL`/
`JNT_SPESIAL`/`SPX_SPESIAL` (Alur 1), `URGENT` (Alur 2), `SATUAN`/`JNT_SATUAN`/`SPX_SATUAN`
dan `KOMBINASI`/`JNT_KOMBINASI`/`SPX_KOMBINASI` (Alur 3), serta folder Shopee Pagi, J&T Siang,
SPX Standard, GTL-SiCepat spesial, dan mode event — daftar lengkapnya konstanta `SUBFOLDER_*` &
`_gabung_kurir()` di `src/proses_label.py`; pola namanya di bagian 6)
**TIDAK** mengikuti aturan kebab-case di atas dan **sengaja tidak diubah** oleh
standarisasi ini, karena:

- Formatnya (garis bawah `_` sebagai pemisah tanggal/jam/kode pada nama file, dan
  struktur folder tanggal/nomor sesi pada `label-pengiriman/`) adalah bagian dari
  **logika program**, bukan sekadar rapikan folder — mengubahnya berarti mengubah kode
  di `src/main.py`/`src/jubelio.py`/`src/proses_label.py`.
- Beberapa nama folder di antaranya di-parse ulang oleh kode (mis. `sesi_label_baru()`
  dan `folder_label_sesi()` di `src/main.py`, serta `folder_sesi_terbaru()` di
  `src/print_spesial.py`, yang mencari folder tanggal `YYYY-MM-DD` berisi subfolder
  bernomor `N` di dalam `label-pengiriman/`) — ganti strukturnya bisa merusak fungsi
  itu.

Kalau suatu saat pengecualian di bagian 6 mau distandarkan juga, lakukan sebagai perubahan kode
tersendiri (bukan bagian dari rapi-rapi struktur folder), dan uji dulu lewat
`tests/test_main.py` (pembuatan sesi) dan `tests/test_print_spesial.py` (pencarian
sesi terbaru).

## 6. Aturan nama hasil generate

Pola yang dipakai untuk nama **baru** yang dibuat program:

- Folder sesi, awalan label, dan folder hasil: HURUF BESAR.
- `_` memisahkan **kurir** dari **bagian** (`JNT_SATUAN`, `SPXHEMAT_KOMBINASI`) serta memisahkan
  bagian-bagian nama file (`PICK-..._<label>_<tanggal>_<jam>.pdf`).
- `-` memisahkan **kata** di dalam satu bagian (`JNT-SIANG-SPESIAL`, `SPESIAL-SATUAN`).
- Blok rak ditulis terpisah: `BLOK-A`, `BLOK-A1`, `BLOK-AB` (sejak 2026-12-09; label lama `BLOKA` tetap
  dikenali pilah satuan).
- Kode kurir ditulis tanpa pemisah: `JNT`, `JNTNDD`, `SPX`, `SPXHEMAT`, `SPXHEMATPAGI`, `SPXSTD`.
- File jurnal/catatan di `logs/` dan `data/`: huruf kecil, `snake_case` (`picklist_terhenti.jsonl`).
- Jenis cetak (`--jenis`): huruf kecil, kebab-case.

**Pengecualian yang sudah terlanjur ada — JANGAN diganti.** Nama-nama ini dibaca ulang oleh cetak,
pemulihan sesi, pilah satuan, dan catatan "sudah dicetak"; menggantinya membuat sesi lama tidak
terbaca atau label tercetak dobel:

| Nama | Menyimpang karena |
|---|---|
| `SPX_PAGI`, `JNT_SIANG`, `SPX_STANDARD`, `GTL_SICEPAT_SPESIAL` | `_` dipakai sebagai pemisah kata |
| label `JNTSIANG-1QTY-REGULER` (dibanding `JNT-SIANG-*`) | tanpa pemisah di `JNTSIANG` |
| label `SHOPEE-PAGI-*` di folder `SPX_PAGI` / `SPX-PAGI-SPESIAL` | "Shopee Pagi" = "SPX Pagi" |
| `detail-resi-spesial-gtl-sicepat.xlsx` di akar folder sesi | detail spesial lain ada di dalam subfoldernya |
| jenis `jnt-siang-spesial`, `spx-pagi-spesial` (dibanding `spesial-jnt`, `satuan-jnt-siang`) | urutan kata terbalik |
| kelas `jnt-siang-satuan` di `pulihkan_sesi.py` | jenis cetaknya `satuan-jnt-siang` |
| `resi-tercetak-*.jsonl`, `resi-sedang-dicetak.json`, `resi-dobel_*.txt`, `metrik-*.jsonl`, `cache-rak-bundle.json` | kebab-case di `logs/`/`data/` |
| `SKU_Spesial_<tanggal>.pdf` | huruf kapital di awal kata |

## 7. Struktur saat ini

```
proses-pesanan-otomatis/
├─ README.md                      # halaman utama, tetap di root
├─ .env / .gitignore              # konfigurasi
├─ requirements.txt               # daftar library Python
├─ proses-pesanan.bat             # satu-satunya .bat di root (buka app)
├─ bat/                           # semua .bat lain (proses-harian, jalankan, instalasi, varian -uji, ...)
├─ src/                           # semua kode, snake_case
│  ├─ main.py                  # entry point CLI
│  ├─ jubelio.py, iresis.py, jaringan.py                      # akses server
│  ├─ proses_label.py, sku_spesial.py, pilah_satuan.py, ...   # proses pesanan
│  ├─ alur.py, menu_konsol.py, jalankan_harian.py, server_ui.py  # menu & UI
│  └─ print_spesial.py, peringatan_*.py, ...                  # cetak & pengawasan
├─ docs/                          # dokumentasi lain, semua kebab-case
│  ├─ standar-struktur-proyek.md  # dokumen ini
│  ├─ instalasi.md
│  ├─ jadwal-proses.md
│  ├─ rencana-pengembangan.md
│  ├─ panduan-sku-spesial.md
│  ├─ referensi-implementasi-sku-spesial-awal.md
│  ├─ analisa-alur-cetak-label.md
│  ├─ desain-pecah-per-blok-rak.md
│  ├─ rencana-pecah-satuan-per-sub-blok.md
│  ├─ panduan-sinkron-google-drive.md
│  ├─ referensi-api-jubelio.md
│  ├─ cetak-bulk-label.md
│  └─ pep-8.md
├─ tests/                         # kasus uji
├─ sniff/                         # perekam alur Jubelio (tools dev)
├─ data/                          # data program (hasil unduh tidak dikomit, dibuat otomatis)
│  ├─ laporan-siap-proses/        # Excel hasil download Jubelio
│  ├─ laporan-faktur/             # Excel faktur & pesanan untuk upload IRESIS
│  ├─ laporan-sku-spesial/        # PDF ringkasan SKU spesial
│  ├─ riwayat_picklist.xlsx       # riwayat semua picklist
│  ├─ template/                   # template PICKLIST per sesi (dikomit)
│  └─ prototype-desktop/          # UI desktop index.html (dikomit)
├─ label-pengiriman/              # PDF label pengiriman per picklist (dibuat otomatis)
└─ logs/                          # log tiap eksekusi (dibuat otomatis)
```
