# Rencana: Picklist satuan dipecah per lorong rak (A1-1 .. A1-12, B1-1, ...)

Status: **DINYALAKAN 2026-12-12** (tahap 1-6 selesai; `TINGKAT_PECAH_SATUAN = "lorong"`). Mundur: ubah konstanta itu ke
`"sub-blok"` (perilaku sebelumnya) atau `"blok"`.
Lanjutan dari [rencana-pecah-satuan-per-sub-blok.md](rencana-pecah-satuan-per-sub-blok.md)
(sub-blok `A1`, `A2`, ...) yang sudah berjalan sejak 2026-12-09.

## 1. Permintaan

- Semua TIPE (harian, event, malam): picklist **satuan** dipecah lebih rinci menjadi `A1-1` sampai
  `A1-12`, begitu juga `A2-*`, `B*-*`, `C*-*`, `D*-*`.
- Label/folder lama yang baru sampai `A1`, `A2`, dst tetap harus bisa dikenali.
- Hasil **pilah** (`pilah_satuan.py`) juga harus menghasilkan `A1-1`, `A1-2`, dst, termasuk dari PDF
  satuan lama (`BLOK-A`, `BLOK-A1`).

## 2. Asumsi yang perlu Anda benarkan

Nomor rak berformat `A1-12-4 /1` (contoh dari kode `sub_blok_rak()`):

| Bagian | Contoh | Nama sekarang |
|---|---|---|
| huruf | `A` | blok |
| angka pertama | `1` | sub-blok (`A1`) |
| angka kedua | `12` | **tingkat baru: "lorong" (`A1-12`)** |
| angka ketiga | `4` | tidak dipakai |

Jadi `A1-1 .. A1-12` = angka kedua 1 sampai 12 di dalam sub-blok `A1`. Sebutan "lorong" hanya nama
sementara di dokumen/kode; **tolong konfirmasi arti angka kedua itu benar** (bukan, misalnya, deret/sisi).

Tidak ada angka 12 yang ditulis tetap di kode (sama seperti sub-blok): lorong baru otomatis ikut.

## 3. Hal yang membuat ini bukan sekadar "tambah satu tingkat"

1. **Jumlah picklist melonjak.** Sekarang satuan J&T ~11 picklist, SPX ~9 (simulasi 2026-12-09). Dengan
   lorong bisa 10x lipat, dan banyak yang isinya hanya 1-5 pesanan. Tiap picklist = 1 PDF, 1 baris
   `PICKLIST.xlsx`, 1 proses picking/resi, ditambah request filter rak ke Jubelio naik. **Perlu diputuskan
   di bagian 6 apakah pecah selalu atau ada ambang.**
2. **Pesanan yang barangnya di dua lorong** (mis. bundle `A1-3` + `A1-5`) tidak mungkin masuk satu lorong:
   jatuh ke tingkat di atasnya (`A1`), lalu `A`, lalu `LAINNYA` - cadangan bertingkat yang sudah ada
   diperpanjang satu tingkat.
3. **Banyak kode yang mengira label sub-blok = huruf + satu angka**
   (`BLOK-[A-D]\d*$`, `BLOK-[A-Z]\d+$`, `blok_induk()` yang membuang semua angka di belakang, UI
   `urutKel` memotong `r.slice(6)`). `A1-12` akan salah dibaca di tempat-tempat itu bila tidak diubah
   bersamaan. Inilah sebab utama dibagi bertahap.
4. **Hari peralihan**: sesi hari ini bisa berisi label `BLOK-A`, `BLOK-A1`, dan `BLOK-A1-3` sekaligus;
   tidak boleh ada resi yang hilang/dobel.

## 4. Desain

### 4.1 Model tingkat (satu sumber di `src/sku_spesial.py`)

Kelompok rak = rantai: `A` (blok) -> `A1` (sub-blok) -> `A1-12` (lorong) -> `LAINNYA`.

- `lorong_rak(rak)` -> `"A1-12"` (atau `None`), di samping `sub_blok_rak()`.
- `induk_kelompok("A1-12")` -> `"A1"`, `induk_kelompok("A1")` -> `"A"`, `induk_kelompok("A")` -> `None`.
  `blok_induk()` dipertahankan (selalu mengembalikan huruf blok) supaya pemanggil lama tetap benar.
- `label_kelompok(set_lorong)` menggantikan/memperluas `label_sub_blok()`: satu lorong -> `A1-12`; beberapa
  lorong satu sub-blok -> `A1`; beberapa sub-blok satu blok -> `A`; lintas blok -> `AB` (sama seperti sekarang).
- Sakelar menggantikan boolean: `TINGKAT_PECAH_SATUAN = "lorong"` (`"lorong"` | `"sub-blok"` | `"blok"`);
  `PECAH_SATUAN_PER_SUB_BLOK` tetap ada sebagai alias supaya tes/kode lama tidak patah. Mengembalikan ke
  perilaku sekarang = ubah satu konstanta.
- Urutan: `A1-2` sebelum `A1-10`, `A1` (sisa sub-blok) setelah semua `A1-n`, lalu `A2-*` ... (perluasan
  `_urut_sub_blok()`; angka dibandingkan sebagai angka).

### 4.2 Nama label

`JNT-1QTY-REGULER-BLOK-A1-12`, `SPX-1QTY-REGULER-BLOK-B3-7`, dst. Folder (`JNT_SATUAN`, `SPX_SATUAN`) dan
jenis cetak tidak berubah; tidak ada `.bat`/menu baru.

### 4.3 Pembuatan picklist (`proses_label.py`)

Filter rak ke Jubelio tetap memakai string rak lengkap (`A1-12-4 /1`), jadi pengelompokan tetap di sisi
program: `blok_dari_kombinasi()` / `kelompokkan_kombinasi_per_blok()` / `pisah_per_blok()` / `blok_per_pesanan()`
diberi tingkat ketiga. Tidak ada endpoint baru.

### 4.4 Pilah (`pilah_satuan.py`)

- `skema_pdf()` mengenali 4 skema: `lorong` (BLOK-A1-3), `sub-blok` (BLOK-A1), `blok` (BLOK-A), `lainnya`/`lama`.
- `perlu_pecah()` benar untuk semua skema yang **lebih kasar** dari tingkat sakelar.
- `kelompok_dari_rak()`: PDF `BLOK-A1` hanya boleh turun ke `A1-n` di bawah `A1`; PDF `BLOK-A` turun ke
  `A?-n` mana pun di bawah `A`; barang lintas lorong/rak tak lengkap -> tetap di kelompok asal (atau induk
  terdekat yang mencakup semuanya), bukan dipaksakan.
- Keluaran: `SPESIAL-SATUAN-*` (tidak berubah, per SKU) dan `SISA-SATUAN-*` per `BLOK-A1-1`, `BLOK-A1-2`, ...
  Penanda "dikurasi" dan cek tercetak bekerja pada path file, jadi tidak ikut berubah.

## 5. Tahapan (tiap tahap bisa di-commit dan diuji sendiri)

| # | Tahap | Isi | File | Aman dirilis sendiri? |
|---|---|---|---|---|
| 0 | **Review & keputusan** | Jawab bagian 6; konfirmasi arti angka kedua rak. Cek read-only data rak nyata: sebaran lorong per sub-blok & jumlah pesanan satuan per lorong (ukuran dampak jumlah picklist). | - | - |
| 1 | **Fondasi data** | `lorong_rak`, `induk_kelompok`, `label_kelompok`, `TINGKAT_PECAH_SATUAN`, urutan alami. Sakelar default **`sub-blok`** (perilaku produksi tidak berubah). | `sku_spesial.py`, `tests/test_sku_spesial.py` | Ya (tanpa efek) |
| 2 | **Pembaca label tahan banyak tingkat** | Semua regex/penguraian label diperluas menerima `BLOK-A`, `BLOK-A1`, `BLOK-A1-12` (pilah, pemulihan sesi, cetak, laporan, `urutKel` di `index.html`). Masih belum ada label baru yang dibuat. | `pilah_satuan.py`, `pulihkan_sesi.py`, `print_spesial.py`, `server_ui.py`, `data/prototype-desktop/index.html` | Ya (tanpa efek) |
| 3 | **Pembuatan picklist per lorong** | Perluas `blok_dari_kombinasi`, `kelompokkan_kombinasi_per_blok`, `pisah_per_blok`, `blok_per_pesanan`, `_kelompok_per_blok`, `_urut_sub_blok`; cadangan bertingkat lorong -> sub-blok -> blok -> LAINNYA. Dites dengan sakelar `lorong`; default masih `sub-blok`. | `proses_label.py`, `tests/test_proses_label.py` | Ya (sakelar masih mati) |
| 4 | **Pilah per lorong** | `skema_pdf`, `perlu_pecah`, `kelompok_dari_rak`, `belum_terpecah`, `kelompok_sisa`, urutan `SISA-SATUAN`; skenario campuran BLOK-A + BLOK-A1 + BLOK-A1-3 di satu tanggal. | `pilah_satuan.py`, `tests/test_pilah_satuan.py`, `tests/test_server_ui.py` | Ya (ikut sakelar) |
| 5 | **Uji nyata read-only & ukur** | `bat\proses-harian-uji.bat` (mode uji) dengan sakelar `lorong`: bandingkan jumlah pesanan per lorong dengan total per sub-blok (harus sama), hitung jumlah picklist & perkiraan lama TIPE (`analisis_metrik.py`). | - | - |
| 6 | **Nyalakan** | Ganti default sakelar ke `lorong` (satu baris), `tests\jalankan_semua.py` hijau, perbarui dokumentasi (`desain-pecah-per-blok-rak.md`, `CLAUDE.md`, README). Rollback = kembalikan konstanta. | `sku_spesial.py`, docs | Rilis sesungguhnya |

Setelah tahap 1-4 program berperilaku **persis seperti sekarang** sampai tahap 6, jadi aman di-merge bertahap
dan bisa diuji tanpa risiko ke proses harian.

## 6. Keputusan

**Sudah diputuskan (2026-12-12): pecah SELALU per lorong, tanpa ambang.** Tahap 3 tidak membuat logika
ambang; picklist kecil tetap berdiri sendiri. Dampak jumlah picklist diukur di tahap 5 sebagai informasi.
Poin 2-4 di bawah belum dijawab - dipakai asumsi yang tertulis sampai Anda mengoreksi.

1. ~~**Pecah selalu atau ada ambang?**~~ (terjawab: selalu pecah.) Opsi awal: (a) Selalu pecah per lorong, picklist kecil pun tetap sendiri (paling
   sesuai permintaan, picklist terbanyak); (b) lorong yang pesanannya < N digabung ke induknya (`A1`), usul
   N = 10. Rekomendasi saya: **(b) dengan N yang bisa diubah di satu konstanta, hasil ukuran tahap 0 jadi dasar
   angkanya** - tapi default (a) kalau Anda ingin persis seperti diminta.
2. **Cakupan:** hanya yang sekarang sudah sub-blok (1 Qty Reguler + satuan J&T Siang), atau juga jalur lain?
   Asumsi saya: hanya yang sama dengan cakupan sub-blok sekarang; Kombinasi, GTL-SiCepat, Shopee Pagi, SPX Standard
   tetap per blok.
3. **Waktu rilis:** tahap 1-4 bisa kapan saja (tanpa efek). Tahap 6 sebaiknya **bukan di hari event** (12.12 hari
   ini): usul menyalakan sesudah event dan setelah tahap 5 selesai.
4. **Label lama di pilah:** PDF `BLOK-A`/`BLOK-A1` lama akan dipecah menurut **rak master SKU saat ini**, bukan
   rak saat label dibuat. Kalau rak SKU dipindah di antaranya, hasilnya bisa beda dari posisi saat picking;
   pecahan yang rak SKU-nya tidak diketahui tetap di kelompok asal. Apakah ini bisa diterima?

## 7. Risiko & mitigasi

| Risiko | Mitigasi |
|---|---|
| Picklist terlalu banyak, TIPE lebih lama | Ambang N (keputusan 1), ukur di tahap 5, sakelar mundur |
| Request filter rak ke Jubelio naik (429) | Sudah ada retry/backoff; paralelisme dibatasi `MAKS_KOMBINASI_PER_PANGGILAN`; cek log `http_lambat` di tahap 5 |
| Regex label lama salah baca `A1-12` | Seluruh tahap 2 + tes tiap pembaca label sebelum label baru ada |
| Resi hilang/dobel di hari peralihan | Tes campuran 3 skema; jumlah pesanan per kelompok dijumlah harus = total (dicek di tahap 5) |
| UI Cetak mengurut `A1-10` sebelum `A1-2` | `urutKel` diganti urutan angka (tahap 2) |

## 8. Hasil tahap 0 (2026-12-12, read-only)

Sumber: Excel Siap Proses yang masih tersimpan di `data/laporan-siap-proses` (09-12 08.06 = hari penuh, 10-12 07.35 =
hari sepi). Satuan = pesanan 1 baris, qty 1. **Perkiraan atas**: SKU spesial belum dikeluarkan (jadi picklist
sendiri), dan ambang `MAKS_PESANAN_PICKLIST` belum menambah picklist. Skrip di scratchpad sesi, tidak ada data
diubah dan tidak ada panggilan ke Jubelio.

| | 09-12 (826 satuan) | 10-12 (388 satuan) |
|---|---|---|
| Lorong terisi | 44 | 29 |
| Lorong berisi <= 5 pesanan | 21 (48%) | 16 (55%) |
| Median / maks pesanan per lorong | 7 / 143 | 5 / 74 |
| Rak tanpa/tak dikenal | 6 pesanan | 3 pesanan |
| **J&T**: picklist sub-blok -> lorong | 12 -> 32 | 8 -> 16 |
| **SPX**: picklist sub-blok -> lorong | 9 -> 41 | 9 -> 23 |

Temuan:
- Pada data ini angka kedua rak berkisar 1-12 (A1 sampai lorong 12, B2 sampai 10), cocok dengan permintaan
  "A1-1 sampai A1-12". Konfirmasi arti angka itu tetap perlu dari Anda.
- Dengan "selalu pecah": picklist satuan sekitar **2,7x (J&T) dan 4,6x (SPX)** hari ramai, 2x / 2,6x hari sepi,
  dan hampir separuhnya berisi 5 pesanan atau kurang. Total per hari bisa ~70 picklist satuan (sekarang ~21).
- Sub-blok sangat tidak merata (A1-1: 143 pesanan, C5-5: 126), jadi sebagian lorong tetap besar dan
  memecah lagi lewat batas `MAKS_PESANAN_PICKLIST`.
- Pesanan lintas lorong dalam satu sub-blok tidak terdeteksi di data ini karena hanya baris tunggal; pada data nyata
  bundle akan naik ke tingkat `A1` (sudah dirancang).

Tahap 0 selesai kecuali konfirmasi arti angka kedua rak.

## 9. Hasil tahap 5 (2026-12-12 ±08.00, data hidup, read-only)

Dua pengujian, keduanya hanya login + GET (tidak ada picklist/resi dibuat):

1. **Mode uji `main.py --label --kurir jnt|spx`** dengan `TINGKAT_PECAH_SATUAN` diganti sementara lewat skrip
   pembungkus (kode produksi tidak diubah). Berjalan tanpa error di kedua tingkat. Jumlah antar-run sedikit
   berbeda (J&T 93 vs 99, SPX 151 vs 155) karena pesanan masuk/diproses di antara run yang berjarak 3-8 menit -
   **bukan bukti**, hanya konfirmasi bahwa alurnya jalan.
2. **Perbandingan terkontrol**: pesanan satuan diambil SEKALI, lalu dikelompokkan per sub-blok dan per lorong
   dari data yang sama (Excel fallback ikut, tanpa rak bundle live).

| | J&T | SPX |
|---|---|---|
| Pesanan satuan | 149 | 347 |
| Picklist sub-blok -> lorong | 11 -> 36 | 12 -> 42 |
| Jumlah lorong dijumlah per sub-blok = jumlah sub-blok | **ya, semua cocok** | **ya, semua cocok** |
| Lorong berisi <= 5 pesanan | 29 dari 36 | 30 dari 42 |
| Median / maks per lorong | 3 / 19 | 4 / 117 |
| Kelompok induk (sisa lintas lorong) | 0 | 0 |

Kesimpulan: tidak ada pesanan hilang/dobel antar tingkat; label `BLOK-A1-n` terbentuk benar; tidak ada pesanan
satuan yang tersebar lintas lorong pada data ini. Dampak "selalu pecah": sekitar **3,3x (J&T) dan 3,5x (SPX)**
picklist, ~85% berisi <= 5 pesanan (total ~78 picklist satuan pada snapshot ini, sekarang ~23).
Maks per lorong 117 < `MAKS_PESANAN_PICKLIST` (200), jadi tidak ada lorong yang terbelah lagi.

Belum diuji: lama TIPE sebenarnya & request ke Jubelio dengan 78 picklist (butuh run sungguhan - tahap 6),
cadangan Excel untuk bundle dengan rak live, dan jalur J&T Siang satuan (memakai fungsi yang sama).
Catatan: `main.py` membersihkan laporan Excel > 3 hari saat berjalan (perilaku biasa, termasuk file 09-12 yang dipakai tahap 0).
