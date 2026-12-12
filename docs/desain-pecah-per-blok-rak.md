# Desain: Pecah picklist per blok rak (A, B, C, D)

Berlaku sejak 2026-12-09, menggantikan pemecahan per grup rak (`2A/3A/1B/2B/3B`) dan per lantai
(`1/2/3`) karena penomoran rak gudang sudah tidak memakai lantai.

## Format nomor rak

Dari data Jubelio 09-12-2026: `<Blok><n>-<n>-<n> /<n>`, mis. `A1-1-1 /1`, `A1-12-4 /1&2`,
`C9-9-9/9`. **Huruf pertama (diikuti angka) = blok.** Pesanan multi-rak muncul sebagai gabungan
dipisah `" - "`. Format lama (`2A-B1-1`) dan teks lain tidak dikenali sebagai blok.

Satu-satunya sumber aturan: `BLOK_RAK` + `blok_rak()` di `src/sku_spesial.py`.

## Aturan

- Semua picklist lintas SKU (1 qty & kombinasi reguler, urgent GTL-SiCepat, Shopee Pagi, J&T Resi
  Siang termasuk satuannya, SPX Standard) dipecah `BLOK-A`, `BLOK-B`, `BLOK-C`, `BLOK-D`, lalu
  `LAINNYA`; urutan itu = urutan pembuatan picklist. Blok kosong dilewati.
- Label: mis. `JNT-1QTY-REGULER-BLOK-A1-12`, `KOMBINASI-REGULER-BLOK-C`, `SHOPEE-PAGI-BLOK-B`.
- **Satuan dipecah per lorong** (sejak 2026-12-12; 1 Qty Reguler harian/event/malam & satuan J&T Resi Siang): rantai
  kelompok `A` (blok) -> `A1` (sub-blok = huruf + angka pertama) -> `A1-12` (lorong = + angka kedua nomor rak,
  `A1-12-4 /1` -> `A1-12`). Label `BLOK-A1-1` .. `BLOK-A1-12`, `BLOK-A2-1`, ... urut angka, hanya yang berisi
  (rak baru otomatis ikut). Cadangan bertingkat: barang tersebar di beberapa lorong satu sub-blok -> `BLOK-A1`;
  beberapa sub-blok satu blok -> `BLOK-A`; lintas blok/rak tak diketahui -> `LAINNYA`. Alur lain tetap per blok.
  Sakelar tingkat: `sku_spesial.TINGKAT_PECAH_SATUAN` (`"lorong"` bawaan | `"sub-blok"` | `"blok"`); sakelar lama
  `PECAH_SATUAN_PER_SUB_BLOK = False` tetap mengalahkan (= per blok). Label sub-blok lama (`BLOK-A1`) dan blok
  (`BLOK-A`) tetap dikenali; `pilah_satuan` memecah PDF yang lebih kasar dari tingkat target lewat rak master SKU.
  Ukuran dampak: ~3-3,5x lebih banyak picklist satuan, ~85% berisi <= 5 pesanan
  ([rencana-pecah-satuan-per-lorong.md](rencana-pecah-satuan-per-lorong.md)).
- **Bagian Kombinasi reguler** (J&T/SPX, harian & event): pesanan yang barangnya tersebar di >1 blok dapat
  picklist per gabungan blok, sesudah `BLOK-D`: `BLOK-AB`, `BLOK-AC`, `BLOK-AD`, `BLOK-BC`, `BLOK-BD`, `BLOK-CD`,
  `BLOK-ABC`, `BLOK-ABD`, `BLOK-ACD`, `BLOK-BCD`, `BLOK-ABCD` (`GABUNGAN_BLOK`). Gabungan kosong tidak dibuat.
- `LAINNYA`: rak kosong/tak dikenal; di luar bagian Kombinasi juga item yang tersebar di lebih dari satu blok.
- SKU spesial tidak dipecah; urutannya menurut nomor rak dengan angka dibandingkan sebagai angka
  (`A1-2` sebelum `A1-10`, `kunci_rak()`).

## Alur data

1. `ambil_kombinasi_rak()` — paging `sales/v2/orders/zones-racks-combination` (`status=PAID`,
   `combination_type=racks`).
2. `kelompokkan_kombinasi_per_blok()` — kombinasi masuk blok/gabungan blok sesuai huruf semua segmennya.
3. `ambil_id_per_blok()` — `ready-to-process?combination[]=...` per blok (maks 40 nilai per
   request), dibatasi channel/kurir skenarionya.
4. `pisah_per_blok()` — partisi pesanan; SKU bundling (lokasi virtual di API) memakai cadangan
   `blok_per_pesanan()` (kolom Rak Excel; baris tanpa rak memakai rak master komponen dari
   `rak_bundle_live()`), keduanya mengabaikan komponen `TL`.

Semua barang dalam satu pesanan ikut menentukan (sejak 2026-12-09; dulu barang biasa + bundle beda blok
bisa masuk blok bundle-nya). Terbukti campur blok (gabungan blok) atau ada rak di luar A-D (`LAINNYA`)
mengalahkan hasil API live. Campur blok tapi masih ada barang tanpa rak → `LAINNYA` (gabungan belum pasti). Ada barang yang raknya tidak diketahui → tidak ditebak: ikut API live, kalau tidak cocok `LAINNYA`.

Kalau data rak gagal diambil, semua pesanan masuk `LAINNYA`/fallback Excel; proses tetap jalan.
