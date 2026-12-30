# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Bahasa

Codebase ini (kode, dokumentasi, nama variabel/fungsi, commit, log) sebagian besar ditulis
dalam Bahasa Indonesia secara sengaja — ikuti konvensi yang sudah ada saat menambah/mengubah
kode atau dokumentasi, jangan terjemahkan ke Inggris.

## Apa project ini

Otomatisasi proses pesanan (picklist → resi → label pengiriman) untuk toko online yang pakai
Jubelio sebagai sistem manajemen pesanan. Tidak ada UI web — semuanya CLI Python dijalankan
lewat `.bat` di Windows, dipicu manual oleh tim operasional atau Windows Task Scheduler.
Jubelio diakses lewat API HTTP langsung (bukan browser automation) menggunakan cookie token
dari login; `sniff/` berisi perekam traffic (Playwright) untuk re-reverse-engineer alur kalau
Jubelio berubah.

## Menjalankan & menguji

```bash
# Install sekali di awal
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt

# Jalankan alur utama (lihat --help untuk semua opsi; lihat juga README.md per-alur)
bat\jalankan.bat
bat\jalankan.bat --label --kurir jnt --sku <SKU> --jalankan

# Uji tanpa akses internet (server Jubelio / requests ditiru di dalam test)
.venv\Scripts\python tests\test_proses_label.py
.venv\Scripts\python tests\test_print_spesial.py
.venv\Scripts\python tests\test_resi_tercetak.py # catatan cetak per resi + peringatan cetak dobel
.venv\Scripts\python tests\test_sku_spesial.py
.venv\Scripts\python tests\test_jubelio.py
.venv\Scripts\python tests\test_iresis.py # upload IRESIS (requests ditiru)
.venv\Scripts\python tests\test_main.py
.venv\Scripts\python tests\test_rekap_master_excel.py
.venv\Scripts\python tests\test_server_ui.py
.venv\Scripts\python tests\test_operator_aktif.py
.venv\Scripts\python tests\test_pilah_satuan.py
.venv\Scripts\python tests\test_peringatan_sisa.py
.venv\Scripts\python tests\test_wajib_cek.py
.venv\Scripts\python tests\test_jalankan_harian.py
.venv\Scripts\python tests\test_jaringan.py # retry koneksi putus (jaringan.py) + buat picklist tidak ganda
.venv\Scripts\python tests\test_laporan_sesi.py # laporan-sesi-N.txt per TIPE (PERLU TINDAKAN)
.venv\Scripts\python tests\test_unggah_gdrive.py # zip sesi -> folder Google Drive for Desktop
.venv\Scripts\python tests\test_metrik.py # metrik JSONL + analisis anomali/pembanding
.venv\Scripts\python tests\test_alur_gagal_ulang.py # gagal di picking/resi/PDF -> ulang -> Excel 1 baris, warna, metrik (Jubelio tiruan)
.venv\Scripts\python tests\test_ringkasan_harian.py # ringkasan harian (TIPE molor, gangguan per jam, WAJIB CEK, laporan sesi)
.venv\Scripts\python tests\test_penjaga_tes.py # penjaga tes (jaringan & tulis data asli diblokir)
.venv\Scripts\python tests\jalankan_semua.py # SEMUA tes di bawah penjaga + snapshot sebelum/sesudah (bukti data tak tersentuh)
.venv\Scripts\python tests\test_sumber_daya.py # mode hemat RAM 8 GB, prioritas proses, gerbang RAM, pandas dimuat saat dibutuhkan
.venv\Scripts\python tests\test_alur.py     # definisi langkah/TIPE + menu konsol (WAJIB setelah mengubah langkah/flag)
.venv\Scripts\python tests\test_bat.py      # WAJIB setelah mengubah file .bat apa pun
```

Tidak ada test runner (pytest dsb) terpasang sebagai framework — tiap file test adalah skrip
mandiri yang dijalankan langsung dengan `python`, memakai server Jubelio tiruan
(`JubelioPalsu`/mock di `test_proses_label.py`, berbasis fixture kecil `tests/fixtures/rekaman_report_jubelio.har` hasil ringkasan rekaman HAR sniff 2026-09-26)
atau `requests.get`/`post`/`Session` yang ditiru langsung (`test_jubelio.py`), bukan
`unittest`/`pytest` assertions berjalan via CLI test discovery. Jalankan satu file sekaligus
seperti di atas untuk "menjalankan satu test". `test_sku_spesial.py` dan `test_main.py` murni
logika data/filesystem (tanpa API sama sekali) — cocok dijalankan paling sering karena paling
cepat dan jadi yang pertama dicek kalau mengubah aturan bisnis SKU spesial atau penomoran
sesi label.

**Mode uji vs sungguhan**: hampir semua alur CLI defaultnya adalah mode uji (read-only, hanya
menampilkan rencana) kecuali diberi flag `--jalankan`, yang baru benar-benar mengubah data di
Jubelio. `bat\proses-harian-uji.bat` adalah kembaran `bat\proses-harian.bat` yang selalu memakai mode
uji — pakai ini untuk mencoba perubahan sebelum menjalankan `bat\proses-harian.bat` sungguhan.

## SPX Instant punya langkah sendiri (2026-12-17)

`SPX Instant` & `SPX Instant Prioritas` HANYA diproses langkah "Urgent SPX Instant" (`--urgent --channel spx-instant`, semua TIPE/EVENT kecuali MALAM & EVENT - MALAM sejak 2026-12-23, sebelum
langkah Shopee mana pun; picklist `SPX-INSTANT`, folder `SPX_INSTANT`, jenis cetak `spx-instant`; tanpa filter `order_type`, tidak pernah
`--lewati-malam`, semua jam). **HANYA cetak label, TIDAK PERNAH "Siap Kirim"** (2026-12-17): `wms/sales/shipments/orders/` & slot pickup tidak
dikirim untuk pesanan Instant (resi tidak diambil; PDF berbarcode nomor pesanan) - `proses_label._baris_instant()`/`_siap_cetak()`, di jalur utama,
pemulihan & resi susulan. Jalur baru yang meminta resi WAJIB memisahkan `_spx_instant()` dulu. Siap Kirim Instant manual di Jubelio. Semua alur spesial/satuan/kombinasi/Shopee Pagi membuangnya: saringan klien `proses_label._buang_kurir_kecuali()` dan
`sku_spesial.AWALAN_SPX_INSTANT` (hitungan spesial dari Excel). Alur BARU yang mengambil pesanan SPX WAJIB lewat saringan itu (filter `spx` Jubelio
mencocokkan sebagian teks, jadi Instant ikut terambil). Tes: `tests/test_proses_label.py`, `tests/test_sku_spesial.py`, `tests/test_alur.py`.

## Rak gudang = blok A-D (bukan lantai)

Nomor rak berformat `A1-1-1 /1`: huruf pertama = **blok**. Semua picklist lintas SKU dipecah
`BLOK-A`..`BLOK-D` + `LAINNYA` (sejak 2026-12-09); bagian Kombinasi reguler juga per gabungan blok `BLOK-AB`..`BLOK-ABCD`; aturannya hanya di `sku_spesial.BLOK_RAK`/`blok_rak()`.
Picklist **satuan** (1 Qty Reguler & satuan J&T Siang) dipecah lebih rinci per **lorong** `BLOK-A1-1` .. `BLOK-A1-12`, `BLOK-A2-1`, ... (sejak 2026-12-12; `lorong_rak()`, rantai `A` -> `A1` -> `A1-12` lewat `induk_kelompok()`/`label_kelompok()`; sakelar tingkat `TINGKAT_PECAH_SATUAN` = `"lorong"` | `"sub-blok"` | `"blok"`, sakelar lama `PECAH_SATUAN_PER_SUB_BLOK` False = per blok; label `BLOK-A1`/`BLOK-A` lama tetap dikenali). Rencana & hasil ukur: [docs/rencana-pecah-satuan-per-lorong.md](docs/rencana-pecah-satuan-per-lorong.md).
Detail: [docs/desain-pecah-per-blok-rak.md](docs/desain-pecah-per-blok-rak.md). Label `LANTAI*`/`2A`
di catatan lama atau folder sesi lama = skema sebelumnya.

## Arsitektur

Modul di `src/` (snake_case wajib — lihat
[docs/standar-struktur-proyek.md](docs/standar-struktur-proyek.md) untuk aturan penamaan
project secara umum, root tidak boleh berisi file `.py`):

- `src/jubelio.py` — login API Jubelio & download Excel laporan (HTTP langsung dengan cookie
  `JB_OMNI_ACCESS_TOKEN`, bukan browser). Kalau Jubelio mengubah alurnya dan download gagal,
  rekam ulang lewat `bat\rekam-jubelio.bat` untuk menemukan endpoint baru.
- `src/sku_spesial.py` — baca Excel hasil download, hitung mana SKU yang "spesial"
  (lihat [docs/panduan-sku-spesial.md](docs/panduan-sku-spesial.md) untuk aturan bisnisnya),
  buat PDF ringkasan.
- `src/proses_label.py` — modul terbesar (~1000 baris): semua alur picklist → picking → resi →
  label PDF, untuk SEMUA skenario (SKU spesial per-SKU, urgent per-channel/kurir, reguler,
  Shopee Pagi, J&T Resi Siang), plus pencatatan riwayat ke `data/riwayat_picklist.xlsx`. Label
  Lazada diminta dengan `isFromLz=true` (template "Label Pengiriman Lazada", A5) lalu
  disimpan apa adanya (A5) — tanpa `isFromLz` PDF-nya beda dari unduhan manual (sniff
  2026-10-07). Di kertas 100x150 mm label Lazada harus dicetak skala 68% - dilakukan otomatis
  oleh `print_spesial.py` (lihat di bawah).
  **GTL-SiCepat spesial** (2026-10-23): langkah TERSENDIRI "Spesial GTL & SiCepat" (`main.py --urgent --channel gtl-sicepat-spesial`, ada di SEMUA TIPE/EVENT/MALAM, tepat SEBELUM "Urgent GTL & SiCepat") mengecek SKU yang punya
  >= `MIN_RESI` (3) pesanan (1 item, qty 1, bukan bundle, bukan `C225-UB`, nilai != 0; `pisah_spesial_per_sku()` via `items-to-pick`,
  read-only, gagal = semua dipecah per blok) -> picklist `GTL-SICEPAT-SPESIAL-<SKU>` di subfolder SENDIRI `GTL_SICEPAT_SPESIAL`
  (bukan URGENT; jenis cetak `gtl-spesial`, tampil "GTL-SiCepat Spesial" di UI Cetak & menu `cetak-label.bat`) dibuat DULU, sisanya baru
  dipecah per blok rak BLOK-A/B/C/D/LAINNYA (tetap URGENT, jenis `gtl-sicepat`; pemulihan sesi mengenali keduanya lewat `kelas_jenis()`). Detail resi: `detail-resi-spesial-gtl-sicepat.xlsx` di folder sesi
  (`detail_spesial_terpisah()`, ikut ditulis jalur `--lanjut`/pemulihan selama nama label dipertahankan). Tes: `tests/test_proses_label.py`.
  **SPX Pagi spesial** (TIPE 2; langkah TERSENDIRI "Spesial SPX <= 12.00 (Resi Pagi)" = `main.py --shopee-pagi --spesial-saja`, tepat sebelum langkah "SPX <= 12.00 (Resi Pagi)" = `--shopee-pagi` yang kini hanya per blok; `proses_shopee_pagi(spesial_saja=)`): SKU dengan >= `MIN_RESI` pesanan (aturan sama, `pisah_spesial_per_sku()`) dibuat picklist `SHOPEE-PAGI-SPESIAL-<SKU>` di folder `SPX-PAGI-SPESIAL` (PDF per SKU + `detail-resi-spesial-spx-pagi.xlsx` DI DALAM folder itu; sisa tetap `SHOPEE-PAGI-BLOK-*` di `SPX_PAGI`); jenis cetak `spx-pagi-spesial` (UI: "Shopee Pagi Spesial", menu `cetak-label.bat`). Peta awalan label -> subfolder/detail ada di `SPESIAL_TERPISAH` (`proses_label.py`), dipakai juga GTL-SiCepat.
  **SPX Pagi satuan** (2026-12-17, TIPE 2; urut: spesial -> "Satuan SPX <= 12.00 (Resi Pagi)" = `--shopee-pagi --satuan-saja` -> sisanya/kombinasi
  per blok, pola sama dengan J&T Resi Siang): pesanan 1 qty per blok/lorong rak, label `SPXPAGI-1QTY-REGULER-BLOK-<x>` di folder `SPXPAGI_SATUAN` (jenis
  cetak `satuan-spx-pagi`, ikut `pilah_satuan`). Satuan yang gagal dibuat di langkah itu tetap diambil langkah per blok sesudahnya.
  **SPX Standard spesial (event, 2026-10-31)**: `main.py --spx-standard [--pagi] --spesial-saja` ("Spesial SPX Standard"/"Spesial SPX Standard Pagi <= 12.00", di SEMUA EVENT - TIPE/MALAM, tepat SEBELUM langkah per bloknya): SKU >= `MIN_RESI` pesanan SPX Standard -> picklist `SPX-STANDARD-SPESIAL-<SKU>` dan versi pagi `SHOPEE-PAGI-SPX-STANDARD-SPESIAL-<SKU>`, KEDUANYA di folder `SPX-STANDARD-SPESIAL` (sejak 2026-12-12; dulu di `SPX_STANDARD`/`SPX-PAGI-SPESIAL`) dengan `detail-resi-spesial-spx-standard.xlsx`; lewat `SPESIAL_TERPISAH`. Jenis cetak `spx-standard-spesial` (UI "SPX Standard Spesial", menu HARIAN) SELALU terpisah dari `spx-standard`/`spx-pagi-spesial`: `FILTER_NAMA_KECUALI` di `print_spesial.py` membuang file spesial dari kedua jenis itu, juga di sesi lama yang menaruhnya di folder yang sama; paket `spx-standard` = spesial -> pagi -> seharian.
  **J&T Resi Siang 3 langkah** (TIPE 4 & EVENT - TIPE 4, `main.py --jnt-siang [--spesial-saja|--satuan-saja]`, urut: "Spesial J&T <= 15.00 (Resi Siang)" -> "Satuan J&T <= 15.00 (Resi Siang)" -> "J&T <= 15.00 (Resi Siang)" per blok; `_subkelompok_jnt_siang()`): spesial = picklist `JNT-SIANG-SPESIAL-<SKU>` di folder `JNT-SIANG-SPESIAL` (+ `detail-resi-spesial-jnt-siang.xlsx` di dalamnya, jenis cetak `jnt-siang-spesial`); satuan = pesanan 1 qty per blok rak, label `JNTSIANG-1QTY-REGULER-BLOK-<x>` di folder `JNTSIANG_SATUAN` (jenis cetak `satuan-jnt-siang`; folder satuan per kurir, jadi ikut `pilah_satuan` bebas jam bersama satuan jam sebelumnya - `cari_pdf_satuan(jendela=True)` membuang HANYA satuan gabungan sesi di luar jendela jam); sisanya per blok di `JNT_SIANG`.
  **Optimasi P1 (2026-10-30)**: (1) `snapshot_siap_proses.py` - Excel Siap Proses + nilai pesanan diunduh SEKALI per TIPE/job (env `SNAPSHOT_SIAP_PROSES` diisi `menu_konsol.py` & `jalankan_harian.py`; `main.muat_data_excel()` memakainya, umur maks 30 menit, tanpa env = unduh baru seperti dulu; resi kandidat yang belum ada dicari terpisah `ambil_nilai_pesanan(semua_halaman=False)`); (2) pra-cek `main.pracek_lewati()` - `--label --tanpa-reguler` dilewati kalau pesanan Siap Proses kurir itu < `MIN_RESI`, `--reguler` kalau 0 (1 request `proses_label.jumlah_siap_proses()`, batas atas, gagal = lanjut); (3) `--jnt-siang --event` membuang J&T NDD (langkah event J&T Siang di `KATALOG_EVENT` membawa `--event`); (4) `pulihkan_sesi.kelas_jenis()` mengenali label per kurir (`satuan-JNT`, `kombinasi-SPXHEMAT`, `spx-standard`, `bawaan_jenis()`).
  **Optimasi P2 (2026-10-30)**: (1) spesial berbasis `items-to-pick` (GTL/SPX Pagi/J&T Siang) diurutkan menurut rak master (`_rak_per_sku()`, `rack_no` kartu item, SKU tanpa rak di akhir) seperti spesial Excel - keduanya lewat satu kunci `sku_spesial.kunci_urut_spesial()` (rak terkecil dulu A1-1-1, A1-1-2, ..., angka alami; sejak 2026-12-12 SKU tanpa rak juga di akhir pada jalur Excel, dulu justru di awal; "No Rak" spesial Excel = rak TERKECIL SKU (`_rak_terkecil()`), bukan rak dominan; jalur items-to-pick memakai satu rak master); (2) `buat_picklist()` memakai `_saring_item()` (bukan `_cek_item()` ketat): hanya PESANAN janggal (item lain, qty != 1, bundle bukan PTAA, hilang, lokasi di luar lokasi terbanyak) yang dikeluarkan, SKU tetap jadi selama >= `MIN_RESI`; pesanan SKU spesial yang tidak jadi picklist spesial (SKU dilewati/gagal atau dikeluarkan) dilaporkan `proses(dilepas=)` dan `main.proses_label_sku()` mengeluarkannya dari `resi_spesial_semua` supaya diproses picklist REGULER (dulu hilang sampai peringatan 'pesanan tak tersentuh'); (3) paket cetak `event-urgent-siang` (gtl-spesial, gtl-sicepat, jnt-siang-spesial, satuan-jnt-siang, jnt-siang) di grup EVENT menu cetak; (4) log durasi per fase (`_log_fase()`: picking | resi | pdf, dan fase buat picklist) untuk optimasi berbasis data.
  **Prefetch spesial (B3, 2026-10-30)**: `proses()` mencari pesanan (`cari_pesanan`, hanya BACA) `JENDELA_PREFETCH_SKU` (4) SKU ke depan di thread lain selagi picklist SKU sebelumnya dibuat; hasilnya dipakai `buat_picklist(pesanan_awal=)` HANYA percobaan pertama; pembuatan picklist tetap SERIAL berurutan (nomor PICK/deteksi terlompat); prefetch gagal = cari sendiri.
  **Optimasi 2026-11-11** (celah 3-4 menit tanpa log di antara "Kandidat (rencana)" dan "MEMPROSES"): (1) fallback rak SKU bundle
  (`main._lengkapi_fallback_bundle()`) memakai SATU pencarian per SKU (`_rak_komponen_bundle()`, cache di `Klien` + `data/cache-rak-bundle.json`
  umur 30 menit, per SKU), SKU unik diresolusi paralel, ada log "Fallback rak SKU bundle: ..." dan waktunya masuk "Waktu buat daftar resi
  spesial"/"Total waktu"; (2) `proses()` mengirim langkah 3-6 tiap picklist ke `Gelombang` SEGERA setelah picklist dibuat (dulu menunggu semua SKU
  selesai dibuat). Tes: `tests/test_proses_label.py`.
  **Ketahanan login (2026-11-11)**: `jubelio.login()` mengulang HTTP 502/503/504 (`MAKS_COBA_LOGIN_GATEWAY` 4x, jeda 5/10/15 dtk);
  `Klien` yang mendapat HTTP 401 di tengah proses login ulang otomatis (`Klien.login_ulang`, diisi `main.login()`; maks `MAKS_LOGIN_ULANG` 3x
  per Klien, aman dari banyak worker) lalu mengulang request itu dengan token baru - tanpa `login_ulang` perilaku lama (401 = error).
- `src/print_spesial.py` — program terpisah untuk mencetak ulang (bulk, lewat SumatraPDF,
  parameter `--jenis`) label SPESIAL/GTL-SICEPAT/SATUAN/KOMBINASI yang sudah ada; tidak
  membuat picklist/label baru. Punya 31 jenis (termasuk `spesial-satuan`/`sisa-satuan` = hasil `pilah_satuan.py`, folder tingkat tanggal dilampirkan ke sesi TERAKHIR tanggal itu; paket `pilah-satuan`); `bat\cetak-label.bat` = MENU (grup HARIAN/EVENT/
  PER KURIR/satu jenis; `PAKET` = beberapa jenis berurutan dalam 1 sesi, printer dipilih sekali).
  Default hanya mengambil folder sesi TERBARU yang berisi PDF (sesi kosong dilewati); `--semua-sesi [--hari N]` (dan pertanyaan di menu)
  mencetak semua sesi N hari terakhir terlama→terbaru, dedupe lewat `logs/sudah_dicetak.txt`,
  nomor terlompat dicek per sesi. `--file PDF` (diulang) / `--file-dari DAFTAR.txt` mencetak file
  PDF TERTENTU saja (untuk UI pilih-per-file): path harus ada, `.pdf`, dan di dalam
  `label-pengiriman` (kalau tidak, error sebelum cetak apa pun); dedupe sama; tidak bisa digabung
  `--jenis`/`--paket`/`--folder`/`--semua-sesi`/`--ulang`.
  Hanya `bat\cetak-label.bat` + 4 pintasan harian yang boleh ada sebagai `.bat` cetak (dikunci
  `tests/test_print_spesial.py`) — jenis baru cukup ditambah di `JENIS_LABEL` + `MENU`/`PAKET`,
  JANGAN membuat `.bat` per jenis lagi.
  **Cetak terputus & lanjut per halaman** (insiden 2026-10-10: file LANTAI1/2 gagal beruntun): file yang
  tidak selesai ("lewati" saat printer bermasalah, job hilang dari antrean, atau batas tunggu habis)
  dicatat beserta `PagesPrinted`/`TotalPages` (Get-PrintJob) di `logs/cetak_sebagian.json`. Lanjut lewat
  menu "LANJUTKAN cetak yang terputus" / `--lanjut-sebagian [--mulai-dari PDF=HALAMAN ...]` — hanya halaman
  sisa (SumatraPDF `-print-settings "N-total"`), sisa job lama dibuang dulu (`Remove-PrintJob`) supaya tidak
  dobel. Tanpa konsol (stdin=DEVNULL, dari UI) status printer bermasalah ditunggu `TUNGGU_PRINTER_PULIH_S`
  (180 dtk) sebelum file dilewati, dan file gagal dicoba ulang otomatis `PERCOBAAN_ULANG_CETAK`x. Akurasi
  halaman bergantung driver melapor ke spooler (printer thermal tertentu tidak) — makanya halaman mulai
  bisa diganti user. Tes: `tests/test_print_spesial.py`.
  **Dokumen panjang dipotong** (2026-10-15; cetak berhenti ~halaman 103 pada file 100+ halaman, timeout SumatraPDF 120 dtk
  memotong job di spooler): `cetak()` mengirim dokumen > `POTONG_HALAMAN` (50) halaman sebagai beberapa job berurutan
  (`-print-settings "1-50"`, `"51-100"`, ...), tiap potongan dipantau & diulang sendiri (`PERCOBAAN_ULANG_CETAK`) sehingga potongan
  yang sudah tercetak tidak dobel; potongan gagal/dilewati dicatat ke `cetak_sebagian.json` relatif seluruh dokumen (lanjut sebagian
  ikut dipotong). Tes: `uji_cetak_dokumen_panjang_dipotong_per_50_halaman`.
  **Cetak banyak printer** (2026-10-15): UI Cetak tombol "Banyak printer" -> `POST /api/cetak {"files", "printers": [...]}`
  (`server_ui.mulai_cetak_banyak()`): file terpilih dibagi jadi blok BERURUTAN dengan bobot halaman terberat sekecil mungkin
  (`print_spesial.bagi_ke_printer()`, DP), tiap printer = satu job `mulai_cetak` biasa (proses terpisah); semua printer harus
  bebas sebelum satu pun dimulai; printer berlebih (file < printer) tidak dipakai; printer virtual (OneNote/PDF/XPS/Fax) ditandai
  di `/api/printer` ("virtual"). Catatan `cetak_sebagian.json` dikunci (`_kunci_catatan`) karena 5 proses bisa menulis bersamaan.
  **Label Lazada skala 68%** (2026-10-13): PDF Lazada A5, kertas 100x150 mm. `cetak()` mengirim SALINAN
  sementara (`buat_salinan_skala()`, `pypdf`: halaman > 100x150 diperkecil `SKALA_LAZADA` di tengah halaman
  100x150) + `-print-settings noscale` untuk SEMUA file `PICK-..._LAZADA_...` (jenis `lazada`, `--file` dari UI
  kelompok "Urgent Lazada · skala 68%", `--ulang`, lanjut sebagian). Jumlah halaman sama; `sudah_dicetak` tetap
  path asli. SumatraPDF tidak punya opsi skala persen - jangan diganti `-print-settings fit/shrink`.
  **Cetak per resi / anti dobel** (2026-12-08, `src/resi_tercetak.py`): tiap halaman yang keluar dicatat resinya di
  `logs/resi-tercetak-YYYY-MM.jsonl` (dibaca 3 bulan; tidak pernah dihapus program). Kunci = "No Resi", label Lazada = nomor di bawah
  "Diantar oleh", cadangan no pesanan lalu sidik teks. SEMUA jalur cetak lewat `putuskan_dobel()` (jenis/paket, `--file`, `--ulang`, coba ulang,
  lanjut sebagian): resi sudah dicetak / dua kali di pilihan -> ditanya lewati (bawaan) / cetak ulang / batal, juga dengan `--tanpa-konfirmasi`
  dan `--cetak-ulang-semua`; tanpa konsol = lewati; `--dobel skip|cetak` menjawab di muka. "Lewati" per HALAMAN. UI: server menjawab
  `{"perlu_konfirmasi"}` tanpa mencetak (pop up), memeriksa juga resi di job printer lain & seluruh pilihan "Banyak printer" (`--dobel-dari`).
  File bertanda tercetak berumur <= 3 hari disusulkan ke catatan sekali. PDF yang dicetak manual di luar program tidak tercatat.
  Label > 1 halaman: halaman lanjutan (tanpa resi & tanpa blok "Penerima"/"Diantar oleh") memakai kunci label sebelumnya (`kunci_halaman()`),
  dan resinya baru dicatat setelah halaman TERAKHIR label keluar (cetak terputus di tengah label tidak membuat sisanya dilewati).
  Jalur cetak baru WAJIB lewat `putuskan_dobel()` + `cetak()`. Tes: `tests/test_resi_tercetak.py`.
  **Daftar resi yang bisa dicek (2026-12-09)**: konsol menampilkan semua nomor resi + `logs/resi-dobel_*.txt` + pop up Windows, pilihan `O`
  membuka daftar & PDF-nya; pop up UI memuat SEMUA baris (tidak dipotong), "Salin semua", tautan buka PDF yang akan dicetak & PDF asal di halamannya
  (`GET /api/pdf?rel=`, hanya PDF di `label-pengiriman`), dan tidak bisa ditutup Esc/klik latar. File asal selalu path relatif (sesi `N` dan
  `N-PEMULIHAN` bernama file sama). Resi yang SEDANG dikirim proses cetak lain di PC yang sama (`logs/resi-sedang-dicetak.json`, hanya PID hidup)
  ikut dianggap dobel, jadi dua jendela cetak bersamaan tidak sama-sama lolos.
- `src/pilah_satuan.py` — pilah ulang label SATUAN yang sudah dicetak (`python src/pilah_satuan.py --tanggal YYYY-MM-DD`):
  READ-ONLY ke Jubelio (GET `sales/picklists/{id}`), SEMUA jenis satuan (2026-10-23: gabungan `SATUAN` + per kurir `JNT_/SPX_/SPXHEMAT_/SPXHEMATPAGI_/JNTNDD_SATUAN`, `pdf_satuan_sesi()`) dikumpulkan lintas sesi; **J&T dan SPX dipilah TERPISAH** (2026-12-07: `kode_kurir()` = JNT/SPX/LAIN, ambang `MIN_RESI` dihitung per kurir, tidak pernah satu PDF berisi dua kurir); TANPA batas jam (2026-10-24: syarat 07.00-12.00 / 20.00-07.00 dihapus, sesi jam berapa pun boleh; `periksa_sesi()` hanya menolak sesi tanpa label satuan atau yang PDF-nya baru diubah); resi kurir selain J&T/SPX tidak dihitung; memetakan tiap label PDF SATUAN semua sesi ke SKU lewat "No Resi"
  di teks label (label > 1 halaman dipindah utuh & dihitung 1 resi, aturan `resi_tercetak.kunci_halaman()`), lalu SKU dengan >= `MIN_RESI` resi (lintas sesi, per kurir) dibuatkan PDF per SKU
  di `label-pengiriman/<tanggal>/`. Tidak membuat picklist/resi baru. Halaman tak cocok = umumnya pesanan batal
  setelah dicetak. Hasil: `SPESIAL-SATUAN-<sesi>-<JNT|SPX|LAIN>/` (PDF per SKU + `detail-resi-spesial-satuan-<sesi>-<K>.xlsx`) dan
  `SISA-SATUAN-<sesi>-<K>/` (sisa per lorong rak BLOK-A1-1/A1-2/.../LAINNYA, tingkat mengikuti `TINGKAT_PECAH_SATUAN`). Nama PDF satuan asal diperiksa dulu (`skema_pdf()`): yang sudah sampai tingkat target dipakai apa adanya; yang lebih kasar (`BLOK-A`, `BLOK-A1` pada target lorong), `LAINNYA`, dan skema lama (2A/1B) dipecah per halaman lewat rak master SKU (`kelompok_dari_rak()`; hanya turun ke kelompok di bawah asalnya - A -> A1 -> A1-3, gabungan blok tidak boleh pindah blok, rak tak diketahui = tetap di asal/LAINNYA, jumlahnya diperingatkan). Label di `JNT*_SATUAN`/`SPX*_SATUAN` yang kurir Jubelio-nya kini beda dengan folder asal (kurir diganti setelah label dibuat; `pisah_salah_kurir()`)
  dikeluarkan dari semua hasil & diperingatkan (CLI + UI, `salah_kurir`). Folder versi lama tanpa akhiran kurir tetap dikenali
  (`kurasi_satuan.folder_hasil_ada()`/`label_folder()`), dan yang sudah (sebagian) tercetak tidak boleh dibuat ulang per kurir (`KurasiBentrok`); `--sesi 1-2-3`, `--analisis-saja`, `--cache`, `--json`.
  Syarat spesial SAMA dengan spesial biasa (15-10-2026): awalan `C225-UB` dikecualikan, bundle (`bundle_item_id`; BD dst,
  PTAA ikut ditolak), pesanan multi-item & qty bukan 1 ditolak (`item_picklist()` -> `boleh_spesial`, `kelompokkan()`); cache lama tanpa kunci itu diabaikan.
  Pengaman: sesi yang PDF-nya diubah <2 menit lalu ditolak (proses harian masih menulis), server 409 selama job harian/download ulang berjalan;
  pilah ulang di atas PDF yang sudah dikurasi ke folder hasil LAIN ditolak (`KurasiBentrok`, resi dobel); cache analisis maks 15 menit;
  nomor PICK terlompat di antara picklist satuan = peringatan. `--tanpa-pdf` / UI "Hanya Excel" = daftar resi saja (label fisik sudah dicetak,
  tidak menandai dikurasi). PDF SPESIAL-SATUAN bernama `SPESIAL-SATUAN_<K>_<rak>_<SKU>_<n>resi.pdf` -> urut cetak per kurir, lalu blok rak (BLOK-A..BLOK-D,LAINNYA) lalu SKU.
  Penanda "dikurasi" (`src/kurasi_satuan.py`, `logs/satuan_dikurasi.json`): PDF satuan asal yang halamannya sudah dipindah ke folder hasil
  dianggap sudah tercetak oleh cetak bulk (`print_spesial.sudah_atau_dikurasi()`) & ditandai pill "dikurasi" di UI Cetak (disembunyikan bersama
  yang tercetak); berlaku selama folder hasilnya ada. Status "tercetak" file hasil dijaga bila dibuat ulang dengan isi identik (sidik SHA-256),
  dilupakan bila isinya berubah/hilang (`lupakan_sudah_dicetak()`).
  **Pilah LANJUTAN** (2026-10-22; `--sesi 3 --lanjutan-dari 1-2`, API `lanjutan_dari`): sesi baru digabung dengan satuan sesi lama TANPA resi yang
  sudah jadi `SPESIAL-SATUAN-1-2` (dibaca dari `detail-resi-spesial-satuan-*.xlsx`/PDF-nya, yang mungkin sudah tercetak) -> `SPESIAL/SISA-SATUAN-1-2+3`
  (bertingkat: `--lanjutan-dari 1-2+3`). Folder spesial lama tidak disentuh; PDF `SISA-SATUAN-1-2` dipindah ke subfolder `sudah-dipilah-lagi`
  (folder tetap ada supaya penanda dikurasi sesi lama berlaku). Ditolak bila SISA lama sudah (sebagian) tercetak (label dobel), sesi baru tumpang
  tindih, atau hasil lama tak ada. Tombol/pilihan di UI web belum ada (baru CLI + API).
  UI: tab "Pilah" (`/api/pilah/sesi|analisis|buat|job` di `server_ui.py`, proses terpisah + cache `logs/pilah_analisis.json`
  supaya "Buat folder" tidak memanggil Jubelio lagi); folder hasil ikut tampil di menu Cetak. Tes: `tests/test_pilah_satuan.py`, `tests/test_server_ui.py`.
- `src/server_ui.py` — server lokal (stdlib, hanya 127.0.0.1) untuk UI desktop di
  `data/prototype-desktop/index.html` (`python src/server_ui.py --buka`). Baru menu Cetak yang sungguhan:
  API `/api/sesi` (3 hari, jenis spesial/satuan/kombinasi/gtl-sicepat, file PDF + status tercetak),
  `/api/printer`, `/api/cetak`, `/api/job`. Cetak terputus: `/api/sebagian` + `/api/sebagian/lanjut` (tombol "Terputus" di UI, lewat `--lanjut-sebagian --mulai-dari`). Cetak SELALU lewat proses terpisah
  `print_spesial.py --file-dari ... --printer ... --tanpa-konfirmasi` (jangan mencetak langsung dari
  server). Penjagaan: Host harus localhost, POST wajib JSON, path divalidasi `pilih_file_spesifik()`,
  satu job sekaligus. Menu Harian di UI SUNGGUHAN lewat `src/jalankan_harian.py` (lihat di bawah).
  **Cetak ulang dari UI** (2026-10-20): saat filter "sembunyikan yang sudah dicetak" dimatikan, file bertanda tercetak boleh dipilih dan
  UI mengirim `ulang:true` (-> `--cetak-ulang-semua`, hanya untuk file terpilih); satuan yang sudah dikurasi tetap tidak dikirim.
  Peluncurnya `proses-pesanan.bat` (`--buka --menu harian`; `--menu cetak` membuka Cetak dulu); server kedua
  dicegah (`Server.allow_reuse_address = False` — di Windows SO_REUSEADDR membolehkan bind ganda ke
  port yang sama), klik kedua hanya membuka tampilan. Job cetak dikunci PER PRINTER (`_jobs[printer]`):
  printer berbeda boleh mencetak bersamaan, printer sama/file sama yang sedang dicetak -> 409. Supaya
  aman paralel, `print_spesial.py` TIDAK boleh memakai `taskkill /IM SumatraPDF.exe` (mematikan cetak
  printer lain; `_matikan_sumatra()` hanya mematikan proses yang command line-nya memuat path file
  itu), `catat_sudah_dicetak()` memakai kunci file (`_kunci_catatan`), dan nama file daftar
  gagal/pilihan unik per proses (PID/uuid). Tes: `tests/test_server_ui.py`.
- `src/jaringan.py` — ketahanan koneksi putus sesaat (wifi berganti/sinyal naik-turun), SATU pembungkus untuk semua jalur HTTP
  (`jubelio._kirim_dengan_retry429`, `proses_label.Klien._kirim`, `iresis._kirim`): `kirim_tahan_putus(panggil, idempoten=)` — backoff
  bertahap + jitter, menunggu koneksi pulih (`koneksi_hidup()`, cek TCP ringan) tanpa memakai jatah percobaan, batas total `BATAS_TUNGGU_S` (120 dtk)
  dihitung sejak gangguan PERTAMA. Request yang MENGUBAH data (`Klien.post/post_mentah(idempoten=False)`, bawaan) hanya diulang kalau pasti
  belum terkirim (gagal menyambung/DNS); putus SETELAH terkirim = `HasilTidakPasti`. Buat picklist (`_kirim_picklist`): tunggu koneksi pulih, kirim
  ulang SEKALI (Jubelio menolak pesanan yang sudah dipakai picklist = `PESAN_SUDAH_DIPAKAI`, jadi tidak ganda); kalau ditolak -> `ProsesError`
  "picklist kemungkinan SUDAH terbentuk". POST yang aman diulang (items-to-pick, empty-stock, selesaikan picking, resi, slot pickup) wajib
  diberi `idempoten=True` secara eksplisit.
  **Picklist terbentuk dari request yang timeout** (2026-12-16, insiden 12-15: 3 picklist spesial gagal `HTTP 500 23505`, nomor terlompat): sesudah `HasilTidakPasti`
  (atau 23505 langsung) `_kirim_picklist` menunggu `JEDA_CEK_PICKLIST_TERBENTUK_S` lalu memindai (GET) nomor sekitar `peringatan_picklist.nomor_terakhir()`
  (`_cari_picklist_terbentuk()`); picklist yang item aktifnya subset pesanan kita DIPAKAI (tanpa kirim ulang POST, metrik `picklist/ditemukan_setelah_putus`),
  tidak ketemu = kirim ulang seperti dulu, dan 23505 diperlakukan sama dengan `PESAN_SUDAH_DIPAKAI` (ProsesError "kemungkinan SUDAH terbentuk"). Episode gangguan dicatat `logs/gangguan_jaringan.jsonl` (`baca_sejak()`, bahan laporan sesi Fase 2).
  Tes WAJIB mengganti `jaringan.probe_bawaan = lambda targets=None: True` (tes tidak boleh menyentuh jaringan). Tes: `tests/test_jaringan.py`.
- **Optimasi waktu proses (2026-12-16)** di `proses_label.py`: (1) timeout baca pendek untuk request yang aman diulang - `Klien.get` 45 dtk (`TIMEOUT_GET_S`),
  POST `idempoten=True` 30 dtk (`TIMEOUT_POST_IDEMPOTEN_S`), POST yang mengubah data tetap 120 dtk (insiden 12-15: satu POST resi 2 x 120 dtk); (2) `Gelombang` = pool besar
  (`MAKS_MENUNGGU_RESI` 64) + semaphore `MAKS_WORKER_PARALEL` (5) pekerja AKTIF; picklist yang menunggu resi melepas slot lewat `lepas_slot()` (di `_lanjutkan_picklist_inti`),
  jadi antrean "dibuat -> picking" (median 3 mnt, maks 14 mnt di 12-15) hilang; request resi dibatasi `Klien.gerbang_resi` (6), jeda polling 3,5 -> 7 dtk setelah 60 dtk;
  (3) `minta_resi()` berhenti menunggu bila sebagian sudah dapat resi dan sisanya tidak maju `TUNGGU_RESI_MACET_S` (45 dtk; env, 0 = mati) - sisanya = resi susulan;
  (4) `rekap_waktu._cek_ulang_tanpa_resi()` menjalankan `--resi-susulan --hari 1` HANYA MEMBACA (bawaan sejak 2026-12-16: unduh label susulan & pembaruan Excel DITUNDA, masih manual oleh tim
  karena pesanan yang diunduh/dicetak manual dari Jubelio tidak tercatat; `RESI_SUSULAN_OTOMATIS=1` = unduh label + Excel diperbarui otomatis, `--resi-susulan --jalankan` manual tetap ada) dan tetap jalan bila ada pesanan tanpa resi dari TIPE sebelumnya; (5) metrik rinci jeda awal: jenis `awal` (login, excel_url, excel_unduh, excel_baca,
  nilai_pesanan, hitung_spesial, pracek, fallback_bundle) dan `picklist` (cari_pesanan, items_to_pick, cek_stok_kosong) - dasar Tahap 4 (pangkas jeda awal; JANGAN mengubah login/token
  tanpa data ini: token pernah kedaluwarsa ~11 mnt setelah login). Tes: `tests/test_proses_label.py`, `tests/test_laporan_sesi.py`.
  **Jeda awal reguler (2026-12-16)**: metrik `awal/daftar_reguler|kombinasi_rak|id_per_blok`; `kombinasi_rak` diambil SEKALI per `Klien` (`_kombinasi_rak_cache()`, satuan & kombinasi berbagi);
  pencarian `id_per_blok` memakai `MAKS_PARALEL_ID_BLOK` (8, env) pekerja (dulu 5). Dry run `--label --kurir jnt`: 65,6 -> 53,5 dtk (satu sampel).
- `src/pemutus_arus.py` — pemutus arus per `proses_label.Klien` (2026-12-16): >= 5 galat server (HTTP 5xx kecuali 23505 / timeout) dan >= separuh request
  dalam 60 dtk -> semua request ditahan 20 dtk (berlipat s.d. 120), lalu hanya 2 request bersamaan + timeout baca 30 dtk sampai ada yang sukses.
  Hanya memperlambat, tidak pernah menggagalkan request. Per proses (tidak dibagi antar proses `main.py`). Tes: `tests/test_pemutus_arus.py`.
- `src/laporan_sesi.py` — `label-pengiriman/<tanggal>/<N>/laporan-sesi-<N>.txt` (sesi pemulihan: `laporan-sesi-N-PEMULIHAN.txt`), ditulis SEKALI per TIPE
  oleh `rekap_waktu._tulis_laporan()` (SESUDAH pop up WAJIB CEK, hasilnya `wajib_cek.baca()` ikut dibaca bila milik TIPE itu) - jadi sama untuk
  menu konsol & job UI. Baris pertama selalu `PERLU TINDAKAN:`: lancar = persis `PERLU TINDAKAN: Proses berjalan lancar.`; ada masalah = daftar
  bernomor (masalah + "Yang perlu dilakukan"). Sumber = jurnal yang sudah ada sejak TIPE mulai (picklist terhenti/terlompat, tanpa resi, tak tersentuh,
  WAJIB CEK bukan "aman", gangguan jaringan yang `menyerah`/`tidak-pasti` — yang `pulih` sendiri TIDAK dilaporkan) + langkah yang exit code != 0
  (`menu_konsol`/`jalankan_harian` meneruskan lewat env `LAPORAN_SESI_GAGAL`; mode uji = env `LAPORAN_SESI_UJI=1` -> file tidak ditulis).
  Kegagalan menulis tidak menggagalkan TIPE; TIPE yang dihentikan (Ctrl+C/tombol Hentikan) tidak membuat laporan. Tes: `tests/test_laporan_sesi.py`.
  **Laporan lebih jujur (2026-12-16)**: langkah exit code != 0 digabung jadi SATU butir (`_butir_langkah_gagal()`; kalau ada picklist belum selesai -> "N langkah tidak selesai penuh",
  bukan "berhenti karena error"); gangguan jaringan sejenis (hasil+layanan) digabung dengan jumlah & rentang jam; butir WAJIB CEK selalu paling atas; butir "pesanan lama belum
  masuk picklist" di sesi KUSTOM diberi catatan sesi parsial (`kumpulkan(judul=)`).
  **Unggah ulang memperbaiki laporan** (`unggah_gdrive.py --sesi/--tanggal` -> `unggah_gdrive.unggah_dan_perbarui_laporan()`): laporan yang SUDAH ADA dibaca balik
  (`baca_laporan()`), butir berawalan `AWALAN_BUTIR_GDRIVE` ("Zip sesi TIDAK terunggah ke Google Drive", "Google Drive: ") dibuang SEBELUM zip dibuat (jadi laporan di
  dalam zip & salinan polos di Drive ikut bersih), lalu butir baru ditambah hanya kalau unggah ini sendiri gagal/ada peringatan (`perbarui_butir_gdrive()`); butir
  non-Drive utuh & dinomori ulang, "Dibuat" asli tetap + baris "Diperbarui:", tinggal butir Drive = "Proses berjalan lancar.", idempoten, `GDRIVE_UPLOAD=0`/tanpa laporan
  = tidak disentuh. Awalan itu SATU sumber dengan `butir_gdrive()` (tes menjaganya); folder laporan memakai `unggah_gdrive.FOLDER_LABEL` (tes mem-patch-nya).
- `src/unggah_gdrive.py` — zip folder sesi (`data/gdrive-zip`, dihapus sesudahnya) lalu salin ke `<My Drive>/label-pengiriman/<tanggal>/<N>/
  label-pengiriman-<tanggal>-sesi-<N>.zip` lewat Google Drive for Desktop (BUKAN API/OAuth: dipilih supaya tanpa login ulang; akun layanan tak punya
  kuota di My Drive Gmail, OAuth mode Testing kedaluwarsa 7 hari). Dipanggil `rekap_waktu._unggah_gdrive()` SESUDAH laporan sesi (laporan ikut ter-zip;
  gagal/peringatan -> laporan ditulis ulang dengan butir `laporan_sesi.butir_gdrive()`; mode uji tidak mengunggah). Folder Drive otomatis (`G:\My Drive`,
  `Drive Saya`, profil user) atau `GDRIVE_FOLDER` di .env; `GDRIVE_UPLOAD=0` mematikan. Salin lewat `.part`, TUNGGU ukuran sama dengan sumber
  (`tunggu_ukuran()`, maks `TUNGGU_UKURAN_S` 30 dtk: drive virtual G: melaporkan ukuran belum final ~0,1-0,2 dtk setelah `copyfile` selesai - zip 6,3 MB
  sempat terbaca 6291456 = 6 MiB; insiden 2026-12-03 15.22 "ukuran hasil salinan 6291456 != 6309438" itu kegagalan PALSU) + cek checksum SHA-256, baru
  ganti nama, diulang 3x;
  zip identik (SHA-256, `logs/gdrive_terunggah.json`) dilewati. Program TIDAK bisa memastikan sinkron ke internet: proses `GoogleDriveFS.exe` mati =
  peringatan. `laporan-sesi-N.txt` JUGA disalin polos ke folder sesi di Drive (di samping zip; `salin_laporan()`, selalu dicoba walau zip gagal, ditimpa
  bila isinya berubah; `rekap_waktu` menyalin ulang setelah laporan ditulis ulang) supaya terbaca dari Drive tanpa extract; tes WAJIB meniru `salin_laporan`/
  `unggah_sesi` di tes yang memanggil `rekap_waktu` (folder Drive asli bisa terdeteksi di PC ini). CLI: `--cek` (read-only), `--sesi`, `--tanggal`.
  Tes: `tests/test_unggah_gdrive.py`.
- `src/metrik.py` + `src/analisis_metrik.py` — log TERSTRUKTUR untuk telusur masalah & analisis performa: `logs/metrik-YYYY-MM.jsonl`, satu baris JSON per
  kejadian (`jenis`, `nama`, `durasi_s`, `ok`, `galat{tipe,pesan}`, `sesi`, `perangkat`, `pid`, `mulai`/`epoch`, `ctx{picklist,sku,pesanan,...}`). Jenis:
  `main` (tiap proses main.py: argumen, kode, durasi + baris "mulai" berisi versi kode git), `langkah` (tiap langkah menu), `tipe` (total satu TIPE),
  `picklist` (`buat` = POST buat picklist, `langkah_3_6` = total + `gagal_di`), `fase` (picking | resi | pdf; fase yang gagal ok=false + galat),
  `http_lambat` (request >= `BATAS_HTTP_LAMBAT_S` 5 dtk termasuk coba ulang), `excel`, `gdrive` (zip_s, salin_s, ukuran_mb), `laporan`. Tanpa
  `metrik.atur_folder()` TIDAK menulis apa pun (tes aman) - diaktifkan di `main.main()`, `rekap_waktu`/`menu_konsol`/`unggah_gdrive` HANYA di blok
  `__main__`, dan `server_ui.main()`; JANGAN mengaktifkannya di fungsi yang dipanggil tes. `analisis_metrik.py` (READ-ONLY): ringkasan n/rata/median/p95/maks/gagal
  per proses, ANOMALI (> max(3x median, median+3xMAD, median+2 dtk), min 5 sampel) + petunjuk penyebab dari kejadian yang waktunya bertumpuk (request
  lambat, `gangguan_jaringan.jsonl`, kegagalan, picklist sama), daftar kegagalan, `--bandingkan A_dari A_sampai B_dari B_sampai` (sebelum/sesudah optimasi), `--json`.
  Tes: `tests/test_metrik.py`.
- `src/ringkasan_harian.py` — `label-pengiriman/<tanggal>/ringkasan-harian-<tanggal>.txt` (2026-12-16), SATU file jawaban "bagaimana proses hari ini?": TIPE hari itu
  (jam, durasi, ditandai MOLOR bila > 1,5x median 14 hari terakhir dan >= 5 menit lebih lama, ADA LANGKAH GAGAL), 5 langkah terlama, gangguan Jubelio per JAM
  (request lambat, koneksi menyerah/tidak pasti, fase/buat picklist gagal, pemutus arus terbuka; >= 10 kejadian = "ramai"), ringkasan picklist, sisa pesanan batas kirim
  (WAJIB CEK terakhir hari itu) dan butir PERLU TINDAKAN tiap sesi. READ-ONLY (metrik, `gangguan_jaringan.jsonl`, `wajib_cek.json`, `laporan-sesi-N.txt`); ditulis ulang di akhir tiap TIPE
  oleh `rekap_waktu._tulis_ringkasan_harian()` (sesudah laporan, dilewati mode uji / penjaga tes, gagal tidak menggagalkan TIPE); manual: `python src/ringkasan_harian.py [--tanggal D] [--tulis]`.
  `pemutus_arus` mencatat metrik `pemutus/buka|pulih`. Tes: `tests/test_ringkasan_harian.py`.
- **Tes tidak boleh menyentuh data asli** (insiden 2026-12-03: `test_main.py` memanggil `isi_scan_picklist` tanpa tiruan -> login ke IRESIS ASLI dengan kredensial
  palsu `bot`/`x`; `main.main()` di tes menulis `logs/serah_terima.json` & `metrik` asli; `test_print_spesial.py` memakai `logs/cetak_sebagian.json(.lock)` asli;
  tes rekap/laporan menulis `logs/metrik-*.jsonl` asli). Pagarnya: `python tests\jalankan_semua.py` = snapshot SHA-256 `logs/`, `data/`, `label-pengiriman/`, `.env`,
  folder Drive -> tiap tes dijalankan di bawah `tests/penjaga_tes.py` (koneksi/DNS non-loopback & tulis ke jalur dilindungi DIBLOKIR + dicatat; `test_penjaga_tes.py`
  dikecualikan karena menguji penjaga itu sendiri) -> snapshot sesudah harus IDENTIK; keluar 0 hanya kalau semua lulus, 0 diblokir, data identik. Tes baru yang memanggil
  `main.main()`/modul yang punya jalur `logs/`/`data/` WAJIB mengarahkannya ke folder sementara (lihat awal `test_main.py`/`test_print_spesial.py`).
  `python tests\bukti_data_utuh.py baca --keluar X.json` (sebelum & sesudah) + `bandingkan A B` = bukti READ-ONLY keadaan Jubelio (jumlah per status) & IRESIS (Total Picklist
  hari ini) dengan pagar HTTP sendiri (hanya GET + login + laporan baca; POST lain diblokir). Selisih kecil bisa dari kerja operator (data hidup).
- `src/alur.py` — SATU-SATUNYA sumber definisi alur menu: `KATALOG`/`KATALOG_EVENT` (nama langkah -> flag
  `main.py`), `PRESET` (isi tiap TIPE 1-4/MALAM, harian & `EVENT - ...`), `susun_argumen()` (menambah
  `--jalankan`, `--lewati-malam` hanya judul TIPE 1/KUSTOM/EVENT 1,3,4, `--non-wajib*`), teks menu konsol.
  Ubah langkah/urutan/flag HANYA di sini (dulu disalin di 6 `.bat` + KATALOG UI). Preset di
  `data/prototype-desktop/index.html` (JS) masih salinan terpisah: `tests/test_alur.py` hanya memastikan
  semua nama langkah ada di sana — kalau mengubah isi TIPE, ubah JS-nya juga. Tes: `tests/test_alur.py`
  (tiap langkah diterima argparse `main.py` sungguhan, aturan bisnis tiap TIPE, menu konsol dengan ketikan palsu).
- `src/menu_konsol.py` — menu konsol (`menu_konsol.py harian|event|malam [--uji]`) yang dipanggil SEMUA
  `bat\proses-harian/event/malam[-uji].bat` (kini peluncur tipis 1 baris, tanpa label/goto/daftar langkah).
  Tiap langkah = SATU proses `main.py` berurutan, langkah gagal tidak menghentikan berikutnya, rekap waktu di
  akhir TIPE, `LABEL_SESI_DIR` dihitung per TIPE yang dijalankan (tiap TIPE sesi BARU, folder dibuat saat TIPE dijalankan - bukan saat menu dibuka; mode uji tidak membuat folder sesi). Nama langkah memakai `<=` (bukan `≤`) di konsol.
  Cek jam memakai `MENU_JAM` (EVENT - TIPE 2 memakai kunci "2", bukan "E2" — perilaku .bat lama dipertahankan).
- `src/coba_ulang.py` — percobaan ulang OTOMATIS di akhir tiap TIPE (konsol `menu_konsol.py` & UI
  `jalankan_harian.py`): setelah semua langkah, SEBELUM `rekap_waktu.py`, tiap picklist TERHENTI/gagal unduh PDF
  selama TIPE itu (`peringatan_gagal.daftar_terhenti()` op "tambah", bukan yatim) dilanjutkan SEKALI lewat
  `main.py --lanjut ... --jalankan` (perintah sama dengan tombol "Download ulang" UI). Mode uji tidak mencoba.
  Yang berhasil hilang dari rekap (`peringatan_gagal.baca_belum_pulih`). Tes: `tests/test_coba_ulang.py`.
  **Download ulang = perbarui + upload ulang (2026-11-27)**: `proses_label.lanjutkan()` MEMPERBARUI baris nomor picklist
  itu di `PICKLIST.xlsx` sesi & `riwayat_picklist.xlsx` (`catat(..., perbarui=True)` / `catat_riwayat(..., perbarui=True)`;
  belum ada = ditambah). Operator/tanggal/jam/jenis awal, NON WAJIB KELUAR & catatan tim di kolom U, dan SCAN tetap; warna
  kuning dipulihkan; gagal lagi = baris tetap kuning. Resi Keluar yang sudah terisi digabung (`gabung_resi()`). Sesudah ada
  download ulang, `upload_ulang_iresis()` mengunggah faktur & pesanan **hari ini saja** (`--upload-iresis --tanpa-cek-sisa
  --dari <hari ini> --sampai <hari ini> --jalankan`; tanpa `--paksa`, jadi 20.00-05.00 dilewati) lalu SCAN diisi: sekali
  per TIPE di akhir coba ulang (juga bila retry masih gagal; menu MALAM tidak), sekali per job tombol "Download ulang" UI
  (gagal = job berstatus gagal, `iresis_gagal`), dan sesudah `--lanjut ... --jalankan` manual (`main.jalankan_cli()`,
  tidak bila env `wajib_cek.ENV_PEMANGGIL` ada). Pemanggil `main.py` baru yang memakai `--lanjut` wajib mengisi env itu
  kalau mengurus upload sendiri.
- `src/jalankan_harian.py` — menjalankan langkah menu Harian dari UI (SUNGGUHAN, mengubah data di
  Jubelio): tiap langkah di `KATALOG` (dari `alur.py`) = satu proses `main.py <flag> --jalankan` berurutan
  (BUKAN memanggil fungsi langsung), lalu `rekap_waktu.py`. Perilaku sama dengan `menu_konsol.py` (satu
  `susun_argumen()`): `LABEL_SESI_DIR` dihitung sekali per job (job berikutnya selalu sesi baru), langkah gagal tidak menghentikan berikutnya.
  Jangan pernah menjalankan job ini di tes tanpa meniru `_luncurkan` (akan menyentuh Jubelio sungguhan).
  Menu Event di UI memakai judul `EVENT - TIPE 1..4`/`EVENT - MALAM`/`EVENT - KUSTOM` dan `KATALOG_EVENT`
  (flag `--event`; MALAM menolak IRESIS).
- `src/peringatan_picklist.py` — deteksi nomor picklist yang terlompat (picklist batal/gagal
  dibuat karena Jubelio error). Nomor terakhir disimpan di `logs/picklist_terakhir.txt`,
  peringatan di `logs/picklist_terlompat.jsonl`; dicetak paling akhir oleh `main.py` dan juga
  di bawah rekap waktu `src/rekap_waktu.py` (akhir tiap TIPE `bat\proses-harian.bat`).
  Nomor di gap DIVERIFIKASI ke Jubelio (`periksa_nomor(no, k.ada_picklist)`, GET `sales/picklists/{id}`,
  404 = tidak ada; 10 pekerja paralel, batas 30 dtk, sisa = "belum pasti" tetap dilaporkan): nomor yang
  ADA (dibuat PC lain semalam) tidak lagi jadi peringatan/baris "PICKLIST CANCEL". Tidak ada endpoint
  daftar picklist di Jubelio (sudah dicoba 2026-10-14), jadi cek per-ID.
- `src/peringatan_resi.py` — pola yang sama dengan `peringatan_picklist.py`, tapi untuk
  pesanan yang sudah Picking > Selesai namun tidak kunjung dapat nomor resi sampai batas
  tunggu `minta_resi()` di `proses_label.py` habis (dan bukan berstatus batal) — biasanya
  tanda ada request cancel dari customer/channel yang masih diproses Jubelio, sehingga tim
  resi perlu tahu nomor pesanannya untuk diinformasikan ke tim admin/CS. Peringatan di
  `logs/pesanan_tanpa_resi.jsonl`; dicetak di tempat yang sama (akhir `main.py` & rekap
  waktu tiap TIPE). **Resi susulan** (insiden 2026-10-19: 715 pesanan Shopee SPX Hemat tidak dapat resi dalam 180 dtk sejak
  ±15.30, Jubelio menjawab `marketplace_status` "The order is not valid to ship.", resi baru keluar belakangan sehingga tidak ikut
  label PDF): `main.py --resi-susulan [--hari N] [--jalankan]` membaca peringatan di atas, cek ulang tiap pesanan
  (`proses_label.resi_susulan()`), dan yang kini punya resi diunduh ke `label-pengiriman/<hari ini>/SUSULAN/PICK-..._SUSULAN_*.pdf`
  (dicatat di `logs/resi_susulan.jsonl` agar tidak dobel). Tanpa `--jalankan` hanya membaca. `minta_resi()` kini mencatat alasan
  `channel_status/marketplace_status` pesanan yang tak kunjung dapat resi ke log.
  **Resi susulan memperbarui Excel** (hanya `--jalankan`; `main._perbarui_excel_resi_susulan()` -> `rekap_master_excel.perbarui_resi_susulan()`): baris
  picklist itu dicari di `PICKLIST.xlsx` folder sesi (`N`/`N-PEMULIHAN`) `--hari`+1 hari terakhir (terbaru dulu), TIDAK menambah baris: kolom N (Resi
  Keluar) += pesanan yang labelnya terunduh (maks Total Pesanan), kolom U mencoret pesanan yang kini beres (ada resi/batal; catatan tim tetap), warna: masih
  ada pesanan tanpa resi & tadinya kuning penuh = TETAP kuning penuh; sesuai = kuning hilang. Baris GAGAL/TERHENTI (N kosong) dibiarkan (pakai `--lanjut`);
  baris tidak ketemu = hanya log + metrik `excel/resi_susulan_tidak_ketemu`. Nomor pesanan dikenali sebagai daftar bila memuat angka (`POLA_NO_PESANAN`).
  Tes: `tests/test_rekap_master_excel.py` (5 skenario), `tests/test_alur_gagal_ulang.py` (end-to-end lewat `main.resi_susulan`).
  **Cek ulang otomatis di akhir TIPE (2026-12-16)**: `rekap_waktu._cek_ulang_tanpa_resi()` menjalankan `main.py --resi-susulan --hari 1` TANPA `--jalankan` (read-only; dilewati di mode uji /
  bila tak ada peringatan) sebelum rekap; `main.resi_susulan()` menyimpan status tiap pesanan ke `logs/resi_dicek.json` (`peringatan_resi.simpan_hasil_cek()`: ada/selesai/batal/lanjut/kosong).
  `laporan_sesi._butir_tanpa_resi()` memakainya: pesanan batal/lanjut/selesai tidak disebut lagi, nomor dihitung UNIK, yang resinya sudah keluar tapi label belum diunduh jadi butir sendiri
  (tindakan: resi susulan); hasil lebih tua dari awal TIPE diabaikan.
- `src/pulihkan_sesi.py` — **pemulihan satu sesi** (`main.py --pulihkan-sesi YYYY-MM-DD/N [--jalankan]`):
  TIDAK membuat picklist baru; untuk semua picklist yang sudah dibuat di sesi itu (daftar dari `logs/picklist_terhenti.jsonl`
  per `sesi` + nama PDF di folder sesi + `PICKLIST.xlsx` sesi — Excel menangkap picklist tanpa PDF/jurnal, mis. spesial yang resinya 0: insiden 2026-10-20, 93 dari 103 terdeteksi;
  tag/subfolder ditebak dari jenis di kolom T dengan contoh picklist sejenis di sesi itu) mengulang tahap sesudahnya lewat `proses_label.pulihkan_picklist()`: selesaikan picking, minta resi
  untuk SEMUA pesanan picklist (bukan hanya yang belum-dicetak seperti `--lanjut`), unduh ulang PDF, `detail-resi-*.xlsx`, `PICKLIST.xlsx`
  dan riwayat — untuk SEMUA picklist sesi itu (yang tidak bermasalah ikut, jadi folder hasilnya satu sesi LENGKAP dengan Excel utuh; tidak ada pilihan sebagian). Semua keluaran ke folder BARU `label-pengiriman/<tanggal>/N-PEMULIHAN` (N = nomor sesi terbesar hari itu + 1); sesi asal
  tidak disentuh. `src/nama_sesi.py` = satu-satunya pola nama folder sesi (`N` atau `N-PEMULIHAN`): cetak bulk, menu Cetak UI
  (judul "N-PEMULIHAN"), `--sesi`, dan penomoran sesi baru memperlakukannya sebagai sesi (pilah_satuan/kurasi tetap hanya sesi `N` biasa).
  **Pilah satuan bisa memakai `N-PEMULIHAN`** (kode sesi `11P`, mis. `--sesi 1-2-11P`; UI mengirim kode itu): berguna kalau satuan sesi N tidak lengkap. Jam tampil
  di UI dari sesi ASAL (penanda `pulihan.json` di folder pemulihan), sesi N dan `NP` tidak boleh dipilih bersamaan (resi sama), tanpa `--sesi`
  pemulihan menggantikan sesi asalnya. Folder hasil: `SPESIAL-SATUAN-<kode>` (mis. `-11P`).
  **UI tab Pulih (tersambung ke data nyata)**: `GET /api/pulih/sesi` (status tiap picklist dari data LOKAL: jurnal terhenti, `PICKLIST.xlsx`, PDF, peringatan tanpa resi),
  `POST /api/pulih/cek|jalankan` (= `main.py --pulihkan-sesi` mode uji / sungguhan, proses terpisah, satu job sekaligus, 409 bila harian/download ulang/pilah berjalan),
  `GET /api/pulih/job` (kemajuan, hasil per picklist `OK/CEK/GAGAL`, folder tujuan). Mode uji membaca Jubelio lewat `proses_label.cek_picklist()` (perkiraan resi sekarang).
  **Paralel** (`--paralel N`, bawaan 5, maks 10): picklist dipulihkan bersamaan; Excel/riwayat ditulis berurutan nomor picklist lewat `proses_label.tulis_hasil_pulihan()` (hasil
  `pulihkan_picklist(tulis=False)`). Progress UI dibaca dari log main.py (`=== Pulihkan`, `[3|5|6] PICK-..`, `OK/GAGAL PICK-..`) — parser WAJIB menoleransi awalan log `YYYY-MM-DD HH:MM LEVEL`.
  SKU spesial yang hanya ada di `PICKLIST.xlsx` (tanpa PDF/jurnal): folder J&T/SPX ditentukan dari kurir pesanan di Jubelio
  (`cek_kurir` -> `proses_label.tag_spesial_dari_kurir()`; tak pasti = `SPESIAL` + peringatan), jangan dipinjam dari SKU lain.
  Kolom T memakai nama tampilan kurir (`J&T-...`), diterjemahkan ke kode nama file oleh `pulihkan_sesi.nama_label_file()`.
  Tanpa `--jalankan` hanya melapor (folder tidak dibuat). Satu picklist gagal tidak menghentikan yang lain (exit 1 di akhir).
  **Picklist lengkap cukup DISALIN** (2026-12-15, `pulihkan_sesi.siapkan_salinan()`/`salin_picklist()`): picklist yang tidak terhenti, tanpa peringatan tanpa-resi, `PICKLIST.xlsx` sesi asal Resi Keluar == Total Pesanan, TEPAT 1 PDF sah (`%PDF`) dan (jenis spesial) punya baris `detail-resi*.xlsx` -> PDF disalin (path relatif & nama sama) + baris Excel & detail resi ditulis ulang, TANPA Jubelio (login pun dilewati bila semua lengkap); riwayat tidak ditambah (sudah ada). Yang tidak lengkap tetap lewat Jubelio; `--tanpa-salin` memaksa semua lewat Jubelio. Tes: `tests/test_main.py`.
- `src/peringatan_sisa.py` — penjaga "pesanan tak tersentuh" (insiden 2026-10-09: 2 resi wajib keluar,
  channel Tokopedia asli `TP-...` id 128 & kurir JNE, tidak pernah masuk picklist apa pun TANPA peringatan).
  Dipanggil `main.py --upload-iresis` (langkah terakhir tiap TIPE; tetap jalan walau upload IRESIS dilewati
  di jendela malam): mengambil SEMUA pesanan Siap Proses tanpa filter channel/kurir, memperingatkan yang
  jam pesannya sebelum hari ini 00:00 WIB beserta tebakan alasan (kurir/channel di luar alur, atau sebab
  lain). Peringatan di `logs/pesanan_tak_tersentuh.jsonl`, dicetak ulang di rekap waktu; kegagalan API/login
  hanya jadi warning. Channel `TP-` (128) sekarang ikut alur reguler/J&T Siang lewat
  `CHANNEL_IDS_TIKTOK_TOKOPEDIA`; kurir JNE/LEX punya skenario urgent `JNE-LEX` sendiri (langkah "Urgent JNE
  & LEX" di semua .bat/KATALOG/UI, setelah Lazada & GTL-SiCepat, tanpa jam tunda, channel Lazada dikecualikan lewat
  `KECUALI_CHANNEL_URGENT` karena Lazada juga berkurir JNE/LEX, label `JNE-LEX` di subfolder URGENT, dicetak manual). Tes: `tests/test_peringatan_sisa.py`.
- `src/wajib_cek.py` — pop up **"WAJIB CEK"** setiap proses pesanan selesai ATAU dihentikan. Dua angka utama = pesanan **BELUM
  DIPROSES** (`TAB_BELUM_DIPROSES`: Stok Kosong, Request Cancel, Siap Proses, Picklist Belum Selesai/`ready-to-pick`, Gagal/
  `failed`; semua channel/kurir, read-only, dengan rincian per status): **batas kirim hari ini** (termasuk (mungkin) lewat) dan
  **tanggal pesanan kemarin** (WIB). Kotak TERPISAH (tidak ikut angka utama): **sudah diproses BELUM TERKIRIM**
  (`ready-to-ship`) batas hari ini + yang belum punya nomor resi. Latar belakang (verifikasi 26-27/11/2026): versi lama hanya
  menghitung Siap Proses -> 224 pesanan Stok Kosong & Request Cancel berbatas hari ini tidak terlihat (program sendiri
  memindahkan pesanan ke Stok Kosong). API tidak memberi tanggal batas kirim, hanya `due_date_minute` = sisa menit (sniff
  2026-11-26), jadi batas = waktu ambil + sisa menit (toleransi mundur 2 menit). Nilai 0: `channel_status` "Pending" (Lazada
  baru) = "tanpa info batas kirim"; status lain = **mungkin sudah lewat** (pesanan lama belum terkirim bernilai 0); negatif =
  lewat. Data "belum terkirim" lama bernilai 0 tidak dihitung sebagai tanpa-resi (alarm palsu).
  **Pengambilan**: `ambil_daftar()` hanya membungkus `jubelio.ambil_semua_halaman()` (lihat "Daftar pesanan berhalaman" —
  satu logika dengan alur pemrosesan; JANGAN menyalinnya lagi, salinan lama bisa kehilangan 1 pesanan tersembunyi tanpa
  peringatan kalau bersamaan ada pesanan baru masuk). Tidak memakai `_ambil_pesanan_channel_mentah` (khusus Siap Proses).
  Bedanya lewat `saat_kurang=`: kekurangan jadi catatan "mungkin kurang N" di pop up, bukan peringatan proses
  `peringatan_gagal`. Putaran WAJIB berbeda urutan/ukuran: jam pesan seri di batas halaman membuat Jubelio menyembunyikan
  satu pesanan secara TETAP (nyata 27/11: ASC selalu 6792 unik dari 6793, yang tersembunyi baru muncul di DESC).
  Gagal Siap Proses = pop up "CEK MANUAL" (angka "?"); gagal status lain = level `gagal`, angka 0 jadi "?". Tidak pernah
  menggagalkan TIPE.
  **Pemicu**: `rekap_waktu.py` (dalam `finally`, tetap jalan walau rekap error; menu konsol termasuk `-uji`, dan job UI);
  job UI dihentikan & Ctrl+C di menu konsol (`wajib_cek.perintah("... (DIHENTIKAN)")`; klik Hentikan kedua diabaikan);
  Download ulang & Pulih sungguhan di UI (`server_ui._wajib_cek_sesudah`, sekali di akhir); `main.py --jalankan/--lanjut`
  langsung (`main.jalankan_cli()`, juga saat error). Pemanggil yang memunculkan sendiri WAJIB mengisi env
  `wajib_cek.ENV_PEMANGGIL` supaya `main.py` per langkah tidak ikut memunculkan. Tidak tercakup: jendela cmd/app ditutup
  paksa atau PC mati. Cek manual: `python src/wajib_cek.py`.
  **Dua tampilan dari satu data** (`wajib_cek.susun()`: level `bahaya`/`waspada`/`aman`/`gagal`, kalimat utama, kartu, catatan;
  ubah teks/aturan urgensi HANYA di sana): (1) desktop `src/wajib_cek_desktop.py` (tkinter, proses terpisah `pythonw`, ketiga
  std handle `DEVNULL` — kalau tidak, job UI menunggu tombol; cadangan MessageBox); (2) UI web (`#wc` di `index.html`, periksa
  `GET /api/wajib-cek` tiap 2,5 detik, jadi muncul juga sesudah refresh/tab baru). Hasil di `logs/wajib_cek.json`; "SUDAH SAYA
  CEK" di salah satu tampilan menulis id ke `logs/wajib_cek_dikonfirmasi.txt` (`POST /api/wajib-cek/konfirmasi`) dan menutup
  tampilan satunya. Hanya hasil HARI INI yang ditampilkan di web. Urgensi: merah/oranye berkedip, angka sangat besar, judul tab
  berkedip, tombol taskbar berkedip, tombol baru aktif 3 detik, tidak bisa ditutup Esc/Enter/klik latar; `aman` hijau diam.
  Alarm dibunyikan pop up desktop (diulang tiap 15 detik maks 2 menit untuk bahaya/gagal); web hanya berbunyi kalau
  `popup_desktop` false (supaya tidak dobel). `--tanpa-popup` tidak memunculkan apa pun (termasuk web). Setelah mengubah
  `server_ui.py`, app UI harus ditutup lalu dibuka lagi. Tes: `tests/test_wajib_cek.py` (jendela tkinter disembunyikan;
  perilaku browser diuji manual).
- `src/peringatan_gagal.py` — persistensi lintas-proses (pola sama, `logs/picklist_bermasalah.
  jsonl`) untuk picklist/proses yang TERHENTI/GAGAL (lihat `main.cetak_bermasalah()`, dipicu
  mis. timeout unduh label PDF di `proses_label.py`). `main.cetak_bermasalah()` sendiri sudah
  mencetak peringatan ini LANGSUNG saat terjadi; modul ini cuma menyimpannya ke file supaya
  `src/rekap_waktu.py` bisa mencetaknya ULANG di rekap akhir tiap TIPE — kalau langkah yang
  bermasalah bukan langkah terakhir TIPE itu, peringatannya tenggelam di tengah log dan luput
  dibaca kalau cuma scroll ke rekap paling bawah (insiden 2026-10-06).
  **Notifikasi tidak menumpuk (2026-12-30)**: picklist terhenti yang PDF labelnya sudah ada (utuh, `%PDF`..`%%EOF`, sesi mana
  pun pada tanggalnya termasuk `N-PEMULIHAN`, bukan `SUSULAN`) ditutup otomatis (`tutup_yang_sudah_ada_pdf()`, jurnal `sebab: pdf-ada`)
  - berlaku untuk UI, rekap, laporan sesi & coba ulang (yang ditutup TIDAK dicoba ulang, jadi baris Excel-nya diingatkan di
  laporan sesi). Sisanya bisa ditutup manual: UI "Picklist terhenti" -> "Sudah beres" (`/api/terhenti/beres`). Tes: `tests/test_coba_ulang.py`.
- `src/rekap_master_excel.py` — catat tiap picklist ke `PICKLIST.xlsx` PER SESI, langsung di
  folder sesi (`label-pengiriman/YYYY-MM-DD/N/PICKLIST.xlsx`), dibuat dari
  `data/template/picklist-form-kosong.xlsx` (sheet "HARI IN - FORM KOSONG" milik tim: rumus B/E/O/Q/W
  & format sama, supaya baris-barisnya mudah di-copy-paste manual ke file master). Program TIDAK
  PERNAH membuka/menulis file master (dulu salinan ~51 ribu baris: buka ~48 detik + simpan ~67
  detik per proses, insiden 2026-10-06 -> antrean + `--tulis-excel`; sekarang dibuang). Kolom
  F/G/H/L/M/N/T/U diisi, rumus disalin ke tiap baris baru; sel O (MINUS) kuning kalau
  Total Pesanan - Resi Keluar > 0; baris GAGAL/TERHENTI kuning. "PICKLIST CANCEL" (baris kuning)
  HANYA untuk nomor yang terlompat SELAMA proses python berjalan: gap sebelum picklist PERTAMA
  proses cuma diperingatkan di layar (`peringatan_picklist.ambil_nomor_hilang()` mengembalikan
  kosong untuk gap itu — bisa dibuat orang lain di PC lain). `catat(folder_sesi, baris,
  nomor_terlompat)` langsung menambah baris & menyimpan atomik (file sementara lalu
  `os.replace`; file kecil ±60 ms); workbook ditahan di memori per proses, jadi kalau simpan
  gagal (file dibuka di Excel) isinya ikut tersimpan di `catat()` berikutnya / `selesai()`
  (dipanggil `main.py` di akhir proses; peringatan lewat `peringatan_gagal` kalau tetap gagal).
  Template dibuat ulang lewat `python src/buat_template_picklist.py` (butuh `PICKLIST.xlsx`
  salinan master, ±2 menit) — hanya kalau tim mengubah format form; template sengaja disalin ke
  workbook BARU (menghapus baris saja tidak cukup: stylesheet 22 ribu fill membuat tiap save ~1
  detik).
  **SATU nomor picklist = SATU baris (update, bukan append)**: `catat()` SELALU mencari baris nomor itu dulu (`_cari_baris()`, juga kalau pemanggil
  lupa `perbarui=True`); ada -> `_perbarui_baris()`, belum ada -> tambah. Baris "PICKLIST CANCEL" untuk nomor yang sudah punya baris tidak ditambah.
  Warna saat DIULANG (`--lanjut`/`coba_ulang`/pemulihan): gagal lagi = kuning penuh B:U; berhasil tapi masih ada pesanan tanpa resi (request cancel,
  `Tanpa Resi` tidak kosong) dan barisnya tadinya kuning penuh = TETAP kuning penuh; berhasil & sesuai = kuning dihapus (sel O tetap kuning kalau
  MINUS > 0 karena pesanan batal). `selesai()` memperingatkan nomor ganda hasil edit manual tim (tidak dihapus). Tiap `catat()` menulis log
  "Excel <sesi>: PICK-N tambah/perbarui baris R (warna a -> b ...)" + metrik jenis `excel`. Tes: `tests/test_rekap_master_excel.py`, `tests/test_alur_gagal_ulang.py`.
- `src/operator_aktif.py` — daftar operator & operator aktif di `data/operator.json` (tidak dikomit,
  per PC; bawaan PUTRI/ALFIANA/SAHRUL/DENADA/SELVI kalau file belum ada). Dibaca ULANG tiap
  `rekap_master_excel` menulis baris (kolom F), jadi ganti operator langsung berlaku di proses
  berikutnya. Diatur lewat dropdown "Operator" di header UI (`/api/operator`; ganti operator DITOLAK 409
  selama proses harian/download ulang berjalan) atau CLI `main.py --operator [NAMA]` /
  `--tambah-operator NAMA`. Tes: `tests/test_operator_aktif.py`.
- `src/serah_terima.py` — untuk 2 perangkat bergantian memakai folder project yang disinkronkan
  (PC kantor siang, laptop malam; OneDrive/Google Drive/Syncthing). Kunci `logs/serah_terima.json`:
  `main.py --jalankan/--lanjut` dan `print_spesial.py` mengambilnya di awal & melepasnya di akhir;
  ditolak (exit 1) kalau dipegang PERANGKAT LAIN yang masih segar (TTL 3 jam; basi = diambil alih),
  `--abaikan-kunci` untuk memaksa. Proses di perangkat sama boleh paralel (daftar PID). Perangkat lain
  yang selesai <10 menit lalu = peringatan "tunggu sinkron". Nama perangkat = `PERANGKAT` di `.env`
  (kalau kosong: nama komputer). Juga memeriksa file salinan konflik sinkron (`.sync-conflict-`,
  `conflicted copy`, `nama (1).ext`, `nama-NAMAPC.ext`) di logs/, data/, sesi 3 hari terakhir:
  peringatan di awal proses, atau `main.py --cek-sinkron` (exit 1 kalau ada konflik/kunci dipegang
  lain). `.venv/`, `.env`, `data/operator.json` jangan disinkronkan. Tes: `tests/test_serah_terima.py`.
- `src/sumber_daya.py` + `src/ukur_ui.py` — optimasi PC ber-RAM 8 GB (2026-12-12). `sumber_daya`: `mode_hemat()` (RAM <= 8,5 GB atau env `MODE_HEMAT=1|0`;
  `--paralel` pulih bawaan 5 -> 3), `turunkan_prioritas()` (BELOW_NORMAL, dipanggil `pilah_satuan.main()` & pemulihan sesi supaya tidak memperlambat proses harian/cetak),
  `periksa_ram_cukup()` (pilah/pulih ditolak 409 bila RAM bebas < 600 MB, env `RAM_BEBAS_MIN_MB`, 0 = mati). `sku_spesial.pd` = proxy malas: pandas (+numpy ~50 MB) dan reportlab
  hanya dimuat saat dipakai, jadi `--lanjut`/`--pulihkan-sesi`/`--resi-susulan`/`--upload-iresis` tidak membayarnya - JANGAN menambah `import pandas` di level modul.
  Server UI: `/api/sesi` di-cache (tanda = mtime folder + catatan, ETag/304), `/api/pdf` bertahap, `/api/status` (wajib-cek + operator), maks 12 request bersamaan.
  UI web: polling berhenti saat tab tersembunyi, satu tab aktif (Web Lock), log maks 500 baris, menu Cetak memuat isi sesi/jenis hanya yang dibuka (maks 100 file per jenis).
  Ukur sebelum/sesudah: `python src/ukur_ui.py --simpan a.json` lalu `--bandingkan a.json b.json`. Tes: `tests/test_sumber_daya.py`.
- `src/transfer_stok.py` — jendela Transfer Stok (07.50-08.00, 09.00-09.10, 11.00-11.10, 13.00-13.10,
  15.00-15.10, 16.00-16.10): `main.py --jalankan/--lanjut` yang mulai di dalam jendela kini MENUNGGU sampai jendela selesai lalu lanjut
  sendiri (`tunggu_selesai()`, 2026-12-16; insiden 12-15: 3 langkah SPX + 13 percobaan ulang gagal beruntun di 11.00-11.10); `TRANSFER_STOK_TUNGGU=0` = perilaku lama
  (pop up Windows + log, exit 1). Penolakan awal di `jalankan_harian.mulai()` (UI) tetap, dan
  `jalankan_harian.mulai()` melempar `HarianError` (muncul di UI) — kecuali job hanya berisi upload IRESIS.
  Mode uji tidak terpengaruh; paksa dengan `--abaikan-transfer-stok`. Ubah jam di `JENDELA`. Tes: `tests/test_transfer_stok.py`.
- `src/iresis.py` — upload Excel "Daftar Penjualan Faktur" (diunduh lewat
  `jubelio.ambil_url_faktur()` + `unduh_excel()`) ke menu Upload Resi IRESIS (server lokal
  `192.168.3.5`, login form + multipart `receiptFile`, sniff 2026-10-07), lewat
  `main.py --upload-iresis [--jalankan]` — langkah paling akhir tiap TIPE `bat\proses-harian.bat`. Mengunggah 2 file: faktur (`reference=invoice`, 2 hari) lalu pesanan (`reference=order`, 4 hari; sniff 2026-10-07 14:12).
  Sesudah upload, `ambil_total_picklist()` mengambil laporan "Total Picklist" IRESIS (sniff 2026-10-09) lalu `rekap_master_excel.isi_scan()` mengisi kolom P (SCAN) `PICKLIST.xlsx` folder sesi hari-hari terakhir, dicocokkan lewat nomor picklist di kolom L. Kegagalan tidak menghentikan TIPE (cetak_bermasalah + rekap waktu). Butuh `IRESIS_USERNAME`/
  `IRESIS_PASSWORD` di `.env`.
- `src/jurnal_peringatan.py` (jurnal JSONL + blok cetak bersama modul `peringatan_*`), `src/util_umum.py`
  (tulis JSON atomik, setup logging), `src/resi_dilepas.py` (pesanan SKU spesial yang tidak jadi picklist
  spesial, disimpan di `logs/resi_dilepas.json` supaya proses `--reguler` terpisah tetap mengambilnya).
- `src/main.py` — satu-satunya entry point CLI (`argparse`), merutekan ke alur yang sesuai
  berdasarkan flag (`--label`, `--urgent`, `--reguler`, `--shopee-pagi`, `--jnt-siang`,
  `--lanjut`). `ROOT = Path(__file__).resolve().parent.parent` dihitung di sini supaya folder
  data (`data/`, `label-pengiriman/`, dll) selalu dibuat di root project, bukan
  di dalam `src/` — modul lain tidak punya `ROOT` sendiri dan mengandalkan ini.
  `bersihkan_laporan_lama()` (dipanggil tiap `main.py` jalan, setelah log siap) menghapus unduhan di
  `data/laporan-siap-proses|faktur|sku-spesial` yang lebih tua dari `MASA_SIMPAN_LAPORAN_HARI` (3 hari);
  folder sesi label & riwayat tidak disentuh. Tes: `tests/test_main.py`.

**Daftar pesanan berhalaman** (celah seri di batas halaman, lihat `wajib_cek`): semua daftar pesanan diambil lewat
`jubelio.ambil_semua_halaman()` (di `proses_label.py` lewat `_ambil_berhalaman()`; JANGAN menulis loop halaman pesanan
sendiri) - dipakai `_ambil_pesanan_channel_mentah()` (reguler/urgent/J&T Siang/sampel/`peringatan_sisa`), `cari_pesanan()`,
`ambil_id_per_blok()`, `pesanan_selesai_pick()`, `_pesanan_picklist()`, dan `jubelio.ambil_stok_kosong()`. Aturan: ASC
dari halaman terakhir ke 1, jumlah unik vs `totalCount`, kalau kurang ulangi `PUTARAN_HALAMAN` lalu hasil digabung &
diurutkan ulang menurut `transaction_date` (filter sama di semua putaran). Tetap kurang = proses lanjut dengan peringatan
"mungkin KURANG N pesanan" yang ikut rekap akhir (`peringatan_gagal`). `ambil_nilai_pesanan()` sengaja tidak memakainya
(nomor yang dicari dan tak muncul dicari satu-satu lewat `q`). Tes: `tests/test_proses_label.py` (`_SesiSeriBatasHalaman`).

**Lima alur CLI berbeda dan independen** (dijabarkan lengkap di README.md): `--label`
(SKU spesial → otomatis lanjut `--reguler` kecuali dibatasi `--sku`), `--urgent` (Lazada /
GTL-SiCepat, selalu manual terpisah, TIDAK pernah bagian dari `--label --jalankan`),
`--reguler` (sisa TikTok Shop & Shopee non-spesial, bisa berdiri sendiri atau otomatis
setelah `--label`), `--shopee-pagi` dan `--jnt-siang` (manual 1x/hari, filter waktu pesan
WIB). Opsi `--kurir jnt`/`--kurir spx` pada `--label`/`--reguler` memisahkan picklist per
kurir.
**J&T dan SPX wajib selalu dipisah** (2026-12-07): `--label`/`--reguler` TANPA `--kurir` ditolak (`main.pesan_salah_mode_event`), SKU
"spesial" dihitung PER KURIR (`main.kurir_hitung()` = `--kurir`), tidak ada lagi langkah "SPX-J&T" gabungan di `alur.py` (TIPE 1/4/MALAM
memakai `LANGKAH_JNT` lalu `LANGKAH_SPX`; `flag_non_wajib`: TIPE 1/4 menandai J&T & SPX, TIPE 2/3 hanya SPX). Laporan tanpa `--label`
dan tanpa `--kurir` membuat dua PDF (J&T, SPX). `muat_data_excel()` mengambil nilai pesanan untuk SEMUA kandidat J&T+SPX sekaligus
(snapshot dipakai kedua kurir). Cetak jenis `spesial`/`satuan`/`kombinasi` mencetak folder J&T dulu lalu SPX (tidak berselang-seling);
folder gabungan lama (`SPESIAL`/`SATUAN`/`KOMBINASI`) tetap dikenali.

**Mode event** (hari 10.10/11.11/12.12 dst; `bat\proses-event.bat`/`bat\proses-event-uji.bat`, 5 pilihan
menu: EVENT - TIPE 1-4 + MALAM): J&T, SPX Hemat, SPX Standard dipisah seharian. Flag `--event` (bersama `--label`/
`--reguler` + `--kurir jnt|spx-hemat|spx-hemat-pagi`) membuat penentuan SKU spesial dihitung PER
KURIR (`kurir_hitung` di `sku_spesial.py`); SPX Standard tidak punya jalur spesial — hanya
`--spx-standard [--pagi]`, dipecah per blok. `--kurir spx-hemat`/`spx-hemat-pagi`/`jnt-ndd` tanpa
`--event` ditolak (`main.pesan_salah_mode_event`). J&T NEXT-DAY DELIVERY (NDD) dipisah dari J&T lain: di mode event
`--kurir jnt` diterjemahkan `main.terapkan_kurir_event()` menjadi kunci internal `jnt-event` (filter `j&t`, NDD dibuang
di sisi klien; nama file/subfolder tetap `JNT_*`), sedangkan NDD = `--kurir jnt-ndd` (`JNTNDD_*`); tanpa `--event` `jnt`
tetap memuat NDD. `KATALOG_EVENT` (alur.py) punya 3 langkah "J&T NDD" setelah J&T Kombinasi. Kunci kurir event TIDAK boleh ditambahkan ke
`KURIR_LABEL_FILE` (yang menurunkan jenis cetak harian di `print_spesial.py`) — pakai
`KURIR_LABEL_FILE_EVENT`/`KURIR_KODE_FILE_SEMUA`. Detail & jadwal:
[docs/jadwal-proses.md](docs/jadwal-proses.md) bagian "bat\proses-event.bat — mode event".

**Pesanan kemarin (EVENT - TIPE 1 saja, 2026-12-30)**: 6 langkah "J&T/SPX Spesial|Satuan|Kombinasi Kemarin" sesudah Urgent
dan SEBELUM langkah hari ini = `--event --kurir jnt-kemarin|spx-kemarin` (`proses_label.KURIR_KEMARIN`): jam pesan sebelum hari
ini 00.00 WIB (`batas_untuk_kurir()`), kurir digabung (J&T termasuk NDD; SPX semua kecuali Instant), folder `JNTKEMARIN_*`/
`SPXKEMARIN_*`, paket cetak `kemarin`. Excel disaring `main.saring_df_kemarin()` SEBELUM SKU spesial dihitung (nomor pesanan dari
`nomor_pesanan_kemarin()`, query sama dengan reguler - JANGAN beri `is_total_qty`, itu menyembunyikan pesanan kombinasi).

`bat\proses-harian.bat`/`proses-event.bat`/`proses-malam.bat` (sungguhan) dan kembaran `-uji`-nya (mode uji)
hanya meluncurkan `src\menu_konsol.py`; isi tiap TIPE ada di `src/alur.py` (`PRESET`) — urutan lengkap tiap TIPE
ada di [docs/jadwal-proses.md](docs/jadwal-proses.md). Jalankan `tests/test_alur.py` setelah mengubah langkah/flag
di `alur.py` atau flag di `main.py` (argparse tiap langkah divalidasi di sana).

## Konvensi penting lain

- Semua nama folder/file **baru** (bukan yang dibuat otomatis oleh program saat runtime,
  lihat bagian 5 [docs/standar-struktur-proyek.md](docs/standar-struktur-proyek.md)) harus
  kebab-case untuk folder/docs/bat, snake_case untuk `.py` — detail lengkap ada di dokumen
  itu, termasuk daftar nama yang SENGAJA tidak diubah karena jadi bagian logika program
  (pola nama file picklist/label hasil generate, folder sesi `label-pengiriman/YYYY-MM-DD/N`).
- Gaya kode Python mengikuti PEP 8 — ringkasannya ada di [docs/pep-8.md](docs/pep-8.md).
- **`.bat`: di dalam `for /f ... in ('...')`, path python.exe TIDAK boleh dikutip** — tulis
  `('.venv\Scripts\python.exe -c "..."')`, BUKAN `('".venv\Scripts\python.exe" -c "..."')`.
  for /f menjalankan perintahnya lewat `cmd /c`, yang membuang kutip pertama & terakhir kalau
  perintah diawali `"`, sehingga muncul error `'.venv\Scripts\python.exe" -c "import' is not
  recognized...`. Pola berkutip itu hanya aman untuk baris perintah biasa (di luar for /f).
  Bug ini sudah 3x muncul lagi karena for /f baru menyalin pola baris biasa;
  `tests/test_bat.py` sekarang menolaknya.
- **Lokasi `.bat`**: di root HANYA `proses-pesanan.bat` (tombol buka app, dulu `buka-app.bat`,
  yang diawali `cd /d "%~dp0"`); SEMUA `.bat` lain (`proses-harian`, `proses-malam`, `cetak-label`,
  `jalankan`, `instalasi`, varian `-uji`, event, pintasan cetak) ada di `bat/` dan harus diawali
  `cd /d "%~dp0.."` (bukan `%~dp0`) supaya `.venv\` dan `src\` tetap ketemu. `.bat` baru taruh di
  `bat/`; JANGAN menambah `.bat` lain di root (dikunci `tests/test_bat.py`). `git mv` bisa membuang CRLF — cek ulang (aturan di bawah).
- **`.bat` WAJIB berakhiran baris CRLF, bukan LF.** Di file LF, cmd.exe salah menghitung
  posisi saat mencari label (`call :catat_waktu`, `goto menu`) sehingga eksekusi melompat ke
  baris yang salah — kejadian 2026-10-01: memilih TIPE 1 ikut menjalankan langkah TIPE 2/3/4
  SUNGGUHAN, lalu menu "0. Keluar" malah melanjutkan "8/8 SPX KOMBINASI" (kembali ke `call`
  yang belum selesai). Alat edit (termasuk Claude) sering menulis file baru sebagai LF, dan git
  tidak mengubah working copy saat commit, jadi `.gitattributes` saja tidak cukup — cek
  ulang CRLF setelah mengedit `.bat`; `tests/test_bat.py` menolak `.bat` LF dan memastikan bat menu
  hanya peluncur tipis (tanpa label/goto/daftar langkah — risiko lompat label hilang sejak menu pindah ke Python).
  Jangan juga mengedit `.bat` yang sedang berjalan (cmd membaca ulang file per baris
  berdasarkan posisi byte).
- `.env` (tidak dikomit) berisi `JUBELIO_EMAIL`/`JUBELIO_PASSWORD` — lihat
  [docs/instalasi.md](docs/instalasi.md) untuk setup dari nol di PC lain.
