# Jadwal Proses Pesanan Harian (Tim Resi)

Dokumentasi jadwal operasional tim resi: jam berapa proses apa dijalankan,
dipetakan ke menu/perintah program yang sebenarnya. Ini dokumentasi
**kebijakan/SOP tim**, bukan kode — perubahan jadwal cukup edit file ini,
tidak perlu ubah program.

**Revisi 2026-11-26/27 (pop up WAJIB CEK)**: setiap proses pesanan **selesai atau dihentikan** (menu konsol termasuk mode
uji, UI web Harian/Event, Download ulang, Pulih, dan perintah `--jalankan` manual) muncul pop up **"WAJIB CEK"**:
- **dua angka besar** = pesanan **belum diproses** (Siap Proses, Stok Kosong, Request Cancel, picklist belum selesai, gagal;
  rinciannya tertulis di tiap kotak) yang **batas kirimnya hari ini** dan yang **tanggal pesanannya kemarin**;
- **kotak terpisah** = pesanan **sudah diproses tapi belum terkirim** yang batasnya hari ini (pastikan diserahkan ke kurir),
  dan yang **belum punya nomor resi** (periksa segera).

Warna **merah berkedip + alarm** = ada pesanan mendesak belum diproses / belum beresi; **oranye** = ada yang harus dicek
atau dipastikan terkirim; **hijau** = tidak ada apa pun; angka **"?"** = data gagal diambil, cek manual di Jubelio. Kalau
tertulis "data mungkin kurang", cek manual juga. Angka hanya benar pada **jam yang tertulis** di pop up (pesanan yang masuk
sesudahnya belum terhitung). Tim resi wajib memeriksa angkanya lalu menekan **SUDAH SAYA CEK** (cukup sekali, di jendela PC
atau di web). Cek ulang kapan saja: `python src/wajib_cek.py`. Kalau jendela program ditutup paksa atau PC mati di tengah
proses, pop up tidak muncul: jalankan cek ulang itu.

**Revisi 2026-10-12 (menu konsol)**: isi tiap TIPE/MALAM (daftar langkah, flag, `--lewati-malam`, `--non-wajib*`) kini
HANYA ditulis di `src/alur.py` (`PRESET`); `bat\proses-harian.bat`, `proses-event.bat`, `proses-malam.bat` dan kembaran
`-uji`-nya hanya peluncur 1 baris ke `src/menu_konsol.py` (dulu daftar langkah disalin di tiap `.bat` + KATALOG UI).
Menu Harian di UI memakai definisi yang sama. Perubahan jadwal/urutan langkah = edit `alur.py` (+ preset JS di
`data/prototype-desktop/index.html`), lalu jalankan `tests/test_alur.py`. Tampilan menu, urutan, dan konfirmasi Y/N
tidak berubah; beda kecil: nama langkah di rekap waktu kini mengikuti nama di UI (mis. "SPX <= 12.00 (Resi Pagi)").

**Revisi 2026-12-30**: EVENT - TIPE 1 punya 6 langkah **pesanan kemarin**, tepat sesudah langkah Urgent dan SEBELUM
langkah hari ini: J&T Spesial Kemarin, J&T Satuan Kemarin, J&T Kombinasi Kemarin, lalu SPX Spesial / Satuan / Kombinasi
Kemarin (`--label`/`--reguler --event --kurir jnt-kemarin|spx-kemarin`).
- Pesanan yang diambil: jam pesan **sebelum hari ini 00.00 WIB** (kemarin dan yang lebih lama).
- Kurir **digabung** (beda dari langkah event lain): J&T termasuk NDD; SPX = Hemat + Standard + lainnya.
  SPX Instant tidak ikut (punya langkah sendiri).
- SKU spesial (minimal 3 pesanan) dihitung hanya dari pesanan lama itu.
- Folder `JNTKEMARIN_SPESIAL/SATUAN/KOMBINASI` dan `SPXKEMARIN_*`; cetak lewat paket `kemarin`
  (menu cetak grup EVENT, pilihan terakhir) atau jenis `*-jnt-kemarin` / `*-spx-kemarin`.

**Revisi 2026-10-12**: mode event memisahkan **J&T Express NEXT-DAY DELIVERY (NDD)** dari J&T Standard &
Hemat. `--event --kurir jnt` kini = J&T TANPA NDD; NDD punya alur sendiri `--event --kurir jnt-ndd` (spesial, 1 qty,
kombinasi; subfolder/label `JNTNDD_*`, jenis cetak `*-jnt-ndd`, paket `jnt-ndd`). Tiga langkah "J&T NDD ..." ditambahkan
tepat setelah J&T Kombinasi di semua pilihan menu event (TIPE 1-4 + MALAM), `KATALOG_EVENT` dan UI. Tanpa `--event`
(alur harian) J&T tetap menyertakan NDD. Hitungan SKU spesial juga terpisah (NDD punya ambang 3 resi sendiri).

**Revisi 2026-10-09**: menu `bat\proses-event.bat` jadi 5 pilihan (EVENT - TIPE 1-4 + MALAM, sama dengan menu
Event di UI desktop), menggantikan 2 pilihan lama (SESI BIASA / TEPAT JAM 13.00); J&T Resi Siang kini langkah
tetap TIPE 4. Lihat bagian "bat\proses-event.bat — mode event".

**Revisi 2026-12-07**: **J&T dan SPX wajib selalu dipisah** di SEMUA TIPE dan MALAM — selalu ada
J&T Spesial, J&T 1 qty reguler, J&T Kombinasi, SPX Spesial, SPX 1 qty reguler, SPX Kombinasi.
Langkah gabungan "SPX - J&T ..." dihapus, `--label`/`--reguler` wajib diberi `--kurir`, SKU spesial
dihitung per kurir, dan pilah satuan juga menghasilkan folder per kurir. Catatan revisi lama di bawah
yang menyebut "gabung J&T+SPX" tidak berlaku lagi.

**Revisi 2026-10-08**: tambah **mode event** (`bat\proses-event.bat`, hari 10.10 / 11.11 / 12.12 dst)
— J&T, SPX Hemat, dan SPX Standard dipisah sepanjang hari. `bat\proses-harian.bat` **tidak berubah**
sama sekali; lihat bagian "bat\proses-event.bat — mode event" di bawah.

**Revisi 2026-10-06**: tambah langkah **Recheck Stok** (`--recheck-stok`) sebagai langkah
PALING PERTAMA di tiap TIPE 1-4 (sebelum Sampel TikTok) — cek ulang stok SEMUA pesanan
berstatus stok kosong (`EMPTY_STOCK`, biasanya bekas picklist sebelumnya yang gagal karena
stok tidak ada) sekaligus, supaya pesanan yang stoknya sudah tersedia lagi ikut terhitung di
langkah-langkah berikutnya TIPE yang sama. Lihat bagian "Recheck stok" di bawah.

**Revisi 2026-10-01**: `bat\proses-harian.bat` memakai **4 TIPE** (menggantikan
penamaan "SESI PAGI/JAM 13.00/SESI SORE/JAM 15.00" sebelumnya yang kurang
jelas) — **TIPE 1**, **TIPE 2**, **TIPE 3**, **TIPE 4**, dijalankan **1 kali
klik + 1 konfirmasi Y/N** per tipe. (saat itu TIPE 1 & 4 masih menggabung J&T+SPX - sudah tidak berlaku sejak revisi 2026-12-07).
TIPE 2 (tepat jam
13.00) menghabiskan wajib keluar Shopee (SPX Resi Pagi, ≤ 12.00); TIPE 4
(tepat jam 15.00) menghabiskan wajib keluar TikTok Shop (J&T Resi Siang,
≤ 15.00). **TIPE 1 juga dipakai di sore hari, 16.00–17.00** — dulu
jendelanya terus sampai 07.00 keesokan harinya, kini dibatasi sampai 17.00;
setelah itu malam/dini hari memakai `bat\proses-malam.bat` (Urgent + J&T & SPX).

## Istilah tim → bat\proses-harian.bat / perintah program

| Istilah tim | Perintah (`bat\jalankan.bat ...`) |
|---|---|
| Recheck stok | `--recheck-stok --jalankan` |
| Sampel TikTok (nilai 0/kosong) | `--sampel --jalankan` |
| Urgent SPX Instant (semua TIPE & event, tidak di MALAM; SEBELUM langkah Shopee lain, lihat "SPX Instant") | `--urgent --channel spx-instant --jalankan` |
| Urgent Lazada | `--urgent --channel lazada --jalankan` |
| Spesial GTL & SiCepat | `--urgent --channel gtl-sicepat-spesial --jalankan` |
| Urgent GTL & SiCepat | `--urgent --channel gtl-sicepat --jalankan` |
| Urgent JNE & LEX | `--urgent --channel jne-lex --jalankan` (kurir di luar J&T/SPX/GTL/SiCepat: 1 picklist gabungan lintas channel, tanpa jam tunda) |
| Spesial SPX ≤ 12.00 (SKU >= 3 pesanan, folder `SPX-PAGI-SPESIAL`, hanya TIPE 2; sebelum langkah di bawah) | `--shopee-pagi --spesial-saja --jalankan` |
| Satuan SPX ≤ 12.00 (1 qty per blok rak, folder `SPXPAGI_SATUAN`, ikut pilah satuan; langkah 2 dari 3) | `--shopee-pagi --satuan-saja --jalankan` |
| SPX ≤ 12.00 (SPX Resi Pagi, habiskan wajib keluar Shopee; sisanya/kombinasi per blok) | `--shopee-pagi --jalankan` |
| Spesial J&T ≤ 15.00 (SKU >= 3 pesanan, folder `JNT-SIANG-SPESIAL`, TIPE 4; langkah 1 dari 3) | `--jnt-siang --spesial-saja --jalankan` |
| Satuan J&T ≤ 15.00 (1 qty per blok rak, folder `JNTSIANG_SATUAN`, ikut pilah satuan; langkah 2 dari 3) | `--jnt-siang --satuan-saja --jalankan` |
| J&T ≤ 15.00, channel TikTok Shop (J&T Resi Siang, sisanya per blok; langkah 3 dari 3) | `--jnt-siang --jalankan` |
| J&T spesial | `--label --kurir jnt --tanpa-reguler --jalankan` |
| J&T 1 SKU 1 qty reguler | `--reguler --bagian 1qty --kurir jnt --jalankan` |
| J&T kombinasi reguler | `--reguler --bagian kombinasi --kurir jnt --jalankan` |
| SPX spesial | `--label --kurir spx --tanpa-reguler --jalankan` |
| SPX 1 SKU 1 qty reguler | `--reguler --bagian 1qty --kurir spx --jalankan` |
| SPX kombinasi reguler | `--reguler --bagian kombinasi --kurir spx --jalankan` |

## bat\proses-harian.bat — 4 TIPE

> Isi tiap TIPE di bawah = `PRESET` di `src/alur.py`; `.bat` hanya meluncurkan `src\menu_konsol.py harian`.

```
1. JNT & SPX DIPISAH                    (07.00-12.00 / 16.00-17.00)
2. DIPISAH + SPX RESI <= 12.00          (TEPAT JAM 13.00)
3. DIPISAH, TANPA SPX RESI PAGI         (13.00-15.00)
4. DIPISAH + JNT RESI <= 15.00          (TEPAT JAM 15.00)
0. Keluar
```

Tiap pilihan menjalankan urutan langkah di bawah **berurut, 1 kali klik +
1 konfirmasi Y/N**. Recheck stok **selalu** dijalankan PALING PERTAMA di
tiap tipe (lihat pembahasan lebih lanjut di bawah), lalu picklist sampel
(TikTok Shop nilai 0/kosong) **selalu** dicek setelahnya (dilewati kalau
tidak ada pesanannya), lalu picklist urgent (Lazada, GTL/SiCepat, JNE/LEX) **selalu**
ikut setelahnya — tidak ada lagi cara memicunya sendirian lewat menu (masih
bisa manual lewat `bat\jalankan.bat --recheck-stok ...`/`bat\jalankan.bat --sampel
...`/`bat\jalankan.bat --urgent ...` kalau perlu).

### TIPE 1 — J&T & SPX dipisah (07.00-12.00, dan 16.00-17.00)

1. RECHECK STOK
2. SAMPEL TIKTOK (NILAI 0)
3. URGENT SPX INSTANT (FOLDER SPX_INSTANT)
4. URGENT LAZADA
5. SPESIAL GTL & SICEPAT (SKU >= 3 PESANAN, FOLDER GTL_SICEPAT_SPESIAL)
6. URGENT GTL & SICEPAT (PER BLOK)
7. URGENT JNE & LEX
8. J&T SPESIAL
9. J&T 1 QTY REGULER
10. J&T KOMBINASI
11. SPX SPESIAL
12. SPX 1 QTY REGULER
13. SPX KOMBINASI
14. UPLOAD FAKTUR & PESANAN KE IRESIS *(lihat "Upload faktur ke IRESIS" di bawah)*

Dipakai untuk siklus pagi **07.00-11.xx**, DAN dipakai lagi untuk siklus
sore **16.00-17.00** — begitu TIPE 4 selesai (jam 15.00-an), TIPE 1
menggantikannya sampai jam 17.00. Setelah 17.00 sampai TIPE 1 lagi besok
pagi jam 07.00 (malam/dini hari), pakai `bat\proses-malam.bat` (lihat di
bawah), bukan TIPE 1.

### TIPE 2 — dipisah + SPX Resi Pagi (TEPAT jam 13.00)

1. RECHECK STOK
2. SAMPEL TIKTOK (NILAI 0)
3. URGENT SPX INSTANT (FOLDER SPX_INSTANT)
4. URGENT LAZADA
5. SPESIAL GTL & SICEPAT (SKU >= 3 PESANAN, FOLDER GTL_SICEPAT_SPESIAL)
6. URGENT GTL & SICEPAT (PER BLOK)
7. URGENT JNE & LEX
8. SPESIAL SPX ≤ 12.00 (SPX RESI PAGI; SKU >= 3 PESANAN, FOLDER SPX-PAGI-SPESIAL)
9. SATUAN SPX ≤ 12.00 (SPX RESI PAGI; FOLDER SPXPAGI_SATUAN, IKUT PILAH SATUAN)
10. SPX ≤ 12.00 (SPX RESI PAGI; SISANYA/KOMBINASI PER BLOK)
11. J&T SPESIAL
12. J&T 1 QTY REGULER
13. J&T KOMBINASI
14. SPX - SPESIAL
15. SPX - 1 QTY REGULER
16. SPX - KOMBINASI
17. UPLOAD FAKTUR & PESANAN KE IRESIS *(lihat "Upload faktur ke IRESIS" di bawah)*

Dipicu **tepat jam 13.00**, menghabiskan wajib keluar Shopee (langkah 7-9,
channel Shopee, jam pesan WIB maksimal 12.00 siang hari itu, cukup
**1x sehari** — jangan diulang di TIPE 3). Jam **12.00-13.00 sengaja
dikosongkan** dari jendela tipe mana pun (jam istirahat tim) — bukan celah
jadwal.

### TIPE 3 — dipisah, tanpa SPX Resi Pagi (13.00-15.00)

1. RECHECK STOK
2. SAMPEL TIKTOK (NILAI 0)
3. URGENT SPX INSTANT (FOLDER SPX_INSTANT)
4. URGENT LAZADA
5. SPESIAL GTL & SICEPAT (SKU >= 3 PESANAN, FOLDER GTL_SICEPAT_SPESIAL)
6. URGENT GTL & SICEPAT (PER BLOK)
7. URGENT JNE & LEX
8. J&T SPESIAL
9. J&T 1 QTY REGULER
10. J&T KOMBINASI
11. SPX - SPESIAL
12. SPX - 1 QTY REGULER
13. SPX - KOMBINASI
14. UPLOAD FAKTUR & PESANAN KE IRESIS *(lihat "Upload faktur ke IRESIS" di bawah)*

Dipakai **setelah TIPE 2 selesai** (kapan pun itu, tidak harus tepat jam
13.00) **dan sebelum TIPE 4 dimulai** — jam 13.00 sampai 15.00. **Tidak
dipakai lagi** di luar rentang ini (malam hari pakai `bat\proses-malam.bat`, lihat
di bawah).

### TIPE 4 — dipisah + J&T Resi Siang (TEPAT jam 15.00)

1. RECHECK STOK
2. SAMPEL TIKTOK (NILAI 0)
3. URGENT SPX INSTANT (FOLDER SPX_INSTANT)
4. URGENT LAZADA
5. SPESIAL GTL & SICEPAT (SKU >= 3 PESANAN, FOLDER GTL_SICEPAT_SPESIAL)
6. URGENT GTL & SICEPAT (PER BLOK)
7. URGENT JNE & LEX
8. SPESIAL J&T ≤ 15.00 (J&T RESI SIANG; FOLDER JNT-SIANG-SPESIAL)
9. SATUAN J&T ≤ 15.00 (J&T RESI SIANG; FOLDER JNTSIANG_SATUAN, IKUT PILAH SATUAN)
10. J&T ≤ 15.00 (J&T RESI SIANG; SISANYA PER BLOK)
11. J&T SPESIAL
12. J&T 1 QTY REGULER
13. J&T KOMBINASI
14. SPX SPESIAL
15. SPX 1 QTY REGULER
16. SPX KOMBINASI
17. UPLOAD FAKTUR & PESANAN KE IRESIS *(lihat "Upload faktur ke IRESIS" di bawah)*

Dipicu **tepat jam 15.00**, menghabiskan wajib keluar TikTok Shop (langkah
7-9, channel TikTok Shop, kurir J&T, jam pesan WIB maksimal 15.00 hari itu,
cukup **1x sehari** — jangan diulang di TIPE 1 berikutnya). Setelah TIPE 4
selesai, lanjut ke **TIPE 1** (lihat di atas) sampai jam 17.00.

### bat\proses-malam.bat (tanpa menu)

(Peluncur ke `src\menu_konsol.py malam`; langkahnya = `PRESET["MALAM"]` di `src/alur.py`.)

Satu klik + 1 konfirmasi Y/N, tanpa cek jam & tanpa Recheck Stok/Sampel/IRESIS: 1. Urgent Lazada,
2. Spesial GTL & SiCepat, 3. Urgent GTL & SiCepat (tanpa `--lewati-malam`, jadi tidak ditahan),
4. Urgent JNE & LEX, 5. J&T SPESIAL, 6. J&T 1 QTY REGULER, 7. J&T KOMBINASI, 8. SPX SPESIAL,
9. SPX 1 QTY REGULER, 10. SPX KOMBINASI, lalu rekap waktu. **Tanpa Urgent SPX Instant** (sejak 2026-12-23).

### Upload faktur ke IRESIS (langkah paling terakhir tiap TIPE)

**Sejak 2026-10-07**: langkah **UPLOAD FAKTUR & PESANAN KE IRESIS** (`--upload-iresis --jalankan`) jadi
langkah paling akhir tiap TIPE 1-4. Dulu langkah manual tim: unduh Excel "Daftar Penjualan
Faktur" dari Jubelio lalu upload ke menu *Upload Resi* IRESIS supaya database IRESIS
(picklist/resi/status) ter-update. Sekarang program mengunduh laporan 2 hari terakhir
(`--hari N` untuk mengubah) ke `data/laporan-faktur/` lalu mengunggahnya lewat `src/iresis.py`.

- **Sejak 2026-10-07 (sniff 14:12)**: langkah yang sama juga mengunggah laporan **PESANAN**
  (`reference=order`, endpoint & form IRESIS sama) sebagai upload ke-2, rentang 4 hari
  (3 hari ke belakang + hari ini; ubah dengan `--hari-pesanan N`), disimpan sebagai
  `data/laporan-faktur/daftar_penjualan_pesanan_*.xlsx`. Gagalnya faktur tidak membatalkan upload
  pesanan (dan sebaliknya); exit code 1 kalau salah satu gagal.
- Butuh `IRESIS_USERNAME` & `IRESIS_PASSWORD` di `.env` (opsional `IRESIS_URL`,
  `IRESIS_NAMA_PK`, `IRESIS_CA_BUNDLE`); PC harus satu LAN dengan server IRESIS.
- **Revisi 2026-10-08**: jam **20.00-04.59** semua yang terkait IRESIS (unduh faktur/pesanan +
  upload) **dilewati otomatis** (`jam_tanpa_iresis()` di `src/main.py`; langkah di menu tetap
  tampil tapi langsung selesai). Paksa manual: `bat\jalankan.bat --upload-iresis --jalankan --paksa`.
- Upload ulang aman (IRESIS melewati baris yang tidak berubah).
- Gagal (server mati/login salah/respons aneh): TIPE tetap selesai, peringatan "UPLOAD IRESIS
  GAGAL" dicetak mencolok & muncul lagi di rekap waktu; upload ulang manual dengan
  `bat\jalankan.bat --upload-iresis --jalankan`.

### Rekap PICKLIST.xlsx (per sesi)

**Revisi 2026-10-09**: tidak ada lagi langkah **TULIS PICKLIST.XLSX** (`--tulis-excel`, antrean
`logs/antrian_picklist_excel.jsonl`) di tiap TIPE. Tiap picklist langsung ditulis ke
`PICKLIST.xlsx` di folder sesi label (dari `data/template/picklist-form-kosong.xlsx`), file kecil
yang disimpan ±60 ms. File master tidak pernah dibuka lagi — tim copy-paste manual dari file
sesi. Sel MINUS (O) > 0 kuning; "PICKLIST CANCEL" hanya untuk nomor yang terlompat selama
proses berjalan (gap sebelum picklist pertama proses hanya diperingatkan). Lihat README bagian
"Rekap PICKLIST.xlsx". Implementasi: `catat()`/`selesai()` di `src/rekap_master_excel.py`.

### SPX Instant (langkah tersendiri, sebelum Shopee lainnya)

Langkah **URGENT SPX INSTANT** ada di SEMUA TIPE harian dan EVENT, **kecuali MALAM & EVENT - MALAM** (sejak 2026-12-23) (`--urgent --channel spx-instant`):

- Mengambil semua pesanan Siap Proses kurir `SPX Instant` dan `SPX Instant Prioritas` menjadi picklist
  `SPX-INSTANT` (maks 200 per picklist), label di folder `SPX_INSTANT` (jenis cetak `spx-instant`).
- Diproses di SEMUA jam (preset MALAM tidak memuatnya): tanpa jam tunda, tanpa filter tipe pesanan, tidak pernah dilewati
  `--lewati-malam`.
- **Hanya cetak label, BUKAN Siap Kirim**: sesudah picking selesai program tidak meminta nomor resi (tidak ada
  request siap kirim / slot pickup), labelnya langsung diunduh - isinya barcode nomor pesanan. **Siap Kirim
  pesanan Instant dilakukan manual di Jubelio** saat paketnya siap. Ini berlaku juga untuk `--lanjut`,
  "Download ulang", coba ulang otomatis, Pulih sesi, dan resi susulan.
- Di `PICKLIST.xlsx`, "Resi Keluar" untuk picklist ini = jumlah label yang dicetak; pesanan batal tidak dicetak.
- Langkah Shopee lain (spesial, 1 qty, kombinasi, SPX Resi Pagi; harian maupun event) TIDAK memasukkan
  SPX Instant, juga kalau langkah khususnya gagal atau tidak dicentang (menu KUSTOM): pesanannya tetap
  di Siap Proses, jalankan ulang langkah ini.
- `GoSend Instant` / `GrabExpress Instant` bukan bagian aturan ini.

### Jam tunda Urgent Lazada & GTL/SiCepat

**Revisi 2026-10-02**: pesanan urgent yang jam pesannya (WIB) masih jauh dari waktu proses
tidak buru-buru dipicklist — ditahan dulu, baru dilanjutkan otomatis begitu urgent dijalankan
lagi setelah jam 16.00 (lewat `bat\proses-malam.bat`):

| | Urgent Lazada | Urgent GTL/SiCepat |
|---|---|---|
| Jam tunda (WIB) | di atas 14.00 | di atas 15.00 |
| Dilanjutkan otomatis setelah | jam 16.00 | jam 16.00 |

Berlaku di setiap TIPE (07.00-15.00): pesanan yang jam pesannya di atas jam tunda hari itu
TIDAK ikut picklist saat itu — bukan dibuang, cuma ditahan sampai `bat\proses-malam.bat`
dijalankan SETELAH jam 16.00, lalu otomatis ikut tanpa batas jam lagi (batas tunda diabaikan
sepenuhnya setelah jam 16.00). `bat\proses-malam.bat` tidak punya penjaga jam dan tidak berjalan
otomatis: kalau dijalankan sebelum 16.00 pesanan masih tertahan, kalau tidak dijalankan sama
sekali urgent baru terambil lagi di TIPE 1 pagi berikutnya. Implementasi kode:
`JAM_CUTOFF_URGENT_LAZADA`/`JAM_CUTOFF_URGENT_GTL_SICEPAT`/`JAM_LANJUT_URGENT` &
`_saring_jam_urgent()` di `src/proses_label.py`.

**Revisi 2026-10-08**: TIPE 1 yang dijalankan di jendela malam (16.00-06.59) **melewati**
langkah 3 & 4 (Urgent Lazada, Urgent GTL & SiCepat) lewat `--urgent ... --lewati-malam`
(`jam_malam()` di `src/main.py`) — sebelumnya pesanan yang ditahan ikut terambil begitu jam 16.00.
TIPE 1 pagi (07.00-12.00) tetap menjalankan urgent. Pesanan urgent yang tertahan tidak hilang:
diproses di `bat\proses-malam.bat` (urgent tanpa `--lewati-malam`, jadi tidak ditahan) yang
dijalankan setelah jam 16.00, atau di TIPE 1 pagi / TIPE 2-4 berikutnya, atau manual lewat
`bat\jalankan.bat --urgent`.

### Recheck stok

Dijalankan **PALING PERTAMA di tiap TIPE 1-4** (langkah 1, sebelum picklist sampel) — cek
ulang stok untuk SEMUA pesanan yang berstatus stok kosong (`EMPTY_STOCK`, biasanya bekas
picklist sebelumnya yang gagal karena stok tidak ada). Pesanan yang stoknya sudah tersedia
lagi otomatis kembali ke proses normal, sehingga ikut terhitung di langkah-langkah
berikutnya (sampel/urgent/spesial/reguler) TIPE yang sama. Kalau tidak ada pesanan stok
kosong saat itu, langkah ini otomatis dilewati tanpa memanggil Jubelio lagi.

| | Recheck stok |
|---|---|
| Lingkup | SEMUA pesanan `EMPTY_STOCK` sekaligus (bukan per-pesanan/per-SKU) |
| Dipicu di | TIPE 1-4, langkah 1 (paling pertama, tiap kali TIPE dijalankan) |
| CLI | `--recheck-stok` |

Implementasi kode: `ambil_stok_kosong()`/`recheck_stok()` di `src/jubelio.py`,
`recheck_stok_pesanan()` di `src/main.py`.

### Picklist sampel (TikTok Shop nilai 0/kosong)

Dicek **langkah 2 di tiap TIPE 1-4** (setelah Recheck Stok, sebelum Urgent Lazada) — pesanan
channel TikTok Shop yang nilainya 0/kosong (sampel/kreator) digabung jadi **1 picklist**
("SAMPEL-TIKTOK"), bukan dibuang. Kalau tidak ada pesanan sampel saat itu, langkah ini
otomatis dilewati tanpa membuat picklist apa pun, lalu lanjut ke langkah berikutnya.

| | Picklist sampel |
|---|---|
| Channel | TikTok Shop ("Shop \| Tokopedia") |
| Syarat | nilai pesanan (`grand_total`) 0 atau kosong |
| Dipicu di | TIPE 1-4, langkah 2 (setelah Recheck Stok, tiap kali TIPE dijalankan) |
| CLI | `--sampel` |
| Label riwayat/PDF | `SAMPEL-TIKTOK` |

Format nama file PDF & kolom SKU di riwayat: lihat
[README.md bagian 0](../README.md#0-picklist-sampel---sampel). Implementasi kode:
`ambil_pesanan_sampel()`/`rencana_sampel()`/`proses_sampel()` di `src/proses_label.py`.

### J&T Resi Siang & SPX Resi Pagi

Baik Shopee maupun TikTok Shop punya aturan "wajib keluar" di jam
tertentu, cuma beda kurir dan beda jam cutoff:

| | SPX Resi Pagi | J&T Resi Siang |
|---|---|---|
| Channel | Shopee | TikTok Shop |
| Kurir | SPX saja (kurir Shopee lain diproses alur reguler) | J&T saja |
| Jam cutoff (WIB) | ≤ 12.00 | ≤ 15.00 |
| Dipicu di | TIPE 2, tepat jam 13.00 | TIPE 4, tepat jam 15.00 |
| CLI | `--shopee-pagi` | `--jnt-siang` |
| Label riwayat/PDF | `SHOPEE-PAGI` | `JNT-SIANG` |

Keduanya dijalankan cukup **1x sehari**. Implementasi kode:
`ambil_pesanan_shopee_pagi()`/`ambil_pesanan_jnt_siang()` dkk di
`proses_label.py` (pola identik, beda channel/kurir/jam cutoff). Detail
pemakaian CLI: lihat [README.md](../README.md) bagian 4 & 5.

Urutan dalam tiap TIPE tidak saling bergantung secara teknis (kecuali
spesial harus tahu SKU spesial hari itu, sudah ditangani lewat baca ulang
Excel di setiap langkah), tapi urgent dijalankan **lebih dulu** supaya
pesanan yang sudah "diambil" urgent tidak ikut terhitung sebagai kandidat
SKU spesial (kebijakan operasional tim, `bat\proses-harian.bat` sudah mengikuti
urutan ini).

Detail masing-masing alur & opsi `--kurir`: lihat [README.md](../README.md).

### Tulisan "NON WAJIB KELUAR" (kolom U PICKLIST.xlsx)

**Revisi 2026-10-09**: picklist yang bukan target wajib keluar hari itu diberi tulisan `NON WAJIB KELUAR`
di kolom U `PICKLIST.xlsx` (digabung dengan daftar pesanan tanpa resi: `NON WAJIB KELUAR | SO1, SO2`).
Lewat flag `main.py --non-wajib` / `--non-wajib-sore` pada langkah `--label`/`--reguler`:

| Menu | Langkah bertulisan | Flag |
|---|---|---|
| TIPE 2, TIPE 3 | SPX Spesial, SPX 1 Qty (Satuan), SPX Kombinasi | `--non-wajib` |
| TIPE 4 | J&T dan SPX: Spesial, 1 Qty, Kombinasi | `--non-wajib` |
| TIPE 1 | J&T dan SPX: Spesial, 1 Qty, Kombinasi — **hanya kalau menu dimulai 16.01 atau lebih** | `--non-wajib-sore` |

TIPE 1 pagi (07.00-12.00) dan 16.00 pas tetap wajib keluar (tanpa tulisan). Jam ditentukan dari waktu
**menu dimulai** (env `WAKTU_MENU_MULAI`, diisi sekali per menu oleh `menu_konsol.py` (dipanggil
`proses-harian.bat`) / `jalankan_harian.py`), bukan per picklist, jadi satu TIPE tidak berisi picklist bertulisan dan tidak
bertulisan sekaligus. Menu 1 yang dimulai setelah 17.00 tetap bertulisan. Tidak berlaku di
`proses-malam.bat`, mode event (`proses-event.bat`), KUSTOM, Urgent, Sampel, SPX Resi Pagi, J&T Resi Siang
(`MALAM`/event belum punya aturan wajib-keluar sendiri). Implementasi: `atur_catatan_non_wajib()` di
`src/main.py`, `atur_catatan_proses()` di `src/rekap_master_excel.py`, `flag_non_wajib()` di
`src/alur.py`.

### Penjaga jam

TIPE 1-4 diberi peringatan Y/N kalau dipilih di luar jamnya (`dalam_jam_menu("1".."4")`, lewat
`menu_konsol.py` / `MENU_JAM` di `src/alur.py`). MALAM tidak punya jendela jam. (`dalam_jam_menu("E2")` — jendela
12.00-15.59 untuk pilihan "TEPAT JAM 13.00" versi lama — tidak dipakai lagi oleh menu konsol; EVENT - TIPE 2 tetap
memakai kunci "2", dibiarkan karena tes.)

### Uji coba sebelum hari event pertama (10.10)

1. Di hari biasa, buka web Jubelio (Siap Proses) dan cek: jumlah filter kurir `spx hemat` +
   `spx standard` **sama dengan** `spx`. Kalau tidak sama, ada varian lain yang belum tertangani.
2. Jalankan `bat\proses-event-uji.bat` pilihan 1-5 (mode uji, hanya baca). Cek log: SPX Standard
   muncul hanya per blok; SPX Hemat muncul sebagai spesial/satuan/kombinasi; tidak ada pesanan
   SPX kilat; jumlah per kelompok masuk akal terhadap angka di web Jubelio.
3. Di hari event jalankan lagi `bat\proses-event-uji.bat` dulu, baru `bat\proses-event.bat`. Setelah
   langkah pertama selesai, cek folder `label-pengiriman/<tanggal>/<sesi>/` dan hasil cetaknya
   (`bat\cetak-label.bat`, grup EVENT -> SPX Hemat dst) sebelum meneruskan sesi berikutnya.
4. Cadangan: `bat\proses-harian.bat` tidak berubah dan tetap bisa dipakai kapan saja.

## Jadwal harian (sudah berjalan pakai program)

Dijalankan tim setiap hari, siklus 2 jam di jam kerja (jam bulat, lalu
diulang lagi setelah proses transfer bank/pembayaran selesai) dan 1x per
jam di luar jam kerja:

| Jam | Yang dijalankan | TIPE bat\proses-harian.bat |
|---|---|---|
| 07.00 | Recheck stok, Sampel TikTok (nilai 0/kosong), Urgent Lazada, Urgent GTL/SiCepat, J&T lalu SPX: spesial, 1 qty reguler, kombinasi reguler (**dipisah**) | 1 |
| 07.xx (setelah transfer) | (ulang) | 1 |
| 09.00 | (ulang) | 1 |
| 09.xx (setelah transfer) | (ulang) | 1 |
| 11.00 | (ulang) | 1 |
| 11.xx (setelah transfer) | (ulang) | 1 |
| 12.00-13.00 | *(jam istirahat, tidak ada proses)* | - |
| 13.00 | Recheck stok, Sampel TikTok (nilai 0/kosong), Urgent Lazada, Urgent GTL/SiCepat, **SPX ≤ 12.00 (SPX Resi Pagi)**, J&T spesial, J&T 1 qty reguler, J&T kombinasi, SPX spesial, SPX 1 qty reguler, SPX kombinasi (**dipisah**) | 2 |
| 13.xx (setelah TIPE 2 selesai) | Recheck stok, Sampel TikTok (nilai 0/kosong), Urgent Lazada, Urgent GTL/SiCepat, J&T spesial, J&T 1 qty reguler, J&T kombinasi, SPX spesial, SPX 1 qty reguler, SPX kombinasi (**dipisah**, tanpa SPX Resi Pagi lagi) | 3 |
| 15.00 | Recheck stok, Sampel TikTok (nilai 0/kosong), Urgent Lazada, Urgent GTL/SiCepat, **J&T ≤ 15.00 (J&T Resi Siang)**, lalu J&T dan SPX: spesial, 1 qty reguler, kombinasi (**dipisah**) | 4 |
| 16.00 | Recheck stok, Sampel TikTok (nilai 0/kosong), ~~Urgent Lazada, Urgent GTL/SiCepat~~ (**dilewati** 16.00-06.59, lihat catatan di bawah), J&T dan SPX: spesial, 1 qty reguler, kombinasi (**dipisah**, tanpa J&T Resi Siang lagi - sudah selesai jam 15.00) | 1 |
| 16.xx (setelah transfer, sebelum 17.00) | (ulang) | 1 |
| 17.00-06.xx (malam & dini hari) | Urgent Lazada, Urgent GTL/SiCepat, J&T dan SPX (**dipisah**), 1x per jam bila ada pesanan masuk | `bat\proses-malam.bat` |

**Catatan jam 13.00**: hanya siklus ini yang menyertakan SPX Resi Pagi
(langkah 5 di TIPE 2 — channel Shopee, jam pesan WIB maksimal 12.00 siang
hari itu). Setelah jam 13.00, siklus berikutnya (13.xx dst, sebelum jam
15.00) pakai TIPE 3, bukan TIPE 2 lagi.

**Catatan jam 15.00**: hanya siklus ini yang menyertakan J&T Resi Siang
(channel TikTok Shop, jam pesan WIB maksimal 15.00 siang hari itu). Setelah
jam 15.00, siklus berikutnya (16.00-17.00) **kembali**
pakai TIPE 1 (J&T dan SPX tetap dipisah).

**Jadwal malam & dini hari (17.00-07.00)** memakai `bat\proses-malam.bat`
(lihat bagian "bat\proses-malam.bat" di atas), bukan lagi siklus TIPE 1. Kalau belum pernah dicoba pakai program di luar jam kerja normal
(mis. tengah malam), jalankan dulu manual dan cek hasilnya di Jubelio
(jumlah picklist, resi, label PDF) sebelum mempercayakannya tanpa
pengawasan.

## Aturan permanen (jangan sampai dilanggar perubahan apa pun ke depan)

- **Pesanan SPX tipe pengiriman kilat tidak pernah diikutkan** ke picklist
  apa pun di alur ini (spesial, 1 qty reguler, kombinasi reguler, SPX Resi
  Pagi), di TIPE mana pun. Ini sudah diimplementasikan di kode (`TIPE_PESANAN_FILTER`,
  otomatis aktif setiap kali filter kurir SPX atau channel Shopee dipakai —
  lihat bagian 3 [README.md](../README.md)). Setiap pengembangan baru wajib
  mempertahankan aturan ini.
- **J&T dan SPX tidak pernah digabung** dalam satu picklist spesial/satuan/kombinasi, di TIPE mana
  pun maupun MALAM; `--label`/`--reguler` tanpa `--kurir` ditolak. Penentuan SKU "spesial" (dari
  Excel, `hitung_sku_spesial` di `sku_spesial.py`) dihitung **per kurir** (minimal 3 resi di kurir
  itu). Mode event (`--event`) membagi lebih halus lagi: J&T tanpa NDD, J&T NDD, SPX Hemat
  terpisah, SPX Standard dihitung sendiri lewat langkah spesial `--spx-standard --spesial-saja`
  (SKU >= 3 pesanan; folder `SPX-STANDARD-SPESIAL`, dicetak terpisah dari SPX Standard per blok).

- **Picklist satuan (1 Qty Reguler & satuan J&T Siang) dipecah per lorong rak** (sejak 2026-12-12):
  `BLOK-A1-1` .. `BLOK-A1-12`, `BLOK-A2-1`, ... (juga B/C/D), bukan lagi per blok/sub-blok.
  Jumlah picklist satuan per proses jadi sekitar 3x lebih banyak tetapi isinya lebih kecil
  (sebagian besar lorong <= 5 pesanan). Label lama `BLOK-A1`/`BLOK-A` tetap dikenali; hasil pilah
  satuan juga menghasilkan `A1-1`, `A1-2`, dst. Rencana & hasil ukur:
  [rencana-pecah-satuan-per-lorong.md](rencana-pecah-satuan-per-lorong.md).
- **Urutan pembuatan picklist spesial**: SKU dengan nomor rak terkecil lebih dulu (A1-1-1, A1-1-2, ...,
  angka alami), SKU tanpa rak di akhir. Cara memilih SKU spesial tidak berubah (tetap per SKU).

---

Rencana pengembangan yang belum diimplementasikan (proses otomatis berbasis
polling, pemisahan SPX Standard vs SPX Hemat) didokumentasikan terpisah di
[rencana-pengembangan.md](rencana-pengembangan.md) supaya tidak tercampur
dengan jadwal operasional aktual di atas.
