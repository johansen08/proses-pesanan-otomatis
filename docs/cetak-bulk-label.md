# Cetak Bulk Label (SumatraPDF)

Panduan lengkap fitur **cetak bulk label**: cara install SumatraPDF (syarat wajib fitur ini)
dan cara pakai fiturnya sehari-hari. Semua `.bat` cetak menjalankan `src/print_spesial.py`:

- **`bat\cetak-label.bat`** — **MENU** (HARIAN / EVENT / PER KURIR / satu jenis); pilih jenis atau
  paket, lalu printer dipilih **sekali** untuk semua yang dicetak. Ini yang dipakai untuk hari
  event dan untuk semua jenis selain empat pintasan di bawah.
- **Pintasan harian** `bat\cetak-label-spesial.bat` / `bat\cetak-label-gtl-sicepat.bat` /
  `bat\cetak-label-satuan.bat` / `bat\cetak-label-kombinasi.bat` — klik 2x langsung mencetak 1 jenis
  (`--jenis <jenis>`), tanpa menu.

## 1. Apa fitur ini

Mencetak ulang semua label pengiriman yang sudah ada di subfolder tertentu folder
sesi `label-pengiriman/<tanggal>/<sesi>/`, secara **bulk dan berurut** (nomor PICK
terkecil/paling dulu dibuat, duluan dicetak), langsung ke printer pilihan, tanpa
perlu buka file PDF satu-satu secara manual. Ada 29 jenis; 4 jenis harian punya pintasan
`.bat` sendiri, semuanya (termasuk sisanya) bisa dipilih lewat menu `bat\cetak-label.bat`
(kolom `.bat` di tabel di bawah = pintasan, atau "menu" bila hanya lewat menu):

| Jenis (`--jenis`) | `.bat` | Subfolder dicari | Dibuat alur |
|---|---|---|---|
| `spesial` | `bat\cetak-label-spesial.bat` | `SPESIAL`, `JNT_SPESIAL`, `SPX_SPESIAL` — hanya file bertanda `_SPESIAL_` | `--label --kurir jnt/spx` (Alur 1, SKU spesial); J&T dicetak dulu, lalu SPX |
| `gtl-sicepat` | `bat\cetak-label-gtl-sicepat.bat` | `URGENT` (tanpa varian kurir) — hanya file `GTL-SICEPAT-*` | `--urgent --channel gtl-sicepat` (Alur 2) |
| `satuan` | `bat\cetak-label-satuan.bat` | `SATUAN`, `JNT_SATUAN`, `SPX_SATUAN` — semua PDF | `--reguler --bagian 1qty` (Alur 3); J&T dulu, lalu SPX |
| `spesial-jnt` / `spesial-spx` | menu: PER KURIR | `JNT_SPESIAL` / `SPX_SPESIAL` saja | `--label --kurir jnt/spx` |
| `satuan-jnt` / `satuan-spx` | menu: PER KURIR | `JNT_SATUAN` / `SPX_SATUAN` saja | `--reguler --bagian 1qty --kurir jnt/spx` |
| `kombinasi-jnt` / `kombinasi-spx` | menu: PER KURIR | `JNT_KOMBINASI` / `SPX_KOMBINASI` saja | `--reguler --bagian kombinasi --kurir jnt/spx` |
| `spx-pagi` | menu: HARIAN | `SPX_PAGI` (Shopee Pagi, `SHOPEE-PAGI-BLOK-*`) — sesi lama (sebelum 2026-10-07) masih di root folder sesi, tidak ikut | `--shopee-pagi` |
| `satuan-spx-pagi` | menu: HARIAN | `SPXPAGI_SATUAN` — semua PDF | `--shopee-pagi --satuan-saja` |
| `jnt-siang` | menu: HARIAN | `JNT_SIANG` (`JNT-SIANG-BLOK-*`) — sesi lama tidak ikut | `--jnt-siang` |
| `jnt-siang-spesial` | menu: HARIAN | `JNT-SIANG-SPESIAL` — semua PDF | `--jnt-siang --spesial-saja` |
| `satuan-jnt-siang` | menu: HARIAN | `JNTSIANG_SATUAN` — semua PDF | `--jnt-siang --satuan-saja` |
| `gtl-spesial` | menu: HARIAN | `GTL_SICEPAT_SPESIAL` — semua PDF | `--urgent --channel gtl-sicepat-spesial` |
| `spx-pagi-spesial` | menu: HARIAN | `SPX-PAGI-SPESIAL` — semua PDF | `--shopee-pagi --spesial-saja` |
| `spesial-satuan` / `sisa-satuan` | menu: HARIAN (paket `pilah-satuan`) | `SPESIAL-SATUAN-<sesi>-<kurir>` / `SISA-SATUAN-<sesi>-<kurir>` di folder **tanggal** | `src/pilah_satuan.py` |
| `spx-instant` | menu: HARIAN & EVENT (pilihan terakhir; UI: "SPX Instant") | `SPX_INSTANT` — semua PDF | `--urgent --channel spx-instant` |
| `lazada` | menu: SATU JENIS (& UI desktop: "Urgent Lazada · skala 68%") | `URGENT` — hanya file `PICK-..._LAZADA_...`, dicetak **skala 68%** | `--urgent` (Alur 2, Lazada) |
| `kombinasi` | `bat\cetak-label-kombinasi.bat` | `KOMBINASI`, `JNT_KOMBINASI`, `SPX_KOMBINASI` — semua PDF | `--reguler --bagian kombinasi` (Alur 3); J&T dulu, lalu SPX |

**Mode event** (`bat\proses-event.bat`, hari 10.10 / 11.11 / 12.12 dst — lihat
[jadwal-proses.md](jadwal-proses.md)) punya jenis sendiri; jenis gabungan di atas (`spesial`,
`satuan`, `kombinasi`) **tidak** ikut mencetak folder event. J&T mode event memakai jenis
`*-jnt` yang sudah ada (foldernya sama dengan harian).

| Jenis (`--jenis`) | `.bat` | Subfolder dicari | Dibuat alur |
|---|---|---|---|
| `spesial-jnt-ndd` / `satuan-jnt-ndd` / `kombinasi-jnt-ndd` | menu: EVENT | `JNTNDD_SPESIAL` / `JNTNDD_SATUAN` / `JNTNDD_KOMBINASI` | `--event --kurir jnt-ndd` (J&T NEXT-DAY DELIVERY) |
| `spesial-spx-hemat` / `satuan-spx-hemat` / `kombinasi-spx-hemat` | menu: EVENT | `SPXHEMAT_SPESIAL` / `SPXHEMAT_SATUAN` / `SPXHEMAT_KOMBINASI` | `--event --kurir spx-hemat` |
| `spesial-spx-hemat-pagi` / `satuan-spx-hemat-pagi` / `kombinasi-spx-hemat-pagi` | menu: EVENT | `SPXHEMATPAGI_SPESIAL` / `SPXHEMATPAGI_SATUAN` / `SPXHEMATPAGI_KOMBINASI` | `--event --kurir spx-hemat-pagi` (Shopee Pagi, s.d. 12:00) |
| `spx-standard` | menu: EVENT | `SPX_STANDARD` (`SPX-STANDARD-BLOK-*`) — semua PDF per blok, **tanpa** spesial | `--spx-standard` |
| `spx-standard-spesial` | menu: HARIAN & EVENT | `SPX-STANDARD-SPESIAL` (`SPX-STANDARD-SPESIAL-<SKU>` seharian + `SHOPEE-PAGI-SPX-STANDARD-SPESIAL-<SKU>` pagi), **selalu dicetak terpisah** dari `spx-standard`/`spx-pagi-spesial`; sesi lama yang menaruhnya di `SPX_STANDARD`/`SPX-PAGI-SPESIAL` dikenali lewat nama file | `--spx-standard [--pagi] --spesial-saja` |
| `spx-pagi` (sudah ada) | menu: EVENT | `SPX_PAGI` — di mode event juga berisi `SHOPEE-PAGI-SPX-STANDARD-BLOK-*` | `--spx-standard --pagi` |

`tests/test_print_spesial.py` menjaga agar setiap jenis & paket terjangkau dari menu, daftar `.bat`
cetak tidak menumpuk lagi (hanya menu + 4 pintasan harian), dan agar nama folder yang ditulis
`proses_label.py` selalu sama dengan yang dicari `print_spesial.py`.

Untuk jenis `satuan`/`kombinasi`, nama file labelnya variatif (mis. `1QTY-REGULER-BLOK-A`,
`KOMBINASI-REGULER-BLOK-B`) dan TIDAK punya tag unik seperti `_SPESIAL_` — karena
subfolder-nya sendiri sudah eksklusif per jenis (dibuat `proses_label.py` khusus alur itu),
**semua PDF** di subfolder itu ikut dicetak, tanpa filter nama tambahan.
Label satuan sejak 2026-12-12 dipecah per lorong (`1QTY-REGULER-BLOK-A1-12`); urutan cetak/hasil pilah:
induk dulu (`BLOK-A`, `BLOK-A1`), lalu lorong menurut angka (`A1-2` sebelum `A1-10`), lalu blok berikutnya.
Jenis khusus yang disaring nama: `gtl-sicepat`, `lazada`, `spx-standard-spesial` (dan `spx-standard`/`spx-pagi-spesial`
justru membuang file SPX Standard spesial).

Jenis `gtl-sicepat` (dulu `urgent`) memakai subfolder `URGENT` yang dipakai bersama label
**Lazada** & JNE-LEX, jadi ada saringan nama: hanya `PICK-..._GTL-SICEPAT-...` (BLOK-A/B/C/D/LAINNYA)
yang dicetak. Pengecekan "nomor PICK terlompat" tetap dihitung dari SEMUA PDF di `URGENT`
(termasuk Lazada), supaya picklist Lazada di antara nomor GTL-SiCepat tidak salah dianggap hilang.

**Label Lazada dicetak skala 68%** (jenis `lazada`, atau pilih file di UI desktop kelompok
"Urgent Lazada · skala 68%"). PDF Lazada berukuran A5 (148x210 mm, template "Label Pengiriman
Lazada", lihat `docs/analisa-alur-cetak-label.md` bagian 6), padahal kertas label 100x150 mm.
SumatraPDF tidak punya opsi skala persen, jadi `cetak()` di `print_spesial.py` membuat SALINAN
sementara (`buat_salinan_skala()`, pakai `pypdf`): tiap halaman yang lebih besar dari 100x150 mm
diperkecil 68% (sama dengan cetak manual tim) dan ditaruh di tengah halaman 100x150 mm, lalu
dikirim dengan `-print-settings noscale` (SumatraPDF tidak mengecilkannya lagi). Berlaku untuk
SEMUA jalur cetak file `PICK-..._LAZADA_...` (menu, `--file` dari UI, `--ulang`, lanjut cetak
terputus — jumlah halaman salinan sama, jadi nomor halaman tetap berlaku). File aslinya tidak
diubah dan yang dicatat di `logs/sudah_dicetak.txt` tetap path asli; salinan dihapus setelah
cetak. Label Lazada lama yang sudah 100x150 mm (sebelum `isFromLz`, s.d. 2026-10-07) dicetak
apa adanya.

**Program ini TIDAK membuat picklist/label baru.** Fungsinya cuma mencetak ulang
PDF label yang sudah ada. Picklist & label itu sendiri dibuat lewat alur
`--label`/`--urgent`/`--reguler` (lihat README bagian 1-3).

## 2. Download & setup SumatraPDF (sekali saja per PC)

Fitur ini **wajib** menggunakan [SumatraPDF](https://www.sumatrapdfreader.org/) —
pembaca PDF gratis & ringan yang dipakai di sini untuk mencetak PDF langsung dari
command line (`-print-to -silent`) tanpa jendela PDF reader terbuka satu per satu
untuk tiap label. Setup ini berlaku untuk KEEMPAT jenis (`spesial`/`gtl-sicepat`/
`satuan`/`kombinasi`) — sekali install, dipakai semua `.bat` cetak bulk.

### 2.1 Download & install

1. Buka https://www.sumatrapdfreader.org/download-free-pdf-viewer
2. Pilih installer **64-bit** (sesuai Windows 64-bit yang umum dipakai), bukan versi
   "portable" — supaya terpasang di lokasi standar dan mudah ditemukan otomatis oleh
   `print_spesial.py`.
3. Jalankan installer, ikuti langkah instalasi default (Next → Install → Finish).
   Tidak perlu set SumatraPDF sebagai pembaca PDF default di Windows — fitur ini
   hanya memanggil `SumatraPDF.exe` langsung, tidak lewat asosiasi file.

Lokasi hasil install biasanya salah satu dari:

```
C:\Program Files\SumatraPDF\SumatraPDF.exe
C:\Program Files (x86)\SumatraPDF\SumatraPDF.exe
%LOCALAPPDATA%\SumatraPDF\SumatraPDF.exe
```

### 2.2 Verifikasi terdeteksi otomatis

`print_spesial.py` mencari `SumatraPDF.exe` otomatis, berurutan:

1. Environment variable `SUMATRA_PDF_PATH` (kalau diset).
2. PATH sistem (`SumatraPDF.exe`/`SumatraPDF`).
3. Tiga lokasi install umum di atas.

Kalau install lewat installer default, biasanya langsung ketemu tanpa setting
tambahan. Cek dengan menjalankan salah satu `.bat` cetak bulk (mis.
`bat\cetak-label-spesial.bat`) — kalau SumatraPDF **tidak** ditemukan, program berhenti
dengan pesan:

```
SumatraPDF.exe tidak ditemukan. Install dari https://www.sumatrapdfreader.org/
atau set environment variable SUMATRA_PDF_PATH ke lokasi SumatraPDF.exe.
```

### 2.3 Kalau terinstall di lokasi tidak standar

Set environment variable `SUMATRA_PDF_PATH` ke path lengkap `SumatraPDF.exe`.
Lewat PowerShell (permanen, berlaku untuk user Windows saat ini):

```powershell
[Environment]::SetEnvironmentVariable("SUMATRA_PDF_PATH", "D:\Apps\SumatraPDF\SumatraPDF.exe", "User")
```

Buka terminal/PC baru (atau klik 2x ulang `.bat` cetak bulk setelah restart) supaya
environment variable baru terbaca.

## 3. Cara pakai

### 3.1 Lewat menu (disarankan, wajib untuk hari event)

```bash
bat\cetak-label.bat
```

```
1. HARIAN                   -> J&T (SPESIAL/SATUAN/KOMBINASI) / SPX (SPESIAL/SATUAN/KOMBINASI) / GTL & SICEPAT / SHOPEE PAGI / J&T RESI SIANG / hasil pilah satuan
2. EVENT                    -> SEMUA EVENT / J&T / J&T NDD / SPX Hemat Pagi / SPX Hemat / SPX Standard / Urgent + J&T Resi Siang
3. PER KURIR                -> Semua J&T / Semua SPX
4. SATU JENIS               -> semua 29 jenis, satu per satu
0. Keluar
```

Pilih grup, lalu pilihan (0 = kembali). Pilihan berupa **paket** mencetak beberapa jenis
**berurutan dalam satu sesi** — printer dipilih **sekali** dan konfirmasi Y/N **sekali**:

| Paket (`--paket`) | Isi, berurutan |
|---|---|
| `event-semua` | J&T (spesial, satuan, kombinasi) → J&T NDD (3 jenis) → SPX Hemat Pagi (3 jenis) → SPX Hemat (3 jenis) → SPX Standard (`spx-standard-spesial`, `spx-pagi`, `spx-standard`) |
| `jnt` / `spx` | spesial → satuan → kombinasi kurir itu |
| `spx-hemat` / `spx-hemat-pagi` | spesial → satuan → kombinasi |
| `spx-standard` | `spx-standard-spesial` → `spx-pagi` → `spx-standard` (tiap jenis satu kelompok cetak, tidak tercampur) |
| `jnt-ndd` | spesial → satuan → kombinasi J&T NDD |
| `event-urgent-siang` | `gtl-spesial` → `gtl-sicepat` → `jnt-siang-spesial` → `satuan-jnt-siang` → `jnt-siang` |
| `pilah-satuan` | `spesial-satuan` → `sisa-satuan` |

Tiap jenis di dalam paket dicetak berurut nomor PICK-nya sendiri, lalu jenis berikutnya
menyusul — sengaja, supaya tumpukan fisik per kelompok tidak tercampur. Label yang sudah
tercatat tercetak (`logs/sudah_dicetak.txt`) dilewati, dan peringatan nomor PICK terlompat
dihitung gabungan semua jenis yang dipilih.

Tanpa menu (langsung), argumen diteruskan apa adanya:

```bash
bat\cetak-label.bat --paket event-semua
bat\cetak-label.bat --jenis spesial-jnt,satuan-jnt,kombinasi-jnt     # beberapa jenis dipisah koma
bat\cetak-label.bat --ulang "logs\gagal_cetak_2026-10-01_153000.txt"  # cetak ulang yang gagal
```

### 3.2 Pintasan harian (tanpa menu)

Klik 2x langsung mencetak satu jenis harian:

```bash
bat\cetak-label-spesial.bat
bat\cetak-label-gtl-sicepat.bat
bat\cetak-label-satuan.bat
bat\cetak-label-kombinasi.bat
```

Urutan kerja program (sama untuk semua jenis & paket):

1. Cari folder sesi `label-pengiriman/YYYY-MM-DD/N` **terbaru** secara otomatis
   (dibandingkan dari tanggal lalu nomor urut sesi di nama folder, bukan dari waktu
   modifikasi file).
2. Cari file PDF di subfolder jenis itu (lihat tabel bagian 1) di folder sesi itu.
3. Tampilkan daftar printer yang terhubung ke komputer (lewat `Get-Printer`
   PowerShell) — pilih nomor printer.
4. Konfirmasi (Y/N) sebelum mulai cetak.
5. Cetak satu per satu secara **berurut** (nomor PICK terkecil dulu).

### 3.3 Sesi menumpuk (mis. malam sampai pagi): `--semua-sesi`

Secara default program hanya mengambil **satu** folder sesi, yang terbaru **dan berisi PDF**
(folder sesi kosong dilewati). Kalau sesi malam
(mis. `2026-10-07/5`, `/6`) belum sempat dicetak lalu pagi ada sesi baru (`2026-10-08/1`), sesi
malam tidak ikut tercetak. Gunakan `--semua-sesi`:

```bash
bat\cetak-label.bat --paket jnt --semua-sesi            # sesi kemarin + hari ini
bat\cetak-label.bat --paket jnt --semua-sesi --hari 3   # 3 hari terakhir
```

Dari menu `bat\cetak-label.bat`, setelah memilih jenis/paket muncul pertanyaan **"Cetak dari sesi
mana?"**: `1` = sesi terbaru saja (default, Enter), `2` = semua sesi 2 hari terakhir. Pintasan
harian (`bat\cetak-label-spesial.bat` dst) tidak bertanya; tambahkan `--semua-sesi` di belakangnya.

- Urutan cetak: sesi **terlama → terbaru** (tanggal lalu nomor sesi sebagai angka), di dalam
  tiap sesi mengikuti urutan jenis. Printer dan konfirmasi Y/N tetap **sekali** untuk semuanya.
- Label yang sudah tercatat di `logs/sudah_dicetak.txt` dilewati, jadi aman dijalankan
  berulang tanpa cetak dobel.
- Peringatan nomor PICK terlompat dihitung **per sesi** (nomor PICK sesi malam dan pagi
  berbeda rentang), dan pesannya menyebut sesi yang bersangkutan.
- Tidak bisa digabung dengan `--folder` atau `--ulang`.
- `--hari N` = N hari terakhir termasuk hari ini (`1` = hari ini saja).

### Pilihan tambahan

Berlaku sama untuk keempat `.bat` (contoh pakai `bat\cetak-label-gtl-sicepat.bat`, ganti
nama `.bat`-nya sesuai jenis yang mau dicetak):

| Perintah | Kegunaan |
|---|---|
| `bat\cetak-label-gtl-sicepat.bat --folder "label-pengiriman\2026-10-01\3"` | Pakai folder sesi tertentu, bukan yang terbaru (mis. mau cetak ulang sesi sebelumnya) |
| `bat\cetak-label-gtl-sicepat.bat --semua-sesi [--hari N]` | Cetak dari **semua** sesi N hari terakhir (default 2), bukan hanya yang terbaru — lihat bagian 3.3 |
| `bat\cetak-label-gtl-sicepat.bat --tanpa-konfirmasi` | Lewati tanya Y/N sebelum mulai cetak (tetap tanya pilih printer) |
| `bat\cetak-label-gtl-sicepat.bat --ulang "logs\gagal_cetak_2026-10-01_153000.txt"` | Cetak ULANG hanya file dari daftar gagal sebelumnya (lihat bagian 4), tanpa mencari ulang folder sesi |

## 4. Kertas habis / printer bermasalah di tengah cetak

Program memantau antrian cetak Windows (`Get-PrintJob`, modul PrintManagement)
setelah tiap file dikirim. Kalau job itu ditandai bermasalah (status salah satu
dari `PaperOut`, `Error`, `UserIntervention`, `Offline`, `Blocked_DevQ`), program:

1. **Berhenti di file itu** (tidak lanjut ke file berikutnya dulu).
2. Menampilkan pesan di layar untuk memperbaiki masalahnya (isi ulang kertas,
   buka yang macet, dst).
3. Tekan **ENTER** untuk melanjutkan — mencetak ulang **dari file yang sama**,
   bukan lanjut ke file berikutnya, supaya tidak ada label yang terlewat diam-diam
   dan file sebelumnya tidak ikut tercetak dobel.
4. Atau ketik `lewati` + ENTER untuk melewati **1 file itu saja** (dicatat sebagai
   gagal, lihat bagian 5).

**Keterbatasan**: deteksi ini bergantung pada driver printer melaporkan status ke
Windows Print Spooler. Printer label/thermal tertentu yang mencetak langsung tanpa
melapor balik mungkin **tidak** melaporkan status ini sama sekali — kalau begitu
program tetap jalan tanpa pemantauan otomatis (ada peringatan di log/layar saat
mulai), dan daftar berhasil/gagal (bagian 5) jadi jaring pengaman untuk kasus itu.

## 5. Log & daftar gagal

- **Log tiap file**: setiap file yang diproses (berhasil, gagal, atau dilewati)
  dicatat ke `logs/cetak_YYYY-MM.log` (format sama seperti `logs/run_YYYY-MM.log`
  di `main.py`) sekaligus ditampilkan di layar — log ini DIBAGI bersama untuk
  keempat jenis (tidak dipisah per jenis).
- **Kalau ada yang gagal**: setelah semua file selesai diproses, daftar nama file
  yang gagal/dilewati disimpan ke `logs/gagal_cetak_<tanggal>_<jam>.txt` (satu path
  file per baris), dan program langsung menawarkan mencetak **ULANG hanya file yang
  gagal itu** (Y/N) — bisa langsung saat itu juga, atau belakangan lewat
  `--ulang "logs\gagal_cetak_....txt"` (lewat `.bat` jenis yang sama).
- Proses ulang (`--ulang` maupun tawaran langsung) bisa diulang berkali-kali kalau
  masih ada yang gagal lagi, sampai semua berhasil atau user memilih berhenti.

## 6. Troubleshooting

| Masalah | Penyebab umum | Solusi |
|---|---|---|
| `SumatraPDF.exe tidak ditemukan` | Belum install, atau terpasang di lokasi tidak standar | Install ulang (bagian 2.1) atau set `SUMATRA_PDF_PATH` (bagian 2.3) |
| `Tidak ada printer terhubung ke komputer ini` | Printer belum ditambahkan di Windows (Settings → Printers & scanners), atau driver belum terpasang | Pasang/hubungkan printer dulu di Windows sebelum menjalankan program |
| `Tidak ada folder sesi (YYYY-MM-DD/N)` | Belum ada label yang dibuat hari itu lewat alur terkait | Jalankan alur yang sesuai (`--label`/`--urgent`/`--reguler --jalankan`) dulu sampai label PDF terbentuk |
| `Tidak ada label <JENIS> di folder ini.` | Folder sesi ada, tapi tidak ada label jenis itu (mis. tidak ada pesanan urgent hari itu) | Normal, bukan error — cek jenis/folder sesi yang dimaksud sudah benar |
| Program tidak tahu kertas habis sampai dicek manual | Printer tidak melapor status ke Windows Print Spooler (lihat bagian 4) | Pantau fisik printer saat sesi cetak besar; andalkan daftar gagal (bagian 5) sebagai jaring pengaman |

## Label yang sudah tercetak & nomor PICK terlompat (revisi 2026-10-07)

- **Tidak tercetak dobel**: tiap label yang berhasil dicetak dicatat di `logs/sudah_dicetak.txt`
  (path absolut). Cetak berikutnya (folder sesi sama dipakai banyak TIPE) melewatinya dan
  hanya mencetak yang baru. Tambahkan `--cetak-ulang-semua` untuk mencetak ulang semuanya,
  atau hapus baris/file catatannya untuk mencetak ulang sebagian.
- **Nomor PICK terlompat** kini hanya menghitung nomor yang tidak ada di MANA PUN di folder
  sesi (semua subfolder/jenis/kurir). Nomor yang "bolong" karena milik J&T/SPX/jenis lain
  tidak lagi memicu peringatan palsu.
- **Shopee Pagi** (`--shopee-pagi`) kini hanya mengambil kurir **SPX** (`KURIR_FILTER_SHOPEE_PAGI`).
