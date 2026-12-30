"""Proses pesanan Jubelio sampai label pengiriman PDF - 5 alur, langkah 3-6 dipakai bersama
(lihat analisa-alur-cetak-label.md untuk detail request/respons langkah-langkah ini):
  1. Filter pesanan Siap Proses (disaring pakai aturan masing-masing, lihat di bawah)
  2. Buat picklist                          -> PICK-000xxxxxx
  3. Selesaikan picking, tunggu semua item berstatus FINISH_PICK
  4. Ambil pesanan picklist di Picking > Selesai
  5. Siap dikirim, tunggu semua nomor resi keluar
  6. Unduh label PDF (Telerik report-prod, tanpa browser)
Setiap picklist dicatat di riwayat_picklist.xlsx. Picklist SKU spesial (Alur 1) juga dicatat
per-resi di detail-resi-spesial.xlsx/detail-resi-bukan-spesial.xlsx - lihat catat_detail_spesial().

Alur 0 - picklist sampel (fungsi rencana_sampel()/proses_sampel()): lintas SKU, pesanan channel
TikTok Shop ("Shop | Tokopedia") yang nilainya 0/kosong (lihat CHANNEL_ID_TIKTOK_SHOP &
catatan TT-586350230929114342-67824, 01-10-2026) - SEBELUMNYA dibuang diam-diam oleh
ambil_pesanan_channel() (dipakai Alur 2-5) tanpa pernah masuk picklist apa pun. Mulai
proses-harian.bat TIPE 1-4, picklist ini SELALU dicek PALING PERTAMA (sebelum picklist
urgent) lewat main.py --sampel: 1 picklist kalau ada pesanannya, dilewati kalau tidak ada,
lalu lanjut seperti biasa ke urgent/spesial/reguler. ambil_pesanan_channel() (Alur 2-5) TETAP
mengeluarkan pesanan sampel ini dari hasilnya supaya tidak dobel diproses.

Alur 1 - SKU spesial (fungsi rencana()/proses()/lanjutkan()): per SKU, SELALU 1 kurir per
proses lewat parameter `kurir` ("jnt"/"spx" - lihat KURIR_PILIHAN; J&T dan SPX tidak pernah
digabung), disaring dengan aturan SKU spesial (resi tunggal, qty 1, nilai != 0, SKU >= 3 resi
sejenis PER KURIR - lihat panduan-sku-spesial.md). 1 picklist = 1 SKU, validasi SKU-nya sama semua lewat _cek_item().
Nama file label PDF alur ini (dan hanya alur ini) disisipi penanda `SPESIAL`:
`PICK-000xxxxxx_SPESIAL_<SKU>_<tanggal>_<jam>.pdf`, DAN disimpan di subfolder `SPESIAL`
di dalam folder sesi (mis. `label-pengiriman/2026-10-02/1/SPESIAL/`, bukan langsung di
`label-pengiriman/2026-10-02/1/`) - lihat TAG_SPESIAL, dipakai lewat parameter `tag` di
lanjutkan_picklist() baik untuk penanda nama file maupun nama subfolder. Alur ini juga satu-
satunya yang mengisi detail-resi-spesial.xlsx/detail-resi-bukan-spesial.xlsx (langsung di
folder sesi, BUKAN di subfolder SPESIAL) - lihat catat_detail_spesial(). Alur 2 & 3 juga
disimpan di subfolder masing-masing (`URGENT`, `SATUAN`, `KOMBINASI` - lihat parameter
`subfolder`, berbeda dari `tag`: TIDAK ikut disisipkan ke nama file, lihat catatan di Alur
2/3 di bawah); Alur 0, 4 & 5 (sampel, Shopee Pagi, J&T Resi Siang) TIDAK memakai penanda
maupun subfolder apa pun, tetap langsung di folder sesi.

Alur 2 - picklist urgent (fungsi rencana_urgent()/proses_urgent()): lintas SKU, 3 skenario -
channel Lazada, kurir GTL/SiCepat (lintas channel, TIDAK dibatasi channel Tokopedia - lihat
SKENARIO_URGENT), dan kurir JNE/LEX (JNE-LEX: 1 picklist gabungan tanpa jam tunda, urutan
paling akhir setelah Lazada & GTL-SiCepat), sebanyak mungkin per picklist (maks MAKS_PESANAN_PICKLIST, dipecah
kalau lebih). Tidak ada validasi SKU sejenis (multi-SKU per pesanan boleh). Pesanan yang jam
pesannya (WIB) di atas jam cutoff skenario (Lazada > jam 14.00, GTL/SiCepat > jam 15.00)
ditahan dulu, baru diproses otomatis setelah jam 16.00 (lihat JAM_CUTOFF_URGENT_LAZADA/
JAM_CUTOFF_URGENT_GTL_SICEPAT, JAM_LANJUT_URGENT & _saring_jam_urgent()). **Alur berdiri
sendiri** - dipanggil HANYA lewat main.py --urgent, TIDAK otomatis dipanggil oleh alur 1
(--label --jalankan). Kalau perlu urgent diproses lebih dulu, itu harus dijalankan manual
terpisah sebelum --label --jalankan (lihat README bagian "Picklist urgent"). Label KEDUA
skenario (Lazada maupun GTL/SiCepat) disimpan di subfolder `URGENT` di dalam folder sesi
(mis. `label-pengiriman/2026-10-02/1/URGENT/`) - lihat SUBFOLDER_URGENT, parameter
`subfolder` di lanjutkan_picklist().

Alur 3 - picklist sisa reguler (fungsi rencana_reguler()/proses_reguler()), dijalankan
SETELAH alur 1: lintas SKU, channel TikTok Shop ("Shop | Tokopedia" TT-... & "TOKOPEDIA" TP-...) & Shopee, 1 kurir
per proses lewat parameter `kurir` (J&T atau SPX, sama seperti alur 1), yang
BUKAN bagian SKU spesial (dikecualikan lewat resi_spesial_semua) - dipecah 2 picklist: 1 SKU
1 qty, dan kombinasi (qty > 1). Sama seperti alur 2: lintas SKU, maks MAKS_PESANAN_PICKLIST
per picklist. Label bagian "1 qty" disimpan di subfolder `SATUAN`, bagian "kombinasi" di
subfolder `KOMBINASI` (lihat SUBFOLDER_SATUAN/SUBFOLDER_KOMBINASI) - dengan --kurir disisipi
awalan JNT_/SPX_ sama seperti TAG_SPESIAL (mis. `JNT_SATUAN`/`SPX_KOMBINASI`).

Alur 4 - picklist Shopee Pagi (fungsi rencana_shopee_pagi()/proses_shopee_pagi()), dijalankan
MANUAL 1x sehari (mis. jam 13:00), BUKAN bagian alur otomatis main.py --label --jalankan:
lintas SKU, channel Shopee saja, pesanan yang jam pesannya (WIB) maksimal jam 12 siang hari
ini (JAM_CUTOFF_SHOPEE_PAGI) - digabung jadi 1 picklist, maks MAKS_PESANAN_PICKLIST.

Alur 5 - picklist J&T Resi Siang (fungsi rencana_jnt_siang()/proses_jnt_siang()), dijalankan
MANUAL 1x sehari (mis. jam 15:00), BUKAN bagian alur otomatis main.py --label --jalankan:
sama pola dengan alur 4, tapi channel TikTok Shop saja, kurir J&T saja, pesanan yang jam
pesannya (WIB) maksimal jam 15 siang hari ini (JAM_CUTOFF_JNT_SIANG) - digabung jadi 1
picklist, maks MAKS_PESANAN_PICKLIST. Aturan bisnis J&T: pesanan TikTok Shop wajib keluar
lewat J&T digabung 1 picklist paling lambat jam 15:00 (lihat docs/jadwal-proses.md).

Alur 2, 3, 4 & 5 berbagi _proses_channel_batch() (buat picklist -> langkah 3-6), beda cuma
sumber datanya (ambil_pesanan_channel(), ambil_pesanan_reguler()+pisah_reguler(),
ambil_pesanan_shopee_pagi(), atau ambil_pesanan_jnt_siang()) dan label yang dipakai untuk
nama file/kolom SKU di riwayat (nama skenario, bukan SKU asli).

Mode uji (rencana*(), default lewat main.py tanpa --jalankan) hanya membaca data (langkah 1)
dan menampilkan rencana. Langkah 2-6 hanya dijalankan lewat proses*()/lanjutkan() (main.py
--jalankan).
"""
from __future__ import annotations

import contextlib
import csv
import json
import logging
import os
import re
import threading
import time
from urllib.parse import urlsplit, urlunsplit
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

import jaringan
import jubelio
import metrik
import peringatan_gagal
import peringatan_picklist
import pemutus_arus
import peringatan_resi
import rekap_master_excel
from sku_spesial import (AWALAN_SPX_INSTANT, AWALAN_JNT_NDD, AWALAN_KOMPONEN_DIABAIKAN, BLOK_RAK, GABUNGAN_BLOK, KURIR_DIIZINKAN,
                         LABEL_RAK_LAINNYA, MIN_RESI, PECAH_SATUAN_PER_SUB_BLOK, TINGKAT_BLOK, TINGKAT_LORONG,
                         TINGKAT_SUB_BLOK, blok_induk, kedalaman_kelompok, kunci_urut_kelompok,
                         kunci_urut_spesial, label_kelompok, label_sub_blok, lorong_rak, potong_tingkat, sku_dikecualikan_spesial,
                         sub_blok_rak, tingkat_pecah_satuan)

# Host server report (Telerik) Jubelio, urut dari yang dicoba PERTAMA. report.jubelio.com lebih
# stabil; report-prod.jubelio.com (host bawaan URL dari API Jubelio) sering bermasalah (410/504/
# dokumen macet), jadi dipakai sebagai cadangan. unduh_label() menjalankan SELURUH alur
# (halaman -> client -> dokumen -> unduh) di SATU host per percobaan, lalu berganti host di
# percobaan berikutnya.
HOST_REPORT = ("report.jubelio.com", "report-prod.jubelio.com")
HOST_REPORT_UTAMA = HOST_REPORT[0]
KURIR_FILTER = ["j&t", "spx"]           # nilai filter kurir di web Jubelio
# Pemisahan J&T/SPX saat proses (dipakai TIPE 2 & TIPE 3 - lihat src/alur.py &
# docs/jadwal-proses.md): nilai --kurir CLI ("jnt"/"spx") -> nilai filter kurir Jubelio.
# Alur harian SELALU memakai "jnt" atau "spx" (J&T & SPX dipisah, main.py mewajibkan --kurir);
# kurir=None (keduanya) hanya untuk pemanggil internal/tes.
#
# "spx-hemat"/"spx-standard" (mode EVENT, proses-event.bat - lihat docs/jadwal-proses.md): varian
# SPX dipisah sendiri-sendiri. Nilai filter `couriers[]` Jubelio TIDAK membedakan huruf besar/
# kecil dan memakai pencocokan sebagian teks, jadi harus selengkap "spx hemat" (bukan "hemat"
# saja - ikut menangkap "J&T Express Hemat"); sniff 2026-10-08 & uji langsung API.
#
# "spx-hemat-pagi" = SPX Hemat untuk Shopee Pagi mode event (pesanan jam pesan <= 12:00 saja -
# lihat KURIR_BERBATAS): filter kurirnya SAMA dengan "spx-hemat", tapi diberi kunci sendiri
# supaya tag/subfolder/label/nama file-nya TERPISAH dari SPX Hemat sisa hari (SPXHEMATPAGI_*).
#
# J&T NEXT-DAY DELIVERY (NDD) dipisah di mode event: "jnt-ndd" = hanya NDD; "jnt-event" = nilai
# --kurir jnt + --event (diterjemahkan main.terapkan_kurir_event()) = filter "j&t" yang SAMA dengan
# "jnt" tetapi NDD dibuang di sisi klien (KURIR_KECUALI_SHIPPER), supaya jenis J&T lain yang
# belum dikenal tetap ikut (bukan didaftar satu per satu). "jnt" polos (harian) tetap menyertakan NDD.
KURIR_PILIHAN = {"jnt": "j&t", "spx": "spx", "spx-hemat": "spx hemat",
                 "spx-hemat-pagi": "spx hemat", "spx-standard": "spx standard",
                 "jnt-event": "j&t", "jnt-ndd": "j&t express next-day delivery",
                 "jnt-kemarin": "j&t", "spx-kemarin": "spx"}
# Mode event, langkah "Kemarin": pesanan yang jam pesannya SEBELUM hari ini 00.00 WIB (kemarin dan lebih lama).
# Kurirnya sengaja DIGABUNG: J&T termasuk NDD, SPX = Hemat + Standard + lainnya (SPX Instant tetap punya
# langkah sendiri). Folder/label sendiri (JNTKEMARIN_*, SPXKEMARIN_*).
KURIR_KEMARIN = ("jnt-kemarin", "spx-kemarin")
KURIR_KECUALI_SHIPPER = {"jnt-event": AWALAN_JNT_NDD}


def _spx_instant(o: dict) -> bool:
    return str(o.get("shipper", "")).upper().startswith(AWALAN_SPX_INSTANT)


def _buang_kurir_kecuali(pesanan: list[dict], kurir: str | None) -> list[dict]:
    """Saringan sisi klien untuk alur spesial/satuan/kombinasi/Shopee Pagi: buang SPX Instant (selalu - punya
    langkah sendiri) dan shipper berawalan KURIR_KECUALI_SHIPPER[kurir] (NDD untuk jnt-event)."""
    pesanan = [o for o in pesanan if not _spx_instant(o)]
    kecuali = KURIR_KECUALI_SHIPPER.get(kurir) if kurir else None
    if not kecuali:
        return pesanan
    return [o for o in pesanan if not str(o.get("shipper", "")).upper().startswith(kecuali)]
# Penanda di nama file label PDF DAN nama subfolder tempat labelnya disimpan
# (folder_label / tag), HANYA untuk picklist SKU spesial (Alur 1 - proses()/
# lanjutkan_picklist() dipanggil dari proses()); lanjutkan() (--lanjut) hanya memakainya kalau
# diberi --tag, yang sudah tercantum di Catatan TERHENTI (lihat perintah_lanjut()). Kalau
# --kurir jnt/spx dipakai di alur 1, tag disisipi awalan KURIR_LABEL_FILE (mis.
# "JNT_SPESIAL"/"SPX_SPESIAL") supaya nama file & subfolder J&T dan SPX tidak bercampur -
# lihat proses().
TAG_SPESIAL = "SPESIAL"

# Subfolder tempat label disimpan di dalam folder sesi (folder_label), untuk Alur 2
# (urgent) & Alur 3 (reguler) - BEDA dengan TAG_SPESIAL di atas: hanya memengaruhi lokasi
# file, nama file PDF tidak ikut disisipi penanda ini (lihat parameter `subfolder` di
# lanjutkan_picklist(), beda dari `tag`). Tujuannya supaya tim gudang bisa menyortir fisik
# print-out Lazada/GTL-SiCepat (urgent), 1 qty reguler (satuan), dan kombinasi/multi-qty
# reguler (kombinasi) tanpa harus baca nama file satu-satu.
SUBFOLDER_URGENT = "URGENT"            # Alur 2: Lazada, GTL-SiCepat & JNE-LEX (semua skenario)
SUBFOLDER_SPX_INSTANT = "SPX_INSTANT"     # Alur 2: SPX Instant (dipisah supaya dicetak & dikirim lebih dulu)
SUBFOLDER_SPX_STANDARD = "SPX_STANDARD"   # Alur 6 (event): SPX Standard per blok (SKU spesialnya TERPISAH, lihat bawah)
# SKU spesial SPX Standard (seharian & pagi) wajib terpisah dari SPX Standard per blok supaya tidak tercampur
# saat dicetak (jenis cetak spx-standard-spesial). Sesi sebelum 2026-12-12 menaruhnya di SPX_STANDARD (seharian)
# dan SPX-PAGI-SPESIAL (pagi) - print_spesial.py masih mengenalinya lewat nama file.
SUBFOLDER_SPX_STANDARD_SPESIAL = "SPX-STANDARD-SPESIAL"
SUBFOLDER_SPX_PAGI_SPESIAL = "SPX-PAGI-SPESIAL"   # Alur 4: SKU spesial Shopee Pagi (SPX <= 12.00), dipisah dari SPX_PAGI
SUBFOLDER_GTL_SPESIAL = "GTL_SICEPAT_SPESIAL"   # Alur 2: SKU spesial GTL-SiCepat (dipisah dari URGENT supaya mudah dicetak bulk)
SUBFOLDER_SATUAN = "SATUAN"            # Alur 3 bagian "1qty" (1 SKU qty 1, bukan spesial)
SUBFOLDER_KOMBINASI = "KOMBINASI"      # Alur 3 bagian "kombinasi" (qty > 1 / multi-baris)
SUBFOLDER_SPX_PAGI = "SPX_PAGI"        # Shopee Pagi (SPX <= 12.00), nama file tetap SHOPEE-PAGI-*
SUBFOLDER_SPX_PAGI_SATUAN = "SPXPAGI_SATUAN"        # Alur 4: satuan (1 qty) Shopee Pagi - folder satuan per kurir, ikut pilah_satuan
SUBFOLDER_JNT_SIANG_SPESIAL = "JNT-SIANG-SPESIAL"   # Alur 5: SKU spesial J&T Resi Siang (dipisah supaya mudah dicetak bulk)
SUBFOLDER_JNT_SIANG_SATUAN = "JNTSIANG_SATUAN"      # Alur 5: satuan (1 qty) J&T Resi Siang - folder satuan per kurir, ikut pilah_satuan
SUBFOLDER_JNT_SIANG = "JNT_SIANG"      # J&T Resi Siang (TikTok Shop <= 15.00), nama file JNT-SIANG-*


def _filter_kurir(kurir: str | None, gabungan: list[str]) -> list[str]:
    return [KURIR_PILIHAN[kurir]] if kurir else gabungan
# SKU bundle (paket) yang boleh diproses sebagai SKU spesial: hanya yang namanya
# mengandung "PTAA" (mis. T01-PTAA-5). Bundle lain (PTAE, PTAD, BKAG, dst) TIDAK
# boleh jadi picklist spesial - baru diketahui bundle atau bukan lewat bundle_item_id
# saat items-to-pick (lihat _cek_item()), bukan dari nama SKU-nya sendiri.
SKU_BUNDLE_DIIZINKAN = "ptaa"
# Tipe pesanan yang diproses (sniff 29-09-2026). "kilat" (pengiriman kilat)
# sengaja dikeluarkan karena tipe itu tidak diproses lewat alur ini.
TIPE_PESANAN_FILTER = ["umum", "prioritas", "po", "dropshipper", "kirim_hari_ini",
                       "cod", "multi_location", "multi_package"]
PESAN_SUDAH_DIPAKAI = "sudah dipakai di transaksi lain"
# HTTP 500 berisi kode Postgres 23505 (unique violation) saat buat picklist: biasanya request PERTAMA
# (yang timeout) ternyata masih berjalan/sudah selesai di server, sehingga kirim ulang bertabrakan
# (insiden 2026-12-15: 3 picklist spesial gagal, nomor terlompat, picklist terbentuk tanpa tercatat).
KODE_DATA_GANDA = "23505"
JEDA_CEK_PICKLIST_TERBENTUK_S = 15      # beri waktu request yang timeout menyelesaikan diri di server
JANGKAUAN_CARI_MUNDUR = 10              # nomor di bawah "terakhir" yang ikut dipindai (proses lain bisa menggeser catatan)
JANGKAUAN_CARI_MAJU = 30

# Picklist urgent per channel/kurir (lintas SKU) - alur berdiri sendiri, lihat catatan "Alur 2"
# di docstring atas (TIDAK otomatis dipanggil sebelum picklist SKU spesial).
CHANNEL_ID_LAZADA = 4
# Kurir GTL & SiCepat = urgent apa pun channel-nya (TIDAK dibatasi channel Tokopedia): sniff
# 29-09-2026 channel_id dari core-api/marketplace/all-channel, 128 = TOKOPEDIA asli, 131076 =
# "Shop | Tokopedia" (logo TikTok, BUKAN Tokopedia asli, lihat CHANNEL_ID_TIKTOK_SHOP) - kedua
# channel itu sama-sama urgent kalau kurirnya GTL/SiCepat, jadi filter channel sengaja
# DILEPAS di sini, cukup filter kurir.
KURIR_FILTER_URGENT_GTL_SICEPAT = ["gtl", "sicepat"]
KURIR_FILTER_URGENT_JNE_LEX = ["jne", "lex"]
# SPX Instant ("SPX Instant" & "SPX Instant Prioritas"): langkah tersendiri, PALING AWAL di kelompok urgent (sebelum
# langkah Shopee mana pun), tanpa jam tunda & tanpa filter tipe pesanan supaya tidak ada yang terbuang diam-diam,
# diproses di semua jam. Pesanan Instant TIDAK PERNAH diminta resinya (tidak "Siap Kirim"), hanya cetak label
# (PDF berbarcode nomor pesanan) - lihat _spx_instant() di langkah 5.
NAMA_URGENT_SPX_INSTANT = "SPX-Instant"
KURIR_FILTER_URGENT_SPX_INSTANT = [AWALAN_SPX_INSTANT.lower()]
MAKS_PESANAN_PICKLIST = 200             # gabung sebanyak mungkin, pecah kalau lebih dari ini
# Jam tunda per skenario urgent (WIB, HARI INI): pesanan yang jam pesannya di atas jam ini
# belum "mendesak" - sengaja DITAHAN dulu (tidak masuk picklist) sampai JAM_LANJUT_URGENT,
# bukan dibuang. Kebijakan tim: Lazada ditahan di atas jam 14.00, GTL/SiCepat ditahan di atas
# jam 15.00 - keduanya baru dilanjutkan otomatis setelah jam 16.00 (lihat JAM_LANJUT_URGENT &
# _saring_jam_urgent()). Pesanan tanpa transaction_date TIDAK ditahan (lebih aman langsung
# diproses daripada tidak pernah tercek lagi).
JAM_CUTOFF_URGENT_LAZADA = 14
JAM_CUTOFF_URGENT_GTL_SICEPAT = 15
# Setelah jam ini (WIB), jam tunda di atas diabaikan sepenuhnya - proses_urgent()/
# rencana_urgent() berikutnya memproses SEMUA pesanan termasuk yang tadinya ditahan (selaras
# dengan jadwal tim: proses-harian.bat TIPE 1 jam 16.00, lihat docs/jadwal-proses.md).
JAM_LANJUT_URGENT = 16
# GTL-SiCepat (lintas channel, volumenya besar) dipecah per BLOK rak gudang (sama pola
# dengan bagian "kombinasi" picklist sisa reguler, lihat _kelompok_kombinasi_per_blok() -
# live API ready-to-process dibatasi channel_ids/couriers skenario ini, bukan
# CHANNEL_IDS_REGULER/KURIR_FILTER_REGULER). Lazada (volume kecil) TETAP 1 picklist gabungan
# seperti semula - elemen ke-5 tuple ini (`per_blok`) yang membedakan.
BAGIAN_SPESIAL, BAGIAN_SATUAN = "spesial", "satuan"   # bagian J&T Resi Siang & satuan Shopee Pagi
MODE_GTL_SPESIAL = "spesial"   # nilai `per_blok` skenario: hanya SKU spesial, tanpa pecah blok
SKENARIO_URGENT = [
    (NAMA_URGENT_SPX_INSTANT, None, KURIR_FILTER_URGENT_SPX_INSTANT, None, False),
    ("Lazada", [CHANNEL_ID_LAZADA], None, JAM_CUTOFF_URGENT_LAZADA, False),
    # SKU spesial GTL-SiCepat (>= MIN_RESI pesanan/SKU, lihat pisah_spesial_per_sku()) DULU, di langkah
    # tersendiri sebelum "GTL-SiCepat" per blok; mode "spesial" hanya membuat picklist per SKU.
    ("GTL-SiCepat-Spesial", None, KURIR_FILTER_URGENT_GTL_SICEPAT, JAM_CUTOFF_URGENT_GTL_SICEPAT,
     MODE_GTL_SPESIAL),
    ("GTL-SiCepat", None, KURIR_FILTER_URGENT_GTL_SICEPAT, JAM_CUTOFF_URGENT_GTL_SICEPAT, True),
    # Kurir di luar J&T/SPX/GTL/SiCepat (JNE-MP, LEX ID) tidak punya alur lain -> 1 picklist
    # gabungan lintas channel, TANPA jam tunda (jam_cutoff None). Lazada jalan duluan, jadi LEX ID
    # milik Lazada sudah diambil skenario Lazada; ini hanya sisanya.
    ("JNE-LEX", None, KURIR_FILTER_URGENT_JNE_LEX, None, False),
]

# Picklist "sisa reguler" (lintas SKU, dibuat SETELAH picklist SKU spesial selesai): pesanan
# channel TikTok Shop & Shopee, kurir J&T/SPX, yang BUKAN bagian dari SKU spesial hari itu.
# channel_id 131076 = "Shop | Tokopedia" di Jubelio, itu nama lain TikTok Shop (nomor pesanan
# TT-...). Channel_id 128 = "TOKOPEDIA" (nomor pesanan TP-..., toko "(TTS)") JUGA marketplace
# TikTok-Tokopedia dengan label & aturan pengiriman yang sama, jadi ikut alur reguler/J&T Siang
# (dulu terlewat: insiden 09/10/2026 - 2 resi wajib keluar TP-... tidak pernah masuk picklist).
CHANNEL_ID_TIKTOK_SHOP = 131076
CHANNEL_ID_TOKOPEDIA = 128
CHANNEL_ID_SHOPEE = 64
CHANNEL_IDS_TIKTOK_TOKOPEDIA = [CHANNEL_ID_TIKTOK_SHOP, CHANNEL_ID_TOKOPEDIA]
CHANNEL_IDS_REGULER = CHANNEL_IDS_TIKTOK_TOKOPEDIA + [CHANNEL_ID_SHOPEE]
KURIR_FILTER_REGULER = ["j&t", "spx"]
LABEL_REGULER_1QTY = "1QTY-REGULER"     # 1 SKU, qty 1, tidak spesial
LABEL_REGULER_KOMBINASI = "KOMBINASI-REGULER"   # sisanya (multi-baris/qty>1), tidak spesial

# Picklist lintas SKU (1qty & kombinasi reguler, urgent GTL-SiCepat, Shopee Pagi, J&T Siang, SPX
# Standard) dipecah per BLOK rak gudang (BLOK_RAK di sku_spesial.py, urutan A-D = urutan pembuatan),
# label "BLOK-A".."BLOK-D" - lihat docs/desain-pecah-per-blok-rak.md.
MAKS_KOMBINASI_PER_PANGGILAN = 40        # batasi panjang query combination[] per request

# Picklist "Shopee Pagi" (lintas SKU): dijalankan MANUAL, 1x sehari jam 13:00 - bukan bagian
# alur otomatis --label --jalankan. Semua pesanan channel Shopee yang jam pesannya (WIB)
# maksimal jam 12:00 HARI INI, digabung jadi 1 picklist (dipecah kalau > MAKS_PESANAN_PICKLIST).
JAM_CUTOFF_SHOPEE_PAGI = 12
LABEL_SHOPEE_PAGI = "SHOPEE-PAGI"
# Satuan Shopee Pagi: label memuat "1QTY-REGULER-BLOK-<x>" supaya pilah_satuan.nama_kelompok() mengenali kelompok raknya
LABEL_SHOPEE_PAGI_SATUAN = "SPXPAGI-1QTY-REGULER"
# Hanya kurir SPX yang ikut (sesuai namanya "SPX Resi Pagi"): pesanan Shopee kurir lain tidak
# ikut picklist ini - mereka diproses alur reguler biasa (KURIR_FILTER_REGULER).
KURIR_FILTER_SHOPEE_PAGI = ["spx"]
WIB = ZoneInfo("Asia/Jakarta")

# Picklist "J&T Resi Siang" (lintas SKU): dijalankan MANUAL, 1x sehari jam 15:00 - bukan
# bagian alur otomatis --label --jalankan. Aturan bisnis J&T: pesanan channel TikTok Shop
# yang wajib keluar hari itu lewat kurir J&T harus digabung jadi 1 picklist paling lambat
# jam 15:00 (supaya tidak tercampur pesanan yang masuk setelah jam 15:00) - sejajar dengan
# Shopee Pagi (SPX ≤ 12:00) tapi beda channel (TikTok Shop, bukan Shopee), beda kurir
# (difilter J&T saja - SPX di channel TikTok Shop TIDAK ikut aturan ini) dan beda jam
# cutoff. Lihat docs/jadwal-proses.md bagian "J&T Resi Siang".
JAM_CUTOFF_JNT_SIANG = 15
LABEL_JNT_SIANG = "JNT-SIANG"
# Satuan J&T Siang: label memuat "1QTY-REGULER-BLOK-<x>" supaya pilah_satuan.nama_kelompok() mengenali kelompok raknya
LABEL_JNT_SIANG_SATUAN = "JNTSIANG-1QTY-REGULER"

MAKS_COBA_PICKLIST = 3
# Langkah 3-6 (tunggu picking selesai, minta resi, unduh PDF - lihat lanjutkan_picklist())
# paling banyak menghabiskan waktu TUNGGU (bukan HTTP), jadi proses() menjalankannya BERSAMAAN
# antar SKU lewat ThreadPoolExecutor - picklist (langkah 1-2) TETAP dibuat berurutan dulu
# (lihat proses()) karena deteksi picklist terlompat (peringatan_picklist.ambil_nomor_hilang())
# butuh urutan pasti nomor picklist yang baru dibuat.
MAKS_WORKER_PARALEL = 5
# Prefetch pencarian pesanan per SKU spesial di proses(): sebanyak ini SKU berikutnya dicari (cari_pesanan, hanya
# BACA) selagi picklist SKU sebelumnya dibuat; pembuatan picklist TETAP serial (urutan nomor PICK).
JENDELA_PREFETCH_SKU = 4
TUNGGU_PICKING_S = 90                   # batas tunggu status FINISH_PICK
STATUS_BATAL_PICKING = ("CANCELED", "REQUEST_CANCEL")   # item ini tidak akan pernah FINISH_PICK
TUNGGU_FINISH_PICK_S = 90               # batas tunggu pesanan muncul di Picking > Selesai
TUNGGU_RESI_S = 180                     # batas tunggu semua nomor resi keluar
JEDA_RESI_S = 3.5                       # jeda polling resi (sama dengan web)
JEDA_RESI_LAMA_S = 7                    # jeda polling setelah menunggu > AMBANG_RESI_LAMA_S (resi yang macet)
AMBANG_RESI_LAMA_S = 60
TUNGGU_RESI_MACET_S = int(os.environ.get("TUNGGU_RESI_MACET_S", 45))   # berhenti menunggu kalau sebagian sudah
                                        # dapat resi tapi sisanya tidak maju selama ini (0 = mati); sisanya jadi
                                        # resi susulan (insiden 2026-12-15: 39 picklist menahan 180 dtk)
MAKS_POLLING_RESI = 6                   # request resi BERSAMAAN (menunggu/tidur tidak dihitung)
# pencarian ID pesanan per blok rak (read-only; 66 kelompok lorong ~12 dtk dengan 5 pekerja)
MAKS_PARALEL_ID_BLOK = int(os.environ.get("MAKS_PARALEL_ID_BLOK", 8))
MAKS_MENUNGGU_RESI = 64                 # picklist yang boleh MENUNGGU resi bersamaan (thread tidur, murah)
# Dokumen label NORMALNYA jadi dalam hitungan detik: 613 label 02-06/10/2026 (selisih jam di
# nama file vs waktu file ditulis = seluruh unduh_label()) median 3-5 detik, PALING LAMA 25,5
# detik - termasuk label 198 halaman (7,2 detik), jadi ukuran label bukan penyebab lambat.
# Dokumen yang belum jadi setelah TUNGGU_PDF_S praktis MACET di node report-prod-nya (insiden
# 2026-10-06: dulu ditunggu 180 detik lalu HTML5 180 detik lagi di client/node yang SAMA =
# 6 menit sia-sia per picklist, menahan seluruh langkah urgent/reguler yang berurutan) ->
# unduh_label() mengulang dari awal dengan client baru, sama seperti 410 Expired.
TUNGGU_PDF_S = 45
TUNGGU_INFO_DOKUMEN_S = 30              # batas 1 request cek status dokumen (biasanya instan)
TUNGGU_UNDUH_PDF_S = 30                 # batas tunggu request unduh dokumen PDF itu sendiri
TUNGGU_LABEL_S = 240                    # batas total coba ulang label (410 Expired/dokumen macet)
JEDA_COBA_LABEL_S = 5
# Koneksi putus di tengah request (mis. RemoteDisconnected) - ulangi request YANG SAMA
# beberapa kali sebelum menyerah, supaya 1 kedipan koneksi tidak menggagalkan seluruh
# picklist (operator harus --lanjut manual). Dipasang di Klien._kirim(), dipakai semua
# request keluar (get/post/report_get/report_post) - jadi retry-nya tepat di titik
# request yang gagal, bukan mengulang dari awal langkah 3-6.
# Sejak 2026-12 jumlah percobaan & jeda dipegang jaringan.py (backoff bertahap, tunggu koneksi pulih,
# batas total 120 dtk); request yang MENGUBAH data hanya diulang kalau pasti belum terkirim.
MAKS_COBA_KONEKSI = jaringan.MAKS_COBA
JEDA_COBA_KONEKSI_S = jaringan.JEDA_AWAL_S
# Request (termasuk semua percobaan ulangnya) yang lebih lama dari ini dicatat ke metrik (jenis http_lambat)
BATAS_HTTP_LAMBAT_S = 5.0
# HTTP 502/503/504 dari report-prod (mis. "Halaman label gagal dibuka (HTTP 504)" saat server
# report Jubelio kelebihan beban, insiden 2026-10-06) - diulang dengan jatah MAKS_COBA_KONEKSI
# yang sama. HANYA untuk report_get()/report_post(): request report-prod cuma membuat objek
# render sementara (client/instance/dokumen) jadi aman diulang, BEDA dengan POST ke API utama
# (mis. buat picklist) yang bisa saja sudah diproses walau gateway membalas 504 -> picklist ganda.
KODE_GATEWAY_SEMENTARA = (502, 503, 504)
# HTTP 429 (Too Many Requests) dari Jubelio - lihat jubelio.MAKS_COBA_429/_kirim_dengan_retry429
# untuk latar belakang (kejadian 03-10-2026: 26+ picklist SKU spesial berturut-turut bikin
# Jubelio membatasi laju). Dipasang di sini juga karena Klien dipakai untuk picklist/resi/label,
# bukan cuma ambil_nilai_pesanan.
MAKS_COBA_429 = jubelio.MAKS_COBA_429
JEDA_COBA_429_S = jubelio.JEDA_COBA_429_S

KOLOM_RIWAYAT = ["Waktu", "SKU", "No Picklist", "Total Pesanan", "Resi Keluar",
                 "File Label", "Catatan", "Durasi"]

# Detail resi SKU spesial (1 file per sesi, di folder_label - lihat catat_detail_spesial()):
# dipakai HANYA utk picklist ber-tag TAG_SPESIAL (Alur 1), 1 baris per pesanan yang resinya
# BENAR-BENAR keluar & labelnya berhasil diunduh (bukan yang batal/belum dapat resi - itu
# sudah ditangani peringatan_resi.py). Kalau dari 1 picklist SKU spesial jumlah baris itu
# masih >= MIN_RESI, SKU-nya tetap sah spesial -> NAMA_DETAIL_SPESIAL. Kalau < MIN_RESI
# (mis. sebagian resi di picklist itu ternyata batal/request-cancel saat proses, jadi yang
# benar-benar tercetak cuma 1-2) -> SKU itu gugur jadi tidak spesial lagi, tapi baris yang
# sudah tercetak labelnya tetap dicatat, ke file BEDA (NAMA_DETAIL_BUKAN_SPESIAL) supaya bisa
# dipisah saat memilah resi fisik.
NAMA_DETAIL_SPESIAL = "detail-resi-spesial.xlsx"
NAMA_DETAIL_BUKAN_SPESIAL = "detail-resi-bukan-spesial.xlsx"
KOLOM_DETAIL_SPESIAL = ["No Picklist", "SKU", "No Pesanan", "No Resi"]

# SKU spesial urgent GTL-SiCepat (lihat pisah_spesial_per_sku()): label/nama file picklistnya
# "GTL-SICEPAT-SPESIAL-<SKU>" (tetap cocok pola cetak jenis gtl-sicepat), detail resinya ke file
# tersendiri di folder sesi (SKU di kolom "SKU" = SKU asli, bukan label).
AWALAN_LABEL_GTL_SPESIAL = "GTL-SICEPAT-SPESIAL-"
NAMA_DETAIL_SPESIAL_GTL = "detail-resi-spesial-gtl-sicepat.xlsx"


# SKU spesial Shopee Pagi (SPX <= 12.00, --shopee-pagi): label "SHOPEE-PAGI-SPESIAL-<SKU>", folder
# SUBFOLDER_SPX_PAGI_SPESIAL, detail resi detail-resi-spesial-spx-pagi.xlsx.
AWALAN_LABEL_SPX_PAGI_SPESIAL = "SHOPEE-PAGI-SPESIAL-"
NAMA_DETAIL_SPESIAL_SPX_PAGI = "detail-resi-spesial-spx-pagi.xlsx"   # DI DALAM folder SUBFOLDER_SPX_PAGI_SPESIAL

# SKU spesial J&T Resi Siang (--jnt-siang --spesial-saja): label "JNT-SIANG-SPESIAL-<SKU>", folder
# SUBFOLDER_JNT_SIANG_SPESIAL, detail resi detail-resi-spesial-jnt-siang.xlsx DI DALAM folder itu.
AWALAN_LABEL_JNT_SIANG_SPESIAL = "JNT-SIANG-SPESIAL-"
NAMA_DETAIL_SPESIAL_JNT_SIANG = "detail-resi-spesial-jnt-siang.xlsx"

# SKU spesial SPX Standard (mode event, `--spx-standard --spesial-saja`): seharian label
# "SPX-STANDARD-SPESIAL-<SKU>", versi pagi "SHOPEE-PAGI-SPX-STANDARD-SPESIAL-<SKU>"; KEDUANYA di
# SUBFOLDER_SPX_STANDARD_SPESIAL (jenis cetak spx-standard-spesial, terpisah dari spx-standard & spx-pagi-spesial).
AWALAN_LABEL_SPX_STANDARD_SPESIAL = "SPX-STANDARD-SPESIAL-"
AWALAN_LABEL_SPX_STANDARD_PAGI_SPESIAL = "SHOPEE-PAGI-SPX-STANDARD-SPESIAL-"
NAMA_DETAIL_SPESIAL_SPX_STANDARD = "detail-resi-spesial-spx-standard.xlsx"   # DI DALAM folder SUBFOLDER_SPX_STANDARD_SPESIAL

# awalan label picklist SPESIAL bersubfolder sendiri -> (subfolder, path detail resi relatif folder sesi)
SPESIAL_TERPISAH = {
    AWALAN_LABEL_GTL_SPESIAL: (SUBFOLDER_GTL_SPESIAL, NAMA_DETAIL_SPESIAL_GTL),
    AWALAN_LABEL_SPX_PAGI_SPESIAL: (SUBFOLDER_SPX_PAGI_SPESIAL,
                                    f"{SUBFOLDER_SPX_PAGI_SPESIAL}/{NAMA_DETAIL_SPESIAL_SPX_PAGI}"),
    AWALAN_LABEL_JNT_SIANG_SPESIAL: (SUBFOLDER_JNT_SIANG_SPESIAL,
                                     f"{SUBFOLDER_JNT_SIANG_SPESIAL}/{NAMA_DETAIL_SPESIAL_JNT_SIANG}"),
    AWALAN_LABEL_SPX_STANDARD_SPESIAL: (SUBFOLDER_SPX_STANDARD_SPESIAL,
                                        f"{SUBFOLDER_SPX_STANDARD_SPESIAL}/{NAMA_DETAIL_SPESIAL_SPX_STANDARD}"),
    AWALAN_LABEL_SPX_STANDARD_PAGI_SPESIAL: (SUBFOLDER_SPX_STANDARD_SPESIAL,
                                             f"{SUBFOLDER_SPX_STANDARD_SPESIAL}/{NAMA_DETAIL_SPESIAL_SPX_STANDARD}"),
}


def _spesial_terpisah(label: str | None) -> tuple[str, str, str] | None:
    """(awalan, subfolder, nama file detail) kalau `label` picklist SPESIAL bersubfolder sendiri
    (lihat SPESIAL_TERPISAH), selain itu None."""
    for awalan, (subfolder, detail) in SPESIAL_TERPISAH.items():
        if label and label.upper().startswith(awalan):
            return awalan, subfolder, detail
    return None


def detail_spesial_terpisah(nama_file: str | None, picklist_no: str,
                            baris_ada_resi: list[dict]) -> tuple[str, list[dict]] | None:
    """(nama file detail, baris) untuk picklist SKU spesial bersubfolder sendiri (GTL-SiCepat /
    Shopee Pagi - nama file label diawali salah satu awalan SPESIAL_TERPISAH), None untuk
    picklist lain atau kalau tak ada resi keluar. Dipakai lanjutkan_picklist() &
    pulihkan_picklist() supaya jalur lanjut/pemulihan ikut menulis detail."""
    info = _spesial_terpisah(nama_file)
    if not baris_ada_resi or not info:
        return None
    sku = nama_file[len(info[0]):]
    nama_detail = info[2]
    if len(baris_ada_resi) < MIN_RESI:      # sama seperti NAMA_DETAIL_BUKAN_SPESIAL: SKU gugur jadi tidak spesial
        folder, _, dasar = nama_detail.rpartition("/")
        nama_detail = (folder + "/" if folder else "") + dasar.replace("detail-resi-spesial", "detail-resi-bukan-spesial", 1)
    return nama_detail, [
        {"No Picklist": picklist_no, "SKU": sku, "No Pesanan": r.get("salesorder_no"),
         "No Resi": r.get("tracking_no")} for r in baris_ada_resi]


def nama_detail_per_kurir(nama_dasar: str, tag: str | None) -> str:
    """Nama file detail resi untuk `tag` picklist: kalau --kurir jnt/spx dipakai (tag diawali
    JNT_/SPX_, lihat _tag_spesial()) disisipi akhiran kurir sebelum ekstensi, mis.
    detail-resi-spesial.xlsx -> detail-resi-spesial-jnt.xlsx, supaya resi J&T dan SPX
    tidak bercampur di 1 file. Tanpa kurir (picklist lama gabungan, lewat --lanjut) nama dasar
    apa adanya."""
    for kode in KURIR_KODE_FILE_SEMUA.values():
        if tag and tag.startswith(f"{kode}_"):
            dasar, ekstensi = nama_dasar.rsplit(".", 1)
            return f"{dasar}-{kode.lower()}.{ekstensi}"
    return nama_dasar

log = logging.getLogger("sku-spesial")


class ProsesError(RuntimeError):
    pass


class Lewati(Exception):
    """SKU tidak diproses (bukan error sistem), mis. pesanan tersisa < MIN_RESI."""


class DokumenMacet(ProsesError):
    """Dokumen label report-prod belum jadi setelah TUNGGU_PDF_S - lihat unduh_label()."""


# ============================================================== koneksi
# Login ulang otomatis saat Jubelio membalas HTTP 401 di tengah proses (insiden 2026-11-11: "Invalid
# credentials" ~11 menit setelah login menghentikan 1 picklist). Diisi main.login() (tanpa itu, 401 dikembalikan
# apa adanya seperti dulu). Maks MAKS_LOGIN_ULANG per Klien supaya tidak berputar kalau kredensial memang salah.
MAKS_LOGIN_ULANG = 3

# Timeout baca per request (detik). Request yang aman diulang (GET / POST idempoten) diberi timeout
# PENDEK lalu diulang cepat oleh jaringan.kirim_tahan_putus: insiden 2026-12-15 10.26 satu POST resi
# (normalnya 6 dtk) menunggu 2 x 120 dtk. POST yang MENGUBAH data tetap 120 dtk (hasil tidak pasti
# kalau diputus, lihat jaringan.HasilTidakPasti). Env TIMEOUT_GET_S / TIMEOUT_POST_IDEMPOTEN_S menimpa.
TIMEOUT_GET_S = float(os.environ.get("TIMEOUT_GET_S", 45))
TIMEOUT_POST_IDEMPOTEN_S = float(os.environ.get("TIMEOUT_POST_IDEMPOTEN_S", 30))
TIMEOUT_POST_UBAH_S = 120


class Klien:
    login_ulang = None          # callable() -> token baru; lihat main.login()

    def __init__(self, token: str, sesi=None, tidur=time.sleep):
        self.token = token
        self._lock_login = threading.Lock()
        self._jumlah_login_ulang = 0
        self.gerbang_resi = threading.BoundedSemaphore(MAKS_POLLING_RESI)
        self._kombinasi_rak: list[str] | None = None    # lihat _kombinasi_rak_cache()
        self._kunci_kombinasi = threading.Lock()
        self.sesi = sesi or requests.Session()
        self.tidur = tidur
        # tidur=lambda: self.tidur supaya tes yang meniru tidur tidak menunggu sungguhan
        self.pemutus = pemutus_arus.PemutusArus(tidur=lambda detik: self.tidur(detik))
        self.cookie = {"JB_OMNI_ACCESS_TOKEN": token}
        # Load balancer report-prod memilih node dari token di Referer; client Telerik
        # hanya ada di memori node itu, jadi Referer harus URL halaman label (seperti web).
        # HANYA dipakai sebagai default awal (1 Klien dipakai bersama banyak worker paralel -
        # lihat proses()): unduh_label() TIDAK BOLEH menimpa atribut ini lagi (race condition
        # antar-thread - 1 SKU bisa memakai Referer SKU lain yang sedang jalan bersamaan,
        # menyasar node report-prod yang salah -> _tunggu_dokumen() timeout 180 detik, insiden
        # 2026-10-06), tapi harus meneruskan `referer` secara eksplisit ke tiap report_get()/
        # report_post() di sepanjang alurnya sendiri (lihat _buat_instance_report(),
        # _tunggu_dokumen(), unduh_label()).
        self.halaman_report = f"https://{HOST_REPORT_UTAMA}/"

    @staticmethod
    def _json(r, apa: str):
        if r.status_code >= 400:
            raise ProsesError(f"{apa} gagal (HTTP {r.status_code}): {jubelio._pesan(r)}")
        return r.json()

    def _pulihkan_token(self, kw: dict) -> bool:
        """Dipanggil saat HTTP 401: login ulang (sekali per token, aman dari banyak worker bersamaan) lalu
        ganti token di header/cookie `kw` supaya request bisa diulang. False kalau tidak bisa pulih."""
        token_lama = ((kw.get("headers") or {}).get("authorization")
                      or (kw.get("cookies") or {}).get("JB_OMNI_ACCESS_TOKEN"))
        if not token_lama or Klien.login_ulang is None:
            return False
        with self._lock_login:
            if self.token == token_lama:        # belum diperbarui worker lain
                if self._jumlah_login_ulang >= MAKS_LOGIN_ULANG:
                    return False
                self._jumlah_login_ulang += 1
                try:
                    baru = Klien.login_ulang()
                except Exception as e:      # noqa: BLE001 - kembali ke perilaku lama (401 dilaporkan)
                    log.warning("  Login ulang setelah HTTP 401 gagal: %s", e)
                    return False
                log.warning("  HTTP 401 (token kedaluwarsa/ditolak) -> login ulang (%d/%d)",
                            self._jumlah_login_ulang, MAKS_LOGIN_ULANG)
                self.token = baru
                self.cookie = {"JB_OMNI_ACCESS_TOKEN": baru}
            baru = self.token
        if "headers" in kw and "authorization" in (kw["headers"] or {}):
            kw["headers"] = {**kw["headers"], "authorization": baru}
        if "cookies" in kw and kw["cookies"]:
            kw["cookies"] = {**kw["cookies"], "JB_OMNI_ACCESS_TOKEN": baru}
        return True

    def _kirim_tahan(self, fn, a, kw, idempoten: bool):
        """Satu request dengan penanganan koneksi putus (jaringan.kirim_tahan_putus). `idempoten=False`
        = request mengubah data: hanya diulang kalau pasti belum terkirim, kalau tidak
        `jaringan.HasilTidakPasti` (periksa status dulu sebelum mengulang)."""
        def sekali():
            # lewat pemutus arus: selagi Jubelio sakit request ditahan/dibatasi, dan request baca
            # memakai timeout pendek (insiden 2026-12-15, lihat pemutus_arus.py)
            kw_kirim = kw
            if (idempoten and self.pemutus.sakit and isinstance(kw.get("timeout"), (int, float))
                    and kw["timeout"] > pemutus_arus.TIMEOUT_SAAT_SAKIT_S):
                kw_kirim = {**kw, "timeout": pemutus_arus.TIMEOUT_SAAT_SAKIT_S}
            return self.pemutus.jalankan(lambda: fn(*a, **kw_kirim))
        return jaringan.kirim_tahan_putus(sekali, idempoten=idempoten,
                                          nama="Jubelio", tidur=self.tidur,
                                          jeda_awal=JEDA_COBA_KONEKSI_S,
                                          maks_coba=MAKS_COBA_KONEKSI)

    def tunggu_koneksi(self, batas_s: float | None = None) -> bool:
        """Tunggu sampai koneksi internet pulih (maks `batas_s`, bawaan jaringan.BATAS_TUNGGU_S).
        Dipakai sebelum memeriksa status request tulis yang hasilnya tidak pasti."""
        batas_s = jaringan.BATAS_TUNGGU_S if batas_s is None else batas_s
        mulai = time.monotonic()
        while not jaringan.probe_bawaan(None):
            if time.monotonic() - mulai >= batas_s:
                return False
            self.tidur(jaringan.JEDA_CEK_KONEKSI_S)
        return True

    def _kirim(self, fn, *a, ulang_gateway: bool = False, idempoten: bool = True, **kw):
        """Seperti _kirim_inti(), plus catatan metrik `http_lambat` untuk request yang total
        durasinya (termasuk coba ulang & tunggu koneksi) >= BATAS_HTTP_LAMBAT_S - bahan analisis anomali."""
        mulai, mulai_epoch, hasil, galat = time.monotonic(), time.time(), None, None
        try:
            hasil = self._kirim_inti(fn, *a, ulang_gateway=ulang_gateway, idempoten=idempoten, **kw)
            return hasil
        except BaseException as e:
            galat = e
            raise
        finally:
            detik = time.monotonic() - mulai
            if detik >= BATAS_HTTP_LAMBAT_S:
                url = urlsplit(str(a[0])) if a else None
                status = getattr(hasil, "status_code", None)
                metrik.catat("http_lambat", getattr(fn, "__name__", "?").upper(), detik, mulai=mulai_epoch,
                             ok=galat is None and (status or 0) < 400, galat=galat,
                             url=f"{url.scheme}://{url.netloc}{url.path}" if url else None,   # tanpa query (ada token)
                             status=status, idempoten=idempoten)

    def _kirim_inti(self, fn, *a, ulang_gateway: bool = False, idempoten: bool = True, **kw):
        """Panggil `fn` (sesi.get/sesi.post), ulangi kalau koneksi putus di tengah jalan
        (ConnectionError/RemoteDisconnected, Timeout) - lihat jaringan.kirim_tahan_putus - atau
        kalau Jubelio membalas HTTP 429 (Too Many Requests) - lihat MAKS_COBA_429.
        `ulang_gateway`: ulangi juga HTTP 502/503/504 - lihat KODE_GATEWAY_SEMENTARA.
        `idempoten`: False untuk request yang mengubah data (lihat _kirim_tahan())."""
        for coba in range(1, MAKS_COBA_KONEKSI + 1):
            r = self._kirim_tahan(fn, a, kw, idempoten)
            if r.status_code == 401 and self._pulihkan_token(kw):
                r = self._kirim_tahan(fn, a, kw, idempoten)
            if r.status_code == 429:
                return self._kirim_ulang_429(fn, a, kw, r, idempoten)
            if ulang_gateway and r.status_code in KODE_GATEWAY_SEMENTARA and coba < MAKS_COBA_KONEKSI:
                log.warning("  Server report membalas HTTP %d (percobaan %d/%d) -> ulangi %d detik "
                            "lagi", r.status_code, coba, MAKS_COBA_KONEKSI, JEDA_COBA_KONEKSI_S)
                self.tidur(JEDA_COBA_KONEKSI_S)
                continue
            return r

    def _kirim_ulang_429(self, fn, a, kw, r, idempoten: bool = True):
        for coba in range(2, MAKS_COBA_429 + 1):
            jeda = jubelio._jeda_retry_after(r, JEDA_COBA_429_S * (coba - 1))
            log.warning("  HTTP 429 Too Many Requests (percobaan %d/%d) -> tunggu %s lagi",
                       coba - 1, MAKS_COBA_429, durasi(jeda))
            self.tidur(jeda)
            r = self._kirim_tahan(fn, a, kw, idempoten)
            if r.status_code != 429:
                return r
        return r

    def get(self, path: str, params=None):
        r = self._kirim(self.sesi.get, f"{jubelio.API}/{path}", params=params,
                        headers=jubelio._header(self.token), timeout=TIMEOUT_GET_S)
        return self._json(r, f"GET {path}")

    def ada_picklist(self, picklist_id: int) -> bool:
        """True kalau picklist ada di Jubelio, False kalau 404 (tidak ada); error lain dilempar."""
        r = self._kirim(self.sesi.get, f"{jubelio.API}/sales/picklists/{picklist_id}",
                        headers=jubelio._header(self.token), timeout=60)
        if r.status_code == 404:
            return False
        self._json(r, f"GET sales/picklists/{picklist_id}")
        return True

    def post_mentah(self, path: str, body, idempoten: bool = False):
        """POST ke API utama. `idempoten=True` HANYA untuk POST yang aman diulang (baca saja / hasil
        sama bila diulang); bawaan False = mengubah data: kalau koneksi putus setelah mungkin terkirim
        dilempar jaringan.HasilTidakPasti, tidak diulang buta."""
        return self._kirim(self.sesi.post, f"{jubelio.API}/{path}", json=body,
                           headers=jubelio._header(self.token),
                           timeout=TIMEOUT_POST_IDEMPOTEN_S if idempoten else TIMEOUT_POST_UBAH_S,
                           idempoten=idempoten)

    def post(self, path: str, body, idempoten: bool = False):
        return self._json(self.post_mentah(path, body, idempoten), f"POST {path}")

    # report-prod (Telerik) memakai cookie, bukan header authorization
    def report_get(self, url: str, params=None, referer: str | None = None, timeout=180):
        return self._kirim(self.sesi.get, url, params=params, cookies=self.cookie, timeout=timeout,
                           ulang_gateway=True,
                           headers={"User-Agent": jubelio.USER_AGENT,
                                    "Referer": referer or self.halaman_report})

    def report_post(self, path: str, body, referer: str | None = None):
        referer = referer or self.halaman_report
        r = self._kirim(self.sesi.post, f"{_api_report(referer)}/{path}", json=body,
                        cookies=self.cookie, timeout=120, ulang_gateway=True,
                        headers={"User-Agent": jubelio.USER_AGENT,
                                 "Referer": referer,
                                 "Origin": f"https://{urlsplit(referer).netloc}",
                                 "X-Requested-With": "XMLHttpRequest"})
        return self._json(r, f"report {path.rsplit('/', 1)[-1]}")


def _ganti_host(url: str, host: str) -> str:
    u = urlsplit(url)
    return urlunsplit((u.scheme, host, u.path, u.query, u.fragment))


def _api_report(referer: str) -> str:
    """Basis API report di host yang SAMA dengan `referer` (URL halaman label)."""
    host = urlsplit(referer).netloc
    return f"https://{host if host in HOST_REPORT else HOST_REPORT_UTAMA}/api/reports"


def _angka(v) -> float:
    return float(v) if v not in (None, "") else 0.0


def _bulat(v):
    f = _angka(v)
    return int(f) if f.is_integer() else f


def _ids_param(ids) -> dict:
    return {f"ids[{i}]": v for i, v in enumerate(ids)}


def durasi(detik: float) -> str:
    menit, dtk = divmod(round(detik), 60)
    return f"{menit} menit {dtk} detik" if menit else f"{dtk} detik"


# ============================================================== 1. filter
def batas_jam_hari_ini(jam: int, sekarang: datetime | None = None) -> datetime:
    """Jam `jam`:00:00 WIB HARI INI (dari `sekarang`, default waktu sungguhan) - batas jam pesan
    untuk picklist ber-cutoff (Shopee Pagi 12:00, J&T Siang 15:00, dan varian mode event)."""
    return (sekarang or datetime.now(WIB)).replace(hour=jam, minute=0, second=0, microsecond=0)


# Kurir yang otomatis dibatasi jam pesan (nilai = jam cutoff WIB hari ini): dipakai main.py supaya
# `--kurir spx-hemat-pagi` selalu berarti "hanya pesanan s.d. jam 12:00" tanpa flag terpisah.
KURIR_BERBATAS = {"spx-hemat-pagi": JAM_CUTOFF_SHOPEE_PAGI}


def batas_untuk_kurir(kurir: str | None, sekarang: datetime | None = None) -> datetime | None:
    """Batas jam pesan untuk `kurir` (lihat KURIR_BERBATAS & KURIR_KEMARIN), None kalau tidak dibatasi."""
    if kurir in KURIR_KEMARIN:      # sampai akhir hari kemarin (batas saring_sampai_batas() inklusif)
        return batas_jam_hari_ini(0, sekarang) - timedelta(microseconds=1)
    jam = KURIR_BERBATAS.get(kurir) if kurir else None
    return batas_jam_hari_ini(jam, sekarang) if jam is not None else None


def waktu_pesan(o: dict) -> datetime | None:
    """Jam pesan `o` (transaction_date, ISO 8601 UTC dari Jubelio) dalam WIB; None kalau tidak ada."""
    ts = o.get("transaction_date")
    if not ts:
        return None
    return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).astimezone(WIB)


def saring_sampai_batas(pesanan: list[dict], batas: datetime | None) -> list[dict]:
    """Pesanan yang jam pesannya (WIB) maksimal `batas` (pas di batas ikut). `batas` None =
    tidak menyaring sama sekali. Pesanan tanpa transaction_date dibuang - sama dengan aturan
    ambil_pesanan_shopee_pagi()/ambil_pesanan_jnt_siang()."""
    if batas is None:
        return pesanan
    return [o for o in pesanan if (waktu := waktu_pesan(o)) is not None and waktu <= batas]


def cari_pesanan(k: Klien, sku: str, kurir: str | None = None,
                 batas: datetime | None = None) -> list[dict]:
    """`kurir`: "jnt"/"spx" (alur harian; None = keduanya, tidak dipakai alur CLI)
    (lihat KURIR_PILIHAN; "spx-hemat"/"spx-standard" mode event).
    `batas`: kalau diisi, hanya pesanan dengan jam pesan <= batas (lihat saring_sampai_batas();
    dipakai Shopee Pagi mode event)."""
    filter_kurir = _filter_kurir(kurir, KURIR_FILTER)
    params = {"q": sku, "is_total_qty": 0, "sku_filter": "true"}
    params.update({f"couriers[{i}]": c for i, c in enumerate(filter_kurir)})
    params.update({f"order_type[{i}]": t for i, t in enumerate(TIPE_PESANAN_FILTER)})
    with metrik.ukur("picklist", "cari_pesanan", sku=sku):
        hasil = _ambil_berhalaman(k, "wms/sales/v2/orders/ready-to-process/", params,
                                  f"Siap Proses SKU {sku}")
    hasil = _urut_waktu(hasil, terbaru_dulu=True)
    return saring_sampai_batas(_buang_kurir_kecuali(hasil, kurir), batas)


def nomor_pesanan_kemarin(k: Klien, kurir: str, sekarang: datetime | None = None) -> set[str]:
    """No pesanan Siap Proses `kurir` (KURIR_KEMARIN) yang dipesan sebelum hari ini - dipakai main.py untuk
    menyaring Excel SEBELUM SKU spesial dihitung, supaya ambang MIN_RESI hanya dari pesanan kemarin/lama."""
    # query yang SAMA dengan langkah reguler (tanpa is_total_qty - parameter itu menyembunyikan pesanan
    # kombinasi, dry run 2026-12-30), tanpa batas channel seperti pencarian SKU spesial
    hasil = _ambil_pesanan_channel_mentah(k, None, _filter_kurir(kurir, KURIR_FILTER))
    hasil = saring_sampai_batas(_buang_kurir_kecuali(hasil, kurir), batas_untuk_kurir(kurir, sekarang))
    return {o["salesorder_no"] for o in hasil}


def _ambil_berhalaman(k: Klien, path: str, params: dict, nama: str) -> list[dict]:
    """Semua pesanan dari satu endpoint daftar berhalaman lewat jubelio.ambil_semua_halaman()
    (tahan pesanan tersembunyi di batas halaman, terlama dulu). `params` = filter saja;
    page/page_size/sort diisi di sini. JANGAN menulis loop halaman pesanan sendiri."""
    def _halaman(page: int, arah: str, ukuran: int) -> dict:
        return k.get(path, {**params, "page": page, "page_size": ukuran,
                            "sort_by": "transaction_date", "sort_direction": arah})

    return jubelio.ambil_semua_halaman(_halaman, nama)


def _urut_waktu(pesanan: list[dict], terbaru_dulu: bool = False) -> list[dict]:
    return sorted(pesanan, key=lambda o: str(o.get("transaction_date") or ""),
                  reverse=terbaru_dulu)


def jumlah_siap_proses(k: Klien, kurir: str | None = None) -> int | None:
    """Jumlah pesanan Siap Proses untuk `kurir` (None = J&T + SPX digabung) lewat SATU request ringan
    (page_size 1, hanya totalCount), semua channel - jadi BATAS ATAS untuk langkah reguler/spesial (yang
    juga dibatasi channel/jam, dan "jnt-event" masih memuat NDD). Dipakai pra-cek main.pracek_lewati()
    untuk melewati langkah yang pasti kosong tanpa mengunduh Excel. None = gagal/tak diketahui (jangan
    dilewati)."""
    params = {"q": "", "page": 1, "page_size": 1, "is_total_qty": 0, "sku_filter": "false",
              "sort_by": "transaction_date", "sort_direction": "ASC"}
    params.update({f"couriers[{i}]": c for i, c in enumerate(_filter_kurir(kurir, KURIR_FILTER))})
    params.update({f"order_type[{i}]": t for i, t in enumerate(TIPE_PESANAN_FILTER)})
    try:
        return int(k.get("wms/sales/v2/orders/ready-to-process/", params).get("totalCount") or 0)
    except Exception as e:      # noqa: BLE001 - pra-cek hanya optimasi, jangan menghentikan langkah
        log.warning("  Pra-cek jumlah pesanan gagal (%s) - langkah dilanjutkan tanpa pra-cek", e)
        return None


def saring(pesanan: list[dict], resi_spesial: set[str],
          kurir: str | None = None) -> tuple[list[dict], list[tuple[str, str]]]:
    """Pesanan yang boleh diproses + (No pesanan, alasan) yang dibuang. `kurir`: lihat
    cari_pesanan()."""
    awalan = ((KURIR_PILIHAN[kurir].upper(),) if kurir
             else tuple(x.upper() for x in KURIR_DIIZINKAN))
    pakai, buang = [], []
    for o in pesanan:
        no = o["salesorder_no"]
        if no not in resi_spesial:
            buang.append((no, "tidak termasuk resi spesial di Excel"))
        elif _angka(o.get("grand_total")) == 0:
            buang.append((no, "nilai pesanan 0 (kreator)"))
        elif _angka(o.get("total_qty")) != 1:
            buang.append((no, f"total qty {o.get('total_qty')}"))
        elif (not str(o.get("shipper", "")).upper().startswith(awalan)
              or _buang_kurir_kecuali([o], kurir) == []):
            buang.append((no, f"kurir {o.get('shipper')}"))
        else:
            pakai.append(o)
    return pakai, buang


# ============================================== 1a. picklist sampel (TikTok Shop nilai 0)
def _ambil_pesanan_channel_mentah(k: Klien, channel_ids: list[int] | None = None,
                                  couriers: list[str] | None = None,
                                  filter_tipe: bool = True) -> list[dict]:
    """Pengambilan mentah dipakai ambil_pesanan_channel() & ambil_pesanan_sampel() - BELUM
    dikeluarkan pesanan sampelnya (lihat masing-masing fungsi itu). Semua pesanan Siap Proses,
    lintas SKU, diurutkan tanggal transaksi TERLAMA dulu (ASC) supaya resi yang lebih lama
    selalu masuk picklist pertama kalau bagi_batch() memecahnya jadi beberapa picklist.
    `channel_ids` opsional: None/kosong = semua channel (dipakai skenario yang urgent-nya
    ditentukan kurir, bukan channel - mis. GTL/SiCepat, yang urgent baik dari Tokopedia asli
    maupun "Shop | Tokopedia"/TikTok). Opsional filter kurir. Kurir SPX dan channel Shopee
    selalu ikut menyertakan pesanan tipe "pengiriman kilat" kalau tidak difilter -> tipe itu
    tidak diproses lewat alur picklist ini (lihat TIPE_PESANAN_FILTER), jadi filter tipe
    pesanan otomatis ditambahkan kalau channel-nya Shopee dan/atau kurirnya SPX."""
    pakai_filter_tipe = ((channel_ids and CHANNEL_ID_SHOPEE in channel_ids)
                         or any(c.lower().startswith("spx") for c in couriers or []))
    params = {"q": "", "sku_filter": "false"}
    if channel_ids:
        params.update({f"channel_ids[{i}]": c for i, c in enumerate(channel_ids)})
    if couriers:
        params.update({f"couriers[{i}]": c for i, c in enumerate(couriers)})
    if pakai_filter_tipe and filter_tipe:
        params.update({f"order_type[{i}]": t for i, t in enumerate(TIPE_PESANAN_FILTER)})
    # terlama dulu: kalau totalnya > MAKS_PESANAN_PICKLIST dan dipecah beberapa picklist
    # (bagi_batch()), resi yang lebih lama (mis. pesanan sebelum jam 12 saat program baru jalan
    # jam 13) harus selalu masuk picklist PERTAMA, bukan tertahan di batch belakangan.
    hasil = _ambil_berhalaman(k, "wms/sales/v2/orders/ready-to-process/", params, "Siap Proses")
    if channel_ids:
        # jaga-jaga: saring lagi di sisi kita terhadap channel_id sungguhan, jangan andalkan
        # filter API saja (lihat catatan "Shop | Tokopedia" di atas)
        izin = set(channel_ids)
        hasil = [o for o in hasil if o.get("source") in izin]
    return hasil


def _is_sampel(o: dict) -> bool:
    """channel TikTok Shop ("Shop | Tokopedia", source 131076) kosong/0 nilainya = pesanan
    sampel/kreator (lihat catatan TT-586350230929114342-67824, 01-10-2026) - khusus channel
    ini saja, BUKAN Shopee/Lazada/GTL-SiCepat yang nilai kecilnya tetap pesanan sungguhan
    (sniff 01-10-2026: Shopee terendah Rp 1.058, tidak pernah 0/kosong)."""
    return o.get("source") == CHANNEL_ID_TIKTOK_SHOP and _angka(o.get("grand_total")) == 0


LABEL_SAMPEL = "SAMPEL-TIKTOK"


def ambil_pesanan_sampel(k: Klien) -> list[dict]:
    """Semua pesanan Siap Proses channel TikTok Shop nilai 0/kosong (lihat _is_sampel()) -
    dipakai picklist sampel (Alur 0), SELALU dicek paling pertama di tiap TIPE
    proses-harian.bat, sebelum urgent."""
    return [o for o in _ambil_pesanan_channel_mentah(k, [CHANNEL_ID_TIKTOK_SHOP]) if _is_sampel(o)]


def rencana_sampel(k: Klien) -> None:
    """Mode uji picklist sampel: hanya membaca data, tidak mengubah apa pun di Jubelio."""
    pesanan = ambil_pesanan_sampel(k)
    batch = bagi_batch([o["salesorder_id"] for o in pesanan])
    log.info("[UJI] Sampel TikTok Shop (nilai 0/kosong) pesanan siap proses %3d -> "
             "%d picklist (maks %d/picklist)", len(pesanan), len(batch), MAKS_PESANAN_PICKLIST)


def proses_sampel(k: Klien, file_riwayat: Path, folder_label: Path) -> list[dict]:
    """Picklist sampel: semua pesanan TikTok Shop nilai 0/kosong, digabung jadi 1 picklist
    (dipecah kalau > MAKS_PESANAN_PICKLIST). Dijalankan PALING PERTAMA di tiap TIPE
    proses-harian.bat (sebelum urgent) lewat main.py --sampel; dilewati otomatis kalau tidak
    ada pesanan sampel saat itu (_proses_channel_batch mengembalikan [] tanpa bikin picklist)."""
    pesanan = ambil_pesanan_sampel(k)
    return _proses_channel_batch(k, "Sampel TikTok Shop", LABEL_SAMPEL, pesanan,
                                 file_riwayat, folder_label)


# ============================================== 1b. picklist urgent per channel
def ambil_pesanan_channel(k: Klien, channel_ids: list[int] | None = None,
                          couriers: list[str] | None = None) -> list[dict]:
    """Seperti _ambil_pesanan_channel_mentah(), tapi pesanan sampel (lihat _is_sampel(), Alur 0)
    dikeluarkan dari hasilnya supaya tidak dobel diproses - picklist sampel punya alurnya
    sendiri (ambil_pesanan_sampel()/proses_sampel()), dijalankan terpisah sebelum ini."""
    hasil = _ambil_pesanan_channel_mentah(k, channel_ids, couriers)
    sampel = [o["salesorder_no"] for o in hasil if _is_sampel(o)]
    if sampel:
        log.warning("  %d pesanan TikTok Shop nilai 0 (sampel/kreator) dikeluarkan dari sini "
                    "(punya picklist sendiri lewat --sampel): %s", len(sampel), ", ".join(sampel))
    return [o for o in hasil if not _is_sampel(o)]


def bagi_batch(ids: list[int], maks: int = MAKS_PESANAN_PICKLIST) -> list[list[int]]:
    """Pecah jadi beberapa batch maks `maks` pesanan, memaksimalkan tiap batch (isi penuh
    dulu baru lanjut ke batch berikutnya), bukan dibagi rata."""
    return [ids[i:i + maks] for i in range(0, len(ids), maks)] if ids else []


def _ambil_item_picklist(k: Klien, ids: list[int],
                         cek=None, saring=None) -> tuple[list[dict], list[int]]:
    """Item yang akan dipicking untuk pesanan `ids` (items-to-pick) minus pesanan stok kosong
    (ditandai di Jubelio, dikeluarkan dari picklist). `cek`: fungsi validasi opsional yang
    menerima item mentah (sebelum stok kosong dipisahkan). Return (items, salesorder_id yang
    tersisa); Lewati kalau semuanya kena stok kosong."""
    with metrik.ukur("picklist", "items_to_pick", pesanan=len(ids)):
        items = k.post("sales/picklists/items-to-pick/", {"ids": ids}, idempoten=True)     # baca saja
    hilang = sorted(set(ids) - {x["salesorder_id"] for x in items})
    if hilang:      # insiden PICK-000216945: 1 dari 3 pesanan lenyap diam-diam (batal/bukan Siap Proses lagi)
        log.warning("  %d dari %d pesanan tidak muncul di items-to-pick (batal/bukan Siap Proses lagi?): "
                    "salesorder_id %s", len(hilang), len(ids), hilang[:10])
    if cek:
        cek(items)
    if saring:      # buang pesanan bermasalah saja (lihat _saring_item()), sebelum cek stok kosong
        items = saring(items)
    with metrik.ukur("picklist", "cek_stok_kosong", pesanan=len(ids)):
        items, pesan_kosong = _pisahkan_stok_kosong(k, items)
    for p in pesan_kosong:
        log.warning("  Stok kosong (ditandai di Jubelio, dikeluarkan dari picklist): %s", p)
    ids_pakai = sorted({x["salesorder_id"] for x in items})
    if not ids_pakai:
        raise Lewati("semua pesanan kena stok kosong, tidak ada yang bisa diproses")
    return items, ids_pakai


def _cari_picklist_terbentuk(k: Klien, ids_pakai: list[int]) -> tuple[int, str, list[int]] | None:
    """Setelah request buat picklist putus/bertabrakan: cari picklist yang SUDAH terbentuk dari pesanan
    `ids_pakai` dengan memindai (GET, read-only) nomor di sekitar nomor picklist terakhir. Satu pesanan
    hanya bisa ada di satu picklist aktif, jadi picklist yang item aktifnya subset tak-kosong `ids_pakai`
    pasti hasil request kita. Return (picklist_id, picklist_no, salesorder_id) atau None (tidak ketemu /
    nomor terakhir tidak diketahui). Tidak pernah melempar error."""
    terakhir = peringatan_picklist.nomor_terakhir()
    if terakhir is None:
        return None
    target = set(ids_pakai)
    kandidat = range(max(1, terakhir - JANGKAUAN_CARI_MUNDUR), terakhir + JANGKAUAN_CARI_MAJU + 1)

    def periksa(no: int):
        try:
            r = k._kirim(k.sesi.get, f"{jubelio.API}/sales/picklists/{no}",
                         headers=jubelio._header(k.token), timeout=30)
            if r.status_code >= 400:
                return None
            p = r.json()
        except Exception:       # noqa: BLE001 - pencarian pelengkap, jangan menggagalkan alur utama
            return None
        aktif = {i["salesorder_id"] for i in p.get("items") or [] if i.get("wms_status") != "CANCELED"}
        if aktif and aktif <= target:
            return p["picklist_id"], p["picklist_no"], sorted(aktif)
        return None

    try:
        with ThreadPoolExecutor(max_workers=MAKS_WORKER_PARALEL) as ex:
            for hasil in ex.map(periksa, kandidat):
                if hasil:
                    return hasil
    except Exception:       # noqa: BLE001
        pass
    return None


def _pakai_picklist_terbentuk(k: Klien, ids_pakai: list[int], sebab: str, mulai_epoch: float,
                              coba: int, diminta: int | None, n_item: int):
    """Cari (dan bila ketemu, pakai) picklist yang sudah terbentuk dari request yang timeout/bertabrakan.
    Return tuple seperti _kirim_picklist() atau None."""
    k.tidur(JEDA_CEK_PICKLIST_TERBENTUK_S)
    ketemu = _cari_picklist_terbentuk(k, ids_pakai)
    if not ketemu:
        return None
    pid, pno, ids = ketemu
    log.warning("  %s -> picklist %s ternyata SUDAH terbentuk dari request tadi (%d pesanan); dipakai, "
                "tidak membuat picklist baru", sebab, pno, len(ids))
    metrik.catat("picklist", "ditemukan_setelah_putus", time.time() - mulai_epoch, mulai=mulai_epoch,
                 picklist=pno, pesanan=len(ids), diminta=diminta, item=n_item, percobaan_ke=coba, sebab=sebab[:80])
    peringatan_picklist.periksa_nomor(pno, k.ada_picklist)
    return pid, pno, ids


def _kirim_picklist(k: Klien, items: list[dict], ids_pakai: list[int], coba: int,
                    tindak_lanjut: str, diminta: int | None = None) -> tuple[int, str, list[int]] | None:
    """POST pembuatan 1 picklist dari `items`. Return (picklist_id, picklist_no, salesorder_id
    yang diterima Jubelio), atau None kalau ditolak karena pesanan sudah dipakai picklist lain
    (PESAN_SUDAH_DIPAKAI) - pemanggil mengulang dengan `tindak_lanjut` ("ulangi"/"filter
    ulang", hanya untuk teks log)."""
    body = {
        "is_completed": False, "is_warehouse": True,
        "items": [{"salesorder_detail_id": x["salesorder_detail_id"], "item_id": x["item_id"],
                   "location_id": x["location_id"], "qty_ordered": _bulat(x["qty_ordered"]),
                   "salesorder_id": x["salesorder_id"], "bundle_item_id": x["bundle_item_id"],
                   "package_detail_id": x.get("package_detail_id") or 0,
                   "package_id": x.get("package_id") or 0} for x in items],
        "merge_location": False, "picker_id": None, "picklist_id": 0,
        "picklist_no": "[auto]", "salesorderIds": ids_pakai,
    }
    mulai_buat, mulai_epoch = time.monotonic(), time.time()

    def _metrik_buat(ok: bool, status=None, galat=None, picklist=None) -> None:
        # `picklist` (nomor PICK) hanya ada kalau berhasil: dipakai analisis antrean "dibuat -> picking"
        ctx = {"picklist": picklist} if picklist else {}
        metrik.catat("picklist", "buat", time.monotonic() - mulai_buat, ok=ok, galat=galat, mulai=mulai_epoch,
                     pesanan=len(ids_pakai), diminta=diminta, item=len(items), status=status, percobaan_ke=coba,
                     **ctx)

    try:
        r = k.post_mentah("wms/sales/picklists/", body)
    except jaringan.HasilTidakPasti as e:
        # Koneksi putus SETELAH request mungkin sampai: picklist mungkin SUDAH terbentuk. Cek status
        # dulu: tunggu koneksi pulih, lalu kirim ulang SEKALI - Jubelio menolak pesanan yang sudah
        # masuk picklist (PESAN_SUDAH_DIPAKAI), jadi tidak mungkin terbentuk picklist ganda.
        log.warning("  Pembuatan picklist: %s", e)
        if not k.tunggu_koneksi():
            _metrik_buat(False, galat=e)
            raise ProsesError("Koneksi tidak pulih saat membuat picklist - picklist MUNGKIN sudah "
                              f"terbentuk di Jubelio, periksa pesanan {ids_pakai[:5]}...") from e
        # request yang timeout mungkin SUDAH selesai/masih jalan di server: cari dulu, jangan kirim ulang
        # (kirim ulang bertabrakan -> HTTP 500 23505 dan nomor picklist terbakar)
        if (ketemu := _pakai_picklist_terbentuk(k, ids_pakai, "Request buat picklist timeout",
                                                 mulai_epoch, coba, diminta, len(items))):
            return ketemu
        r = k.post_mentah("wms/sales/picklists/", body, idempoten=True)
        if r.status_code >= 400 and KODE_DATA_GANDA in r.text:
            if (ketemu := _pakai_picklist_terbentuk(k, ids_pakai, "Kirim ulang bertabrakan (23505)",
                                                     mulai_epoch, coba, diminta, len(items))):
                return ketemu
        if r.status_code >= 400 and (PESAN_SUDAH_DIPAKAI in r.text or KODE_DATA_GANDA in r.text):
            _metrik_buat(False, r.status_code, galat=e)
            raise ProsesError(
                "Koneksi putus saat membuat picklist, dan pesanan kini sudah dipakai picklist lain "
                "- picklist kemungkinan SUDAH terbentuk di Jubelio tanpa tercatat program. Periksa "
                f"di Jubelio (Picking) untuk pesanan {ids_pakai[:5]}{'...' if len(ids_pakai) > 5 else ''}"
                " lalu lanjutkan manual/--pulihkan-sesi.") from e
    if r.status_code >= 400:
        _metrik_buat(False, r.status_code)
    if r.status_code >= 400 and KODE_DATA_GANDA in r.text:
        # 23505 tanpa timeout sebelumnya (mis. bersamaan dengan proses/PC lain): cek apakah sudah terbentuk
        if (ketemu := _pakai_picklist_terbentuk(k, ids_pakai, "Buat picklist bertabrakan (23505)",
                                                 mulai_epoch, coba, diminta, len(items))):
            return ketemu
    if r.status_code >= 400 and PESAN_SUDAH_DIPAKAI in r.text:
        log.warning("  Picklist ditolak (percobaan %d): %s -> %s",
                    coba, jubelio._pesan(r)[:250], tindak_lanjut)
        k.tidur(2)
        return None
    try:
        data = Klien._json(r, "Buat picklist")["data"]
        picks = data.get("picks") or []
    except Exception:
        _metrik_buat(r.status_code < 400, r.status_code)
        raise
    if len(picks) != 1:
        _metrik_buat(r.status_code < 400, r.status_code)
        raise ProsesError(f"Terbentuk {len(picks)} picklist, diharapkan 1: {data}")
    _metrik_buat(True, r.status_code, picklist=picks[0]["picklist_no"])
    peringatan_picklist.periksa_nomor(picks[0]["picklist_no"], k.ada_picklist)
    invalid = set(data.get("invalidSO") or [])
    if invalid:
        log.warning("  %d pesanan ditolak Jubelio (invalidSO): %s", len(invalid), sorted(invalid))
    return picks[0]["picklist_id"], picks[0]["picklist_no"], sorted(set(ids_pakai) - invalid)


def buat_picklist_channel(k: Klien, ids: list[int], min_pesanan: int = 0) -> tuple[int, str, list[int]]:
    """Buat 1 picklist dari daftar salesorder_id apa adanya (lintas SKU/lokasi), dipakai untuk
    picklist urgent per channel. Beda dengan buat_picklist(): tidak ada saring per-SKU/resi
    spesial (idnya sudah difilter lewat ambil_pesanan_channel). `min_pesanan` (> 0 untuk picklist
    SPESIAL, = MIN_RESI): kalau pesanan yang tersisa (stok kosong/batal/hilang dari items-to-pick)
    kurang dari itu, Lewati - picklist spesial TIDAK dibuat dan sisanya jatuh ke picklist per blok."""
    for coba in range(1, MAKS_COBA_PICKLIST + 1):
        items, ids_pakai = _ambil_item_picklist(k, ids)
        if len(ids_pakai) < min_pesanan:
            raise Lewati(f"pesanan tersisa {len(ids_pakai)} dari {len(ids)} (< {min_pesanan}) - "
                         "tidak jadi picklist spesial, sisanya diproses per blok")
        hasil = _kirim_picklist(k, items, ids_pakai, coba, "ulangi", diminta=len(ids))
        if hasil:
            return hasil
    raise ProsesError(f"Picklist tetap ditolak setelah {MAKS_COBA_PICKLIST} percobaan")


# Channel yang DIKECUALIKAN dari skenario urgent tertentu. JNE-LEX lintas channel, tapi Lazada juga
# memakai kurir JNE/LEX - pesanan Lazada HARUS tetap di picklist Lazada (termasuk yang masih
# ditahan jam tunda, tidak boleh bocor ke JNE-LEX) dan tidak boleh tercampur ke picklist JNE-LEX.
KECUALI_CHANNEL_URGENT = {"JNE-LEX": {CHANNEL_ID_LAZADA}}


def _ambil_pesanan_urgent(k: Klien, nama: str, channel_ids: list[int] | None,
                          couriers: list[str] | None) -> list[dict]:
    """ambil_pesanan_channel() untuk skenario urgent `nama`, minus channel di
    KECUALI_CHANNEL_URGENT (disaring di sisi kita, bukan cuma percaya filter API)."""
    if nama == NAMA_URGENT_SPX_INSTANT:     # hanya SPX Instant, jangan andalkan filter API saja
        return [o for o in _ambil_pesanan_channel_mentah(k, channel_ids, couriers, filter_tipe=False)
                if _spx_instant(o) and not _is_sampel(o)]
    pesanan = ambil_pesanan_channel(k, channel_ids, couriers)
    kecuali = KECUALI_CHANNEL_URGENT.get(nama)
    return [o for o in pesanan if o.get("source") not in kecuali] if kecuali else pesanan


def _saring_jam_urgent(pesanan: list[dict], jam_cutoff: int | None,
                       sekarang: datetime | None = None) -> tuple[list[dict], int]:
    """Terapkan jam tunda urgent (lihat JAM_CUTOFF_URGENT_LAZADA/JAM_CUTOFF_URGENT_GTL_SICEPAT
    & JAM_LANJUT_URGENT di atas): sebelum jam JAM_LANJUT_URGENT, pesanan yang jam pesannya
    (WIB) di atas `jam_cutoff` HARI INI ditahan (belum diproses), sisanya diproses seperti
    biasa. Setelah jam JAM_LANJUT_URGENT, semua pesanan diproses tanpa batas jam ini.
    `sekarang`: dipakai tes, default waktu sungguhan (WIB) saat dipanggil. Return (pesanan
    yang boleh diproses sekarang, jumlah yang ditahan)."""
    if jam_cutoff is None:      # skenario tanpa jam tunda (JNE-LEX)
        return pesanan, 0
    now = sekarang or datetime.now(WIB)
    if now.hour >= JAM_LANJUT_URGENT:
        return pesanan, 0
    batas = now.replace(hour=jam_cutoff, minute=0, second=0, microsecond=0)
    pakai, ditahan = [], 0
    for o in pesanan:
        waktu = waktu_pesan(o)
        if waktu is not None and waktu > batas:
            ditahan += 1
            continue
        pakai.append(o)
    return pakai, ditahan


def _rak_per_sku(k: Klien, skus: list[str]) -> dict[str, str]:
    """SKU -> rak master (rack_no kartu item, lewat _item_variasi()), dicari paralel; SKU yang gagal/tanpa rak
    tidak masuk hasil (diurutkan paling akhir). Urutan spesial = urutan rak seperti spesial Excel (No Rak),
    supaya rute picker sama."""
    def _satu(sku: str) -> tuple[str, str | None]:
        try:
            return sku, (_item_variasi(k, sku) or {}).get("rack_no")
        except Exception:      # noqa: BLE001 - hanya untuk urutan, jangan menghentikan alur
            return sku, None
    if not skus:
        return {}
    with ThreadPoolExecutor(max_workers=min(MAKS_WORKER_PARALEL, len(skus))) as ex:
        return {s: str(r) for s, r in ex.map(_satu, skus) if r}


def _sku_item(x: dict) -> str:
    """SKU 1 item items-to-pick: item_code kalau ada, kalau tidak bagian sebelum " - " di
    item_full_name (format "<SKU> - <nama>", lihat _cek_item())."""
    kode = str(x.get("item_code") or "").strip()
    return kode or str(x.get("item_full_name") or "").split(" - ", 1)[0].strip()


def pisah_spesial_per_sku(k: Klien, pesanan: list[dict]) -> tuple[dict[str, list[dict]], list[dict]]:
    """Dari pesanan urgent GTL-SiCepat/Shopee Pagi: SKU yang bisa dibuat spesial = minimal MIN_RESI pesanan
    dengan SKU sama, tiap pesanan hanya 1 baris item, qty 1, bukan bundle, nilai bukan 0, SKU
    tidak berawalan AWALAN_SKU_DIKECUALIKAN_SPESIAL (aturan sama dengan spesial biasa/pilah
    satuan). Return ({SKU: pesanan}, pesanan sisa untuk dipecah per blok). Hanya MEMBACA
    (items-to-pick); kalau gagal, semua pesanan jadi sisa (tidak ada spesial) - jangan
    menghentikan alur urgent."""
    kandidat = [o for o in pesanan
                if _angka(o.get("total_qty")) == 1 and _angka(o.get("grand_total")) != 0]
    per_so: dict[int, list[dict]] = {}
    try:
        for ids in bagi_batch([o["salesorder_id"] for o in kandidat]):
            for x in k.post("sales/picklists/items-to-pick/", {"ids": ids}, idempoten=True):
                per_so.setdefault(x["salesorder_id"], []).append(x)
    except Exception as e:      # noqa: BLE001 - spesial hanya tambahan, pecah blok tetap jalan
        log.warning("  Gagal cek SKU spesial GTL-SiCepat (%s) - semua pesanan dipecah per blok", e)
        return {}, pesanan
    per_sku: dict[str, list[dict]] = {}
    for o in kandidat:
        xs = per_so.get(o["salesorder_id"], [])
        if len(xs) != 1 or xs[0].get("bundle_item_id") or _angka(xs[0].get("qty_ordered")) != 1:
            continue
        sku = _sku_item(xs[0])
        if sku and not sku_dikecualikan_spesial(sku):
            per_sku.setdefault(sku, []).append(o)
    layak = [s for s in per_sku if len(per_sku[s]) >= MIN_RESI]
    rak = _rak_per_sku(k, layak)
    # rak terkecil dulu (SKU tanpa rak terakhir), lalu SKU
    spesial = {s: per_sku[s] for s in sorted(layak, key=lambda s: (kunci_urut_spesial(rak.get(s)), s))}
    id_spesial = {o["salesorder_id"] for v in spesial.values() for o in v}
    return spesial, [o for o in pesanan if o["salesorder_id"] not in id_spesial]


def _subkelompok_gtl(k: Klien, pesanan: list[dict], channel_ids, couriers,
                     mode=True) -> dict[str, list[dict]]:
    """Sub-kelompok urgent GTL-SiCepat. `mode` MODE_GTL_SPESIAL: hanya SKU spesial (key = SKU, label
    skenario "GTL-SICEPAT-SPESIAL" + SKU = AWALAN_LABEL_GTL_SPESIAL, lihat pisah_spesial_per_sku());
    selain itu per blok (BLOK-A/B/C/D/LAINNYA) - pesanan SKU spesial yang masih tersisa di sini
    (langkah spesial tidak dijalankan/gagal) ikut blok seperti biasa."""
    if mode == MODE_GTL_SPESIAL:
        spesial, _ = pisah_spesial_per_sku(k, pesanan)
        log.info("  %d SKU spesial GTL-SiCepat (>= %d pesanan/SKU, %d pesanan)",
                 len(spesial), MIN_RESI, sum(map(len, spesial.values())))
        return spesial
    return _kelompok_per_blok(k, pesanan, channel_ids=channel_ids, couriers=couriers)


def _subkelompok_shopee_pagi(k: Klien, pesanan: list[dict], spesial_saja: bool,
                             satuan_saja: bool = False) -> dict[str, list[dict]]:
    """Sub-kelompok Shopee Pagi. `spesial_saja`: hanya SKU spesial (key "SPESIAL-<SKU>" -> label
    SHOPEE-PAGI-SPESIAL-<SKU>, lihat pisah_spesial_per_sku()); `satuan_saja`: hanya pesanan 1 qty per
    blok/lorong rak; selain itu per blok (BLOK-A/B/C/D/LAINNYA) untuk semua pesanan yang masih Siap
    Proses (langkah spesial & satuan berjalan SEBELUMNYA, jadi isinya tinggal kombinasi)."""
    if spesial_saja:
        spesial, _ = pisah_spesial_per_sku(k, pesanan)
        log.info("  %d SKU spesial Shopee Pagi (>= %d pesanan/SKU, %d pesanan)",
                 len(spesial), MIN_RESI, sum(map(len, spesial.values())))
        return {f"SPESIAL-{sku}": v for sku, v in spesial.items()}
    if satuan_saja:
        pesanan = [o for o in pesanan if _angka(o.get("total_qty")) == 1]
    return _kelompok_per_blok(k, pesanan, channel_ids=[CHANNEL_ID_SHOPEE],
                              couriers=KURIR_FILTER_SHOPEE_PAGI, sub_blok=satuan_saja)


def rencana_urgent(k: Klien, skenario: list[tuple] | None = None,
                   sekarang: datetime | None = None) -> None:
    """Mode uji picklist urgent: hanya membaca data, tidak mengubah apa pun di Jubelio.
    Skenario `per_blok` (GTL-SiCepat) ditampilkan dipecah per BLOK_RAK + LABEL_RAK_LAINNYA
    (lihat _kelompok_kombinasi_per_blok())."""
    for nama, channel_ids, couriers, jam_cutoff, per_blok in skenario or SKENARIO_URGENT:
        mentah = _ambil_pesanan_urgent(k, nama, channel_ids, couriers)
        pesanan, ditahan = _saring_jam_urgent(mentah, jam_cutoff, sekarang)
        tunda = (f" (+{ditahan} ditahan, jam pesan di atas {jam_cutoff:02d}.00 WIB, lanjut "
                f"otomatis setelah jam {JAM_LANJUT_URGENT:02d}.00)" if ditahan else "")
        if not per_blok:
            batch = bagi_batch([o["salesorder_id"] for o in pesanan])
            log.info("[UJI] Urgent %-10s pesanan siap proses %3d -> %d picklist (maks %d/picklist)%s",
                     nama, len(pesanan), len(batch), MAKS_PESANAN_PICKLIST, tunda)
            continue
        log.info("[UJI] Urgent %-10s pesanan siap proses %3d, dipecah per blok%s",
                 nama, len(pesanan), tunda)
        _log_rencana_subkelompok(_subkelompok_gtl(k, pesanan, channel_ids, couriers, per_blok))


_konteks = threading.local()      # slot Gelombang milik thread ini (None di luar Gelombang)


@contextlib.contextmanager
def lepas_slot():
    """Lepas slot pekerja Gelombang milik thread ini selama menunggu (resi) lalu ambil lagi. Di luar
    Gelombang (jalur serial/pemulihan/tes) tidak melakukan apa-apa."""
    slot = getattr(_konteks, "slot", None)
    if slot is None:
        yield
        return
    slot.release()
    try:
        yield
    finally:
        slot.acquire()          # tunggu giliran kerja lagi (antre unduh label)


class Gelombang:
    """Pool paralel BERSAMA untuk langkah 3-6 (tunggu picking, minta resi, unduh PDF). Tugas
    dikirim lewat kirim() begitu picklist-nya dibuat (pembuatan picklist TETAP serial di thread
    pemanggil), dan langsung jalan di latar belakang - jadi pemanggil boleh lanjut membuat
    picklist alur berikutnya (mis. reguler) selagi SKU spesial masih menunggu resi/PDF. `pasca`
    (pencatatan riwayat/PICKLIST.xlsx dsb) SELALU dijalankan di thread yang memanggil tunggu(),
    berurutan sesuai urutan kirim(). Pakai try/finally: tunggu() aman dipanggil berulang."""

    def __init__(self):
        # Pool besar, tapi hanya MAKS_WORKER_PARALEL yang BEKERJA sekaligus (self._slot): picklist yang
        # sedang MENUNGGU resi melepas slotnya (lepas_slot()) sehingga picklist lain boleh picking/unduh
        # label - dulu 5 pekerja tertahan menunggu resi ~14 dtk+ sementara puluhan picklist antre
        # (median antre 3 menit, maks 14 menit pada 2026-12-15).
        self._slot = threading.BoundedSemaphore(MAKS_WORKER_PARALEL)
        self._ex = ThreadPoolExecutor(max_workers=MAKS_MENUNGGU_RESI)
        self._item: list = []

    def _jalan(self, fn):
        self._slot.acquire()
        _konteks.slot = self._slot
        try:
            return fn()
        finally:
            _konteks.slot = None
            self._slot.release()

    def kirim(self, fn, pasca) -> None:
        self._item.append((self._ex.submit(self._jalan, fn), pasca))

    def tunggu(self) -> None:
        item, self._item = self._item, []
        try:
            for masa_depan, pasca in item:
                pasca(masa_depan.result())
        finally:
            self._ex.shutdown(wait=True)
            self._ex = ThreadPoolExecutor(max_workers=MAKS_MENUNGGU_RESI)

class _AntreanTugas(list):
    """list tugas picklist yang sudah dibuat + `galat` (error yang menghentikan pembuatan
    picklist berikutnya di kelompok yang sama, None kalau lancar)."""
    galat: Exception | None = None


def _antre_channel_batch(k: Klien, nama: str, label: str, pesanan: list[dict],
                         label_file: str | None = None,
                         subfolder: str | None = None,
                         folder_label: Path | None = None,
                         min_pesanan: int = 0) -> _AntreanTugas:
    """`folder_label`: kalau diisi, picklist yang baru dibuat langsung dijurnal ke disk
    (peringatan_gagal.catat_dibuat()) supaya tidak hilang jejak kalau proses mati mendadak.
    FASE 1 (serial): pecah `pesanan` jadi batch (maks MAKS_PESANAN_PICKLIST) dan buat 1
    picklist per batch SAJA (langkah 1-2) - harus berurutan karena deteksi picklist terlompat
    (peringatan_picklist.ambil_nomor_hilang()) butuh urutan pasti nomor yang baru dibuat. Hasilnya
    antrean tugas untuk _jalankan_antrean(). Kalau pembuatan picklist batch ke-n melempar error,
    tugas batch sebelumnya TETAP dikembalikan (picklist-nya sudah ada, harus diselesaikan) dan
    error-nya disimpan di atribut `galat` - lihat _proses_channel_batch()."""
    tugas = _AntreanTugas()
    log.info("=== %s", nama)
    batch = bagi_batch([o["salesorder_id"] for o in pesanan])
    if not batch:
        log.info("  Tidak ada pesanan Siap Proses")
        return tugas
    log.info("  %d pesanan -> %d picklist", len(pesanan), len(batch))
    for n, ids in enumerate(batch, 1):
        mulai = time.monotonic()
        try:
            pid, pno, ids_pakai = (buat_picklist_channel(k, ids, min_pesanan=min_pesanan)
                                   if min_pesanan else buat_picklist_channel(k, ids))
        except Lewati as e:
            log.info("  [%d/%d] Dilewati: %s", n, len(batch), e)
            continue
        except Exception as e:      # noqa: BLE001 - tugas yang sudah dibuat tetap dijalankan
            tugas.galat = e
            return tugas
        nomor_terlompat = peringatan_picklist.ambil_nomor_hilang()
        if folder_label is not None:
            peringatan_gagal.catat_dibuat(pno, label_file or label, folder_label,
                                          subfolder=subfolder, diminta=len(ids), dipakai=len(ids_pakai))
        log.info("  [%d/%d] Picklist %s dibuat, %d pesanan%s - lanjut diproses paralel",
                 n, len(batch), pno, len(ids_pakai),
                 f" (diminta {len(ids)})" if len(ids_pakai) != len(ids) else "")
        tugas.append({"mulai": mulai, "pid": pid, "pno": pno, "jumlah": len(ids_pakai),
                      "label": label, "label_file": label_file, "subfolder": subfolder,
                      "nomor_terlompat": nomor_terlompat, "diminta": len(ids)})
    return tugas


def _jalankan_antrean(k: Klien, tugas: list[dict], file_riwayat: Path, folder_label: Path,
                      gelombang: Gelombang | None = None,
                      keluar: list[dict] | None = None) -> list[dict]:
    """FASE 2 (paralel): langkah 3-6 (tunggu picking, minta resi, unduh PDF - lihat
    lanjutkan_picklist()) semua `tugas` BERSAMAAN lewat Gelombang (maks MAKS_WORKER_PARALEL),
    karena di situlah waktu TUNGGU terbanyak - sama dengan proses() untuk SKU spesial. Pencatatan
    riwayat/PICKLIST.xlsx tetap di thread yang memanggil tunggu(), berurutan sesuai urutan
    tugas. Kegagalan 1 tugas tidak menghentikan yang lain. Tanpa `gelombang`, fungsi ini
    membuat Gelombang sendiri dan menunggunya sampai habis (hasil lengkap saat return). Dengan
    `gelombang` dari pemanggil, tugas hanya dikirim: hasil BARU masuk ke `keluar` (list yang
    sama dengan yang dikembalikan) saat pemanggil memanggil gelombang.tunggu()."""
    def _lanjutkan(t: dict) -> dict:
        try:
            baris = lanjutkan_picklist(k, t["pid"], t["pno"], t["jumlah"], t["label"],
                                       folder_label, nama_file=t["label_file"],
                                       subfolder=t["subfolder"])
        except Exception as e:     # noqa: BLE001 - tugas lain tetap lanjut
            baris = _gagal(e, t)
        return baris

    def _gagal(e: BaseException, t: dict) -> dict:
        log.error("  TERHENTI di %s: %s", t["pno"], e, exc_info=(type(e), e, e.__traceback__))
        lanjut = perintah_lanjut(t["pno"], folder_label, t["label_file"] or t["label"],
                                 subfolder=t["subfolder"])
        baris = {"Waktu": datetime.now().strftime("%d-%m-%Y %H:%M"), "SKU": t["label"],
                 "No Picklist": t["pno"], "Total Pesanan": t["jumlah"],
                 "Catatan": f"TERHENTI: {e}. Lanjutkan: {lanjut}"}
        peringatan_gagal.catat_terhenti(t["pno"], t["label_file"] or t["label"],
                                        folder_label, str(e), subfolder=t["subfolder"])
        return baris

    hasil = keluar if keluar is not None else []
    g = gelombang or Gelombang()
    for t in tugas:
        def _pasca(baris: dict, t=t) -> None:
            baris["Durasi"] = durasi(time.monotonic() - t["mulai"])
            if t.get("diminta") and t["diminta"] != t["jumlah"]:      # picklist menyusut: tinggalkan jejak
                susut = f"pesanan diminta {t['diminta']}, masuk picklist {t['jumlah']}"
                baris["Susut"] = susut
                baris["Catatan"] = "; ".join(x for x in (baris.get("Catatan"), susut) if x)
            catat_riwayat(file_riwayat, baris)
            rekap_master_excel.catat(folder_label, baris, t["nomor_terlompat"])
            log.info("  Selesai %s dalam %s", baris.get("No Picklist"), baris["Durasi"])
            hasil.append(baris)
        g.kirim(lambda t=t: _lanjutkan(t), _pasca)
    if gelombang is None:
        g.tunggu()
    return hasil


def _proses_channel_batch(k: Klien, nama: str, label: str, pesanan: list[dict],
                          file_riwayat: Path, folder_label: Path,
                          label_file: str | None = None,
                          subfolder: str | None = None) -> list[dict]:
    """Pecah `pesanan` jadi beberapa batch (maks MAKS_PESANAN_PICKLIST), buat 1 picklist per
    batch sampai label PDF (buat picklist -> selesaikan picking -> minta resi -> unduh label).
    Picklist dibuat berurutan dulu (_antre_channel_batch()), lalu langkah 3-6 semua batch
    dijalankan paralel (_jalankan_antrean()) - tidak lagi menunggu batch sebelumnya sampai PDF.
    `label` dipakai lanjutkan_picklist() cuma sebagai penanda (bukan SKU asli), jadi nama file
    label & kolom SKU di riwayat otomatis jadi mis. PICK-000xxxxxx_LAZADA_<tanggal>_<jam>.pdf.
    `label_file`: varian `label` yang aman dipakai di nama file (mis. tanpa "&"); default sama
    dengan `label`. `subfolder`: lihat parameter `subfolder` di lanjutkan_picklist() (mis.
    SUBFOLDER_URGENT/SUBFOLDER_SATUAN/SUBFOLDER_KOMBINASI) - TIDAK memengaruhi nama file,
    hanya lokasi penyimpanan PDF-nya. Dipakai proses_urgent() & proses_reguler(); kegagalan
    1 batch tidak menghentikan yang lain. Error pembuatan picklist (bukan Lewati) dilempar
    SETELAH tugas yang sudah dibuat selesai dijalankan."""
    tugas = _antre_channel_batch(k, nama, label, pesanan, label_file, subfolder, folder_label)
    hasil = _jalankan_antrean(k, tugas, file_riwayat, folder_label)
    if tugas.galat:
        raise tugas.galat
    return hasil


def proses_urgent(k: Klien, file_riwayat: Path, folder_label: Path,
                  skenario: list[tuple] | None = None,
                  sekarang: datetime | None = None) -> list[dict]:
    """Picklist urgent (channel Lazada; kurir GTL/SiCepat lintas channel - lihat
    SKENARIO_URGENT), sebanyak mungkin per picklist (maks MAKS_PESANAN_PICKLIST, dipecah kalau
    lebih). Alur berdiri sendiri, dipanggil HANYA lewat main.py --urgent (tidak otomatis
    dipanggil dari alur --label --jalankan/SKU spesial). Pesanan yang jam pesannya di atas
    jam cutoff skenario ditahan dulu (lihat _saring_jam_urgent()/JAM_LANJUT_URGENT), baru
    diproses saat proses_urgent() dipanggil lagi setelah jam JAM_LANJUT_URGENT. Skenario
    `per_blok` (GTL-SiCepat) dipecah jadi picklist per BLOK_RAK + LABEL_RAK_LAINNYA (lihat
    _kelompok_kombinasi_per_blok()/_proses_subkelompok()) - label/nama file jadi
    "GTL-SICEPAT-BLOK-A" dst, bukan "GTL-SICEPAT" polos. Skenario "GTL-SiCepat-Spesial"
    (langkah tersendiri SEBELUM "GTL-SiCepat", mode MODE_GTL_SPESIAL): SKU yang punya >= MIN_RESI
    pesanan (1 item, qty 1, bukan bundle - lihat pisah_spesial_per_sku()) dibuat picklist
    "GTL-SICEPAT-SPESIAL-<SKU>" di subfolder SUBFOLDER_GTL_SPESIAL (BUKAN URGENT) +
    detail-resi-spesial-gtl-sicepat.xlsx di folder sesi (lihat detail_spesial_terpisah()). Skenario
    Lazada & GTL-SiCepat (per blok) disimpan di subfolder SUBFOLDER_URGENT ("URGENT") di dalam folder sesi -
    lihat lanjutkan_picklist(). `sekarang`: dipakai tes, default waktu sungguhan (WIB) saat
    dipanggil. Kegagalan 1 skenario/sub-kelompok tidak menghentikan yang lain."""
    hasil = []
    for nama, channel_ids, couriers, jam_cutoff, per_blok in skenario or SKENARIO_URGENT:
        label = nama.upper()
        try:
            mentah = _ambil_pesanan_urgent(k, nama, channel_ids, couriers)
            pesanan, ditahan = _saring_jam_urgent(mentah, jam_cutoff, sekarang)
            if ditahan:
                log.info("  %d pesanan %s ditahan (jam pesan di atas %02d.00 WIB), lanjut "
                         "otomatis setelah jam %02d.00", ditahan, nama, jam_cutoff,
                         JAM_LANJUT_URGENT)
            if per_blok:
                subkelompok = _subkelompok_gtl(k, pesanan, channel_ids, couriers, per_blok)
                hasil += _proses_subkelompok(k, nama, label, subkelompok, file_riwayat,
                                             folder_label, kurir=None, prefix="Urgent",
                                             subfolder=SUBFOLDER_URGENT)
            else:
                hasil += _proses_channel_batch(k, f"Urgent {nama}", label, pesanan,
                                               file_riwayat, folder_label,
                                               subfolder=SUBFOLDER_SPX_INSTANT if nama == NAMA_URGENT_SPX_INSTANT
                                               else SUBFOLDER_URGENT)
        except Exception as e:      # noqa: BLE001 - channel lain & SKU spesial tetap lanjut
            log.exception("  GAGAL urgent %s: %s", nama, e)
            hasil.append({"Waktu": datetime.now().strftime("%d-%m-%Y %H:%M"), "SKU": label,
                          "Catatan": f"GAGAL: {e}"})
    return hasil


# ==================================================== 1c. picklist sisa reguler
def ambil_pesanan_reguler(k: Klien, kurir: str | None = None,
                          batas: datetime | None = None) -> list[dict]:
    """Semua pesanan Siap Proses channel TikTok Shop ("Shop | Tokopedia") & Shopee, kurir
    J&T/SPX (atau 1 kurir saja, lihat cari_pesanan()), lintas SKU (belum dipisah spesial/
    1 qty/kombinasi, lihat pisah_reguler()). `batas`: lihat cari_pesanan()."""
    return saring_sampai_batas(
        _buang_kurir_kecuali(
            ambil_pesanan_channel(k, CHANNEL_IDS_REGULER,
                                  _filter_kurir(kurir, KURIR_FILTER_REGULER)), kurir),
        batas)


def _kombinasi_rak_cache(k: Klien) -> list[str]:
    """ambil_kombinasi_rak() sekali per Klien (= per proses): bagian Satuan & Kombinasi reguler
    sama-sama memintanya (isi sama, 2-4 dtk tiap kali). Gagal tidak disimpan."""
    kunci = getattr(k, "_kunci_kombinasi", None)
    if kunci is None:       # klien tiruan tanpa cache
        return ambil_kombinasi_rak(k)
    with kunci:
        if k._kombinasi_rak is None:
            k._kombinasi_rak = ambil_kombinasi_rak(k)
        return list(k._kombinasi_rak)


def ambil_kombinasi_rak(k: Klien) -> list[str]:
    """Semua kombinasi rak NON-KOSONG (tunggal "A1-1-1 /1" MAUPUN gabungan multi-rak dipisah " - ")
    dari pesanan berstatus PAID, lewat sales/v2/orders/zones-racks-combination (paging sampai
    habis)."""
    hasil, mentah, page = [], 0, 1
    while True:
        params = {"page": page, "q": "", "sort_by": "combination", "sort_direction": "asc",
                  "page_size": 200, "combination_query": "", "location_ids[0]": -1,
                  "combination_type": "racks", "status": "PAID"}
        j = k.get("sales/v2/orders/zones-racks-combination", params)
        data = j.get("data") or []
        mentah += len(data)
        hasil += [row["combination"] for row in data if row.get("combination")]
        if not data or mentah >= int(j.get("totalCount") or 0):
            return hasil
        page += 1


def _tingkat_efektif(sub_blok: bool, tingkat: str | None) -> str:
    """Tingkat pengelompokan: "blok" kalau bukan bagian satuan (`sub_blok` False); selain itu `tingkat`
    ("sub-blok"/"lorong") atau, kalau None, sakelar tingkat_pecah_satuan()."""
    return (tingkat or tingkat_pecah_satuan()) if sub_blok else TINGKAT_BLOK


def blok_dari_kombinasi(kombinasi: str, sub_blok: bool = False, tingkat: str | None = None) -> str | None:
    """Blok ("A") atau gabungan blok ("AC") dari semua segmen kombinasi (dipisah " - " utk gabungan
    multi-rak); None kalau ada segmen yang bloknya tidak dikenal. `sub_blok`: kelompok bagian satuan -
    "A1" kalau semua segmen di satu sub-blok (lihat label_sub_blok()); pada tingkat "lorong" (lihat
    _tingkat_efektif()) "A1-12" kalau semua segmen di satu lorong, "A1" kalau beberapa lorong satu sub-blok."""
    tingkat = _tingkat_efektif(sub_blok, tingkat)
    if tingkat == TINGKAT_LORONG:
        unit = {lorong_rak(segmen) or sub_blok_rak(segmen) for segmen in kombinasi.split(" - ")}
        return None if None in unit else label_kelompok(unit)
    sub = {sub_blok_rak(segmen) for segmen in kombinasi.split(" - ")}
    if None in sub:
        return None
    label = label_sub_blok(sub)
    return label if tingkat == TINGKAT_SUB_BLOK else blok_induk(label)


def kelompokkan_kombinasi_per_blok(kombinasi: list[str], gabungan: bool = False,
                                   sub_blok: bool = False, tingkat: str | None = None) -> dict[str, list[str]]:
    """Kelompokkan string kombinasi rak ke BLOK_RAK (+ GABUNGAN_BLOK kalau `gabungan`) lewat
    blok_dari_kombinasi(). Selain itu diabaikan di sini - pesanannya otomatis masuk LABEL_RAK_LAINNYA
    lewat pisah_per_blok(). `sub_blok`: kunci per sub-blok ("A1") yang ditemukan di data, plus blok
    induknya ("A") untuk kombinasi lintas sub-blok; lintas blok diabaikan. Tingkat "lorong": kunci per
    lorong ("A1-12"), plus sub-blok ("A1") untuk lintas lorong dan blok ("A") untuk lintas sub-blok."""
    hasil = {} if sub_blok else {blok: [] for blok in BLOK_RAK + (GABUNGAN_BLOK if gabungan else [])}
    for c in kombinasi:
        blok = blok_dari_kombinasi(c, sub_blok, tingkat)
        if blok in hasil or (sub_blok and blok and blok_induk(blok) in BLOK_RAK):
            hasil.setdefault(blok, []).append(c)
    return hasil


def _potong(seq: list, n: int) -> list[list]:
    return [seq[i:i + n] for i in range(0, len(seq), n)]


def ambil_id_per_blok(k: Klien, kombinasi_per_blok: dict[str, list[str]],
                      channel_ids: list[int] | None = None,
                      couriers: list[str] | None = None) -> dict[str, set[int]]:
    """Untuk tiap blok di kombinasi_per_blok (lihat kelompokkan_kombinasi_per_blok()), cari
    salesorder_id yang kombinasi raknya cocok lewat ready-to-process?combination[]=... (bisa
    diulang), dibatasi channel_ids/couriers yang sama seperti ambil_pesanan_reguler(). Daftar
    kombinasi dipecah per MAKS_KOMBINASI_PER_PANGGILAN nilai supaya query string tidak
    kepanjangan. Dipakai _kelompok_per_blok(). Antar blok saling independen, jadi
    dijalankan BERSAMAAN lewat ThreadPoolExecutor."""
    pakai_filter_tipe = ((channel_ids and CHANNEL_ID_SHOPEE in channel_ids)
                         or any(c.lower().startswith("spx") for c in couriers or []))

    def _ambil_blok(item: tuple[str, list[str]]) -> tuple[str, set[int]]:
        blok, daftar = item
        ids = set()
        for potongan in _potong(daftar, MAKS_KOMBINASI_PER_PANGGILAN):
            params = {"q": "", "sku_filter": "false", "combination_type": "racks"}
            params.update({f"combination[{i}]": c for i, c in enumerate(potongan)})
            if channel_ids:
                params.update({f"channel_ids[{i}]": c for i, c in enumerate(channel_ids)})
            if couriers:
                params.update({f"couriers[{i}]": c for i, c in enumerate(couriers)})
            if pakai_filter_tipe:
                params.update({f"order_type[{i}]": t for i, t in enumerate(TIPE_PESANAN_FILTER)})
            data = _ambil_berhalaman(k, "wms/sales/v2/orders/ready-to-process/", params,
                                     f"Siap Proses blok {blok}")
            ids.update(o["salesorder_id"] for o in data)
        return blok, ids

    if not kombinasi_per_blok:
        return {}
    with ThreadPoolExecutor(max_workers=min(MAKS_PARALEL_ID_BLOK, len(kombinasi_per_blok))) as ex:
        return dict(ex.map(_ambil_blok, kombinasi_per_blok.items()))


# ===================================================== fallback SKU bundling (live, master data)
def _item_variasi(k: Klien, kode: str) -> dict | None:
    """Cari 1 item exact match `item_code` (case-insensitive, lewat pencarian substring
    variations/v2/) - field "rack_no" di endpoint ini adalah rak MASTER STATIS per item,
    sudah lama ditempel di kartu item, beda dengan location_id di items-to-pick/
    ready-to-process yang selalu -1/virtual untuk item bundle. Inilah yang dicetak Jubelio di
    laporan "Picklist Gudang" sebagai "<item_code>-<rack_no>" (ditemukan lewat sniff
    03-10-2026 - lihat memori project_1qty_per_rak_grup). None kalau tidak ketemu (SKU sudah
    dihapus dsb). Dipakai _rak_komponen_bundle()."""
    j = k.get("variations/v2/", {"page": 1, "q": kode, "page_size": 25, "sort_direction": "NONE"})
    for row in j.get("data") or []:
        if str(row.get("item_code", "")).upper() == kode.upper():
            return row
    return None


def _komposisi_bundle(k: Klien, item_id: int) -> list[dict]:
    """Komponen ASLI SKU bundle (mis. SKU jualan "T01-PTAA-66" -> komponen "T01-PTAA-50" +
    "TL003") lewat v2/inventory/items/{item_id} -> bundles_variants[].compositions[]
    (ditemukan sniff 03-10-2026). Kosong kalau item bukan bundle/tidak ada datanya."""
    j = k.get(f"v2/inventory/items/{item_id}")
    hasil = []
    for bv in j.get("bundles_variants") or []:
        hasil += bv.get("compositions") or []
    return hasil


# Cache rack_no komponen SKU bundle (sku -> (epoch, [rack_no] | None; None = bukan bundle)). Hasil resolusi
# BUKAN bloknya, jadi aturan blok bisa berubah tanpa membuang cache (pencarian per SKU = 3+ GET - insiden
# 2026-11-11: celah 3-4 menit tanpa log). Disimpan di
# memori `Klien` dan (kalau main.py mengisi FILE_CACHE_RAK_BUNDLE) di file, supaya langkah/proses berikutnya
# dalam TIPE yang sama tidak mengulang; rak master jarang berubah, jadi umurnya pendek saja.
FILE_CACHE_RAK_BUNDLE: Path | None = None
UMUR_CACHE_RAK_BUNDLE_S = 1800
_lock_cache_bundle = threading.Lock()


def _cache_bundle(k: Klien) -> dict:
    return k.__dict__.setdefault("_cache_rak_bundle", {})


def _muat_cache_bundle_file(k: Klien) -> None:
    if FILE_CACHE_RAK_BUNDLE is None:
        return
    try:
        data = json.loads(FILE_CACHE_RAK_BUNDLE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    sekarang, cache = time.time(), _cache_bundle(k)
    for sku, v in (data if isinstance(data, dict) else {}).items():
        try:
            if sekarang - float(v["t"]) < UMUR_CACHE_RAK_BUNDLE_S:
                cache.setdefault(sku, (float(v["t"]), v["rak"]))
        except (KeyError, TypeError, ValueError):
            continue


def _simpan_cache_bundle_file(k: Klien) -> None:
    if FILE_CACHE_RAK_BUNDLE is None:
        return
    sekarang = time.time()
    data = {s: {"t": t, "rak": r} for s, (t, r) in _cache_bundle(k).items()
            if sekarang - t < UMUR_CACHE_RAK_BUNDLE_S}
    sementara = FILE_CACHE_RAK_BUNDLE.with_name(f"{FILE_CACHE_RAK_BUNDLE.name}.{threading.get_ident()}.tmp")
    try:
        FILE_CACHE_RAK_BUNDLE.parent.mkdir(parents=True, exist_ok=True)
        sementara.write_text(json.dumps(data), encoding="utf-8")
        sementara.replace(FILE_CACHE_RAK_BUNDLE)
    except OSError as e:        # hanya optimasi
        log.warning("  Cache rak bundle tidak tersimpan (diabaikan): %s", e)


def _rak_komponen_bundle(k: Klien, sku: str) -> list | None:
    """`rack_no` komponen SKU bundle (komponen berawalan AWALAN_KOMPONEN_DIABAIKAN - TL - diabaikan kalau ada
    komponen lain, sama aturan dengan sku_spesial.blok_per_pesanan()); None kalau SKU itu bukan bundle
    atau tidak ditemukan. Melempar exception kalau API gagal (tidak dicache). Dicache per SKU."""
    cache, kunci = _cache_bundle(k), sku.upper()
    if kunci in cache:
        return cache[kunci][1]
    item = _item_variasi(k, sku)
    rak = None
    if item and item.get("is_bundle"):
        komponen = _komposisi_bundle(k, item["item_id"])
        tanpa_tl = [c for c in komponen if not str(c.get("item_code", "")).upper()
                    .startswith(AWALAN_KOMPONEN_DIABAIKAN)]
        rak = []
        for c in (tanpa_tl or komponen):
            comp = _item_variasi(k, str(c.get("item_code", "")))
            rak.append(comp.get("rack_no") if comp else None)
    with _lock_cache_bundle:
        cache[kunci] = (time.time(), rak)
    return rak


def rak_bundle_live(k: Klien, skus: list[str]) -> dict[str, list]:
    """SKU bundle -> rack_no komponennya, lewat master data Jubelio (_rak_komponen_bundle()), BUKAN lewat
    kolom Rak Excel yang memang tidak pernah terisi untuk SKU bundle. SKU yang bukan bundle, tidak ketemu,
    atau gagal diambil tidak ada di hasil - ini fallback TAMBAHAN, tidak boleh menghentikan proses reguler
    kalau API bermasalah. Blok pesanan ditentukan sku_spesial.blok_per_pesanan()."""
    def _satu(sku: str) -> list | None:
        try:
            return _rak_komponen_bundle(k, sku)
        except Exception as e:      # noqa: BLE001 - fallback tambahan, jangan gagalkan proses reguler
            log.warning("  Gagal resolusi rak bundle live utk SKU %s: %s", sku, e)
            return None

    skus = list(dict.fromkeys(skus))
    _muat_cache_bundle_file(k)
    # SKU unik diresolusi BERSAMAAN (tiap SKU 3+ GET berurutan)
    if len(skus) > 1:
        with ThreadPoolExecutor(max_workers=min(MAKS_WORKER_PARALEL, len(skus))) as ex:
            rak = dict(zip(skus, ex.map(_satu, skus)))
    else:
        rak = {s: _satu(s) for s in skus}
    _simpan_cache_bundle_file(k)
    return {sku: r for sku, r in rak.items() if r}


def _urut_sub_blok(label: str) -> tuple:
    """"A1-2" < "A1-10" < "A1" (sisa sub-blok) < "A2" < "A10" < "A" (sisa blok A) < "B1"."""
    return kunci_urut_kelompok(label)


def pisah_per_blok(pesanan: list[dict], id_per_blok: dict[str, set[int]],
                   blok_dari_excel: dict[str, str] | None = None,
                   gabungan: bool = False, sub_blok: bool = False,
                   tingkat: str | None = None) -> dict[str, list[dict]]:
    """Partisi pesanan ke blok (BLOK_RAK, + GABUNGAN_BLOK kalau `gabungan`, urutan itu) +
    LABEL_RAK_LAINNYA. Pesanan yang di `blok_dari_excel` terbukti campur blok (gabungan blok) atau
    LABEL_RAK_LAINNYA mengalahkan API live. Selain itu blok ditentukan dulu lewat id_per_blok
    (salesorder_id, dari live API - lihat ambil_id_per_blok()); kalau tidak cocok, coba
    `blok_dari_excel` (salesorder_no -> blok, dari sku_spesial.blok_per_pesanan() - fallback KHUSUS SKU
    bundling: API live Jubelio selalu melaporkan location_id -1/virtual untuk item bundle, padahal
    kolom Rak di Excel tetap berisi rak fisik asli komponennya). Sisanya - dan campur blok kalau tidak
    `gabungan` - masuk LABEL_RAK_LAINNYA.
    `sub_blok` (satuan): kelompoknya sub-blok ("A1", "A2", ...) yang berisi saja; blok induk ("A") dipakai
    untuk pesanan yang barangnya terbukti tersebar di beberapa sub-blok blok itu. Pada tingkat "lorong"
    (`tingkat`, lihat _tingkat_efektif()) kelompoknya lorong ("A1-1", "A1-12", ...); pesanan yang tersebar di
    beberapa lorong satu sub-blok masuk "A1", tersebar di beberapa sub-blok masuk "A" (cadangan bertingkat).
    Label dari Excel yang lebih rinci dari tingkat dinaikkan ke induknya. Murni logika data."""
    blok_dari_excel = blok_dari_excel or {}
    tingkat = _tingkat_efektif(sub_blok, tingkat)
    if tingkat == TINGKAT_BLOK:
        sub_blok = False
    if sub_blok:
        blok_dari_excel = {no: potong_tingkat(b, tingkat) for no, b in blok_dari_excel.items()}
        kelompok = sorted({*id_per_blok, *(b for b in blok_dari_excel.values()
                                           if blok_induk(b) in BLOK_RAK)}, key=_urut_sub_blok)
    else:
        kelompok = BLOK_RAK + (GABUNGAN_BLOK if gabungan else [])
        blok_dari_excel = {no: blok_induk(b) for no, b in blok_dari_excel.items()}
    hasil = {blok: [] for blok in kelompok + [LABEL_RAK_LAINNYA]}
    for o in pesanan:
        excel = blok_dari_excel.get(o["salesorder_no"])
        live = next((blok for blok in kelompok
                     if o["salesorder_id"] in id_per_blok.get(blok, ())), None)
        # Excel mengalahkan live kalau membuktikan barangnya tersebar (atau rak di luar A-D)
        # "tersebar" = Excel membuktikan barangnya TIDAK di satu kelompok daun (daun = lorong pada tingkat
        # lorong, sub-blok pada tingkat sub-blok); label yang lebih kasar dari daun itulah kelompoknya
        daun = {TINGKAT_LORONG: 3, TINGKAT_SUB_BLOK: 2}.get(tingkat, 1)
        tersebar = excel and (excel not in kelompok or kedalaman_kelompok(excel) < daun if sub_blok
                              else excel not in BLOK_RAK)
        cocok = excel if tersebar else live or excel
        hasil[cocok if cocok in kelompok else LABEL_RAK_LAINNYA].append(o)
    if sub_blok:
        return {blok: p for blok, p in hasil.items() if p}
    return hasil


def pisah_reguler(pesanan: list[dict],
                  resi_spesial_semua: set[str]) -> tuple[list[dict], list[dict]]:
    """Keluarkan resi yang sudah termasuk SKU spesial hari ini, lalu pisah sisanya jadi
    (1 SKU 1 qty, kombinasi/multi-baris/qty>1) berdasarkan total_qty pesanan."""
    sisa = [o for o in pesanan if o["salesorder_no"] not in resi_spesial_semua]
    satu_qty = [o for o in sisa if _angka(o.get("total_qty")) == 1]
    kombinasi = [o for o in sisa if _angka(o.get("total_qty")) != 1]
    return satu_qty, kombinasi


_BAGIAN_REGULER = {
    "1qty": ("1 Qty Reguler", LABEL_REGULER_1QTY, 0, SUBFOLDER_SATUAN),
    "kombinasi": ("Kombinasi Reguler", LABEL_REGULER_KOMBINASI, 1, SUBFOLDER_KOMBINASI),
}
KURIR_LABEL = {"jnt": "J&T", "spx": "SPX", "spx-hemat": "SPX-HEMAT",
               "spx-hemat-pagi": "SPX-HEMAT-PAGI", "spx-standard": "SPX-STANDARD",
               "jnt-event": "J&T", "jnt-ndd": "J&T-NDD",
               "jnt-kemarin": "J&T-KEMARIN", "spx-kemarin": "SPX-KEMARIN"}   # awalan nama/label saat kurir dipisah (tampilan)
# nama file tidak boleh mengandung "&" (dibuang _nama_file()), jadi nama picklist/PDF
# tetap pakai varian tanpa simbol; kolom SKU di riwayat & log tetap pakai KURIR_LABEL.
KURIR_LABEL_FILE = {"jnt": "JNT", "spx": "SPX"}
# Varian SPX mode event dipisah dari KURIR_LABEL_FILE di atas SENGAJA: print_spesial.py
# menurunkan daftar jenis cetak/subfolder-nya dari KURIR_LABEL_FILE, jadi menambahkan di sana
# otomatis mengubah perilaku cetak harian. Dipakai lewat KURIR_KODE_FILE_SEMUA di bawah.
KURIR_LABEL_FILE_EVENT = {"spx-hemat": "SPXHEMAT", "spx-hemat-pagi": "SPXHEMATPAGI",
                          "spx-standard": "SPXSTD",
                          "jnt-event": "JNT",       # J&T tanpa NDD: nama file/subfolder SAMA dgn "jnt"
                          "jnt-ndd": "JNTNDD",
                          "jnt-kemarin": "JNTKEMARIN", "spx-kemarin": "SPXKEMARIN"}
KURIR_KODE_FILE_SEMUA = {**KURIR_LABEL_FILE, **KURIR_LABEL_FILE_EVENT}


def _nama_kurir(nama: str, kurir: str | None) -> str:
    return f"{KURIR_LABEL[kurir]} {nama}" if kurir else nama


def _label_kurir(label: str, kurir: str | None) -> str:
    return f"{KURIR_LABEL[kurir]}-{label}" if kurir else label


def _label_kurir_file(label: str, kurir: str | None) -> str:
    return f"{KURIR_KODE_FILE_SEMUA[kurir]}-{label}" if kurir else label


def _gabung_kurir(dasar: str, kurir: str | None) -> str:
    """Sisipkan awalan kurir (JNT_/SPX_) ke `dasar` (tag nama file atau subfolder) kalau
    --kurir dipakai, supaya J&T dan SPX tidak bercampur - dipakai _tag_spesial() (Alur 1)
    dan subfolder SATUAN/KOMBINASI (Alur 3, lihat proses_reguler())."""
    return f"{KURIR_KODE_FILE_SEMUA[kurir]}_{dasar}" if kurir else dasar


def _tag_spesial(kurir: str | None) -> str:
    """Tag dipakai lanjutkan_picklist() di proses() (Alur 1). Tanpa --kurir tetap
    TAG_SPESIAL polos; dengan --kurir disisipi awalan KURIR_LABEL_FILE supaya nama file
    & subfolder J&T dan SPX tidak bercampur (mis. "JNT_SPESIAL"/"SPX_SPESIAL")."""
    return _gabung_kurir(TAG_SPESIAL, kurir)


def _label_blok(blok: str) -> str:
    """"A" -> "BLOK-A", "AC" -> "BLOK-AC"; LABEL_RAK_LAINNYA dikembalikan apa adanya."""
    return blok if blok == LABEL_RAK_LAINNYA else f"BLOK-{blok}"


def _kelompok_per_blok(k: Klien, pesanan: list[dict],
                       blok_dari_excel: dict[str, str] | None = None,
                       channel_ids: list[int] | None = CHANNEL_IDS_REGULER,
                       couriers: list[str] | None = KURIR_FILTER_REGULER,
                       gabungan: bool = False, sub_blok: bool = False,
                       tingkat: str | None = None) -> dict[str, list[dict]]:
    """Peta "BLOK-A".."BLOK-D"/LAINNYA -> pesanan (key siap dipakai _proses_subkelompok()). `gabungan`
    (bagian Kombinasi reguler): pesanan campur blok dapat kelompok sendiri "BLOK-AB".."BLOK-ABCD" di
    antara BLOK-D dan LAINNYA (hanya yang berisi). `sub_blok` (satuan; mati kalau
    PECAH_SATUAN_PER_SUB_BLOK False): "BLOK-A1", "BLOK-A2", ... (lihat pisah_per_blok()); tingkat "lorong"
    ("BLOK-A1-1", ..., lihat sku_spesial.TINGKAT_PECAH_SATUAN) bila `tingkat`/sakelar memintanya.
    `channel_ids`/`couriers` membatasi query ready-to-process dan harus mencakup lingkup `pesanan`
    (default skenario reguler; urgent GTL-SiCepat dsb meng-override) - hanya dipakai cek keanggotaan
    salesorder_id. Kalau pengambilan data rak live API gagal, SEMUA pesanan jatuh ke
    blok_dari_excel/LABEL_RAK_LAINNYA supaya tidak ada yang hilang."""
    sub_blok = sub_blok and PECAH_SATUAN_PER_SUB_BLOK
    tingkat = _tingkat_efektif(sub_blok, tingkat)
    sub_blok = sub_blok and tingkat != TINGKAT_BLOK
    try:
        with metrik.ukur("awal", "kombinasi_rak"):
            kombinasi_rak = _kombinasi_rak_cache(k)
        kombinasi_per_blok = kelompokkan_kombinasi_per_blok(kombinasi_rak, gabungan, sub_blok, tingkat)
        with metrik.ukur("awal", "id_per_blok", kelompok=len(kombinasi_per_blok), gabungan=gabungan,
                         tingkat=tingkat or ""):
            id_per_blok = ambil_id_per_blok(k, kombinasi_per_blok, channel_ids, couriers)
    except Exception as e:      # noqa: BLE001 - jangan gagalkan seluruh proses gara2 gagal rak
        log.warning("  Gagal ambil data rak (%s) - semua pesanan masuk kelompok \"%s\"/Excel",
                    e, LABEL_RAK_LAINNYA)
        id_per_blok = {}
    per_blok = pisah_per_blok(pesanan, id_per_blok, blok_dari_excel, gabungan, sub_blok, tingkat)
    return {_label_blok(blok): p for blok, p in per_blok.items() if p or blok not in GABUNGAN_BLOK}


def _log_rencana_subkelompok(subkelompok: dict[str, list[dict]]) -> None:
    """Baris mode uji per sub-kelompok: jumlah pesanan -> jumlah picklist."""
    for nama, sub in subkelompok.items():
        batch = bagi_batch([o["salesorder_id"] for o in sub])
        log.info("  %-8s pesanan %3d -> %d picklist (maks %d/picklist)",
                 nama, len(sub), len(batch), MAKS_PESANAN_PICKLIST)


def _proses_subkelompok(k: Klien, nama: str, label: str, subkelompok: dict[str, list[dict]],
                        file_riwayat: Path, folder_label: Path, kurir: str | None,
                        prefix: str = "Reguler", subfolder: str | None = None,
                        gelombang: Gelombang | None = None) -> list[dict]:
    """Proses tiap sub-kelompok (blok rak atau SKU spesial - key subkelompok dipakai apa adanya
    di nama/label, lihat _label_blok()) lewat _proses_channel_batch() - kegagalan 1 sub-kelompok tidak
    menghentikan yang lain. `prefix`: "Reguler" (default, dipakai proses_reguler()) atau
    "Urgent" (proses_urgent(), skenario per_blok - lihat SKENARIO_URGENT); string kosong
    (proses_shopee_pagi()/proses_jnt_siang()) melewatkan prefix sama sekali (nama skenarionya
    sendiri sudah jelas tanpa awalan). `subfolder`: diteruskan apa adanya ke
    _proses_channel_batch() (lihat lanjutkan_picklist()) - sama untuk semua sub-kelompok di
    sini (blok rak TIDAK ikut memecah subfolder, hanya nama file/label). `gelombang`:
    lihat _jalankan_antrean() - kalau diisi, fungsi kembali begitu semua picklist DIBUAT dan
    list hasil terisi lengkap setelah gelombang.tunggu()."""
    antrean, gagal = [], []     # gagal: baris GAGAL dari pembuatan picklist sub-kelompok
    for sub, pesanan in subkelompok.items():
        nama_x, label_x = f"{nama} {sub}", f"{label}-{sub}"
        tampil = _nama_kurir(nama_x, kurir)
        # SKU spesial GTL-SiCepat punya subfolder sendiri (bukan subfolder kelompok lain)
        subfolder_x = info[1] if (info := _spesial_terpisah(label_x)) else subfolder
        try:
            tugas = _antre_channel_batch(k, f"{prefix} {tampil}" if prefix else tampil,
                                         _label_kurir(label_x, kurir), pesanan,
                                         label_file=_label_kurir_file(label_x, kurir),
                                         subfolder=subfolder_x, folder_label=folder_label,
                                         min_pesanan=MIN_RESI if info else 0)
            antrean += tugas
            if tugas.galat:
                raise tugas.galat
        except Exception as e:      # noqa: BLE001 - sub-kelompok lain tetap lanjut
            log.exception("  GAGAL %s %s: %s", prefix.lower(), nama_x, e)
            gagal.append({"Waktu": datetime.now().strftime("%d-%m-%Y %H:%M"),
                          "SKU": _label_kurir(label_x, kurir), "Catatan": f"GAGAL: {e}"})
    # Semua picklist semua sub-kelompok dibuat dulu, lalu langkah 3-6 SEMUANYA paralel
    # (dulu tiap sub-kelompok/batch menunggu PDF sebelumnya selesai).
    hasil = list(gagal)
    _jalankan_antrean(k, antrean, file_riwayat, folder_label, gelombang, keluar=hasil)
    return hasil


def rencana_reguler(k: Klien, resi_spesial_semua: set[str], bagian: str | None = None,
                    kurir: str | None = None,
                    blok_dari_excel: dict[str, str] | None = None,
                    batas: datetime | None = None) -> None:
    """Mode uji picklist sisa reguler: hanya membaca data, tidak mengubah apa pun di Jubelio.
    `kurir`: lihat cari_pesanan(). Bagian "1qty" & "kombinasi" dipecah per blok rak (lihat
    _kelompok_per_blok(), kombinasi juga per gabungan blok; `blok_dari_excel`: fallback SKU bundling). `batas`: lihat cari_pesanan()."""
    with metrik.ukur("awal", "daftar_reguler", kurir=kurir or ""):
        pesanan_reguler = ambil_pesanan_reguler(k, kurir, batas)
    kelompok = pisah_reguler(pesanan_reguler, resi_spesial_semua)
    for kunci, (nama, _, idx, _subfolder) in _BAGIAN_REGULER.items():
        if bagian and bagian != kunci:
            continue
        subkelompok = _kelompok_per_blok(k, kelompok[idx], blok_dari_excel,
                                         gabungan=kunci == "kombinasi", sub_blok=kunci == "1qty")
        for sub, pesanan in subkelompok.items():
            batch = bagi_batch([o["salesorder_id"] for o in pesanan])
            log.info("[UJI] Reguler %-20s pesanan siap proses %3d -> %d picklist "
                     "(maks %d/picklist)", _nama_kurir(f"{nama} {sub}", kurir),
                     len(pesanan), len(batch), MAKS_PESANAN_PICKLIST)


def proses_reguler(k: Klien, resi_spesial_semua: set[str], file_riwayat: Path,
                   folder_label: Path, bagian: str | None = None,
                   kurir: str | None = None,
                   blok_dari_excel: dict[str, str] | None = None,
                   batas: datetime | None = None,
                   gelombang: Gelombang | None = None) -> list[dict]:
    """Picklist "sisa reguler" (bukan SKU spesial) channel TikTok Shop & Shopee, kurir J&T/SPX
    (atau 1 kurir saja - lihat cari_pesanan(), dipakai TIPE 2 & TIPE 3): (1) 1 SKU 1 qty yang
    tidak spesial, (2) kombinasi/multi-baris/qty>1 - keduanya dipecah per blok rak (lihat
    _kelompok_per_blok(); kombinasi campur blok per gabungan blok). Kegagalan 1 sub-kelompok tidak menghentikan sub-kelompok lain (lihat
    _proses_subkelompok()). Dipanggil SETELAH proses SKU spesial selesai (perlu
    resi_spesial_semua supaya tidak dobel proses). Sebanyak mungkin per picklist (maks
    MAKS_PESANAN_PICKLIST, dipecah kalau lebih). `blok_dari_excel`: lihat pisah_per_blok() (fallback
    khusus SKU bundling).
    Bagian "1qty" disimpan di subfolder SUBFOLDER_SATUAN ("SATUAN"), bagian "kombinasi" di
    SUBFOLDER_KOMBINASI ("KOMBINASI") - kalau --kurir dipakai, subfolder disisipi awalan
    JNT_/SPX_ (lihat _gabung_kurir()). `batas`: lihat cari_pesanan(). `gelombang`: lihat
    _proses_subkelompok()."""
    with metrik.ukur("awal", "daftar_reguler", kurir=kurir or ""):
        pesanan_reguler = ambil_pesanan_reguler(k, kurir, batas)
    kelompok = pisah_reguler(pesanan_reguler, resi_spesial_semua)
    hasil = []
    for kunci, (nama, label, idx, subfolder) in _BAGIAN_REGULER.items():
        if bagian and bagian != kunci:
            continue
        subkelompok = _kelompok_per_blok(k, kelompok[idx], blok_dari_excel,
                                         gabungan=kunci == "kombinasi", sub_blok=kunci == "1qty")
        hasil += _proses_subkelompok(k, nama, label, subkelompok, file_riwayat, folder_label,
                                     kurir, subfolder=_gabung_kurir(subfolder, kurir),
                                     gelombang=gelombang)
    return hasil


# ==================================================== 1d. picklist Shopee Pagi
def ambil_pesanan_shopee_pagi(k: Klien, jam: int = JAM_CUTOFF_SHOPEE_PAGI,
                              sekarang: datetime | None = None) -> list[dict]:
    """Semua pesanan Siap Proses channel Shopee dengan jam pesan (WIB) maksimal `jam`
    HARI INI. Dipakai untuk picklist yang dijalankan manual 1x sehari jam 13:00 (mis. resi
    yang masuk sebelum jam 12 siang harus sudah masuk picklist ini). `sekarang`: dipakai
    tes, default waktu sungguhan (WIB) saat dipanggil."""
    pesanan = ambil_pesanan_channel(k, [CHANNEL_ID_SHOPEE], KURIR_FILTER_SHOPEE_PAGI)
    return saring_sampai_batas(_buang_kurir_kecuali(pesanan, "spx"), batas_jam_hari_ini(jam, sekarang))


def rencana_shopee_pagi(k: Klien, spesial_saja: bool = False, satuan_saja: bool = False) -> None:
    """Mode uji picklist Shopee Pagi: hanya membaca data, tidak mengubah apa pun di Jubelio.
    Dipecah per BLOK_RAK + LABEL_RAK_LAINNYA (lihat _kelompok_kombinasi_per_blok()), sama
    pola dengan bagian kombinasi picklist sisa reguler/urgent GTL-SiCepat."""
    pesanan = ambil_pesanan_shopee_pagi(k)
    log.info("[UJI] Shopee Pagi (s.d. jam %02d:00 WIB) pesanan siap proses %3d, %s",
             JAM_CUTOFF_SHOPEE_PAGI, len(pesanan),
             "hanya SKU spesial" if spesial_saja else
             "hanya satuan per blok rak" if satuan_saja else "dipecah per blok")
    _log_rencana_subkelompok(_subkelompok_shopee_pagi(k, pesanan, spesial_saja, satuan_saja))


def proses_shopee_pagi(k: Klien, file_riwayat: Path, folder_label: Path,
                       spesial_saja: bool = False, satuan_saja: bool = False) -> list[dict]:
    """Picklist Shopee Pagi: semua pesanan Shopee yang jam pesannya (WIB) maksimal jam 12
    siang hari ini. Tiga langkah TERPISAH (alur.py, urut spesial -> satuan -> sisanya): `spesial_saja` True = HANYA SKU yang
    punya >= MIN_RESI pesanan (lihat pisah_spesial_per_sku()), picklist "SHOPEE-PAGI-SPESIAL-<SKU>" di
    subfolder SUBFOLDER_SPX_PAGI_SPESIAL ("SPX-PAGI-SPESIAL") + detail-resi-spesial-spx-pagi.xlsx;
    `satuan_saja` True = HANYA pesanan 1 qty, label "SPXPAGI-1QTY-REGULER-BLOK-<x>" di subfolder
    SUBFOLDER_SPX_PAGI_SATUAN ("SPXPAGI_SATUAN", ikut pilah_satuan.py);
    keduanya False = sisanya (kombinasi) dipecah per BLOK rak gudang (A/B/C/D/LAINNYA - lihat
    _kelompok_kombinasi_per_blok()/_proses_subkelompok()), masing-masing dipecah lagi kalau
    > MAKS_PESANAN_PICKLIST. Label/nama file jadi "SHOPEE-PAGI-BLOK-A" dst, bukan
    "SHOPEE-PAGI" polos. Dipanggil MANUAL 1x sehari (mis. jam 13:00), bukan bagian alur
    otomatis --label --jalankan. Kegagalan 1 sub-kelompok tidak menghentikan yang lain."""
    pesanan = ambil_pesanan_shopee_pagi(k)
    subkelompok = _subkelompok_shopee_pagi(k, pesanan, spesial_saja, satuan_saja)
    if satuan_saja:
        return _proses_subkelompok(k, "Shopee Pagi Satuan", LABEL_SHOPEE_PAGI_SATUAN, subkelompok,
                                   file_riwayat, folder_label, kurir=None, prefix="",
                                   subfolder=SUBFOLDER_SPX_PAGI_SATUAN)
    return _proses_subkelompok(k, "Shopee Pagi", LABEL_SHOPEE_PAGI, subkelompok,
                               file_riwayat, folder_label, kurir=None, prefix="",
                               subfolder=SUBFOLDER_SPX_PAGI)


# ==================================================== 1e. picklist J&T Resi Siang
def ambil_pesanan_jnt_siang(k: Klien, jam: int = JAM_CUTOFF_JNT_SIANG,
                            sekarang: datetime | None = None, event: bool = False) -> list[dict]:
    """Semua pesanan Siap Proses channel TikTok Shop, kurir J&T saja, dengan jam pesan
    (WIB) maksimal `jam` HARI INI. Dipakai untuk picklist yang dijalankan manual 1x sehari
    jam 15:00 (resi TikTok Shop wajib keluar lewat J&T yang masuk sebelum jam 15:00 harus
    sudah masuk picklist ini). `sekarang`: dipakai tes, default waktu sungguhan (WIB) saat
    dipanggil. `event`: mode event (--event) - J&T NEXT-DAY DELIVERY (NDD) dibuang (punya langkah
    sendiri sepanjang hari, lihat KURIR_KECUALI_SHIPPER["jnt-event"]); harian tetap menyertakan NDD."""
    pesanan = ambil_pesanan_channel(k, CHANNEL_IDS_TIKTOK_TOKOPEDIA, couriers=["j&t"])
    if event:
        pesanan = _buang_kurir_kecuali(pesanan, "jnt-event")
    return saring_sampai_batas(pesanan, batas_jam_hari_ini(jam, sekarang))


def _subkelompok_jnt_siang(k: Klien, pesanan: list[dict], bagian: str | None) -> dict[str, list[dict]]:
    """Sub-kelompok J&T Resi Siang menurut `bagian` (tiga langkah TERPISAH di alur.py, urut):
    "spesial" = SKU dengan >= MIN_RESI pesanan (key "SPESIAL-<SKU>" -> label JNT-SIANG-SPESIAL-<SKU>,
    lihat pisah_spesial_per_sku()); "satuan" = pesanan 1 qty per blok rak (BLOK-A s.d. BLOK-D/LAINNYA,
    lihat _kelompok_per_blok()); None = sisanya per blok juga. Tiap langkah
    mengambil ULANG pesanan Siap Proses, jadi yang sudah masuk picklist langkah sebelumnya tidak ikut lagi."""
    if bagian == BAGIAN_SPESIAL:
        spesial, _ = pisah_spesial_per_sku(k, pesanan)
        log.info("  %d SKU spesial J&T Resi Siang (>= %d pesanan/SKU, %d pesanan)",
                 len(spesial), MIN_RESI, sum(map(len, spesial.values())))
        return {f"SPESIAL-{sku}": v for sku, v in spesial.items()}
    if bagian == BAGIAN_SATUAN:
        return _kelompok_per_blok(k, [o for o in pesanan if _angka(o.get("total_qty")) == 1],
                                  sub_blok=True)
    return _kelompok_per_blok(k, pesanan, channel_ids=CHANNEL_IDS_TIKTOK_TOKOPEDIA,
                                         couriers=["j&t"])


def rencana_jnt_siang(k: Klien, bagian: str | None = None, event: bool = False) -> None:
    """Mode uji picklist J&T Resi Siang: hanya membaca data, tidak mengubah apa pun di
    Jubelio. `bagian`: lihat _subkelompok_jnt_siang(). `event`: lihat ambil_pesanan_jnt_siang()."""
    pesanan = ambil_pesanan_jnt_siang(k, event=event)
    log.info("[UJI] J&T Resi Siang (s.d. jam %02d:00 WIB) pesanan siap proses %3d, %s",
             JAM_CUTOFF_JNT_SIANG, len(pesanan),
             {BAGIAN_SPESIAL: "hanya SKU spesial", BAGIAN_SATUAN: "hanya satuan per blok rak"}.get(
                 bagian, "dipecah per blok"))
    _log_rencana_subkelompok(_subkelompok_jnt_siang(k, pesanan, bagian))


def proses_jnt_siang(k: Klien, file_riwayat: Path, folder_label: Path,
                     bagian: str | None = None, event: bool = False) -> list[dict]:
    """Picklist J&T Resi Siang: semua pesanan channel TikTok Shop, kurir J&T, yang jam
    pesannya (WIB) maksimal jam 15 siang hari ini. Tiga langkah TERPISAH, berurutan (alur.py):
    1) `bagian`="spesial": SKU >= MIN_RESI pesanan -> picklist "JNT-SIANG-SPESIAL-<SKU>" di subfolder
    SUBFOLDER_JNT_SIANG_SPESIAL + detail-resi-spesial-jnt-siang.xlsx DI DALAM folder itu;
    2) "satuan": pesanan 1 qty per blok rak -> label "JNTSIANG-1QTY-REGULER-BLOK-<x>" di subfolder
    SUBFOLDER_JNT_SIANG_SATUAN (folder satuan per kurir, jadi ikut dipilah pilah_satuan.py bersama
    satuan J&T jam-jam sebelumnya); 3) None: sisanya dipecah per BLOK rak gudang (A/B/C/D/LAINNYA -
    lihat _kelompok_kombinasi_per_blok()/_proses_subkelompok()), label "JNT-SIANG-BLOK-A" dst di
    SUBFOLDER_JNT_SIANG; masing-masing dipecah lagi kalau > MAKS_PESANAN_PICKLIST. Dipanggil MANUAL 1x
    sehari (mis. jam 15:00), bukan bagian alur otomatis --label --jalankan. Kegagalan 1 sub-kelompok
    tidak menghentikan yang lain. `event`: mode event, tanpa NDD (lihat ambil_pesanan_jnt_siang())."""
    pesanan = ambil_pesanan_jnt_siang(k, event=event)
    subkelompok = _subkelompok_jnt_siang(k, pesanan, bagian)
    if bagian == BAGIAN_SATUAN:
        return _proses_subkelompok(k, "J&T Resi Siang Satuan", LABEL_JNT_SIANG_SATUAN, subkelompok,
                                   file_riwayat, folder_label, kurir=None, prefix="",
                                   subfolder=SUBFOLDER_JNT_SIANG_SATUAN)
    return _proses_subkelompok(k, "J&T Resi Siang", LABEL_JNT_SIANG, subkelompok,
                               file_riwayat, folder_label, kurir=None, prefix="",
                               subfolder=SUBFOLDER_JNT_SIANG)


# ==================================================== 1f. picklist SPX Standard (mode event)
# Mode event (proses-event.bat, hari 10.10/11.11/12.12 dst): SPX Standard volumenya kecil, jadi
# TIDAK dipecah spesial/satuan/kombinasi - semua pesanannya digabung lalu dipecah per BLOK rak
# gudang saja (A/B/C/D/LAINNYA, pola sama dengan Shopee Pagi/J&T Siang). SPX Hemat sebaliknya
# diproses lewat alur biasa dengan kurir="spx-hemat" (spesial, satuan, kombinasi).
LABEL_SPX_STANDARD = "SPX-STANDARD"
LABEL_SHOPEE_PAGI_SPX_STANDARD = "SHOPEE-PAGI-SPX-STANDARD"
KURIR_FILTER_SPX_STANDARD = [KURIR_PILIHAN["spx-standard"]]


def _lingkup_spx_standard(pagi: bool, sekarang: datetime | None) -> tuple[list[int], datetime | None]:
    """(channel_ids, batas jam pesan) picklist SPX Standard. `pagi`: versi Shopee Pagi (channel
    Shopee saja, jam pesan <= JAM_CUTOFF_SHOPEE_PAGI hari ini); selain itu seluruh hari event
    (CHANNEL_IDS_REGULER, tanpa batas jam)."""
    if pagi:
        return [CHANNEL_ID_SHOPEE], batas_jam_hari_ini(JAM_CUTOFF_SHOPEE_PAGI, sekarang)
    return CHANNEL_IDS_REGULER, None


def ambil_pesanan_spx_standard(k: Klien, pagi: bool = False,
                               sekarang: datetime | None = None) -> list[dict]:
    """Semua pesanan Siap Proses kurir SPX Standard (lihat _lingkup_spx_standard())."""
    channel_ids, batas = _lingkup_spx_standard(pagi, sekarang)
    return saring_sampai_batas(
        ambil_pesanan_channel(k, channel_ids, KURIR_FILTER_SPX_STANDARD), batas)


def _kelompok_spx_standard(k: Klien, pesanan: list[dict], pagi: bool,
                           blok_dari_excel: dict[str, str] | None = None) -> dict[str, list[dict]]:
    """Peta blok -> pesanan (lihat _kelompok_per_blok())."""
    channel_ids, _ = _lingkup_spx_standard(pagi, None)
    return _kelompok_per_blok(k, pesanan, blok_dari_excel, channel_ids=channel_ids,
                                         couriers=KURIR_FILTER_SPX_STANDARD)


def _subkelompok_spx_standard(k: Klien, pesanan: list[dict], pagi: bool, spesial_saja: bool,
                              blok_dari_excel: dict[str, str] | None = None) -> dict[str, list[dict]]:
    """Sub-kelompok SPX Standard. `spesial_saja`: hanya SKU spesial (key "SPESIAL-<SKU>" -> label
    SPX-STANDARD-SPESIAL-<SKU>, lihat pisah_spesial_per_sku(); hitungan hanya dari pesanan SPX Standard
    lingkup `pagi`); selain itu per blok - langkah spesial berjalan SEBELUMNYA, jadi pesanan SKU spesial
    sudah masuk picklist sendiri."""
    if spesial_saja:
        spesial, _ = pisah_spesial_per_sku(k, pesanan)
        log.info("  %d SKU spesial SPX Standard%s (>= %d pesanan/SKU, %d pesanan)",
                 len(spesial), " Pagi" if pagi else "", MIN_RESI, sum(map(len, spesial.values())))
        return {f"SPESIAL-{sku}": v for sku, v in spesial.items()}
    return _kelompok_spx_standard(k, pesanan, pagi, blok_dari_excel)


def rencana_spx_standard(k: Klien, pagi: bool = False, sekarang: datetime | None = None,
                         blok_dari_excel: dict[str, str] | None = None,
                         spesial_saja: bool = False) -> None:
    """Mode uji picklist SPX Standard: hanya membaca data, tidak mengubah apa pun di Jubelio."""
    pesanan = ambil_pesanan_spx_standard(k, pagi, sekarang)
    log.info("[UJI] %s pesanan siap proses %3d, %s",
             "Shopee Pagi SPX Standard" if pagi else "SPX Standard", len(pesanan),
             "hanya SKU spesial" if spesial_saja else "dipecah per blok")
    _log_rencana_subkelompok(_subkelompok_spx_standard(k, pesanan, pagi, spesial_saja, blok_dari_excel))


def proses_spx_standard(k: Klien, file_riwayat: Path, folder_label: Path, pagi: bool = False,
                        sekarang: datetime | None = None,
                        blok_dari_excel: dict[str, str] | None = None,
                        spesial_saja: bool = False) -> list[dict]:
    """Picklist SPX Standard. Dua langkah TERPISAH (alur.py, spesial dulu): `spesial_saja` True = HANYA SKU
    yang punya >= MIN_RESI pesanan (picklist "SPX-STANDARD-SPESIAL-<SKU>" + versi pagi
    "SHOPEE-PAGI-SPX-STANDARD-SPESIAL-<SKU>", keduanya di SUBFOLDER_SPX_STANDARD_SPESIAL dengan
    detail-resi-spesial-spx-standard.xlsx); False = sisanya digabung (TANPA dipisah satuan/kombinasi), dipecah per
    BLOK rak gudang (A/B/C/D/LAINNYA - lihat _kelompok_spx_standard()/_proses_subkelompok()), masing-masing
    dipecah lagi kalau > MAKS_PESANAN_PICKLIST. Label/nama file "SPX-STANDARD-BLOK-A" dst, disimpan di
    SUBFOLDER_SPX_STANDARD. `pagi`: versi Shopee Pagi di hari event - hanya pesanan Shopee jam
    pesan <= 12:00, label "SHOPEE-PAGI-SPX-STANDARD-BLOK-A" dst, disimpan di SUBFOLDER_SPX_PAGI
    (ikut tercetak bersama jenis cetak spx-pagi). Dipanggil lewat mode event saja, tidak pernah
    dari alur harian. Kegagalan 1 sub-kelompok tidak menghentikan yang lain."""
    pesanan = ambil_pesanan_spx_standard(k, pagi, sekarang)
    subkelompok = _subkelompok_spx_standard(k, pesanan, pagi, spesial_saja, blok_dari_excel)
    if pagi:
        nama, label = "Shopee Pagi SPX Standard", LABEL_SHOPEE_PAGI_SPX_STANDARD
        subfolder = SUBFOLDER_SPX_PAGI
    else:
        nama, label = "SPX Standard", LABEL_SPX_STANDARD
        subfolder = SUBFOLDER_SPX_STANDARD
    return _proses_subkelompok(k, nama, label, subkelompok, file_riwayat, folder_label,
                               kurir=None, prefix="", subfolder=subfolder)


# ============================================================== 2. picklist
def buat_picklist(k: Klien, sku: str, resi_spesial: set[str], kurir: str | None = None,
                  batas: datetime | None = None,
                  pesanan_awal: list[dict] | None = None) -> tuple[int, str, list[int], list[dict]]:
    """`kurir`, `batas`: lihat cari_pesanan(). `pesanan_awal`: hasil cari_pesanan() yang sudah diambil lebih
    dulu (prefetch di proses()), dipakai HANYA percobaan pertama - percobaan ulang (picklist ditolak karena
    pesanan sudah dipakai) selalu mencari ulang."""
    for coba in range(1, MAKS_COBA_PICKLIST + 1):
        ditemukan = pesanan_awal if (coba == 1 and pesanan_awal is not None) else cari_pesanan(k, sku, kurir, batas)
        pakai, _ = saring(ditemukan, resi_spesial, kurir)
        if len(pakai) < MIN_RESI:
            raise Lewati(f"pesanan tersisa {len(pakai)} (< {MIN_RESI})")
        ids = [o["salesorder_id"] for o in pakai]

        items, ids_pakai = _ambil_item_picklist(k, ids, saring=lambda it: _saring_item(sku, ids, it))
        hasil = _kirim_picklist(k, items, ids_pakai, coba, "filter ulang")
        if hasil:
            picklist_id, picklist_no, ids_diterima = hasil
            diterima = set(ids_diterima)
            sisa = [o for o in pakai if o["salesorder_id"] in diterima]
            return picklist_id, picklist_no, [o["salesorder_id"] for o in sisa], sisa
    raise ProsesError(f"Picklist tetap ditolak setelah {MAKS_COBA_PICKLIST} percobaan")


def _alasan_pesanan_tidak_valid(sku: str, so_id: int, xs: list[dict]) -> str | None:
    """Alasan 1 pesanan (item-itemnya `xs` dari items-to-pick) TIDAK boleh masuk picklist spesial `sku`,
    None kalau boleh. SKU biasa = 1 item per pesanan. SKU bundle (paket) meledak jadi >1 komponen per
    pesanan (bundle_item_id sama, 1 salesorder_detail_id); nama komponen tidak berhubungan dengan nama SKU
    jualan, jadi dicek lewat bundle_item_id, bukan nama. SKU bundle hanya boleh jadi spesial kalau namanya
    mengandung "PTAA" (lihat SKU_BUNDLE_DIIZINKAN) - bundle lain (PTAE, PTAD, BKAG, dst) tidak."""
    if len({x["salesorder_detail_id"] for x in xs}) != 1:
        return f"pesanan {so_id} berisi lebih dari 1 baris pesanan untuk {sku}"
    bundle_ids = {x.get("bundle_item_id") or 0 for x in xs}
    if len(bundle_ids) != 1:
        return f"pesanan {so_id}: item campur bundle dan non-bundle"
    if next(iter(bundle_ids)) == 0:
        if len(xs) != 1 or not str(xs[0].get("item_full_name", "")).startswith(f"{sku} - "):
            return f"ada item lain: {xs[0].get('item_full_name')}"
    elif SKU_BUNDLE_DIIZINKAN not in sku.lower():
        return f"SKU {sku} bundle tapi bukan {SKU_BUNDLE_DIIZINKAN.upper()}, tidak diproses sebagai spesial"
    for x in xs:
        if _angka(x["qty_ordered"]) != 1:
            return f"qty item {x['qty_ordered']} pada {x.get('salesorder_no')}"
    return None


def _per_pesanan(items: list[dict]) -> dict[int, list[dict]]:
    per_so: dict[int, list[dict]] = {}
    for x in items:
        per_so.setdefault(x["salesorder_id"], []).append(x)
    return per_so


def _cek_item(sku: str, ids: list[int], items: list[dict]) -> None:
    """Validasi KETAT hasil items-to-pick: pesanan mana pun yang bermasalah melempar Lewati (seluruh SKU
    dilewati). Dipakai tes & alur lama; buat_picklist() memakai _saring_item() yang hanya menggugurkan
    pesanan bermasalah. Aturan per pesanan: lihat _alasan_pesanan_tidak_valid()."""
    per_so = _per_pesanan(items)
    if sorted(per_so) != sorted(ids):
        raise Lewati("item dari Jubelio tidak cocok dengan pesanan")
    for so_id, xs in per_so.items():
        if (alasan := _alasan_pesanan_tidak_valid(sku, so_id, xs)):
            raise Lewati(alasan)
    lokasi = {x["location_id"] for x in items}
    if len(lokasi) != 1:
        raise Lewati(f"pesanan berasal dari {len(lokasi)} lokasi berbeda")


def _saring_item(sku: str, ids: list[int], items: list[dict]) -> list[dict]:
    """Seperti _cek_item() tapi TIDAK menggugurkan seluruh SKU karena 1-2 pesanan janggal: pesanan yang
    item-nya tidak cocok (item lain, qty bukan 1, bundle bukan PTAA, hilang dari items-to-pick, atau lokasi
    di luar lokasi terbanyak) dikeluarkan dan dicatat di log; yang lolos tetap dibuatkan picklist selama
    masih >= MIN_RESI (Lewati kalau kurang). Pesanan yang dikeluarkan TIDAK hilang: proses() melaporkannya
    lewat `dilepas` supaya main.py mengembalikannya ke picklist reguler."""
    per_so = _per_pesanan(items)
    buang: list[str] = [f"pesanan {so} tidak ada di items-to-pick" for so in ids if so not in per_so]
    lolos: dict[int, list[dict]] = {}
    for so_id, xs in per_so.items():
        alasan = _alasan_pesanan_tidak_valid(sku, so_id, xs)
        (buang.append(alasan) if alasan else lolos.__setitem__(so_id, xs))
    lokasi: dict = {}
    for xs in lolos.values():
        for lok in {x["location_id"] for x in xs}:
            lokasi[lok] = lokasi.get(lok, 0) + 1
    if len(lokasi) > 1:
        utama = max(lokasi, key=lambda lok: (lokasi[lok], str(lok)))
        for so_id in [s for s, xs in lolos.items() if {x["location_id"] for x in xs} != {utama}]:
            buang.append(f"pesanan {so_id} di lokasi {sorted({x['location_id'] for x in lolos[so_id]})}, "
                         f"bukan lokasi utama {utama}")
            del lolos[so_id]
    if buang:
        log.warning("  %d pesanan %s dikeluarkan dari picklist spesial (kembali ke reguler): %s",
                    len(buang), sku, "; ".join(buang[:5]) + (" ..." if len(buang) > 5 else ""))
    if len(lolos) < MIN_RESI:
        raise Lewati((buang[0] if buang else "pesanan valid") + f" (valid tersisa {len(lolos)} < {MIN_RESI})")
    return [x for xs in lolos.values() for x in xs]


def _pisahkan_stok_kosong(k: Klien, items: list[dict]) -> tuple[list[dict], list[str]]:
    """Seperti web Jubelio (terverifikasi dari rekaman sniff sungguhan, bukan tebakan dari kode JS):
    kalau total kebutuhan suatu komponen (item_id+location_id) melebihi stoknya, SEMUA pesanan
    yang butuh komponen itu ditandai 'stok kosong' lewat API wms/sales/empty-stock dan dikeluarkan
    dari daftar yang dipakai untuk membuat picklist (bukan cuma kelebihannya). Picklist tetap
    dibuat untuk pesanan yang komponennya masih cukup stok.
    Return: (item yang tetap diproses, daftar pesan ringkasan kekurangan per komponen)."""
    per_komponen: dict[tuple, list[dict]] = {}
    for x in items:
        per_komponen.setdefault((x["location_id"], x["item_id"]), []).append(x)

    kurang: dict[tuple, dict] = {}          # (location_id, item_id) -> {nama, pesanan[]}
    pesanan_kosong: set[str] = set()        # salesorder_no yang dikeluarkan
    for kunci, baris in per_komponen.items():
        stok = _angka(baris[0].get("end_qty"))
        total = sum(_angka(x["qty_ordered"]) for x in baris)
        if total > stok:
            info = kurang.setdefault(kunci, {"nama": baris[0].get("item_full_name"), "pesanan": []})
            for x in baris:
                if x["salesorder_no"] not in info["pesanan"]:
                    info["pesanan"].append(x["salesorder_no"])
                pesanan_kosong.add(x["salesorder_no"])

    if not pesanan_kosong:
        return items, []

    ids_kosong = sorted({x["salesorder_id"] for x in items if x["salesorder_no"] in pesanan_kosong})
    k.post("wms/sales/empty-stock", {"salesorder_ids": ids_kosong}, idempoten=True)   # menandai status: hasil sama bila diulang

    pesan = [f"{v['nama']} tidak cukup stok untuk: {', '.join(v['pesanan'])}" for v in kurang.values()]
    sisa = [x for x in items if x["salesorder_no"] not in pesanan_kosong]
    return sisa, pesan


def _mulai_backoff(awal: float, maks: float, faktor: float = 1.5):
    """Generator jeda polling adaptif (dipakai selesaikan_picking()/pesanan_selesai_pick()/
    _tunggu_dokumen() - BUKAN minta_resi(), yang jedanya sengaja tetap meniru web, lihat
    JEDA_RESI_S): makin lama status yang ditunggu belum siap, makin jarang dicek - responsif
    di awal (kebanyakan kasus selesai cepat), tidak membebani Jubelio dengan request status
    beruntun kalau ternyata lambat."""
    jeda = awal
    while True:
        yield jeda
        jeda = min(jeda * faktor, maks)


# ============================================================== 3. selesaikan picking
def _picking_selesai(p: dict) -> bool:
    # item CANCELED (pesanan dibatalkan customer setelah masuk picklist) tidak akan pernah
    # FINISH_PICK — jangan ditunggu (insiden 2026-10-10: JNT-1QTY-REGULER-1B/2A macet 90 dtk).
    # Begitu juga REQUEST_CANCEL (insiden 2026-12-15: PICK-000217114 gagal dipulihkan).
    items = p.get("items") or []
    return bool(p.get("is_completed")) and bool(items) and all(
        i.get("wms_status") == "FINISH_PICK" for i in items
        if i.get("wms_status") not in STATUS_BATAL_PICKING)


def selesaikan_picking(k: Klien, picklist_id: int) -> None:
    p = k.get(f"sales/picklists/{picklist_id}")
    if _picking_selesai(p):
        log.info("  Picking sudah selesai sebelumnya")
        return
    bin_lokasi = {loc: k.get(f"wms/default-bin/{loc}")["bin_id"]
                  for loc in {i["location_id"] for i in p["items"]}}

    body = {
        "is_completed": True, "is_warehouse": True,
        "items": [{"bin_id": bin_lokasi[i["location_id"]], "bundle_item_id": i["bundle_item_id"],
                   "item_id": i["item_id"], "location_id": i["location_id"],
                   "picklist_detail_id": i["picklist_detail_id"],
                   "qty_ordered": _bulat(i["qty_ordered"]), "qty_picked": _bulat(i["qty_ordered"]),
                   "salesorder_detail_id": i["salesorder_detail_id"],
                   "salesorder_id": i["salesorder_id"], "invoice_no": i.get("invoice_no"),
                   "update": True, "package_id": i.get("package_id") or 0,
                   "package_detail_id": i.get("package_detail_id") or 0} for i in p["items"]],
        "picklist_id": p["picklist_id"], "picklist_no": p["picklist_no"], "note": p.get("note"),
    }
    # menyelesaikan picklist yang SUDAH ada (picklist_id terisi): hasil sama bila diulang, dan
    # selesaikan_picking() memeriksa _picking_selesai() sebelum & sesudahnya
    k.post("wms/sales/picklists/", body, idempoten=True)

    # penanda selesai (di UI: tulisan merah -> hitam)
    batas = time.monotonic() + TUNGGU_PICKING_S
    backoff = _mulai_backoff(0.5, 3)
    while True:
        p = k.get(f"sales/picklists/{picklist_id}")
        if _picking_selesai(p):
            return
        if time.monotonic() > batas:
            status = sorted({str(i.get("wms_status")) for i in p.get("items") or []})
            raise ProsesError(f"Picking belum selesai setelah {TUNGGU_PICKING_S} detik (status {status})")
        k.tidur(next(backoff))


# ============================================================== 4. Picking > Selesai
def pesanan_selesai_pick(k: Klien, picklist_no: str, jumlah: int) -> list[dict]:
    batas = time.monotonic() + TUNGGU_FINISH_PICK_S
    backoff = _mulai_backoff(1, 5)
    while True:
        data = _ambil_berhalaman(k, "wms/sales/v2/orders/finish-pick/",
                                 {"q": picklist_no, "is_printed": 0},
                                 f"Picking Selesai {picklist_no}")
        hasil = _urut_waktu([o for o in data if o.get("picklist_no") in (None, picklist_no)],
                            terbaru_dulu=True)
        if len(hasil) >= jumlah or time.monotonic() > batas:
            return hasil
        k.tidur(next(backoff))


# ============================================================== 5. siap dikirim
def info_slot_pickup(k: Klien, pesanan: list[dict]) -> None:
    """Seperti web: kirim 1 salesorder_id per kurir. Hanya menampilkan slot, tidak memilih."""
    per_kurir = {}
    for o in pesanan:
        per_kurir.setdefault(o.get("shipper"), o["salesorder_id"])
    try:
        k.post("shipment/shipper-pickup-time/", {"ids": list(per_kurir.values())}, idempoten=True)
    except ProsesError as e:
        log.warning("  Info slot pickup gagal diambil (diabaikan): %s", e)


def _ada_resi(r: dict) -> bool:
    return bool(str(r.get("tracking_no") or "").strip())


def _batal(r: dict) -> bool:
    """CANCELED / CANCELLED / IN_CANCEL: resinya tidak akan pernah keluar."""
    return any("CANCEL" in str(r.get(x) or "").upper()
               for x in ("internal_status", "wms_status", "channel_status", "marketplace_status"))


def _cek_batal_detail(k: Klien, rows: list[dict]) -> None:
    """Status di respons resi bisa tertinggal; pastikan lewat detail pesanan. Tiap pesanan
    independen (GET sales/orders/<id>), jadi dicek BERSAMAAN lewat ThreadPoolExecutor - bisa
    sampai MAKS_PESANAN_PICKLIST (200) pesanan sekaligus kalau resi timeout di picklist besar."""
    if not rows:
        return

    def _ambil(r: dict) -> tuple[dict, dict | None]:
        try:
            return r, k.get(f"sales/orders/{r['salesorder_id']}")
        except ProsesError as e:
            log.warning("  Status pesanan %s gagal dicek: %s", r.get("salesorder_no"), e)
            return r, None

    with ThreadPoolExecutor(max_workers=min(MAKS_WORKER_PARALEL, len(rows))) as ex:
        for r, o in ex.map(_ambil, rows):
            if o is not None:
                r.update({x: o.get(x) for x in ("internal_status", "wms_status", "channel_status")})


def minta_resi(k: Klien, ids: list[int], tunggu_s: int | None = None) -> list[dict]:
    """Ulangi seperti web sampai semua nomor resi terisi (atau batas waktu habis).
    Pesanan yang dibatalkan tidak ditunggu."""
    tunggu_s = TUNGGU_RESI_S if tunggu_s is None else tunggu_s
    mulai = time.monotonic()
    batas = mulai + tunggu_s
    gerbang = getattr(k, "gerbang_resi", None)
    jumlah_resi, terakhir_maju = -1, mulai
    while True:
        # hanya REQUEST-nya yang dibatasi gerbang; tidur menunggu tidak menahan slot
        if gerbang is None:
            rows = k.post("wms/sales/shipments/orders/", {"ids": ids}, idempoten=True)   # sengaja diulang seperti web
        else:
            with gerbang:
                rows = k.post("wms/sales/shipments/orders/", {"ids": ids}, idempoten=True)
        tunggu = [r for r in rows if not _ada_resi(r) and not _batal(r)]
        if not tunggu:
            return rows
        sekarang = time.monotonic()
        ada_n = len(rows) - len(tunggu)
        if ada_n != jumlah_resi:
            jumlah_resi, terakhir_maju = ada_n, sekarang
        macet = (TUNGGU_RESI_MACET_S > 0 and any(_ada_resi(r) for r in rows)
                 and sekarang - terakhir_maju >= TUNGGU_RESI_MACET_S)
        if macet and sekarang <= batas:
            log.info("  %d dari %d pesanan sudah dapat resi, %d lainnya tidak maju selama %d detik - label "
                     "sisanya menyusul (resi susulan), tidak ditunggu sampai %d detik",
                     ada_n, len(rows), len(tunggu), TUNGGU_RESI_MACET_S, tunggu_s)
        if sekarang > batas or macet:
            _cek_batal_detail(k, tunggu)
            kosong = [r["salesorder_no"] for r in tunggu if not _batal(r)]
            if kosong:
                log.warning("  %d pesanan belum dapat resi setelah %d detik: %s",
                            len(kosong), min(tunggu_s, int(sekarang - mulai)), kosong)
                # alasan dari marketplace (insiden 2026-10-19: Shopee SPX Hemat "The order is not
                # valid to ship." berjam-jam) - dicatat supaya sebab tidak perlu ditebak lagi
                alasan = {}
                for r in tunggu:
                    if not _batal(r):
                        a = (f"channel_status={r.get('channel_status')!r} "
                             f"marketplace_status={r.get('marketplace_status')!r}")
                        alasan.setdefault(a, []).append(str(r.get("salesorder_no")))
                for a, nomor in alasan.items():
                    log.warning("  Alasan dari Jubelio untuk %d pesanan: %s (mis. %s)",
                                len(nomor), a, ", ".join(nomor[:3]))
            return rows
        k.tidur(JEDA_RESI_S if time.monotonic() - mulai < AMBANG_RESI_LAMA_S else JEDA_RESI_LAMA_S)


# ============================================================== 6. label PDF
def _report_source(html: str) -> dict:
    kunci = "telerik_ReportViewer("
    i = html.find(kunci)
    if i < 0:
        raise ProsesError("Halaman label tidak berisi konfigurasi report")
    cfg, _ = json.JSONDecoder().raw_decode(html, i + len(kunci))
    return cfg["reportSource"]


def _tunggu_dokumen(k: Klien, dasar: str, doc_id: str, referer: str) -> None:
    batas = time.monotonic() + TUNGGU_PDF_S
    backoff = _mulai_backoff(0.3, 2)
    while True:
        r = k.report_get(f"{_api_report(referer)}/{dasar}/documents/{doc_id}/info", referer=referer,
                         timeout=TUNGGU_INFO_DOKUMEN_S)
        if r.status_code == 200:
            return
        if r.status_code != 202:
            raise ProsesError(f"Pembuatan dokumen gagal (HTTP {r.status_code}): {r.text[:200]}")
        if time.monotonic() > batas:
            raise DokumenMacet(f"Dokumen belum selesai dibuat setelah {TUNGGU_PDF_S} detik")
        k.tidur(next(backoff))


def _expired(e: ProsesError) -> bool:
    return "410" in str(e) and "Expired" in str(e)


def _ulang_label(e: ProsesError) -> bool:
    """Gagal yang diulang unduh_label() dari awal dengan client baru (lihat di sana)."""
    return _expired(e) or isinstance(e, DokumenMacet)


def _buat_instance_report(k: Klien, rs: dict, referer: str) -> str:
    """clients -> parameters -> instances."""
    c = k.report_post("clients", {"timeStamp": int(time.time() * 1000)},
                      referer=referer)["clientId"]
    params = k.report_post(f"clients/{c}/parameters",
                           {"report": rs["report"], "parameterValues": rs["parameters"]},
                           referer=referer)
    nilai = {p["id"]: p["value"] for p in params}
    inst = k.report_post(f"clients/{c}/instances",
                         {"report": rs["report"], "parameterValues": nilai},
                         referer=referer)
    return f"clients/{c}/instances/{inst['instanceId']}"


def unduh_label(k: Klien, ids: list[int], tujuan: Path, lazada: bool = False) -> Path:
    """Client Telerik report-prod hanya hidup di memori 1 node; kalau node itu kehilangan
    client kita (HTTP 410 "Client ... not found. Expired.") di langkah MANA PUN - instances,
    documents, info, sampai unduh PDF-nya (insiden 2026-10-06: 20 picklist TERHENTI di
    langkah documents, 1 di unduh PDF, yang dulu tidak ikut diulang) - ATAU dokumennya macet
    tidak kunjung jadi (DokumenMacet, lihat TUNGGU_PDF_S), ulangi SELURUH alur dari halaman
    label dengan client baru (url label & token baru, bisa jatuh ke node lain), sampai
    TUNGGU_LABEL_S habis. `lazada`: lihat _unduh_label_sekali()."""
    mulai = time.monotonic()
    batas = mulai + TUNGGU_LABEL_S
    coba = 0
    while True:
        coba += 1
        host = HOST_REPORT[(coba - 1) % len(HOST_REPORT)]
        try:
            isi = _unduh_label_sekali(k, ids, host, lazada)
            break
        except (ProsesError, requests.exceptions.ConnectionError,
                requests.exceptions.Timeout) as e:
            # gagal APA PUN di host pertama -> langsung coba host cadangan; selanjutnya hanya
            # kalau client kedaluwarsa/dokumen macet
            if coba > 1 and not (isinstance(e, ProsesError) and _ulang_label(e)):
                raise
            if time.monotonic() + JEDA_COBA_LABEL_S > batas:
                raise type(e)(f"{e} (menyerah setelah {coba} percobaan dengan client baru, "
                              f"{durasi(time.monotonic() - mulai)})") from e
            log.info("  Label gagal di %s (percobaan %d: %s), ulangi dari awal dengan client "
                     "baru di %s %d detik lagi", host, coba, e,
                     HOST_REPORT[coba % len(HOST_REPORT)], JEDA_COBA_LABEL_S)
            k.tidur(JEDA_COBA_LABEL_S)
    if coba > 1:
        log.info("  Label berhasil di percobaan %d via %s (%s)", coba, host,
                 durasi(time.monotonic() - mulai))
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    tujuan.write_bytes(isi)
    return tujuan


# Template "Label Pengiriman Lazada" berukuran A5 (148x210 mm), sedangkan kertas label thermal
# 100x150 mm. PDF disimpan A5 asli (sama dengan unduhan manual); label Lazada dicetak MANUAL
# oleh tim dengan skala custom 68% (100/148 = 67,6%) - TIDAK ada cetak bulk Lazada.


def _unduh_label_sekali(k: Klien, ids: list[int], host: str = HOST_REPORT_UTAMA,
                        lazada: bool = False) -> bytes:
    """`lazada`: tambahkan isFromLz=true seperti web untuk pesanan Lazada. Tanpa ini Jubelio
    memberi template umum "Label Pengiriman" (PDF beda dari unduhan manual); dengan ini
    template "Label Pengiriman Lazada" (sniff 2026-10-07)."""
    params = {**_ids_param(ids), "tz": "Asia/Jakarta"}
    if lazada:
        params["isFromLz"] = "true"
    j = k.get("reports/shipping-label/", params)
    # API Jubelio memberi URL di report-prod; dialihkan ke `host` untuk seluruh alur ini
    url_halaman = _ganti_host(j["url"], host)
    halaman = k.report_get(url_halaman, referer="https://v2.jubelio.com/")
    if halaman.status_code != 200:
        raise ProsesError(f"Halaman label gagal dibuka (HTTP {halaman.status_code})")
    rs = _report_source(halaman.text)
    # referer LOKAL (bukan k.halaman_report - k dibagi banyak worker paralel sekaligus, lihat
    # proses(); menimpa atribut bersama itu race condition, lihat catatan di Klien.__init__).
    referer = url_halaman

    dasar = _buat_instance_report(k, rs, referer)

    pdf = {"format": "PDF", "deviceInfo": {"ImmediatePrint": True, "BasePath": "/api/reports"},
           "useCache": True}
    try:
        doc = k.report_post(f"{dasar}/documents", pdf, referer=referer)["documentId"]
        _tunggu_dokumen(k, dasar, doc, referer)
    except ProsesError as e:
        if _ulang_label(e):
            # client hilang (HTML5 di client yang sama pasti 410 juga) / dokumen macet di node
            # ini (HTML5 di node yang sama ikut macet - insiden 2026-10-06) -> unduh_label()
            # mengulang dari awal dengan client baru
            raise
        # cara web: buat tampilan HTML5 dulu, lalu PDF berdasarkan dokumen itu
        log.info("  PDF langsung gagal (%s), mencoba lewat HTML5", e)
        html5 = k.report_post(f"{dasar}/documents", {
            "format": "HTML5", "useCache": True, "deviceInfo": {
                "enableSearch": True, "ContentOnly": True, "UseSVG": True, "BasePath": "/api/reports"}},
            referer=referer)
        _tunggu_dokumen(k, dasar, html5["documentId"], referer)
        doc = k.report_post(f"{dasar}/documents",
                            {**pdf, "baseDocumentID": html5["documentId"]},
                            referer=referer)["documentId"]
        _tunggu_dokumen(k, dasar, doc, referer)

    url_dok = f"{_api_report(referer)}/{dasar}/documents/{doc}"
    r = k.report_get(url_dok, params={"response-content-disposition": "attachment"},
                     referer=referer, timeout=TUNGGU_UNDUH_PDF_S)
    if r.status_code != 200 or not r.content.startswith(b"%PDF"):
        url_alt = _ganti_host(url_dok, next(h for h in HOST_REPORT if h != host))
        log.info("  Unduh PDF label dari %s gagal (HTTP %s), coba %s",
                 url_dok, r.status_code, url_alt)
        r = k.report_get(url_alt, params={"response-content-disposition": "attachment"},
                         referer=referer, timeout=TUNGGU_UNDUH_PDF_S)
    if r.status_code != 200 or not r.content.startswith(b"%PDF"):
        jenis = r.headers.get("content-type") or ""
        # isi JSON ikut dicantumkan supaya _expired() bisa mengenali 410 "Client ... Expired."
        rinci = f": {jubelio._pesan(r)}" if "json" in jenis else ""
        raise ProsesError(f"Unduh PDF label gagal (HTTP {r.status_code}, {jenis}){rinci}")
    return r.content


# ============================================================== riwayat
# Workbook riwayat_picklist.xlsx & detail-resi-*.xlsx dibuka SEKALI per file (cache di sini,
# key = path resolve()) dan disimpan SEKALI di akhir proses lewat tutup_riwayat() (dipanggil
# main.py lewat finally), menghindari load_workbook()+wb.save() ULANG seluruh file tiap
# picklist/batch (O(n^2) kalau dibuka-simpan tiap baris). File ini kecil, jadi cukup 1x per
# proses - mirip rekap_master_excel.py (PICKLIST.xlsx kecil per sesi, disimpan tiap picklist).
# catat_detail_spesial() bisa dipanggil dari beberapa thread worker sekaligus (lihat
# MAKS_WORKER_PARALEL di proses()), jadi semua akses _wb_cache/worksheet dikunci _lock_wb.
_wb_cache: dict[Path, "Workbook"] = {}
_lock_wb = threading.Lock()


def _wb_buka(file: Path, judul: str, kolom: list[str], lebar: tuple[int, ...],
             perbaiki_lama=None) -> tuple["Workbook", "Worksheet"]:
    """Workbook `file` dari cache _wb_cache; belum ada di cache -> dimuat dari disk, atau dibuat
    baru (sheet `judul`, header `kolom`, lebar kolom A.. `lebar`). `perbaiki_lama(ws)`: dipanggil
    hanya untuk file lama yang baru dimuat dari disk. Panggil dengan _lock_wb dipegang."""
    from openpyxl import Workbook, load_workbook

    key = file.resolve()
    if key in _wb_cache:
        wb = _wb_cache[key]
        return wb, wb.active
    if file.exists():
        wb = load_workbook(file)
        ws = wb.active
        if perbaiki_lama:
            perbaiki_lama(ws)
    else:
        file.parent.mkdir(parents=True, exist_ok=True)
        wb = Workbook()
        ws = wb.active
        ws.title = judul
        ws.append(kolom)
        for kol, lbr in zip("ABCDEFGH", lebar):
            ws.column_dimensions[kol].width = lbr
    _wb_cache[key] = wb
    return wb, ws


def _tambah_kolom_durasi(ws) -> None:
    if ws.cell(1, len(KOLOM_RIWAYAT)).value is None:    # file lama belum punya kolom Durasi
        ws.cell(1, len(KOLOM_RIWAYAT), KOLOM_RIWAYAT[-1])
        ws.column_dimensions["H"].width = 18


def _wb_riwayat(file: Path) -> tuple["Workbook", "Worksheet"]:
    return _wb_buka(file, "Riwayat", KOLOM_RIWAYAT, (18, 16, 18, 14, 12, 60, 60, 18),
                    _tambah_kolom_durasi)


def _perbarui_riwayat(ws, baris: dict) -> bool:
    """Perbarui baris riwayat TERAKHIR picklist yang sama dengan hasil download ulang. Waktu & SKU
    proses awal dipertahankan; Resi Keluar/File Label lama tetap kalau hasil baru kosong (gagal
    lagi). False kalau picklist itu belum ada di riwayat."""
    kol = {nama: i for i, nama in enumerate(KOLOM_RIWAYAT, 1)}
    for r in range(ws.max_row, 1, -1):
        if ws.cell(r, kol["No Picklist"]).value != baris.get("No Picklist"):
            continue
        for nama in ("Waktu", "SKU"):
            if not ws.cell(r, kol[nama]).value:
                ws.cell(r, kol[nama]).value = baris.get(nama)
        ws.cell(r, kol["Resi Keluar"]).value = rekap_master_excel.gabung_resi(
            ws.cell(r, kol["Resi Keluar"]).value or None, baris.get("Resi Keluar"),
            baris.get("Total Pesanan"))
        for nama in ("Total Pesanan", "File Label", "Durasi"):
            if baris.get(nama) not in (None, ""):
                ws.cell(r, kol[nama]).value = baris[nama]
        ws.cell(r, kol["Catatan"]).value = baris.get("Catatan", "")
        return True
    return False


def catat_riwayat(file: Path, baris: dict, perbarui: bool = False) -> None:
    """Tambah 1 baris ke riwayat. `perbarui` (download ulang picklist gagal): baris picklist yang
    sama diperbarui, bukan ditambah."""
    try:
        with _lock_wb:
            wb, ws = _wb_riwayat(file)
            if not (perbarui and _perbarui_riwayat(ws, baris)):
                ws.append([baris.get(kol, "") for kol in KOLOM_RIWAYAT])
    except PermissionError:
        cadangan = file.with_suffix(".csv")
        log.warning("  %s sedang dibuka di Excel; riwayat ditulis ke %s", file.name, cadangan.name)
        baru = not cadangan.exists()
        with open(cadangan, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=KOLOM_RIWAYAT)
            if baru:
                w.writeheader()
            w.writerow({kol: baris.get(kol, "") for kol in KOLOM_RIWAYAT})


def _wb_detail_spesial(file: Path) -> tuple["Workbook", "Worksheet"]:
    return _wb_buka(file, "Detail", KOLOM_DETAIL_SPESIAL, (18, 16, 22, 18))


def catat_detail_spesial(folder_label: Path, nama_file: str, baris_list: list[dict]) -> None:
    """Tulis/tambah `baris_list` (kolom KOLOM_DETAIL_SPESIAL) ke `folder_label/nama_file` -
    1 file per sesi, dipanggil dari lanjutkan_picklist() - lihat NAMA_DETAIL_SPESIAL/
    NAMA_DETAIL_BUKAN_SPESIAL untuk kapan masing-masing nama file dipakai."""
    file = folder_label / nama_file
    try:
        with _lock_wb:
            wb, ws = _wb_detail_spesial(file)
            for baris in baris_list:
                ws.append([baris.get(kol, "") for kol in KOLOM_DETAIL_SPESIAL])
    except PermissionError:
        cadangan = file.with_suffix(".csv")
        log.warning("  %s sedang dibuka di Excel; detail ditulis ke %s", file.name, cadangan.name)
        baru = not cadangan.exists()
        with open(cadangan, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=KOLOM_DETAIL_SPESIAL)
            if baru:
                w.writeheader()
            for baris in baris_list:
                w.writerow({kol: baris.get(kol, "") for kol in KOLOM_DETAIL_SPESIAL})


def tutup_riwayat() -> None:
    """Simpan semua workbook riwayat/detail-spesial yang dibuka selama proses ke disk SEKALI -
    WAJIB dipanggil di akhir proses (main.py, lewat finally). Kalau sedang dibuka di Excel
    (PermissionError), dicoba ulang singkat lalu disimpan ke file cadangan supaya baris yang
    sudah ditulis di memori proses ini tidak hilang."""
    import peringatan_gagal

    for key, wb in list(_wb_cache.items()):
        try:
            for coba in range(3):
                try:
                    wb.save(key)
                    break
                except PermissionError:
                    if coba < 2:
                        time.sleep(2)
            else:
                cadangan = key.with_name(f"{key.stem}_tertunda_{datetime.now():%Y%m%d_%H%M%S}.xlsx")
                wb.save(cadangan)
                peringatan_gagal.catat(
                    f"{key.name} sedang dibuka (tutup dulu di Excel) - baris baru disimpan "
                    f"sementara ke {cadangan.name}, gabungkan manual ke {key.name}")
        except Exception as e:     # noqa: BLE001 - jangan sampai proses picklist utama gagal
            peringatan_gagal.catat(f"Gagal simpan {key.name} maupun cadangannya: {e}")
    _wb_cache.clear()


# ============================================================== alur
def _nama_file(teks: str) -> str:
    return re.sub(r"[^\w.-]+", "_", teks)


def perintah_lanjut(picklist_no: str, folder_label: Path, nama: str,
                    tag: str | None = None, subfolder: str | None = None) -> str:
    """Perintah --lanjut lengkap untuk picklist yang TERHENTI, dicantumkan di Catatan
    riwayat/peringatan supaya tinggal disalin. Membawa nama label, tag/subfolder, dan folder
    sesi asal - tanpa itu lanjutkan() tidak tahu picklist ini dari alur mana, sehingga PDF-nya
    tidak masuk subfolder yang dibaca print_spesial.py --jenis dan tidak satu sesi dengan
    label lain dari proses yang sama."""
    def _kutip(s: str) -> str:
        return f'"{s}"' if " " in s else s

    bagian = [r".\bat\jalankan.bat", "--lanjut", picklist_no, "--nama", _kutip(nama)]
    if tag:
        bagian += ["--tag", tag]
    if subfolder:
        bagian += ["--subfolder", subfolder]
    bagian += ["--sesi", f"{folder_label.parent.name}/{folder_label.name}", "--jalankan"]
    return " ".join(bagian)


def _log_fase(picklist_no: str, t: dict[str, float]) -> None:
    """Satu baris log durasi per fase langkah 3-6 satu picklist: "picking" (selesaikan picking + tunggu
    Picking > Selesai), "resi" (minta resi sampai terisi), "pdf" (unduh label). Dasar optimasi berikutnya -
    cari tahu fase mana yang paling lama sebelum menebak."""
    urut = [("picking", "mulai"), ("resi", "picking"), ("pdf", "resi")]
    bagian = [f"{fase} {durasi(t[fase] - t[sebelum])}" for fase, sebelum in urut if fase in t and sebelum in t]
    if bagian:
        log.info("  Durasi fase %s: %s", picklist_no, " | ".join(bagian))


def lanjutkan_picklist(k: Klien, picklist_id: int, picklist_no: str, jumlah: int,
                       sku: str, folder_label: Path, nama_file: str | None = None,
                       tag: str | None = None, subfolder: str | None = None) -> dict:
    """Langkah 3-6 (lihat _lanjutkan_picklist_inti()) + metrik durasi per fase (picking | resi | pdf): berhasil
    maupun gagal (fase yang gagal, galatnya, dan durasi sampai gagal tercatat) di logs/metrik-*.jsonl."""
    t_fase = {"mulai": time.monotonic()}
    try:
        baris = _lanjutkan_picklist_inti(k, picklist_id, picklist_no, jumlah, sku, folder_label,
                                         nama_file, tag, subfolder, t_fase)
    except Exception as e:
        _catat_metrik_fase(picklist_no, sku, jumlah, t_fase, tag, subfolder, galat=e)
        raise
    _catat_metrik_fase(picklist_no, sku, jumlah, t_fase, tag, subfolder, hasil=baris)
    return baris


_URUTAN_FASE = (("picking", "mulai"), ("resi", "picking"), ("pdf", "resi"))


def _catat_metrik_fase(picklist_no: str, sku: str, jumlah: int, t_fase: dict[str, float],
                       tag: str | None, subfolder: str | None, hasil: dict | None = None,
                       galat: BaseException | None = None) -> None:
    """Metrik tiap fase langkah 3-6 satu picklist + satu baris total. Fase yang tidak sempat selesai (gagal)
    dicatat ok=False dengan durasi sejak fase sebelumnya selesai. Tidak pernah melempar error."""
    try:
        sekarang_mono, sekarang_epoch = time.monotonic(), time.time()

        def epoch(mono: float) -> float:
            return sekarang_epoch - (sekarang_mono - mono)

        ctx = {"picklist": picklist_no, "sku": sku, "pesanan": jumlah, "tag": tag, "subfolder": subfolder}
        gagal_di = None
        for fase, sebelum in _URUTAN_FASE:
            if sebelum not in t_fase:
                break
            if fase in t_fase:
                metrik.catat("fase", fase, t_fase[fase] - t_fase[sebelum], mulai=epoch(t_fase[sebelum]), **ctx)
            else:
                gagal_di = fase
                metrik.catat("fase", fase, sekarang_mono - t_fase[sebelum], ok=False, galat=galat,
                             mulai=epoch(t_fase[sebelum]), **ctx)
                break
        total = sekarang_mono - t_fase["mulai"]
        tambahan = {"gagal_di": gagal_di}
        if hasil is not None:
            tambahan.update(resi_keluar=hasil.get("Resi Keluar"), tanpa_resi=len(hasil.get("Tanpa Resi") or []),
                            catatan=hasil.get("Catatan") or None)
            try:
                if hasil.get("File Label"):
                    tambahan["ukuran_pdf_kb"] = round(Path(hasil["File Label"]).stat().st_size / 1024, 1)
            except OSError:
                pass
        metrik.catat("picklist", "langkah_3_6", total, ok=galat is None, galat=galat,
                     mulai=epoch(t_fase["mulai"]), **ctx, **tambahan)
    except Exception as e:      # noqa: BLE001 - metrik tidak boleh menggagalkan picklist
        log.debug("Metrik fase tidak tertulis: %s", e)


def _tahap_picking(k: Klien, picklist_id: int, picklist_no: str, jumlah: int,
                   t_fase: dict[str, float]) -> list[dict]:
    """Langkah 3-5 (selesaikan picking, cari pesanan di Picking > Selesai, info slot pickup) - sebelum menunggu resi."""
    log.info("  [3] Selesaikan picking %s", picklist_no)
    selesaikan_picking(k, picklist_id)

    log.info("  [4] Cari pesanan %s di Picking > Selesai", picklist_no)
    pesanan = pesanan_selesai_pick(k, picklist_no, jumlah)
    t_fase["picking"] = time.monotonic()
    if not pesanan:
        raise ProsesError(f"Tidak ada pesanan {picklist_no} di Picking > Selesai "
                          "(mungkin label sudah dicetak)")
    if len(pesanan) != jumlah:
        log.warning("  Pesanan di Picking > Selesai %d, picklist berisi %d", len(pesanan), jumlah)
    biasa = [o for o in pesanan if not _spx_instant(o)]
    if biasa:
        log.info("  [5] Siap dikirim: minta resi untuk %d pesanan", len(biasa))
        info_slot_pickup(k, biasa)
    return pesanan


def _baris_instant(k: Klien, pesanan: list[dict]) -> list[dict]:
    """Baris pengganti hasil minta_resi() untuk pesanan SPX Instant: resinya TIDAK diminta (bukan "Siap Kirim"),
    labelnya tetap dicetak kecuali pesanannya batal."""
    if not pesanan:
        return []
    log.info("  [5] SPX Instant: %d pesanan hanya cetak label - TIDAK siap kirim, resi tidak diambil", len(pesanan))
    rows = [{**{x: o.get(x) for x in ("salesorder_id", "salesorder_no", "internal_status", "wms_status",
                                      "channel_status", "marketplace_status")}, "_instant": True}
            for o in pesanan]
    _cek_batal_detail(k, rows)
    return rows


def _siap_cetak(r: dict) -> bool:
    """Labelnya boleh diunduh: sudah punya resi, atau SPX Instant (tanpa resi) yang tidak batal."""
    return not _batal(r) if r.get("_instant") else _ada_resi(r)


def _tahap_label(k: Klien, rows: list[dict], pesanan: list[dict], picklist_no: str, jumlah: int,
                 sku: str, folder_label: Path, nama_file: str | None, tag: str | None,
                 subfolder: str | None, t_fase: dict[str, float]) -> dict:
    """Langkah 6 + pencatatan, sesudah nomor resi terisi (`rows` = hasil minta_resi())."""
    baris_ada_resi = [r for r in rows if _siap_cetak(r)]
    ada_resi = [r["salesorder_id"] for r in baris_ada_resi]
    batal = [str(r.get("salesorder_no")) for r in rows if not _siap_cetak(r) and _batal(r)]
    tanpa_resi = [str(r.get("salesorder_no")) for r in rows if not _siap_cetak(r) and not _batal(r)]
    instant = sum(1 for r in baris_ada_resi if r.get("_instant"))
    if batal:
        log.info("  %d pesanan dibatalkan, tidak dicetak (tetap dihitung selesai): %s",
                 len(batal), ", ".join(batal))
    peringatan_resi.catat_tanpa_resi(picklist_no, sku, tanpa_resi)
    catatan = "; ".join(teks for teks in (
        f"batal, tidak dicetak: {', '.join(batal)}" if batal else "",
        f"belum dapat resi: {', '.join(tanpa_resi)}" if tanpa_resi else "",
        f"SPX Instant: {instant} label tanpa resi (belum siap kirim)" if instant else "") if teks)

    file_label = ""
    if ada_resi:
        log.info("  [6] Unduh label PDF (%d pesanan)", len(ada_resi))
        awalan = f"{picklist_no}_{tag}_" if tag else f"{picklist_no}_"
        sub = subfolder if subfolder is not None else tag
        folder_tujuan = (folder_label / sub) if sub else folder_label
        tujuan = folder_tujuan / (f"{awalan}{_nama_file(nama_file or sku)}_"
                                  f"{datetime.now():%Y-%m-%d_%H%M%S}.pdf")
        sumber = {o.get("source") for o in pesanan if o["salesorder_id"] in set(ada_resi)}
        file_label = str(unduh_label(k, ada_resi, tujuan, lazada=sumber == {CHANNEL_ID_LAZADA}))
        log.info("  Label: %s", file_label)
    t_fase["pdf"] = time.monotonic()
    _log_fase(picklist_no, t_fase)

    if tag and tag.endswith(TAG_SPESIAL) and baris_ada_resi:
        nama_detail = nama_detail_per_kurir(
            NAMA_DETAIL_SPESIAL if len(baris_ada_resi) >= MIN_RESI
            else NAMA_DETAIL_BUKAN_SPESIAL, tag)
        catat_detail_spesial(folder_label, nama_detail, [
            {"No Picklist": picklist_no, "SKU": sku, "No Pesanan": r.get("salesorder_no"),
             "No Resi": r.get("tracking_no")} for r in baris_ada_resi])
    detail_terpisah = detail_spesial_terpisah(nama_file or sku, picklist_no, baris_ada_resi)
    if detail_terpisah:
        catat_detail_spesial(folder_label, *detail_terpisah)

    peringatan_gagal.tandai_selesai(picklist_no)
    return {"Waktu": datetime.now().strftime("%d-%m-%Y %H:%M"), "SKU": sku,
            "No Picklist": picklist_no, "Total Pesanan": jumlah, "Resi Keluar": len(ada_resi),
            "File Label": file_label, "Catatan": catatan, "Tanpa Resi": tanpa_resi}



def _lanjutkan_picklist_inti(k: Klien, picklist_id: int, picklist_no: str, jumlah: int,
                             sku: str, folder_label: Path, nama_file: str | None, tag: str | None,
                             subfolder: str | None, t_fase: dict[str, float]) -> dict:
    """Langkah 3-6. Aman dipanggil ulang untuk picklist yang prosesnya terhenti.
    `nama_file`: varian `sku` yang dipakai untuk nama file PDF (mis. tanpa "&"); default
    sama dengan `sku`. `tag`: penanda opsional disisipkan setelah No Picklist di nama file
    (mis. TAG_SPESIAL untuk Alur 1 - SKU spesial); default tanpa penanda. Kalau `tag` diisi,
    file PDF-nya juga disimpan di subfolder `folder_label/<tag>` (bukan langsung di
    `folder_label`), supaya folder sesi tidak penuh puluhan file SPESIAL bercampur label
    lain - lihat TAG_SPESIAL. `subfolder`: subfolder tujuan yang TIDAK ikut disisipkan ke
    nama file (beda dari `tag`) - dipakai Alur 2/3 (lihat SUBFOLDER_URGENT/SUBFOLDER_SATUAN/
    SUBFOLDER_KOMBINASI di proses_urgent()/proses_reguler()) supaya nama file tetap seperti
    semula, cuma lokasi penyimpanannya yang pindah. Default (keduanya None) tanpa subfolder;
    kalau keduanya diisi (tidak terjadi di kode saat ini), `subfolder` menang.
    Kalau `tag` menandakan SKU spesial (lihat TAG_SPESIAL/_tag_spesial()), tiap pesanan yang
    resinya benar-benar keluar dicatat juga ke catat_detail_spesial() - NAMA_DETAIL_SPESIAL
    kalau jumlahnya masih >= MIN_RESI, NAMA_DETAIL_BUKAN_SPESIAL kalau kurang (sebagian resi
    di picklist ini batal/tidak keluar saat proses, jadi SKU-nya gugur jadi tidak spesial)."""
    pesanan = _tahap_picking(k, picklist_id, picklist_no, jumlah, t_fase)
    biasa = [o["salesorder_id"] for o in pesanan if not _spx_instant(o)]
    rows = []
    if biasa:
        with lepas_slot():      # menunggu resi tidak menahan pekerja Gelombang
            rows = minta_resi(k, biasa)
    rows += _baris_instant(k, [o for o in pesanan if _spx_instant(o)])
    t_fase["resi"] = time.monotonic()
    return _tahap_label(k, rows, pesanan, picklist_no, jumlah, sku, folder_label, nama_file, tag,
                        subfolder, t_fase)




def rencana(k: Klien, resi_per_sku: dict[str, list[str]],
            rak_per_sku: dict[str, str] | None = None, kurir: str | None = None,
            batas: datetime | None = None) -> list[dict]:
    """Mode uji: hanya membaca data, tidak mengubah apa pun di Jubelio. `kurir`, `batas`:
    lihat cari_pesanan()."""
    with metrik.ukur("awal", "rencana_spesial", sku=len(resi_per_sku), kurir=kurir or ""):
        return _rencana_per_sku(k, resi_per_sku, rak_per_sku, kurir, batas)


def _rencana_per_sku(k: Klien, resi_per_sku: dict[str, list[str]],
                     rak_per_sku: dict[str, str] | None, kurir: str | None,
                     batas: datetime | None) -> list[dict]:
    """Isi rencana(): cari_pesanan() BERURUTAN per SKU (mode uji tidak memakai prefetch)."""
    rak_per_sku = rak_per_sku or {}
    hasil = []
    for sku, resi in resi_per_sku.items():
        pakai, buang = saring(cari_pesanan(k, sku, kurir, batas), set(resi), kurir)
        hitung_kurir: dict[str, int] = {}
        for o in pakai:
            hitung_kurir[o["shipper"]] = hitung_kurir.get(o["shipper"], 0) + 1
        status = "akan diproses" if len(pakai) >= MIN_RESI else f"dilewati (< {MIN_RESI} pesanan)"
        log.info("[UJI] Rak %-8s %-14s resi spesial %3d | siap diproses %3d | %s | %s",
                 rak_per_sku.get(sku, "-"), sku, len(resi), len(pakai), status,
                 ", ".join(f"{n} {kur}" for kur, n in sorted(hitung_kurir.items())))
        for no, alasan in buang:
            if alasan != "tidak termasuk resi spesial di Excel":
                log.info("        - %s dibuang: %s", no, alasan)
        hilang = set(resi) - {o["salesorder_no"] for o in pakai} - {no for no, _ in buang}
        if hilang:
            log.info("        - %d resi spesial sudah tidak ada di Siap Proses%s", len(hilang),
                     " (atau lewat jam batas)" if batas else "")
        hasil.append({"sku": sku, "pesanan": len(pakai), "status": status})
    return hasil


def proses(k: Klien, resi_per_sku: dict[str, list[str]], folder_label: Path,
           file_riwayat: Path, rak_per_sku: dict[str, str] | None = None,
           kurir: str | None = None, batas: datetime | None = None,
           gelombang: Gelombang | None = None, dilepas: set[str] | None = None) -> list[dict]:
    """Proses SKU sesuai urutan resi_per_sku (urut rak). Tiap hasil berisi Rak, Durasi & detik.
    `dilepas` (set dari pemanggil, diisi in-place SINKRON sebelum return): nomor pesanan SKU spesial yang
    TIDAK masuk picklist spesial (SKU dilewati/gagal dibuat, atau pesanannya dikeluarkan _saring_item()) -
    main.py mengeluarkannya dari `resi_spesial_semua` supaya diproses picklist reguler, bukan hilang.
    `kurir`, `batas`: lihat cari_pesanan(). Picklist (langkah 1-2) dibuat berurutan untuk tiap SKU
    (perlu urutan pasti demi peringatan_picklist.ambil_nomor_hilang()), tapi langkah 3-6
    (tunggu picking, minta resi, unduh PDF - lihat lanjutkan_picklist()) untuk SKU yang
    picklist-nya berhasil dibuat dijalankan BERSAMAAN lewat ThreadPoolExecutor
    (lihat MAKS_WORKER_PARALEL) karena di situlah waktu TUNGGU paling banyak terpakai.
    `gelombang`: pool dari pemanggil (lihat Gelombang) - kalau diisi, proses() kembali begitu
    semua picklist DIBUAT (langkah 3-6 jalan di latar belakang) dan isi list hasil baru lengkap
    setelah gelombang.tunggu(); dipakai main.py supaya picklist reguler bisa dibuat selagi
    SKU spesial masih menunggu resi/PDF."""
    rak_per_sku = rak_per_sku or {}
    hasil: list[dict] = []
    tugas = []     # (indeks di hasil, mulai, pid, pno, jumlah, sku, nomor_terlompat)

    urut_sku = list(resi_per_sku)
    prefetch = ThreadPoolExecutor(max_workers=JENDELA_PREFETCH_SKU) if len(urut_sku) > 1 else None
    masa_depan: dict = {}

    def _prefetch_awal(n0: int):
        """Jadwalkan pencarian pesanan SKU urutan n0 .. n0+JENDELA_PREFETCH_SKU-1 (yang belum dijadwalkan)."""
        for s in urut_sku[n0:n0 + JENDELA_PREFETCH_SKU]:
            if prefetch and s not in masa_depan:
                masa_depan[s] = prefetch.submit(cari_pesanan, k, s, kurir, batas)

    def _lanjutkan(t: tuple) -> tuple:
        idx, mulai, pid, pno, jumlah, sku, nomor_terlompat = t
        try:
            baris = lanjutkan_picklist(k, pid, pno, jumlah, sku, folder_label, tag=_tag_spesial(kurir))
        except Exception as e:     # noqa: BLE001 - satu SKU gagal, SKU lain tetap jalan
            baris = _gagal(e, t)
        return idx, mulai, nomor_terlompat, baris

    def _gagal(e: BaseException, t: tuple) -> dict:
        idx, mulai, pid, pno, jumlah, sku, nomor_terlompat = t
        tag = _tag_spesial(kurir)
        log.error("  TERHENTI di %s: %s", pno, e, exc_info=(type(e), e, e.__traceback__))
        baris = {"Waktu": datetime.now().strftime("%d-%m-%Y %H:%M"), "SKU": sku,
                 "No Picklist": pno, "Total Pesanan": jumlah,
                 "Catatan": f"TERHENTI: {e}. Lanjutkan: {perintah_lanjut(pno, folder_label, sku, tag=tag)}"}
        peringatan_gagal.catat_terhenti(pno, sku, folder_label, str(e), tag=tag)
        return baris

    def _pasca(res: tuple) -> None:
        idx, mulai, nomor_terlompat, baris = res
        rak = hasil[idx]["Rak"]
        detik = time.monotonic() - mulai
        baris.update({"Rak": rak, "detik": detik, "Durasi": durasi(detik)})
        catat_riwayat(file_riwayat, baris)
        rekap_master_excel.catat(folder_label, baris, nomor_terlompat)
        log.info("  Selesai SKU %s dalam %s", baris["SKU"], baris["Durasi"])
        hasil[idx] = baris
        hasil[idx].pop("mulai", None)

    # Langkah 3-6 tiap picklist DIKIRIM ke pool begitu picklist-nya dibuat (pembuatan tetap serial di
    # sini), bukan menunggu semua SKU selesai dibuat dulu - insiden 2026-11-11: 32-115 picklist dibuat
    # berurutan baru resi/PDF-nya mulai, jadi waktu tunggu tidak tumpang tindih dengan pembuatan.
    g = gelombang or Gelombang()

    for n, (sku, resi) in enumerate(resi_per_sku.items(), 1):
        mulai = time.monotonic()
        _prefetch_awal(n - 1)
        rak = rak_per_sku.get(sku, "-")
        log.info("=== [%d/%d] Rak %s | SKU %s (%d resi spesial)",
                 n, len(resi_per_sku), rak, sku, len(resi))
        hasil.append({"Rak": rak, "mulai": mulai})    # placeholder, diisi penuh di bawah
        idx = len(hasil) - 1
        try:
            log.info("  [1-2] Filter pesanan & buat picklist")
            try:       # hasil prefetch; gagal/tidak ada -> buat_picklist mencari sendiri
                awal = masa_depan.pop(sku).result() if sku in masa_depan else None
            except Exception:      # noqa: BLE001 - hanya optimasi
                awal = None
            pid, pno, ids, pesanan_dipakai = buat_picklist(
                k, sku, set(resi), kurir, batas, **({"pesanan_awal": awal} if awal is not None else {}))
            log.info("  Durasi fase buat picklist %s: %s", pno, durasi(time.monotonic() - mulai))
        except Lewati as e:
            log.info("  Dilewati: %s", e)
            if dilepas is not None:
                dilepas.update(resi)
            detik = time.monotonic() - mulai
            hasil[idx] = {"SKU": sku, "Catatan": f"Dilewati: {e}", "Rak": rak,
                         "detik": detik, "Durasi": durasi(detik)}
        except Exception as e:     # noqa: BLE001 - satu SKU gagal, SKU lain tetap jalan
            log.exception("  GAGAL %s: %s", sku, e)
            if dilepas is not None:      # aman: pesanan yang ternyata sudah ber-picklist tidak lagi Siap Proses
                dilepas.update(resi)
            detik = time.monotonic() - mulai
            hasil[idx] = {"SKU": sku, "Catatan": f"GAGAL sebelum picklist dibuat: {e}", "Rak": rak,
                         "detik": detik, "Durasi": durasi(detik)}
        else:
            nomor_terlompat = peringatan_picklist.ambil_nomor_hilang()
            if dilepas is not None:
                dilepas.update(set(resi) - {o["salesorder_no"] for o in pesanan_dipakai})
            peringatan_gagal.catat_dibuat(pno, sku, folder_label, tag=_tag_spesial(kurir))
            log.info("  Picklist %s dibuat, %d pesanan - lanjut diproses paralel", pno, len(ids))
            tugas.append((idx, mulai, pid, pno, len(ids), sku, nomor_terlompat))
            g.kirim(lambda t=tugas[-1]: _lanjutkan(t), _pasca)

    if prefetch:
        prefetch.shutdown(wait=False, cancel_futures=True)
    if gelombang is None:
        g.tunggu()

    for h in hasil:
        h.pop("mulai", None)
    return hasil


def _pesanan_picklist(k: Klien, picklist_no: str) -> dict[str, dict]:
    """{no pesanan: baris finish-pick} untuk satu picklist (is_printed 0 dan 1 digabung)."""
    hasil = {}
    for printed in (0, 1):
        data = _ambil_berhalaman(k, "wms/sales/v2/orders/finish-pick/",
                                 {"q": picklist_no, "is_printed": printed},
                                 f"Picking Selesai {picklist_no}")
        for o in _urut_waktu(data, terbaru_dulu=True):
            if o.get("picklist_no") in (None, picklist_no):
                hasil[str(o.get("salesorder_no"))] = o
    return hasil


def resi_susulan(k: Klien, target: dict[str, list[str]], folder_tujuan: Path,
                 jalankan: bool, sudah: set[str] | None = None) -> dict:
    """Resi susulan (insiden 2026-10-19: ratusan pesanan Shopee SPX Hemat tidak dapat resi
    dalam 180 dtk, resinya baru keluar belakangan sehingga tidak ikut label PDF).
    `target`: {no picklist: [no pesanan tanpa resi]} (dari peringatan_resi.baca_target()).
    `sudah`: no pesanan yang labelnya sudah pernah dibuat susulan (dilewati).
    Mode uji (`jalankan` False): hanya membaca status tiap pesanan (GET), tidak meminta resi
    & tidak mengunduh. Mode sungguhan: minta resi sekali lagi (tunggu singkat) lalu unduh
    label HANYA pesanan yang kini punya resi ke `folder_tujuan/<picklist>_SUSULAN_...pdf`.
    Mengembalikan {"label": [{picklist, pesanan, file}], "masih_kosong": [...], "batal": [...],
    "hilang": [...], "per_picklist": {picklist: {"masih_kosong": [...], "batal": [...]}}} - `per_picklist` dipakai main.resi_susulan()
    untuk memperbarui baris PICKLIST.xlsx tiap picklist (rekap_master_excel.perbarui_resi_susulan())."""
    sudah = sudah or set()
    hasil = {"label": [], "masih_kosong": [], "batal": [], "hilang": [], "per_picklist": {}}
    for picklist_no, nomor in target.items():
        nomor = [n for n in nomor if n not in sudah]
        if not nomor:
            continue
        baris = _pesanan_picklist(k, picklist_no)
        instant = [n for n in nomor if n in baris and _spx_instant(baris[n])]
        if instant:
            log.info("  %s: %d pesanan SPX Instant dilewati (resinya tidak diambil program): %s",
                     picklist_no, len(instant), ", ".join(instant))
        ids = {n: baris[n]["salesorder_id"] for n in nomor if n in baris and n not in instant}
        hilang = [n for n in nomor if n not in baris]
        if hilang:
            hasil["hilang"] += hilang
            log.info("  %s: %d pesanan tidak lagi ada di Picking > Selesai (sudah dicetak/dikirim?): %s",
                     picklist_no, len(hilang), ", ".join(hilang))
        if not ids:
            continue
        if jalankan:
            rows = minta_resi(k, list(ids.values()), tunggu_s=20)
        else:
            rows = []
            for n, i in ids.items():
                d = k.get(f"sales/orders/{i}")
                rows.append({"salesorder_no": n, "salesorder_id": i,
                             "tracking_no": d.get("tracking_no"), "internal_status": d.get("internal_status"),
                             "wms_status": d.get("wms_status"), "channel_status": d.get("channel_status")})
        ada = [r for r in rows if _ada_resi(r)]
        batal_ini = [str(r.get("salesorder_no")) for r in rows if not _ada_resi(r) and _batal(r)]
        kosong_ini = [str(r.get("salesorder_no")) for r in rows if not _ada_resi(r) and not _batal(r)]
        hasil["batal"] += batal_ini
        hasil["masih_kosong"] += kosong_ini
        hasil["per_picklist"][picklist_no] = {"masih_kosong": kosong_ini, "batal": batal_ini}
        log.info("  %s: %d dari %d pesanan sudah punya resi%s", picklist_no, len(ada), len(ids),
                 "" if jalankan else " (mode uji, label tidak diunduh)")
        if not (ada and jalankan):
            if ada:
                hasil["label"] += [{"picklist": picklist_no, "pesanan": str(r["salesorder_no"]),
                                    "file": ""} for r in ada]
            continue
        tujuan = folder_tujuan / f"{picklist_no}_SUSULAN_{datetime.now():%Y-%m-%d_%H%M%S}.pdf"
        sumber = {baris[str(r["salesorder_no"])].get("source") for r in ada}
        file = str(unduh_label(k, [r["salesorder_id"] for r in ada], tujuan,
                               lazada=sumber == {CHANNEL_ID_LAZADA}))
        log.info("  Label susulan: %s", file)
        hasil["label"] += [{"picklist": picklist_no, "pesanan": str(r["salesorder_no"]),
                            "file": file} for r in ada]
    return hasil


def cek_picklist(k: Klien, picklist_no: str) -> tuple[int, int]:
    """(total pesanan, yang sudah punya resi) picklist sekarang di Jubelio - HANYA membaca (mode uji
    pemulihan). Pesanan yang sudah tidak ada di Picking > Selesai dianggap sudah punya resi
    (sudah lanjut ke pengiriman), jadi angkanya perkiraan; `pulihkan_picklist` yang menentukan sungguhan."""
    m = re.fullmatch(r"PICK-0*(\d+)", picklist_no.strip().upper())
    if not m:
        raise ProsesError(f"Format nomor picklist tidak dikenal: {picklist_no}")
    p = k.get(f"sales/picklists/{int(m.group(1))}")
    ids = {i["salesorder_id"] for i in p["items"]}
    baris = {o["salesorder_id"]: o for o in _pesanan_picklist(k, p["picklist_no"]).values()}
    ada = sum(1 for i in ids if i not in baris or _spx_instant(baris[i]) or _ada_resi(baris[i]))
    return len(ids), ada


def tag_spesial_dari_kurir(shippers: list[str], dikenal: list[str]) -> str:
    """Tag folder SKU spesial ("JNT_SPESIAL", "SPX_SPESIAL", ...) dari kurir pesanan picklist-nya. `dikenal`: tag
    spesial lain di sesi yang sama - varian event (SPXHEMAT/SPXHEMATPAGI/JNTNDD) hanya dipakai kalau sesinya
    memang sesi event. Kurir kosong/campur/di luar J&T-SPX = TAG_SPESIAL polos (tidak ditebak J&T atau SPX)."""
    teks = [str(s).strip().upper() for s in shippers if str(s or "").strip()]
    event = any(t.startswith(("SPXHEMAT", "JNTNDD")) for t in dikenal)
    if teks and all(s.startswith("J&T") for s in teks):
        kurir = "jnt-ndd" if event and all(s.startswith(AWALAN_JNT_NDD) for s in teks) else "jnt"
    elif teks and all(s.startswith("SPX") for s in teks):
        kurir = "spx"
        if event and all(s.startswith("SPX HEMAT") for s in teks):
            pagi_saja = _tag_spesial("spx-hemat-pagi") in dikenal and _tag_spesial("spx-hemat") not in dikenal
            kurir = "spx-hemat-pagi" if pagi_saja else "spx-hemat"
    else:
        return TAG_SPESIAL
    # sesi yang spesial kurir itu HANYA dari langkah "Kemarin" (tanpa tag spesial kurir yang sama lainnya)
    awalan = "JNT" if kurir.startswith("jnt") else "SPX"
    if [t for t in dikenal if t.startswith(awalan)] == [_tag_spesial(f"{awalan.lower()}-kemarin")]:
        kurir = f"{awalan.lower()}-kemarin"
    return _tag_spesial(kurir)


def pulihkan_picklist(k: Klien, picklist_no: str, folder_label: Path, file_riwayat: Path,
                      nama: str | None = None, tag: str | None = None,
                      subfolder: str | None = None, tulis: bool = True,
                      cek_kurir: list[str] | None = None) -> dict:
    """Pemulihan satu picklist yang SUDAH dibuat (tidak pernah membuat picklist baru): selesaikan
    picking kalau belum, minta resi untuk SEMUA pesanannya (termasuk yang labelnya sudah pernah
    diunduh - beda dari lanjutkan() yang hanya melihat Picking > Selesai belum-dicetak), unduh
    ulang PDF, lalu isi Excel (detail resi, PICKLIST.xlsx, riwayat). Semua keluaran ditulis ke
    `folder_label` = folder BARU `N-PEMULIHAN` (lihat pulihkan_sesi.py); sesi asal tidak disentuh.
    `tulis` False: hanya kerja Jubelio + PDF (aman dijalankan paralel); Excel/riwayat TIDAK ditulis -
    pemanggil memanggil tulis_hasil_pulihan() berurutan nomor picklist supaya baris Excel rapi.
    `cek_kurir` (bukan None): SKU spesial yang folder kurirnya tidak diketahui dari data lokal (lihat
    pulihkan_sesi.dari_excel()) - `tag` ditentukan dari kurir pesanan lewat tag_spesial_dari_kurir()."""
    m = re.fullmatch(r"PICK-0*(\d+)", picklist_no.strip().upper())
    if not m:
        raise ProsesError(f"Format nomor picklist tidak dikenal: {picklist_no}")
    p = k.get(f"sales/picklists/{int(m.group(1))}")
    picklist_no = p["picklist_no"]
    skus = sorted({str(i.get("item_code")) for i in p["items"]})
    sku = nama or "+".join(skus)
    nama_file = nama or (skus[0] if len(skus) == 1 else "LANJUTAN")
    ids = sorted({i["salesorder_id"] for i in p["items"]})
    log.info("=== Pulihkan %s (SKU %s, %d pesanan)", picklist_no, sku, len(ids))
    if cek_kurir is not None:
        tag, subfolder = tag_spesial_dari_kurir([i.get("shipper") for i in p["items"]], cek_kurir), None
        if tag == TAG_SPESIAL:
            log.warning("  %s: kurir tidak bisa dipastikan - label disimpan di folder %s, pilah J&T/SPX manual",
                        picklist_no, tag)
        else:
            log.info("  %s: folder %s (dari kurir pesanan)", picklist_no, tag)
    mulai = time.monotonic()
    log.info("  [3] Selesaikan picking %s", picklist_no)
    selesaikan_picking(k, p["picklist_id"])
    instant = sorted({i["salesorder_id"] for i in p["items"] if _spx_instant(i)})
    biasa = [i for i in ids if i not in set(instant)]
    rows = []
    if biasa:
        log.info("  [5] %s: minta resi untuk %d pesanan", picklist_no, len(biasa))
        rows = minta_resi(k, biasa)
    rows += _baris_instant(k, [{**k.get(f"sales/orders/{i}"), "salesorder_id": i} for i in instant])
    baris_ada_resi = [r for r in rows if _siap_cetak(r)]
    ada_resi = [r["salesorder_id"] for r in baris_ada_resi]
    batal = [str(r.get("salesorder_no")) for r in rows if not _siap_cetak(r) and _batal(r)]
    tanpa_resi = [str(r.get("salesorder_no")) for r in rows if not _siap_cetak(r) and not _batal(r)]
    peringatan_resi.catat_tanpa_resi(picklist_no, sku, tanpa_resi)
    id_batal = {i["salesorder_id"] for i in p["items"] if i.get("wms_status") in STATUS_BATAL_PICKING}
    ikut_cetak = [str(r.get("salesorder_no")) for r in baris_ada_resi if r["salesorder_id"] in id_batal]
    if ikut_cetak:
        log.warning("  %s: %d pesanan batal/request cancel tapi sudah punya resi, labelnya IKUT di PDF - cek dulu "
                    "sebelum dikirim: %s", picklist_no, len(ikut_cetak), ", ".join(ikut_cetak))
    catatan = "; ".join(teks for teks in (
        "PULIHAN SESI", f"batal, tidak dicetak: {', '.join(batal)}" if batal else "",
        f"SPX Instant: {len(instant)} pesanan tanpa resi (belum siap kirim)" if instant else "",
        f"belum dapat resi: {', '.join(tanpa_resi)}" if tanpa_resi else "") if teks)

    file_label = ""
    if ada_resi:
        awalan = f"{picklist_no}_{tag}_" if tag else f"{picklist_no}_"
        sub = subfolder if subfolder is not None else tag
        folder_tujuan = (folder_label / sub) if sub else folder_label
        tujuan = folder_tujuan / (f"{awalan}{_nama_file(nama_file)}_"
                                  f"{datetime.now():%Y-%m-%d_%H%M%S}.pdf")
        log.info("  [6] %s: unduh label PDF (%d pesanan)", picklist_no, len(ada_resi))
        file_label = str(unduh_label(k, ada_resi, tujuan, lazada="LAZADA" in (nama or "").upper()))
        log.info("  Label: %s", file_label)

    peringatan_gagal.tandai_selesai(picklist_no)
    baris = {"Waktu": datetime.now().strftime("%d-%m-%Y %H:%M"), "SKU": sku,
             "No Picklist": picklist_no, "Total Pesanan": len(ids), "Resi Keluar": len(ada_resi),
             "File Label": file_label, "Catatan": catatan, "Tanpa Resi": tanpa_resi,
             "Durasi": durasi(time.monotonic() - mulai)}
    if tag and tag.endswith(TAG_SPESIAL) and baris_ada_resi:
        baris["_detail"] = (nama_detail_per_kurir(
            NAMA_DETAIL_SPESIAL if len(baris_ada_resi) >= MIN_RESI else NAMA_DETAIL_BUKAN_SPESIAL, tag), [
            {"No Picklist": picklist_no, "SKU": sku, "No Pesanan": r.get("salesorder_no"),
             "No Resi": r.get("tracking_no")} for r in baris_ada_resi])
    elif detail_terpisah := detail_spesial_terpisah(nama_file, picklist_no, baris_ada_resi):
        baris["_detail"] = detail_terpisah
    if tulis:
        tulis_hasil_pulihan(folder_label, baris, file_riwayat)
    return baris


def tulis_hasil_pulihan(folder_label: Path, baris: dict, file_riwayat: Path) -> None:
    """Tulis hasil satu picklist pemulihan ke Excel: detail resi spesial (kunci "_detail" di `baris`),
    riwayat_picklist.xlsx dan PICKLIST.xlsx folder pemulihan. Dipanggil berurutan nomor picklist."""
    detail = baris.pop("_detail", None)
    if detail:
        catat_detail_spesial(folder_label, detail[0], detail[1])
    salinan = baris.pop("_salinan", False)       # picklist lengkap disalin dari sesi asal (pulihkan_sesi.salin_picklist)
    for rel, baris_detail in baris.pop("_detail_salin", None) or []:
        catat_detail_spesial(folder_label / rel.parent, rel.name, baris_detail)
    if not salinan:                              # riwayat sudah memuat picklist ini dari proses asal
        catat_riwayat(file_riwayat, baris)
    rekap_master_excel.catat(folder_label, baris)


def lanjutkan(k: Klien, picklist_no: str, folder_label: Path, file_riwayat: Path,
              nama: str | None = None, tag: str | None = None,
              subfolder: str | None = None) -> dict:
    """Lanjutkan picklist yang prosesnya terhenti (mis. PICK-000154839). `nama`/`tag`/
    `subfolder`: sama dengan saat picklist itu dibuat (lihat perintah_lanjut() - sudah
    tercantum di Catatan TERHENTI-nya), supaya nama file & subfolder PDF-nya sama dengan alur
    asalnya. Tanpa `nama`, nama file memakai SKU-nya kalau cuma 1 SKU, selain itu "LANJUTAN"
    - BUKAN gabungan semua SKU, yang untuk picklist lintas SKU bisa ratusan karakter
    (PICK-000157269: 70 SKU) dan melewati batas 255 karakter nama file Windows."""
    m = re.fullmatch(r"PICK-0*(\d+)", picklist_no.strip().upper())
    if not m:
        raise ProsesError(f"Format nomor picklist tidak dikenal: {picklist_no}")
    p = k.get(f"sales/picklists/{int(m.group(1))}")
    skus = sorted({str(i.get("item_code")) for i in p["items"]})
    sku = nama or "+".join(skus)
    nama_file = nama or (skus[0] if len(skus) == 1 else "LANJUTAN")
    jumlah = len({i["salesorder_id"] for i in p["items"]})
    log.info("=== Lanjutkan %s (SKU %s, %d pesanan)", p["picklist_no"], sku, jumlah)
    mulai = time.monotonic()
    try:
        baris = lanjutkan_picklist(k, p["picklist_id"], p["picklist_no"], jumlah, sku, folder_label,
                                   nama_file=nama_file, tag=tag, subfolder=subfolder)
    except Exception as e:
        baris_gagal = {"Waktu": datetime.now().strftime("%d-%m-%Y %H:%M"), "SKU": sku,
                       "No Picklist": p["picklist_no"], "Total Pesanan": jumlah,
                       "Catatan": f"TERHENTI lagi: {e}",
                       "Durasi": durasi(time.monotonic() - mulai)}
        catat_riwayat(file_riwayat, baris_gagal, perbarui=True)
        rekap_master_excel.catat(folder_label, baris_gagal, perbarui=True)
        raise
    baris["Durasi"] = durasi(time.monotonic() - mulai)
    catat_riwayat(file_riwayat, baris, perbarui=True)
    rekap_master_excel.catat(folder_label, baris, perbarui=True)
    peringatan_gagal.tandai_selesai(p["picklist_no"])
    return baris
