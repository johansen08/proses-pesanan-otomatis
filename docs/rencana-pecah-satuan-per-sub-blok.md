# Rencana: Picklist satuan dipecah per sub-blok rak (A1, A2, B1, ...)

Status: **sudah dikerjakan** (2026-12-09, opsi A). **Digantikan 2026-12-12** oleh pecah per lorong ([rencana-pecah-satuan-per-lorong.md](rencana-pecah-satuan-per-lorong.md)); tingkat sub-blok tetap tersedia lewat sakelar `TINGKAT_PECAH_SATUAN`. Aturan yang berlaku ada di
[desain-pecah-per-blok-rak.md](desain-pecah-per-blok-rak.md); dokumen ini catatan keputusan.

## 1. Kesimpulan cek Jubelio: BISA

Picklist Jubelio dibuat dari daftar ID pesanan, jadi pengelompokan sepenuhnya di sisi program.
Yang perlu dipastikan hanya apakah pesanan bisa dikenali per sub-blok. Hasil cek baca saja
(2026-12-09 pagi, tidak membuat/mengubah apa pun):

- Filter yang sudah dipakai sekarang (`zones-racks-combination` lalu
  `ready-to-process?combination[]=...`) memakai string rak lengkap (`A1-12-4 /1`). Mengelompokkan
  string itu per `A1`, `A2`, dst langsung jalan.
- 144 kombinasi rak: 135 berada di satu sub-blok, 9 lintas sub-blok, 0 format tak dikenal.
- Sub-blok yang muncul: `A1 A2 | B1 B2 B3 B4 B5 | C2 C3 C5 | D1`.
- Pesanan 1 qty siap proses: J&T 48 dari 51 dan SPX 108 dari 109 cocok tepat satu sub-blok,
  tidak ada yang cocok ganda. Sisanya ditangani cadangan Excel/`LAINNYA` seperti sekarang.
- Fitur "zones" Jubelio kosong (tidak dipakai gudang), jadi tidak bisa diandalkan.

**Asumsi yang perlu Anda benarkan:** sub-blok = huruf + angka pertama (`A1-12-4` termasuk `A1`).

## 2. Dampak ke jumlah picklist

Simulasi dari Excel Siap Proses 08.06 hari ini, satuan tanpa SKU spesial (perkiraan: aturan nilai 0
dan bundle tidak ikut disimulasikan).

| Kurir | Pesanan satuan | Sebaran | Sekarang | Opsi A | Opsi B (ambang 30) |
|---|---|---|---|---|---|
| J&T | 65 | A1 23, A2 16, B 11 (5 sub-blok), C 9, D 1, lainnya 5 | 5 | 11 | 6 |
| SPX | 88 | A1 24, A2 25, B 18 (5 sub-blok), C 21 (C2 16, C5 5) | 3 | 9 | 4 |

- **Opsi A - selalu pecah (DIPILIH):** semua sub-blok yang berisi jadi picklist sendiri. Konsekuensi:
  ada picklist berisi 1-5 pesanan, dan tiap picklist berarti satu PDF, satu baris `PICKLIST.xlsx`,
  satu proses picking/resi.
- Opsi B - pecah hanya blok yang pesanannya >= ambang: tidak dipakai.

## 3. Ruang lingkup

Ikut berubah:
- 1 Qty Reguler J&T & SPX (harian, event, malam), termasuk varian event (SPX Hemat, J&T NDD).
- Satuan J&T Resi Siang (`JNTSIANG-1QTY-REGULER-...`).

Tidak berubah: Kombinasi (tetap per blok/gabungan blok), GTL-SiCepat, Shopee Pagi, J&T Siang
non-satuan, SPX Standard, semua jalur SKU spesial.

## 4. Desain

- Label: `JNT-1QTY-REGULER-BLOK-A1`, `...-BLOK-A2`, urut A1, A2, ..., D, lalu `LAINNYA`. Angka diurutkan
  sebagai angka. Sub-blok tidak ditulis tetap di kode: rak baru (mis. `A3`) otomatis ikut.
- Subfolder dan jenis cetak tetap (`JNT_SATUAN`, `SPX_SATUAN`), tidak ada `.bat` atau menu baru.
- Cadangan bertingkat:
  1. Satu sub-blok diketahui -> `BLOK-A1`.
  2. Barang bundle tersebar di `A1` dan `A2` (satu blok) -> `BLOK-A`.
  3. Lintas blok atau rak tidak diketahui -> `LAINNYA` (sama seperti sekarang).
  4. Gagal ambil data rak -> cadangan Excel/`LAINNYA`, proses tetap jalan.
- Aturan hanya di `src/sku_spesial.py` (fungsi `sub_blok_rak()` di samping `blok_rak()`), dengan
  satu sakelar untuk kembali ke perilaku per blok.

## 5. Langkah pengerjaan

| # | Pekerjaan | File |
|---|---|---|
| 0 | Selesaikan dulu perubahan gabungan blok Kombinasi yang belum di-commit (menyentuh fungsi yang sama) | - |
| 1 | `sub_blok_rak()`, sakelar, `blok_per_pesanan()` sampai tingkat sub-blok | `src/sku_spesial.py` |
| 2 | Pengelompokan sub-blok untuk bagian satuan (parameter baru di `_kelompok_per_blok()`, `pisah_per_blok()`) | `src/proses_label.py` |
| 3 | Urutan alami `SPESIAL-SATUAN`/`SISA-SATUAN` (sekarang urut abjad: `A10` sebelum `A2`) | `src/pilah_satuan.py` |
| 4 | Periksa pemulihan sesi, menu Cetak UI, laporan mengenali label baru (dari pembacaan awal berbasis awalan, kemungkinan tidak perlu diubah) | `pulihkan_sesi.py`, `server_ui.py`, `print_spesial.py` |
| 5 | Tes: pengelompokan, cadangan, urutan, mode uji; lalu `tests\jalankan_semua.py` | `tests/` |
| 6 | Uji `bat\proses-harian-uji.bat` dengan data nyata, bandingkan jumlah per sub-blok dengan total per blok | - |
| 7 | Dokumentasi | `desain-pecah-per-blok-rak.md`, `README.md`, `CLAUDE.md` |

## 6. Risiko

- **Dekat 12.12:** sebaiknya dirilis setelah 12.12, atau paling lambat 10.12 dengan sakelar mati dulu
  bila tim belum siap.
- Lebih banyak picklist = proses TIPE lebih lama (belum diukur) dan lebih banyak baris Excel.
- Request filter rak naik dari 4 menjadi sekitar 11 per langkah (berjalan paralel).
- Hari peralihan: `pilah_satuan` bisa memuat label `BLOK-A` lama dan `BLOK-A1` baru sekaligus.
  Sudah ditangani: halaman PDF yang belum per sub-blok dipecah menurut rak master SKU.

## 7. Keputusan

Opsi A, dikerjakan 2026-12-09. Sub-blok = huruf + angka pertama; hanya satuan (bagian 3).
