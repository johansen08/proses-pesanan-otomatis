# Proses Pesanan Otomatis — SKU Spesial

Otomatisasi proses pesanan (picklist → resi → label pengiriman) untuk toko online yang
memakai **Jubelio** sebagai sistem manajemen pesanan (order management system). Dibuat untuk
tim operasional gudang/pengiriman yang setiap hari harus membuat picklist, meminta nomor
resi, dan mencetak label pengiriman secara manual di Jubelio untuk ratusan pesanan dari
beberapa marketplace (TikTok Shop, Shopee, Lazada, Tokopedia) sekaligus — pekerjaan yang
tadinya berulang-ulang lewat antarmuka web Jubelio, sekarang dijalankan lewat satu perintah.

**Tidak ada UI web.** Semuanya berupa CLI Python yang dijalankan lewat file `.bat` di
Windows (klik dua kali, atau dipicu otomatis via Windows Task Scheduler), dipakai langsung
oleh tim operasional tanpa perlu paham Python. Jubelio diakses lewat **API HTTP langsung**
(bukan browser automation) menggunakan cookie token dari hasil login — lebih cepat dan lebih
stabil dibanding men-drive browser, dengan `sniff/` (perekam traffic berbasis Playwright)
sebagai alat bantu untuk merekam ulang alur API Jubelio kalau suatu saat mereka mengubahnya.

Alur bisnis yang dicakup, sesuai aturan toko ini:

- **SKU spesial** — SKU tertentu (lihat [docs/panduan-sku-spesial.md](docs/panduan-sku-spesial.md))
  dipicklist terpisah per SKU supaya proses packing lebih cepat, alih-alih tercampur dengan
  pesanan reguler.
- **Urgent** (Lazada, kurir GTL/SiCepat lintas channel, serta kurir JNE/LEX) — diproses lebih dulu/terpisah
  karena punya tenggat pengiriman lebih ketat.
- **Reguler** (sisa TikTok Shop & Shopee yang bukan SKU spesial) — dipecah 1 Qty vs Kombinasi
  supaya packing lebih efisien.
- **Shopee Pagi** dan **J&T Resi Siang** — dua batch manual 1x/hari yang mengejar jam cutoff
  pengiriman kurir tertentu.
- **Sampel/kreator** (pesanan TikTok Shop nilai 0) — tetap dipicklist & diberi label sendiri
  alih-alih dibuang diam-diam, supaya tim tahu ke mana pesanan itu harus dikirim.

Setiap langkah mencatat riwayat ke `data/riwayat_picklist.xlsx` dan mendeteksi anomali (nomor
picklist yang terlompat karena Jubelio gagal buat picklist, atau pesanan yang sudah "Picking
> Selesai" tapi tidak kunjung dapat resi) supaya tim admin/CS bisa ditindaklanjuti lebih awal.
Hampir semua alur defaultnya **mode uji** (read-only, hanya menampilkan rencana) dan baru
benar-benar mengubah data di Jubelio kalau diberi flag `--jalankan` secara eksplisit.

Download **Laporan Siap Proses** dari Jubelio → hitung SKU spesial → PDF (tanggal, jam, tabel).

Dengan `--label --jalankan`, program membuat picklist sungguhan di Jubelio lewat 2 alur
berurutan (otomatis, satu kali jalan):

1. **Picklist SKU spesial** — per SKU, dari daftar kandidat di Excel. PDF SKU spesial dibuat
   di sini, setelah proses ini selesai (bukan sebelumnya), dari jumlah pesanan aktual.
2. **Picklist sisa reguler** (TikTok Shop & Shopee, bukan SKU spesial) — dibuat setelah SKU
   spesial selesai (perlu tahu SKU mana yang sudah spesial dulu), dipecah 1 Qty Reguler &
   Kombinasi Reguler.

**Picklist urgent** (channel Lazada, kurir GTL/SiCepat lintas channel, kurir JNE/LEX) **BUKAN** bagian dari
`--label --jalankan` — harus dijalankan **terpisah**, lewat `--urgent`, sebelum atau sesudah
menu SKU spesial/reguler sesuai kebutuhan. Ketiganya (`--urgent`, `--label`, `--reguler`) juga
bisa dijalankan berdiri sendiri — lihat bagian masing-masing di bawah.

Struktur folder & aturan penamaan file di project ini: lihat
[docs/standar-struktur-proyek.md](docs/standar-struktur-proyek.md).

Di luar alur lengkap itu, ada **Picklist SPX Resi Pagi** (`--shopee-pagi`) — **bukan** bagian
`--label --jalankan`, dijalankan manual 1x sehari (mis. jam 13:00): channel Shopee saja,
pesanan yang jam pesannya (WIB) maksimal jam 12:00 siang hari ini. Lihat bagian 4 di bawah.
Sejajar dengan itu, ada **Picklist J&T Resi Siang** (`--jnt-siang`) — juga manual 1x sehari
(mis. jam 15:00): channel TikTok Shop saja, kurir J&T saja, pesanan yang jam pesannya (WIB)
maksimal jam 15:00 hari ini (aturan bisnis J&T: wajib keluar TikTok Shop paling lambat jam
15.00). Lihat bagian 5 di bawah.

**J&T dan SPX wajib selalu dipisah (`--kurir`)**: `--label` dan `--reguler` **wajib** diberi
`--kurir jnt` atau `--kurir spx` (tanpa itu ditolak). Hasilnya selalu J&T Spesial, SPX Spesial,
J&T Satuan, SPX Satuan, J&T Kombinasi, dan SPX Kombinasi — di semua TIPE `bat\proses-harian.bat`
maupun `bat\proses-malam.bat`. Penentuan SKU mana yang "spesial" juga dihitung **per kurir**
(minimal 3 resi di kurir itu sendiri). Menjalankan `bat\jalankan.bat` tanpa `--label` (laporan
saja) membuat dua PDF daftar SKU spesial: J&T dan SPX.

**Mode event (`--event`, hari 10.10 / 11.11 / 12.12 dst)**: J&T, **SPX Hemat**, dan **SPX
Standard** dipisah seharian lewat `bat\proses-event.bat`. Di mode ini penentuan SKU spesial
dihitung per kurir event (SPX Hemat sendiri); SPX Standard punya langkah spesial sendiri
(SKU >= 3 pesanan, folder `SPX-STANDARD-SPESIAL`, dicetak terpisah), sisanya dipecah per blok rak. Lihat bagian 7 di bawah dan [docs/jadwal-proses.md](docs/jadwal-proses.md).

Aturan SKU spesial dan data uji: lihat [docs/panduan-sku-spesial.md](docs/panduan-sku-spesial.md)
(kode yang dipakai adalah file `.py` di folder `src/`; versi awal/kerangka ada di
[docs/referensi-implementasi-sku-spesial-awal.md](docs/referensi-implementasi-sku-spesial-awal.md)).

## File

| File | Isi |
|---|---|
| `src/main.py` | Alur CLI: login → download Excel → hitung → (SKU spesial + PDF) → (reguler). `--urgent`/`--reguler`/`--shopee-pagi`/`--jnt-siang` adalah alur terpisah (tidak lewat langkah ini). Lihat `--help` untuk semua opsi |
| `src/jubelio.py` | Login API Jubelio, download Excel laporan, ambil nilai pesanan (tanpa browser) |
| `src/sku_spesial.py` | Baca Excel, hitung SKU spesial, buat PDF |
| `src/proses_label.py` | Picklist → picking → resi → label PDF (SKU spesial per SKU, urgent/reguler/Shopee Pagi/J&T Resi Siang per channel), catat riwayat |
| `src/print_spesial.py` | Cetak bulk label (SPESIAL/GTL-SICEPAT/SATUAN/KOMBINASI) dari folder sesi `label-pengiriman/` terbaru lewat SumatraPDF, lihat `--jenis` |
| `src/peringatan_picklist.py` | Deteksi nomor picklist yang terlompat (picklist batal/gagal dibuat karena Jubelio error) |
| `src/peringatan_resi.py` | Deteksi pesanan yang sudah Picking > Selesai tapi tidak kunjung dapat nomor resi (kemungkinan request cancel yang masih diproses) |
| `src/peringatan_gagal.py` | Simpan picklist/proses yang terhenti/gagal supaya tercetak ulang di rekap akhir tiap TIPE. Juga jurnal "picklist dibuat": picklist yang tidak pernah selesai/gagal (proses mati mendadak) lebih dari 60 menit muncul sebagai peringatan "PICKLIST YATIM" di awal `main.py` dan di daftar Terputus/Download ulang UI |
| `src/alur.py` | **Satu sumber** definisi alur menu: daftar langkah → flag `main.py` (`KATALOG`/`KATALOG_EVENT`), isi tiap TIPE/MALAM (`PRESET`), aturan `--lewati-malam`/`--non-wajib*`. Dipakai menu konsol dan menu Harian di UI |
| `src/menu_konsol.py` | Menu konsol Harian/Event/Malam (`menu_konsol.py harian\|event\|malam [--uji]`) yang dipanggil semua `bat\proses-*.bat`: cek jam, konfirmasi Y/N, jalankan langkah berurutan, rekap waktu |
| `src/wajib_cek.py` | Pop up "WAJIB CEK" sesudah proses pesanan selesai/dihentikan: pesanan belum diproses (Siap Proses, Stok Kosong, Request Cancel, dll) yang batas kirim hari ini dan yang dipesan kemarin, plus yang sudah diproses tapi belum terkirim/belum beresi. Tampil di UI web dan jendela desktop (`src/wajib_cek_desktop.py`). Cek manual: `python src/wajib_cek.py` |
| `src/rekap_waktu.py` | Cetak rekap waktu & semua peringatan (picklist terlompat, tanpa resi, gagal) di akhir tiap TIPE `bat\proses-harian.bat` |
| `src/rekap_master_excel.py` | Catat tiap picklist ke `PICKLIST.xlsx` per sesi (di folder sesi label, dari `data/template/picklist-form-kosong.xlsx`) — langsung ditulis, siap di-copy-paste manual ke file master (lihat bagian "Rekap PICKLIST.xlsx") |
| `bat\jalankan.bat` | Menjalankan `src/main.py` dengan Python di `.venv` |
| `bat\cetak-label-spesial.bat` | Menjalankan `src/print_spesial.py --jenis spesial` (klik 2x) — lihat bagian "Cetak bulk label" |
| `bat\cetak-label-gtl-sicepat.bat` | Menjalankan `src/print_spesial.py --jenis gtl-sicepat` (klik 2x) — hanya label GTL-SiCepat — lihat bagian "Cetak bulk label" |
| `bat\cetak-label-satuan.bat` | Menjalankan `src/print_spesial.py --jenis satuan` (klik 2x) — lihat bagian "Cetak bulk label" |
| `bat\cetak-label-kombinasi.bat` | Menjalankan `src/print_spesial.py --jenis kombinasi` (klik 2x) — lihat bagian "Cetak bulk label" |
| `bat\cetak-label.bat` | **Menu cetak bulk** (klik 2x): HARIAN / EVENT / PER KURIR / satu jenis, termasuk **paket** (mis. SEMUA EVENT) yang mencetak beberapa jenis berurutan dengan printer dipilih sekali — semua jenis lain (per kurir, Shopee Pagi, J&T Resi Siang, SPX Hemat, SPX Standard) hanya lewat menu ini, lihat [docs/cetak-bulk-label.md](docs/cetak-bulk-label.md) |
| `bat\proses-event.bat` | Menu interaktif SUNGGUHAN mode event (klik 2x): 5 pilihan (EVENT - TIPE 1-4 + MALAM) + Keluar — lihat bagian 7. Peluncur tipis ke `src\menu_konsol.py event` |
| `bat\proses-event-uji.bat` | Menu interaktif MODE UJI mode event (`menu_konsol.py event --uji`), langkah identik karena definisinya satu (`src/alur.py`) — tidak ada perubahan di Jubelio |
| `bat\proses-harian.bat` | Menu interaktif SUNGGUHAN (klik 2x), 4 TIPE + Keluar: TIPE 1-4 — tiap TIPE menjalankan urutan langkahnya sendiri (lihat [docs/jadwal-proses.md](docs/jadwal-proses.md)) dalam satu kali konfirmasi Y/N. Peluncur tipis ke `src\menu_konsol.py harian`; isi TIPE ada di `src/alur.py` |
| `bat\proses-harian-uji.bat` | Menu interaktif MODE UJI (klik 2x), struktur sama seperti `bat\proses-harian.bat` - tidak ada perubahan di Jubelio |
| `bat\proses-malam.bat` / `bat\proses-malam-uji.bat` | Proses malam tanpa menu (urgent + J&T & SPX terpisah, tanpa IRESIS), sungguhan / mode uji — `src\menu_konsol.py malam [--uji]` |
| `.env` | Email & password Jubelio (`JUBELIO_EMAIL`, `JUBELIO_PASSWORD`) + akun IRESIS (`IRESIS_USERNAME`, `IRESIS_PASSWORD`) |
| `sniff/` | Perekam alur Jubelio (dijalankan lewat `bat\rekam-jubelio.bat`) untuk analisa jika Jubelio berubah |
| `docs/` | Dokumentasi tambahan (instalasi, jadwal, panduan SKU spesial, analisa alur label, cetak bulk label) |

Hasil: Excel di `data/laporan-siap-proses/`, PDF ringkasan SKU spesial di `data/laporan-sku-spesial/`,
label per picklist di `label-pengiriman/`, log di `logs/`, riwayat semua picklist (SKU spesial, urgent,
reguler) di `data/riwayat_picklist.xlsx`, rekap picklist per sesi di `PICKLIST.xlsx` dalam folder sesi
label (lihat bagian "Rekap PICKLIST.xlsx"). Lihat
[docs/standar-struktur-proyek.md](docs/standar-struktur-proyek.md) untuk aturan penamaan folder/file.

## Instalasi (sekali saja)

```bash
git clone https://github.com/johansen08/proses-pesanan-otomatis.git
cd proses-pesanan-otomatis
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Buat file `.env` berisi `JUBELIO_EMAIL` dan `JUBELIO_PASSWORD` (lihat
[docs/instalasi.md](docs/instalasi.md) bagian 5) — file ini **tidak ikut ter-clone** dari
GitHub karena sengaja di-gitignore (berisi kredensial login), jadi wajib dibuat manual
sendiri; tidak ada file `.env.example` di proyek ini.

Pindah dari PC lama ke PC baru (atau sudah pernah pakai `data/riwayat_picklist.xlsx` sebelumnya)?
Lihat panduan lengkap di [docs/instalasi.md](docs/instalasi.md) (versi Python, semua library
yang perlu di-install, konfigurasi `.env`, dan file lain yang perlu disalin manual).

Jadwal operasional harian tim resi (jam berapa menu apa dijalankan): lihat
[docs/jadwal-proses.md](docs/jadwal-proses.md). Rencana pengembangan ke depan
(belum diimplementasikan): [docs/rencana-pengembangan.md](docs/rencana-pengembangan.md).

## Menjalankan

```bash
bat\jalankan.bat
```

Pilihan:

- `bat\jalankan.bat --excel "C:\path\file.xlsx"` — lewati download, proses file yang sudah ada
  (nilai pesanan tetap dicek ke API).
- `bat\jalankan.bat --excel "C:\path\file.xlsx" --tanpa-cek-nilai` — tanpa akses API sama sekali;
  pesanan kreator (nilai 0) **tidak** dikeluarkan.

Pesanan kreator (nilai pesanan 0) dikeluarkan dari hitungan spesial. Nilainya diambil dari
API daftar pesanan "Siap Proses" karena Excel tidak punya kolom nilai. Jumlah resi yang
dikeluarkan dicatat di log. Resi yang nilainya tidak ditemukan di API juga dikeluarkan.

Cara download (dari rekaman sniff): URL laporan dari API `ready-to-pick-list` diubah path-nya
dari `/` menjadi `/xlsx/`, lalu diunduh langsung dengan cookie `JB_OMNI_ACCESS_TOKEN` = token login.
Jika suatu saat Jubelio mengubah alurnya dan download gagal, rekam ulang dengan
`bat\rekam-jubelio.bat`.

## 0. Picklist sampel (`--sampel`)

**Alur berdiri sendiri, dijalankan PALING PERTAMA di tiap TIPE `bat\proses-harian.bat`** (sebelum
picklist urgent). Pesanan channel TikTok Shop ("Shop | Tokopedia", `channel_id=131076`) yang
nilainya **0 atau kosong** adalah pesanan sampel/kreator (lihat catatan
`TT-586350230929114342-67824`, 01-10-2026) — sebelumnya dibuang diam-diam oleh
`ambil_pesanan_channel()` di semua alur channel (urgent/reguler/Shopee Pagi/J&T Resi Siang)
tanpa pernah masuk picklist apa pun. Sekarang pesanan itu dikumpulkan jadi **1 picklist
tersendiri** (dipecah kalau > 200 pesanan), diproses SAMPAI label PDF juga — kalau tidak ada
pesanan sampel saat itu, langkah ini otomatis dilewati tanpa membuat picklist, lalu lanjut ke
langkah berikutnya seperti biasa.

```bash
bat\jalankan.bat --sampel                 # mode uji
bat\jalankan.bat --sampel --jalankan      # sungguhan
```

Dijalankan sebagai langkah PERTAMA di setiap TIPE `bat\proses-harian.bat` (TIPE 1-4), sebelum
urgent Lazada/GTL-SiCepat. `bat\proses-harian-uji.bat` = versi mode uji (tanpa `--jalankan`).

**Format penamaan**: nomor picklist (`PICK-000xxxxxx`) dibuat otomatis oleh Jubelio sendiri,
sama seperti alur lain — bukan sesuatu yang kita tentukan. Yang kita tentukan cuma "nama SKU
pengganti" dipakai sebagai pengganti nama SKU asli (karena lintas SKU, sama polanya dengan
`LAZADA`/`GTL-SICEPAT`/`1QTY-REGULER`/`SHOPEE-PAGI`/`JNT-SIANG` di bagian 1/3/4/5):
`LABEL_SAMPEL = "SAMPEL-TIKTOK"` (`src/proses_label.py`). Nama ini dipakai di 2 tempat:

- **Nama file PDF label**: `{No Picklist}_SAMPEL-TIKTOK_{tanggal YYYY-MM-DD}_{jam HHMMSS}.pdf`,
  mis. `label-pengiriman/PICK-000155229_SAMPEL-TIKTOK_2026-10-01_070512.pdf`. Tidak memakai
  penanda `SPESIAL` (itu khusus Alur 1 - SKU spesial, lihat bagian "Cetak bulk label"
  di bawah).
- **Kolom SKU di `data/riwayat_picklist.xlsx`**: berisi `SAMPEL-TIKTOK` juga.

`ambil_pesanan_channel()` (dipakai urgent/reguler/Shopee Pagi/J&T Resi Siang) TETAP
mengeluarkan pesanan sampel ini dari hasilnya supaya tidak dobel diproses.

## 1. Picklist urgent (`--urgent`)

**Alur berdiri sendiri, BUKAN bagian dari `--label --jalankan`** (lihat catatan di bawah).
Gabungkan pesanan Siap Proses lintas SKU jadi picklist sebanyak mungkin (maks
200 pesanan/picklist, dipecah kalau lebih), lalu diproses SAMPAI label PDF juga (picking
diselesaikan, resi diminta, label diunduh — sama seperti alur SKU spesial). 2 skenario:

**Resi terlama diambil duluan**: pesanan diurutkan `transaction_date` **ASC** (terlama dulu,
bukan terbaru dulu), jadi kalau totalnya > 200 dan dipecah beberapa picklist, resi yang lebih
lama (mis. sudah dipesan sejak sebelum jam 12 tapi baru diproses jam 1 siang) selalu masuk
picklist **pertama**, bukan tertahan di picklist belakangan. Berlaku juga di picklist sisa
reguler (bagian 3 di bawah), sama-sama lewat `ambil_pesanan_channel()`.

- **SPX Instant** (langkah "Urgent SPX Instant", `--urgent --channel spx-instant`, ada di semua TIPE & event, tidak di MALAM / EVENT - MALAM):
  `SPX Instant` dan `SPX Instant Prioritas` diambil PALING AWAL sebelum pesanan Shopee lain, jadi picklist
  `SPX-INSTANT` di folder `SPX_INSTANT` (jenis cetak `spx-instant`), diproses di semua jam, tanpa jam tunda. **Hanya cetak label, tidak "Siap Kirim"**:
  nomor resi tidak diambil, PDF-nya berbarcode nomor pesanan; Siap Kirim dilakukan manual di Jubelio. Spesial, 1 qty, kombinasi,
  dan Shopee Pagi tidak pernah memasukkannya.
- **Lazada**: semua pesanan channel Lazada (`channel_id=4`), digabung jadi 1 picklist
  (dipecah kalau > 200, lihat di atas). Label PDF-nya memakai template khusus **"Label
  Pengiriman Lazada"** (program mengirim `isFromLz=true` ke `reports/shipping-label/`, sama
  seperti web) yang berukuran A5 dan disimpan apa adanya. Saat dicetak lewat UI desktop
  (kelompok "Urgent Lazada · skala 68%") atau `print_spesial.py --jenis lazada`, label Lazada
  otomatis diperkecil **68%** ke kertas 100x150 mm (sama dengan cetak manual tim; lihat
  `docs/cetak-bulk-label.md`). Detail template di `docs/analisa-alur-cetak-label.md` bagian 6.
- **GTL-SiCepat**: semua pesanan kurir **GTL** atau **SiCepat**, **lintas channel** (TIDAK
  difilter channel). Urgent-nya ditentukan kurir, bukan channel, jadi pesanan Tokopedia
  **asli** (`channel_id=128`) *dan* "Shop | Tokopedia" (`channel_id=131076`, nama lain TikTok
  Shop di Jubelio) dengan kurir itu sama-sama ikut. Volumenya besar, jadi dipecah per
  **BLOK** rak gudang (A/B/C/D/LAINNYA, lihat
  [docs/desain-pecah-per-blok-rak.md](docs/desain-pecah-per-blok-rak.md)), dengan query rak
  live yang dibatasi kurir GTL/SiCepat (bukan J&T/SPX reguler). Label/nama file jadi
  `GTL-SICEPAT-BLOK-A`/`BLOK-B`/`BLOK-C`/`BLOK-D`/`LAINNYA`, masing-masing dipecah lagi kalau
  > 200 pesanan.
- **JNE-LEX**: semua pesanan kurir **JNE** (mis. `JNE-MP JNE`) atau **LEX** (`LEX ID`),
  lintas channel, digabung jadi 1 picklist (volumenya kecil, tidak dipecah per blok), TANPA
  jam tunda. Dijalankan SETELAH Lazada & GTL-SiCepat, dan channel **Lazada DIKECUALIKAN** (Lazada juga
  memakai JNE/LEX, tapi tetap milik picklist Lazada - termasuk yang masih ditahan jam tunda - dan tidak
  boleh tercampur; lihat `KECUALI_CHANNEL_URGENT`); yang masuk hanya kurir ini di channel lain. Label/nama file `JNE-LEX`,
  di subfolder `URGENT`. Sebelumnya kurir ini tidak punya alur sama sekali (insiden
  09/10/2026: resi `TG...` JNE tidak pernah masuk picklist). Dicetak manual (tidak ada cetak bulk).

**Jam tunda**: pesanan yang jam pesannya (WIB) masih di atas jam tunda hari itu belum
dipicklist dulu — Lazada ditahan di atas jam 14.00, GTL/SiCepat di atas jam 15.00 — baru
dilanjutkan otomatis begitu `--urgent` dijalankan lagi setelah jam 16.00 (batas jam ini
diabaikan sepenuhnya setelah jam 16.00). Lihat `docs/jadwal-proses.md` bagian "Jam tunda
Urgent Lazada & GTL/SiCepat" untuk jadwal lengkapnya.

**Tidak dijalankan otomatis oleh `--label --jalankan`.** Harus dipicu manual, terpisah, lewat
`--urgent` (mis. sebelum menjalankan menu SKU spesial/reguler, supaya pesanan yang sudah
"diambil" urgent tidak ikut terhitung sebagai kandidat SKU spesial — tapi ini tanggung jawab
tim/jadwal, bukan otomatis di kode). Jalankan salah satu atau kedua skenario:

```bash
bat\jalankan.bat --urgent                                      # mode uji (keduanya)
bat\jalankan.bat --urgent --channel lazada --jalankan           # Lazada saja, sungguhan
bat\jalankan.bat --urgent --channel gtl-sicepat --jalankan      # GTL/SiCepat saja, sungguhan
bat\jalankan.bat --urgent --channel jne-lex --jalankan          # JNE/LEX saja, sungguhan
```

Dijalankan sebagai langkah ketiga, keempat & kelima di setiap TIPE `bat\proses-harian.bat` (TIPE 1-4,
setelah picklist sampel di bagian 0 di atas) = `bat\jalankan.bat --urgent --channel lazada --jalankan`,
lalu `bat\jalankan.bat --urgent --channel gtl-sicepat --jalankan`, lalu
`bat\jalankan.bat --urgent --channel jne-lex --jalankan`. `bat\proses-harian-uji.bat` = versi
mode uji (tanpa `--jalankan`) masing-masing channel.

- Label PDF urgent: nama file & kolom SKU di riwayat pakai nama skenario (huruf besar),
  bukan SKU, DAN disimpan di subfolder `URGENT` folder sesi (Lazada maupun GTL/SiCepat
  sama-sama di subfolder yang sama) — mis.
  `label-pengiriman/<tanggal>/<sesi>/URGENT/PICK-000155230_LAZADA_2026-09-29_150512.pdf`,
  `label-pengiriman/<tanggal>/<sesi>/URGENT/PICK-000155231_GTL-SICEPAT-BLOK-A_2026-09-29_150612.pdf`.
  Beda dengan subfolder `SPESIAL` (bagian 2 di bawah): nama filenya TIDAK disisipi penanda
  `URGENT`, cuma lokasi penyimpanannya yang pindah ke subfolder itu (lihat parameter
  `subfolder` di `lanjutkan_picklist()`, `src/proses_label.py`). Tercatat juga di
  `data/riwayat_picklist.xlsx` dengan kolom SKU berisi `LAZADA` /
  `GTL-SICEPAT-BLOK-A`/`BLOK-B`/`BLOK-C`/`BLOK-D`/`LAINNYA`.

## 2. Proses SKU spesial sampai label pengiriman (`--label`, `proses_label.py`)

**Langkah pertama** dari alur `--label --jalankan` (sebelum picklist sisa reguler — picklist
urgent **tidak** termasuk, lihat catatan di bagian 1): per SKU dibuat picklist, picking
diselesaikan, resi diminta, lalu label PDF diunduh. Detail alur:
[docs/analisa-alur-cetak-label.md](docs/analisa-alur-cetak-label.md).

**Tanpa `--jalankan` selalu mode uji**: hanya membaca data Jubelio dan menampilkan pesanan yang
akan diproses / dibuang beserta alasannya. Tidak ada yang berubah di Jubelio.

```bash
bat\jalankan.bat --label --kurir jnt                               # mode uji J&T
bat\jalankan.bat --label --kurir spx --sku T01-BSBI-5              # mode uji 1 SKU
bat\jalankan.bat --label --kurir spx --sku T01-BSBI-5 --jalankan
bat\jalankan.bat --label --kurir jnt --jalankan                    # spesial + reguler J&T
bat\jalankan.bat --label --kurir jnt --tanpa-reguler --jalankan    # spesial J&T saja
bat\jalankan.bat --label --kurir spx --tanpa-reguler --jalankan    # spesial SPX saja
bat\jalankan.bat --lanjut PICK-000154839 --jalankan
bat\jalankan.bat --lanjut PICK-000157269 --nama KOMBINASI-REGULER-BLOK-B --subfolder KOMBINASI --sesi 2026-10-06/11 --jalankan
```

Urutan pakai: (1) mode uji semua SKU, (2) mode uji satu SKU, (3) jalankan sungguhan untuk
**satu SKU** dan cek hasilnya di web Jubelio, (4) baru semua SKU. `--lanjut` dipakai untuk
picklist yang prosesnya terhenti di tengah — **salin perintah lengkapnya dari Catatan
`TERHENTI`** (blok PERHATIAN di akhir proses / `data/riwayat_picklist.xlsx`): perintah itu sudah
membawa `--nama` (label, mis. `KOMBINASI-REGULER-BLOK-B` atau SKU-nya), `--subfolder`
(`URGENT`/`SATUAN`/`KOMBINASI`/...) atau `--tag` (SKU spesial: `SPESIAL`/`JNT_SPESIAL`/
`SPX_SPESIAL`), dan `--sesi` (folder sesi asal), sehingga PDF hasil lanjutan bernama & tersimpan
persis seperti alur aslinya dan ikut tercetak lewat .bat cetak bulk per jenis. Tanpa opsi-opsi
itu, PDF disimpan langsung di folder sesi BARU dengan nama `PICK-..._<SKU>_...` (1 SKU) atau
`PICK-..._LANJUTAN_...` (lintas SKU) — tidak terbaca .bat cetak bulk. **Catatan**: `--sku` melewatkan langkah picklist
reguler otomatis (lihat bagian 3) karena perlu daftar SKU spesial yang lengkap, bukan
sebagian (picklist urgent tidak terpengaruh — memang tidak pernah otomatis, lihat bagian 1).
`--tanpa-reguler` melewatkan langkah yang sama tapi tetap memproses SEMUA SKU spesial (dipakai
langkah "J&T Spesial"/"SPX Spesial" supaya picklist sisa reguler diproses
terpisah lewat `--reguler`, lihat bagian 3). `--kurir jnt`/`--kurir spx` wajib (lihat catatan
"J&T dan SPX wajib selalu dipisah" di atas): daftar SKU "spesial" dihitung dari resi kurir itu saja.

SKU selalu diproses berurutan per `No Rak` (sama dengan urutan di PDF daftar). Di akhir log
tampil ringkasan per SKU beserta durasinya, lama pembuatan daftar resi spesial, lama proses
semua SKU, rata-rata per SKU, dan total waktu.

**PDF baru dibuat SETELAH proses SKU spesial selesai** (bukan sebelumnya), dari jumlah
pesanan yang **benar-benar berhasil dipicklist** per SKU — bukan dari daftar kandidat awal.
Kalau ada SKU yang dilewati (pesanan tersisa < 3), gagal, atau sebagian pesanannya kena stok
kosong/invalidSO, PDF akan mencerminkan angka aktual itu, jadi total di PDF selalu sama
dengan yang benar-benar diproses. (Mode uji tetap memakai daftar kandidat, karena tidak ada
proses sungguhan yang bisa "aktual".)

Di semua TIPE `bat\proses-harian.bat`, langkah "J&T Spesial"/"SPX Spesial" =
`bat\jalankan.bat --label --kurir jnt --tanpa-reguler --jalankan` / `bat\jalankan.bat --label
--kurir spx --tanpa-reguler --jalankan` (satu konfirmasi Y/N per TIPE).
`bat\proses-harian-uji.bat` = versi mode uji (tanpa `--jalankan`) yang sama.

- Label PDF: disimpan di subfolder `JNT_SPESIAL`/`SPX_SPESIAL` folder sesi, `label-pengiriman/<tanggal>/<sesi>/<JNT|SPX>_SPESIAL/<PICK-no>_<JNT|SPX>_SPESIAL_<SKU>_<tanggal>_<jam>.pdf` (dipisah dari label alur lain supaya folder sesi tidak penuh puluhan file SPESIAL; tag & subfolder per kurir (mis. `.../JNT_SPESIAL/PICK-000155085_JNT_SPESIAL_BM-AKS27-1_..._....pdf`) supaya label J&T dan SPX tidak bercampur/tertukar — `bat\cetak-label-spesial.bat` mencetak J&T dulu lalu SPX (folder `SPESIAL` lama ikut dicari) (lihat bagian "Cetak bulk label").
- Riwayat: `data/riwayat_picklist.xlsx` (Waktu, SKU, No Picklist, Total Pesanan, Resi Keluar,
  File Label, Catatan, Durasi). Jika file sedang dibuka di Excel, ditulis ke `data/riwayat_picklist.csv`.
- Detail resi (1 file per sesi, langsung di folder sesi `label-pengiriman/<tanggal>/<sesi>/`,
  BUKAN di subfolder SPESIAL): 1 baris per pesanan yang resinya benar-benar keluar & labelnya
  berhasil diunduh (kolom No Picklist, SKU, No Pesanan, No Resi). Kalau dari 1 picklist jumlah
  baris itu masih >= 3 (MIN_RESI), SKU-nya tetap sah spesial → masuk `detail-resi-spesial.xlsx`.
  Kalau sebagian resinya ternyata batal/request-cancel saat proses sehingga yang benar-benar
  tercetak jadi < 3 → SKU-nya gugur jadi tidak spesial lagi, tapi baris yang sudah tercetak
  tetap dicatat, ke `detail-resi-bukan-spesial.xlsx` (file berbeda) supaya bisa dipisah saat
  memilah resi fisik.
- SKU dilewati jika pesanan tersisa < 3, stok kurang, pesanan dari lokasi berbeda,
  atau ada item selain SKU itu.
- Uji tanpa internet: `.venv\Scripts\python tests\test_proses_label.py`

## 3. Picklist sisa reguler (`--reguler`)

**Langkah kedua/terakhir** dari alur `--label --jalankan` — dibuat setelah SKU
spesial selesai diproses (picklist urgent tidak termasuk, lihat bagian 1). Sisa pesanan channel **TikTok Shop** ("Shop | Tokopedia"
di Jubelio, `channel_id=131076`) dan **Shopee** (`channel_id=64`) dengan kurir **J&T/SPX**
yang **bukan** bagian SKU spesial hari itu digabung jadi picklist, dipecah 2 bagian:

- **1 Qty Reguler**: 1 SKU, qty 1 (resi tunggal yang SKU-nya tidak mencapai syarat spesial) -
  dipecah LAGI jadi beberapa picklist per **lorong** rak gudang (`BLOK-A1-1` .. `BLOK-A1-12`, `BLOK-A2-1`, ...;
  lorong = huruf + angka pertama + angka kedua nomor rak, `A1-12-4` -> `A1-12`; berlaku juga untuk satuan J&T Resi
  Siang; pesanan yang barangnya tersebar naik ke `BLOK-A1`/`BLOK-A`).
- **Kombinasi Reguler**: sisanya — pesanan qty > 1 (multi-baris/multi-SKU atau 1 SKU qty > 1),
  juga dipecah per blok, dan pesanan yang barangnya di >1 blok per **gabungan blok**.

Blok diambil dari huruf pertama nomor rak (`A1-1-1 /1` = blok A). Urutan picklist: `BLOK-A`,
`BLOK-B`, `BLOK-C`, `BLOK-D`, lalu `LAINNYA` (rak kosong/tak dikenal atau barang tersebar di lebih
dari satu blok); blok tanpa pesanan dilewati. Khusus Kombinasi Reguler, pesanan lintas blok tidak
masuk `LAINNYA` melainkan `BLOK-AB`, `BLOK-AC`, `BLOK-AD`, `BLOK-BC`, `BLOK-BD`, `BLOK-CD`, `BLOK-ABC`,
`BLOK-ABD`, `BLOK-ACD`, `BLOK-BCD`, atau `BLOK-ABCD` (sesudah `BLOK-D`). Detail:
[docs/desain-pecah-per-blok-rak.md](docs/desain-pecah-per-blok-rak.md).

Resi yang sudah termasuk SKU spesial (dari `resi_per_sku` hasil `hitung_sku_spesial`)
dikeluarkan dari kedua bagian ini, supaya tidak dobel proses dengan picklist SKU spesial.
Sama seperti urgent: sebanyak mungkin per picklist (maks 200, dipecah kalau lebih), diproses
SAMPAI label PDF.

**Filter tipe pesanan**: kurir SPX dan channel Shopee sama-sama bisa menyertakan pesanan tipe
**pengiriman kilat**, yang tidak diproses lewat alur picklist ini. Karena skenario reguler di
atas selalu memakai kurir SPX (`KURIR_FILTER_REGULER`) dan channel Shopee (`CHANNEL_IDS_REGULER`),
`ambil_pesanan_channel()` otomatis menambahkan filter `order_type` (`TIPE_PESANAN_FILTER`,
mengeluarkan "kilat") begitu salah satu dari dua kondisi itu terpenuhi — berlaku juga kalau
nanti ada skenario lain yang memakai SPX atau Shopee.

`bat\jalankan.bat --label --kurir jnt|spx --jalankan` otomatis menjalankan ini **SETELAH** SKU spesial selesai (kalau
tidak dibatasi `--sku`, karena daftar SKU spesial perlu lengkap dulu supaya pengecualiannya
benar). Bisa juga dijalankan terpisah, per bagian — ini tetap download & hitung Excel dulu
(read-only, tanpa proses SKU spesial) supaya tahu resi mana yang harus dikecualikan:

```bash
bat\jalankan.bat --reguler --kurir jnt                                # mode uji J&T (kedua bagian)
bat\jalankan.bat --reguler --bagian 1qty --kurir jnt --jalankan       # satuan J&T
bat\jalankan.bat --reguler --bagian 1qty --kurir spx --jalankan       # satuan SPX
bat\jalankan.bat --reguler --bagian kombinasi --kurir jnt --jalankan  # kombinasi J&T
bat\jalankan.bat --reguler --bagian kombinasi --kurir spx --jalankan  # kombinasi SPX
```

Di semua TIPE `bat\proses-harian.bat`, langkah "J&T 1 qty reguler"/"J&T Kombinasi"/"SPX 1 qty
reguler"/"SPX Kombinasi" = perintah di atas. `bat\proses-harian-uji.bat` = versi mode uji (tanpa
`--jalankan`) yang sama. Kolom SKU di riwayat untuk bagian 1 Qty Reguler per kurir & blok rak
(`J&T-1QTY-REGULER-BLOK-A1-3`, `SPX-1QTY-REGULER-BLOK-B3-8`, ... `-LAINNYA`), bagian Kombinasi Reguler per kurir
& blok rak (`J&T-KOMBINASI-REGULER-BLOK-A`, `SPX-KOMBINASI-REGULER-LAINNYA`, ...). Nama file PDF
tidak boleh memuat simbol `&` (dibuang otomatis), jadi khusus nama file J&T dituliskan `JNT`, mis.
`label-pengiriman/<tanggal>/<sesi>/JNT_SATUAN/PICK-000155301_JNT-1QTY-REGULER-BLOK-A1-3_...pdf`.

Label PDF bagian "1 Qty Reguler" disimpan di subfolder `JNT_SATUAN`/`SPX_SATUAN` folder sesi,
bagian "Kombinasi Reguler" di `JNT_KOMBINASI`/`SPX_KOMBINASI` (lihat `SUBFOLDER_SATUAN`/
`SUBFOLDER_KOMBINASI` & `_gabung_kurir()` di `src/proses_label.py`), sehingga label J&T dan SPX
tidak bercampur.

Tiap TIPE `bat\proses-harian.bat` (TIPE 1-4) menjalankan seluruh langkahnya secara berurut dalam
satu kali klik + satu konfirmasi Y/N — urutan lengkap tiap TIPE ada di
[docs/jadwal-proses.md](docs/jadwal-proses.md). Daftar langkah/flag tiap TIPE ditulis **hanya** di
`src/alur.py` (`.bat` cuma peluncur); setelah mengubahnya jalankan `tests\test_alur.py`.

### Rekap PICKLIST.xlsx (per sesi)

Tiap picklist yang dibuat langsung ditulis ke **`PICKLIST.xlsx` di folder sesi label**
(`label-pengiriman/YYYY-MM-DD/N/PICKLIST.xlsx`), dibuat dari template
`data/template/picklist-form-kosong.xlsx` (sheet "HARI IN - FORM KOSONG" milik tim, rumus & format
sama persis). Tim tinggal verifikasi lalu copy-paste baris-barisnya ke file master — program
tidak pernah membuka file master (dulu salinan ±51 ribu baris yang makan ±2 menit per proses).
Tidak ada lagi langkah/flag `--tulis-excel`. Penulisan ±60 ms per picklist.

- Sel **MINUS** (kolom O) otomatis **kuning** kalau Total Pesanan - Resi Keluar > 0; baris
  picklist GAGAL/TERHENTI kuning seluruhnya.
- Baris kuning **PICKLIST CANCEL** hanya untuk nomor yang terlompat **selama proses berjalan**.
  Nomor yang sudah terlompat sebelum proses dimulai (mis. terakhir 21, sekarang 100) cuma
  diperingatkan di layar — bisa dibuat orang lain di PC lain.
- Kalau `PICKLIST.xlsx` sesi itu sedang dibuka di Excel, isinya ditahan di memori dan ikut
  tersimpan di picklist berikutnya; kalau sampai akhir proses tetap gagal, muncul peringatan di
  rekap TIPE. Tutup file itu di Excel supaya langsung tertulis. File rusak dipindah ke
  `PICKLIST_rusak_*.xlsx` dan dibuat baru.
- Template dibuat ulang (hanya kalau format form di master berubah) lewat
  `python src/buat_template_picklist.py` dengan `PICKLIST.xlsx` salinan master di root.

## 4. Picklist SPX Resi Pagi (`--shopee-pagi`)

**Dijalankan MANUAL 1x sehari** (mis. jam 13:00) — **bukan** bagian alur otomatis
`--label --jalankan`, dan **tidak** perlu download/hitung Excel. Semua pesanan Siap Proses
channel **Shopee** saja (`channel_id=64`, tanpa filter kurir) yang jam pesannya (WIB)
**maksimal jam 12:00 siang hari ini**, dipecah per **BLOK** rak gudang (A/B/C/D/LAINNYA) —
pola yang sama dengan picklist sisa reguler/urgent GTL-SiCepat — masing-masing dipecah lagi kalau > 200 pesanan, diproses
SAMPAI label PDF juga.

```bash
bat\jalankan.bat --shopee-pagi               # mode uji
bat\jalankan.bat --shopee-pagi --jalankan    # sungguhan
```

`bat\proses-harian.bat` TIPE 2, langkah "SPX <= 12.00 (SPX RESI PAGI)" = `bat\jalankan.bat --shopee-pagi
--jalankan` (dijalankan cukup 1x sehari, jangan diulang di TIPE 3). `bat\proses-harian-uji.bat` = versi mode
uji (tanpa `--jalankan`). Nama file & kolom SKU di riwayat:
`SHOPEE-PAGI-BLOK-A`/`BLOK-B`/`BLOK-C`/`BLOK-D`/`LAINNYA`, mis.
`label-pengiriman/PICK-000155400_SHOPEE-PAGI-BLOK-A_...pdf`.

## 5. Picklist J&T Resi Siang (`--jnt-siang`)

**Dijalankan MANUAL 1x sehari** (mis. jam 15:00) — **bukan** bagian alur otomatis
`--label --jalankan`, dan **tidak** perlu download/hitung Excel. Semua pesanan Siap Proses
channel **TikTok Shop** (`channel_id=131076`), kurir **J&T saja**, yang jam pesannya (WIB)
**maksimal jam 15:00 hari ini**, dipecah per **BLOK** rak gudang (A/B/C/D/LAINNYA, sama pola
dengan SPX Resi Pagi di atas), masing-masing dipecah lagi kalau > 200 pesanan, diproses
SAMPAI label PDF juga. Aturan bisnis J&T: pesanan TikTok Shop wajib keluar hari itu lewat J&T
paling lambat jam 15.00 (sejajar dengan aturan SPX Resi Pagi di atas, beda kurir dan beda jam
cutoff — lihat [docs/jadwal-proses.md](docs/jadwal-proses.md)).

```bash
bat\jalankan.bat --jnt-siang               # mode uji
bat\jalankan.bat --jnt-siang --jalankan    # sungguhan
```

`bat\proses-harian.bat` TIPE 4, langkah "J&T <= 15.00 (J&T RESI SIANG)" =
`bat\jalankan.bat --jnt-siang --jalankan` (dijalankan cukup 1x sehari, jangan diulang di siklus
setelahnya). `bat\proses-harian-uji.bat` = versi mode uji (tanpa `--jalankan`). Nama file & kolom
SKU di riwayat: `JNT-SIANG-BLOK-A`/`BLOK-B`/`BLOK-C`/`BLOK-D`/`LAINNYA`, mis.
`label-pengiriman/PICK-000155500_JNT-SIANG-BLOK-A_...pdf`.

## 7. Mode event (`--event`, `--spx-standard`, `bat\proses-event.bat`)

Dipakai seharian di hari event (10.10 / 11.11 / 12.12 dst) menggantikan `bat\proses-harian.bat`;
jadwal & urutan langkah lengkap: [docs/jadwal-proses.md](docs/jadwal-proses.md) bagian
"bat\proses-event.bat — mode event". Ringkasnya:

| Kurir | Alur |
|---|---|
| J&T | spesial, 1 qty, kombinasi (`--event --kurir jnt`) |
| SPX Hemat | spesial, 1 qty, kombinasi (`--event --kurir spx-hemat`) |
| SPX Standard | spesial per SKU (`--spx-standard --spesial-saja`, folder `SPX-STANDARD-SPESIAL`), lalu sisanya per blok A/B/C/D/LAINNYA (`--spx-standard`) |

```bash
bat\jalankan.bat --label --event --kurir jnt --tanpa-reguler --jalankan        # spesial J&T
bat\jalankan.bat --reguler --event --kurir spx-hemat --bagian 1qty --jalankan  # satuan SPX Hemat
bat\jalankan.bat --spx-standard                                                # mode uji SPX Standard
```

- **Pesanan kemarin** (hanya EVENT - TIPE 1, langkah "J&T/SPX ... Kemarin"): `--event --kurir jnt-kemarin|spx-kemarin`
  mengambil pesanan sebelum hari ini 00.00, kurir digabung (J&T termasuk NDD; SPX semua kecuali Instant),
  folder `JNTKEMARIN_*` / `SPXKEMARIN_*`, cetak lewat paket `kemarin`.
- **`--event`** (hanya bersama `--label`/`--reguler` dan `--kurir jnt|spx-hemat|spx-hemat-pagi`):
  penentuan SKU spesial dihitung hanya dari kurir itu (minimal 3 resi per kurir). `--kurir
  spx-hemat`/`spx-hemat-pagi` tanpa `--event` ditolak. Tanpa `--event` semua perilaku harian
  tidak berubah.
- **Shopee Pagi mode event** (pesanan jam pesan s.d. 12:00, folder hasil **terpisah**):
  `--kurir spx-hemat-pagi` (folder `SPXHEMATPAGI_SPESIAL/SATUAN/KOMBINASI`, batas jam 12:00
  otomatis) dan `--spx-standard --pagi` (folder `SPX_PAGI`).
- **Cetak bulk**: tiap folder event punya jenis `print_spesial.py --jenis` dan `.bat` sendiri
  (lihat tabel di [docs/cetak-bulk-label.md](docs/cetak-bulk-label.md)); jenis harian gabungan
  tidak ikut mencetak label event.
- Pembeda kurir memakai filter `couriers[]` Jubelio `spx hemat` / `spx standard` (selengkap itu —
  `hemat` saja ikut menangkap `J&T Express Hemat`).

## 6. Recheck stok (`--recheck-stok`)

**Alur berdiri sendiri, dijalankan PALING PERTAMA di tiap TIPE `bat\proses-harian.bat`** (sebelum
picklist sampel) — cek ulang stok untuk SEMUA pesanan yang berstatus stok kosong
(`EMPTY_STOCK`, biasanya bekas picklist sebelumnya yang gagal karena stok tidak ada
sekaligus, bukan per-pesanan/per-SKU). Pesanan yang stoknya sudah tersedia lagi otomatis
kembali diproses normal, sehingga ikut terhitung di langkah-langkah berikutnya TIPE yang sama
(sampel/urgent/spesial/reguler). Kalau tidak ada pesanan stok kosong saat itu, langkah ini
otomatis dilewati tanpa memanggil Jubelio lagi — tidak membuat picklist/label apa pun, cuma
memicu Jubelio mengecek ulang stok.

```bash
bat\jalankan.bat --recheck-stok                 # mode uji: tampilkan daftar pesanan stok kosong
bat\jalankan.bat --recheck-stok --jalankan      # sungguhan
```

Dijalankan sebagai langkah PERTAMA di setiap TIPE `bat\proses-harian.bat` (TIPE 1-4), sebelum
picklist sampel. `bat\proses-harian-uji.bat` = versi mode uji (tanpa `--jalankan`).

Alur (berdasarkan rekaman sniff, lihat `jubelio.ambil_stok_kosong()`/`jubelio.recheck_stok()`):

1. `GET wms/sales/v2/orders/empty-stock/` — daftar pesanan berstatus stok kosong saat ini.
2. `GET wms/sales/orders/recheck-stock/` — picu Jubelio mengecek ulang stok SEMUA pesanan di
   atas sekaligus (tombol "Recheck Stok" di web, GET tanpa body/parameter).
3. Daftar diambil ulang untuk tahu berapa pesanan yang kembali normal vs masih stok kosong.

## Cetak bulk label (`cetak-label-*.bat`, `src/print_spesial.py`)

Panduan lengkap (termasuk download & setup SumatraPDF): [docs/cetak-bulk-label.md](docs/cetak-bulk-label.md).

Mencetak ulang label pengiriman yang sudah ada secara **bulk dan berurut** (nomor
PICK terkecil/paling dulu dibuat, duluan dicetak), tanpa perlu buka file PDF
satu-satu secara manual. Program ini **tidak** membuat picklist/label baru — cuma
mencetak ulang PDF yang sudah ada. Pintasan harian untuk 4 jenis utama, sisanya lewat menu `bat\cetak-label.bat`:

```bash
bat\cetak-label.bat              # MENU: semua jenis & paket (EVENT, per kurir, Shopee Pagi, ...)
bat\cetak-label-spesial.bat      # subfolder SPESIAL/JNT_SPESIAL/SPX_SPESIAL (Alur 1)
bat\cetak-label-gtl-sicepat.bat  # file GTL-SiCepat di subfolder URGENT (Alur 2)
bat\cetak-label-satuan.bat       # subfolder SATUAN/JNT_SATUAN/SPX_SATUAN (Alur 3, 1qty)
bat\cetak-label-kombinasi.bat    # subfolder KOMBINASI/JNT_KOMBINASI/SPX_KOMBINASI (Alur 3, kombinasi)
```

Urutan kerja (sama untuk keempat jenis): cari folder sesi `label-pengiriman/YYYY-MM-DD/N`
yang **terbaru** secara otomatis → cari file PDF di subfolder jenis itu (untuk
`spesial`, hanya yang namanya mengandung `_SPESIAL_`; untuk jenis lain, semua PDF di
subfolder itu, karena nama filenya variatif dan subfoldernya sudah eksklusif per
jenis) → tampilkan daftar printer yang terhubung ke komputer → pilih nomor printer →
konfirmasi (Y/N) → cetak satu per satu secara berurut.

Pilihan (berlaku sama untuk keempat `.bat`, contoh pakai `bat\cetak-label-gtl-sicepat.bat`):

- `bat\cetak-label-gtl-sicepat.bat --folder "label-pengiriman\2026-10-01\3"` — pakai folder
  sesi tertentu, bukan yang terbaru.
- `bat\cetak-label-gtl-sicepat.bat --semua-sesi [--hari N]` — cetak dari **semua** sesi N hari
  terakhir (default 2: kemarin + hari ini), terlama dulu, bukan hanya yang terbaru. Untuk sesi
  malam yang menumpuk sampai pagi; label yang sudah tercetak dilewati (aman diulang). Dari menu
  `bat\cetak-label.bat` ditanya otomatis. Detail: bagian 3.3 di
  [docs/cetak-bulk-label.md](docs/cetak-bulk-label.md).
- `bat\cetak-label-gtl-sicepat.bat --file "2026-10-07\1\SPESIAL\PICK-000157494_SPESIAL_TRC1_2026-10-07_073930.pdf" --file ...`
  (atau `--file-dari pilihan.txt`, satu path per baris) — cetak file PDF **tertentu** saja, urutan
  cetak = urutan pilihan. Path boleh absolut atau relatif terhadap `label-pengiriman`; file harus
  ada, `.pdf`, dan di dalam `label-pengiriman` (kalau tidak: error, tidak ada yang dicetak). Yang
  sudah tercatat tercetak dilewati (`--cetak-ulang-semua` untuk memaksa). Tidak bisa digabung
  `--jenis`/`--paket`/`--folder`/`--semua-sesi`/`--ulang`.
- **UI desktop (prototype)**: `.venv\Scripts\python src\server_ui.py --buka` membuka
  `data/prototype-desktop/index.html` di `http://127.0.0.1:48765/` (hanya komputer ini). Menu **Cetak**-nya
  memilih tanggal (hari ini, kemarin, 2 hari lalu) → sesi → jenis → file PDF dari `label-pengiriman`
  sungguhan, lalu mencetak pilihan lewat `print_spesial.py --file-dari ... --printer ...` (aturan
  cetak, dedupe `sudah_dicetak.txt`, dan pantau printer sama dengan CLI). Hanya jenis spesial/satuan/
  kombinasi/gtl-sicepat yang tampil; jenis lain tetap lewat `bat\cetak-label.bat`. Kalau `index.html`
  dibuka langsung sebagai file, tampil data contoh.
  Menu **Harian** di UI yang sama menjalankan langkah **SUNGGUHAN** (mengubah data di Jubelio): pilih
  preset TIPE 1-4/Malam atau centang langkah sendiri, konfirmasi, lalu tiap langkah dijalankan sebagai
  `main.py <flag> --jalankan` berurutan (definisi langkah sama dengan `bat\proses-harian.bat`/`bat\proses-malam.bat` — keduanya
  memakai `src/alur.py`, termasuk sesi label sekali per hari, `--lewati-malam` hanya TIPE 1, rekap waktu di akhir). Ada log langsung, tombol
  Hentikan, peringatan kalau di luar jam TIPE, dan panel peringatan hari ini (picklist terlompat/tanpa
  resi/gagal). `.bat` tetap bisa dipakai seperti biasa.
  **Tombol buka app**: klik dua kali `proses-pesanan.bat` (menjalankan `server_ui.py --buka --menu harian`,
  browser langsung di menu Harian). Jendela hitamnya harus tetap terbuka selama app dipakai — menutupnya
  menghentikan app (proses menu Harian yang sedang berjalan ikut terhenti). Klik lagi saat app sudah
  berjalan = hanya membuka tampilannya. `--menu cetak` membuka menu Cetak lebih dulu.
  **Cetak ke 2 printer bersamaan**: di menu Cetak, pilih file + printer pertama, Cetak, lalu
  *Sembunyikan* jendela progres (cetak jalan terus); pilih file lain + printer BERBEDA, Cetak lagi.
  Satu chip per printer di bilah bawah menunjukkan progres (klik untuk catatannya). Printer yang
  sama tidak bisa dipakai dua job sekaligus (tombol Cetak nonaktif), dan file yang sedang dicetak
  satu printer tidak bisa dikirim ke printer lain.
- `bat\cetak-label-gtl-sicepat.bat --printer "NAMA PRINTER"` — nama printer persis seperti di Windows;
  melewati tanya pilih printer (dipakai UI desktop).
- `bat\cetak-label-gtl-sicepat.bat --tanpa-konfirmasi` — lewati tanya Y/N sebelum mulai cetak
  (tetap tanya pilih printer).
- `bat\cetak-label-gtl-sicepat.bat --ulang "logs\gagal_cetak_2026-10-01_153000.txt"` — cetak
  ULANG hanya file dari daftar gagal sebelumnya (lihat bagian "Kertas habis" &
  "Kalau ada yang gagal" di [docs/cetak-bulk-label.md](docs/cetak-bulk-label.md)),
  tanpa mencari ulang folder sesi.

**Kertas habis / printer bermasalah di tengah cetak**: program memantau antrian cetak
Windows (PrintManagement) setelah tiap file dikirim. Kalau job itu ditandai bermasalah
(kertas habis, offline, dll), program **berhenti di file itu** dan menampilkan pesan untuk
memperbaikinya (isi ulang kertas, dst) lalu tekan ENTER untuk **melanjutkan dari file yang
sama** — tidak ada file yang terlewat diam-diam, dan file sebelumnya tidak dicetak ulang.
Bisa juga ketik `lewati` untuk melewati 1 file itu saja (dicatat sebagai gagal). Catatan:
deteksi ini bergantung pada driver printer melapor ke Windows — kalau printer tidak
mendukungnya, program tetap jalan tanpa pemantauan otomatis (ada peringatan di log/layar).

**Log jelas tiap file**: setiap file yang diproses (berhasil, gagal, atau dilewati)
dicatat ke `logs/cetak_YYYY-MM.log` (format sama seperti `logs/run_YYYY-MM.log` di
`main.py`, dibagi bersama keempat jenis) sekaligus ditampilkan di layar.

## Jadwal otomatis (Windows Task Scheduler)

*Create Basic Task* → pilih jadwal → *Start a program*:

- Program: `C:\proses-pesanan-otomatis\jalankan.bat`
- Start in: `C:\proses-pesanan-otomatis`
