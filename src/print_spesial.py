"""Cetak bulk label pengiriman (SPESIAL/GTL-SICEPAT/SATUAN/KOMBINASI) dari folder sesi
label-pengiriman TERBARU.

Program ini TIDAK membuat label baru - cuma mencari file PDF yang SUDAH ada di
subfolder terkait jenis yang dipilih lewat --jenis (lihat JENIS_LABEL):
  Jenis spesial/satuan/kombinasi (tanpa akhiran kurir) mencetak per kurir: J&T dulu lalu SPX.
  --jenis spesial    -> subfolder SPESIAL/JNT_SPESIAL/SPX_SPESIAL (Alur 1, SKU
                        spesial - lihat TAG_SPESIAL & _tag_spesial() di
                        proses_label.py), HANYA file bertanda `_SPESIAL_` yang ikut
                        (mis. PICK-000155621_SPESIAL_TRC1_2026-10-01_080302.pdf).
  --jenis gtl-sicepat -> subfolder URGENT (Alur 2), HANYA file GTL-SiCepat yang ikut (nama
                        file mengandung `_GTL-SICEPAT`, mis. GTL-SICEPAT-BLOK-A). Label
                        Lazada di subfolder yang sama TIDAK ikut (jenis `lazada` sendiri).
  --jenis lazada     -> subfolder URGENT, HANYA file Lazada (PICK-..._LAZADA_...). Dicetak
                        dengan SKALA 68% (lihat SKALA_LAZADA) - berlaku untuk SEMUA jalur cetak
                        file Lazada (jenis ini, --file dari UI desktop, --ulang, lanjut sebagian).
  --jenis satuan     -> subfolder SATUAN/JNT_SATUAN/SPX_SATUAN (Alur 3 bagian "1qty"),
                        SEMUA PDF ikut (mis. 1QTY-REGULER-BLOK-A).
  --jenis kombinasi  -> subfolder KOMBINASI/JNT_KOMBINASI/SPX_KOMBINASI (Alur 3
                        bagian "kombinasi"), SEMUA PDF ikut (mis.
                        KOMBINASI-REGULER-BLOK-B).
  --jenis spesial-jnt / spesial-spx / satuan-jnt / satuan-spx / kombinasi-jnt /
  kombinasi-spx -> sama dengan tiga jenis di atas, tapi HANYA subfolder kurir itu
                        (JNT_SPESIAL, SPX_SATUAN, dst - hasil --kurir jnt/spx).
  --jenis spx-pagi   -> subfolder SPX_PAGI (--shopee-pagi), SEMUA PDF ikut (SHOPEE-PAGI-BLOK-*).
  --jenis jnt-siang  -> subfolder JNT_SIANG (--jnt-siang), SEMUA PDF ikut (JNT-SIANG-BLOK-*).
  Mode EVENT (proses-event.bat, lihat docs/jadwal-proses.md) - jenis TERPISAH, tidak ikut
  jenis gabungan di atas (spesial/satuan/kombinasi tetap hanya folder harian):
  --jenis spesial-jnt-ndd / satuan-jnt-ndd / kombinasi-jnt-ndd -> subfolder JNTNDD_SPESIAL /
                        JNTNDD_SATUAN / JNTNDD_KOMBINASI (--event --kurir jnt-ndd, J&T NEXT-DAY
                        DELIVERY). `--kurir jnt` mode event = J&T TANPA NDD (jenis "-jnt").
  --jenis spesial-spx-hemat / satuan-spx-hemat / kombinasi-spx-hemat -> subfolder
                        SPXHEMAT_SPESIAL / SPXHEMAT_SATUAN / SPXHEMAT_KOMBINASI (--event --kurir
                        spx-hemat). J&T mode event memakai jenis yang SUDAH ada (spesial-jnt dst).
  --jenis spesial-spx-hemat-pagi / satuan-spx-hemat-pagi / kombinasi-spx-hemat-pagi -> subfolder
                        SPXHEMATPAGI_* (--event --kurir spx-hemat-pagi, Shopee Pagi s.d. 12:00).
  --jenis spx-standard-spesial -> subfolder SPX-STANDARD-SPESIAL (--spx-standard --spesial-saja, seharian + pagi), per
                        SKU; SELALU terpisah dari spx-standard. Sesi lama (spesial di SPX_STANDARD / SPX-PAGI-SPESIAL)
                        dikenali lewat nama file (SPX-STANDARD-SPESIAL-*, SHOPEE-PAGI-SPX-STANDARD-SPESIAL-*).
  --jenis spx-standard -> subfolder SPX_STANDARD (--spx-standard), semua PDF per blok (TANPA spesial)
                        (SPX-STANDARD-BLOK-*). Versi Shopee Pagi-nya (--spx-standard --pagi)
                        masuk SPX_PAGI, tercetak lewat --jenis spx-pagi.
Beberapa jenis bisa dicetak dalam SATU sesi (printer dipilih sekali, konfirmasi sekali):
  --jenis spesial-jnt,satuan-jnt,kombinasi-jnt   (daftar jenis dipisah koma, dicetak berurutan)
  --paket event-semua   (paket tetap, lihat PAKET: kemarin, jnt, jnt-ndd, spx, spx-hemat, spx-hemat-pagi,
                         spx-standard, event-semua)
  tanpa --jenis/--paket -> MENU bertingkat (HARIAN / EVENT / PER KURIR / satu jenis), lihat
                         menu_pilih_jenis() - inilah isi cetak-label.bat.
Tiap jenis dicetak BERURUT nomor PICK-nya sendiri (jenis berikutnya menyusul setelah jenis
sebelumnya selesai - sengaja, supaya tumpukan fisik per kelompok tidak tercampur).
Semua jenis dicetak BERURUT (nomor PICK terkecil dulu, nomor diekstrak dari awal nama
file - lihat POLA_SPESIAL/POLA_PICK) ke printer pilihan lewat SumatraPDF (-print-to,
-silent).

Sebelum mencetak (alur folder sesi, bukan `--ulang`), nomor PICK label yang ditemukan dicek
berurut atau tidak (lihat cari_nomor_terlompat()) - kalau ada nomor yang hilang di tengah
(mis. ada PICK 621, 622, lalu lompat ke 700), program BERHENTI dan tanya konfirmasi dulu
sebelum lanjut cetak, supaya user bisa cek dulu apakah ada label yang belum masuk folder ini
(masih dibuat, gagal, atau ketinggalan di folder sesi lain) - pertanyaan ini tetap muncul
meski pakai --tanpa-konfirmasi.

Pemakaian (lihat juga cetak-label.bat = menu, dan cetak-label-spesial.bat/
cetak-label-gtl-sicepat.bat/cetak-label-satuan.bat/cetak-label-kombinasi.bat = pintasan
harian, masing-masing cuma memanggil ini dengan --jenis tetap):
    .venv\\Scripts\\python.exe src\\print_spesial.py --jenis spesial
        # cari folder sesi terbaru, tampilkan daftar printer, pilih, konfirmasi, cetak
    .venv\\Scripts\\python.exe src\\print_spesial.py --jenis gtl-sicepat --folder label-pengiriman/2026-10-01/3
        # pakai folder sesi tertentu, bukan yang terbaru
    .venv\\Scripts\\python.exe src\\print_spesial.py --paket jnt --semua-sesi [--hari 3]
        # SEMUA folder sesi dari 2 hari terakhir (default; --hari N mengubahnya), terlama ->
        # terbaru. Untuk sesi malam yang menumpuk sampai pagi: label yang sudah tercatat
        # tercetak (logs/sudah_dicetak.txt) dilewati, jadi aman dijalankan berulang. Nomor PICK
        # terlompat dicek PER sesi. Dari menu: ditanya "sesi terbaru" atau "semua sesi".
    .venv\\Scripts\\python.exe src\\print_spesial.py --jenis satuan --tanpa-konfirmasi
        # lewati tanya Y/N sebelum mulai cetak (tetap tanya pilih printer)
    .venv\\Scripts\\python.exe src\\print_spesial.py --jenis kombinasi --ulang logs\\gagal_cetak_2026-10-01_153000.txt
        # cetak ULANG hanya file dari daftar gagal sebelumnya (lihat bagian "gagal" di bawah)
    .venv\\Scripts\\python.exe src\\print_spesial.py --file 2026-10-07/1/SPESIAL/PICK-000157494_SPESIAL_TRC1_2026-10-07_073930.pdf --file ...
    .venv\\Scripts\\python.exe src\\print_spesial.py --file-dari pilihan.txt
        # cetak file PDF TERTENTU saja (path relatif terhadap label-pengiriman, atau absolut),
        # urutan cetak = urutan pilihan; --file-dari membaca satu path per baris. File harus ada,
        # berekstensi .pdf & di dalam label-pengiriman (kalau tidak: error, tidak ada yang
        # dicetak). Yang sudah tercatat tercetak dilewati (--cetak-ulang-semua untuk memaksa).
        # Tidak bisa digabung --jenis/--paket/--folder/--semua-sesi/--ulang. Dipakai UI desktop.

File yang TIDAK selesai di tengah jalan (printer bermasalah lalu "lewati", job hilang, atau
batas tunggu tanpa konsol habis) dicatat beserta jumlah halaman yang sudah tercetak
(PagesPrinted dari Get-PrintJob) di logs/cetak_sebagian.json. Lanjutkan lewat menu
"LANJUTKAN cetak yang terputus" atau `--lanjut-sebagian`: hanya halaman sisa yang dicetak
(SumatraPDF -print-settings "N-total"), halaman mulai bisa diganti user, sisa job lama di
antrian dibuang dulu supaya tidak dobel. Butuh pemantauan job (Get-PrintJob) aktif.

Perlu SumatraPDF terinstall (gratis, https://www.sumatrapdfreader.org/) - lokasi
SumatraPDF.exe dicari otomatis di PATH & lokasi install umum (lihat cari_sumatra()),
atau diset manual lewat environment variable SUMATRA_PDF_PATH.

Kertas habis / printer bermasalah di tengah proses: program memantau antrian cetak
Windows (PrintManagement - Get-PrintJob) setelah tiap file dikirim. Kalau job itu
ditandai bermasalah (mis. "PaperOut", "Error", "UserIntervention", "Offline"), program
BERHENTI SEJENAK di file itu dan menunggu user memperbaikinya (isi ulang kertas, dst)
lalu tekan ENTER - BUKAN lanjut ke file berikutnya dulu, supaya urutan cetak tetap benar
dan tidak ada file yang terlewat diam-diam. User juga bisa ketik "lewati" untuk
melewati 1 file itu saja (dicatat sebagai gagal, lihat di bawah).
CATATAN KETERBATASAN: pemantauan ini bergantung pada driver printer melaporkan status
ke Windows Print Spooler. Printer tertentu (umumnya printer label/thermal yang mencetak
langsung tanpa melapor balik) mungkin TIDAK melaporkan status ini sama sekali - kalau
begitu program tidak akan tahu kertas habis sampai dicek fisik sendiri. Daftar
berhasil/gagal (lihat di bawah) tetap berguna sebagai jaring pengaman untuk kasus itu.

CETAK PER RESI (anti dobel, lihat resi_tercetak.py): tiap halaman yang tercetak dicatat nomor resinya. Sebelum
mencetak (semua jalur: jenis/paket, --file, --ulang, coba ulang, lanjut sebagian), halaman yang resinya sudah
dicetak / muncul dua kali / sedang dikirim jendela cetak lain dilaporkan (daftar nomor resi + logs/resi-dobel_*.txt,
pop up Windows) dan DITANYA: [L] lewati halaman itu (bawaan) / [C] cetak ulang / [B] batal / [O] buka PDF-nya dulu.
Tanpa konsol: dilewati. --dobel skip|cetak menjawab di muka (dipakai UI, yang bertanya lewat pop up sendiri).

Setiap file yang diproses (berhasil maupun gagal/dilewati) dicatat jelas ke log
(logs/cetak_YYYY-MM.log, sama seperti run_YYYY-MM.log main.py) DAN ke layar. Setelah
semua file selesai diproses, kalau ada yang gagal: daftar nama filenya disimpan ke
logs/gagal_cetak_<waktu>.txt, dan program langsung menawarkan untuk mencetak ULANG
hanya file yang gagal itu saja (bukan mengulang dari awal) - baik langsung (Y/N) maupun
belakangan lewat --ulang.
"""
from __future__ import annotations

import argparse
import contextlib
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import kurasi_satuan
import nama_sesi
import resi_tercetak
import serah_terima
import util_umum
from proses_label import (KURIR_KODE_FILE_SEMUA, KURIR_LABEL_FILE, KURIR_LABEL_FILE_EVENT,
                           SUBFOLDER_GTL_SPESIAL, SUBFOLDER_JNT_SIANG, SUBFOLDER_JNT_SIANG_SATUAN,
                           SUBFOLDER_JNT_SIANG_SPESIAL, SUBFOLDER_KOMBINASI, SUBFOLDER_SATUAN,
                           SUBFOLDER_SPX_PAGI, SUBFOLDER_SPX_PAGI_SATUAN, SUBFOLDER_SPX_PAGI_SPESIAL,
                           SUBFOLDER_SPX_INSTANT,
                           SUBFOLDER_SPX_STANDARD,
                           SUBFOLDER_SPX_STANDARD_SPESIAL, SUBFOLDER_URGENT, TAG_SPESIAL)

ROOT = Path(__file__).resolve().parent.parent   # root project, bukan folder src/ ini
FOLDER_LABEL = ROOT / "label-pengiriman"
FOLDER_LOG = ROOT / "logs"
# Daftar path label yang SUDAH berhasil dicetak (1 path absolut per baris, ditambah tiap file
# sukses). Cetak berikutnya melewati file di daftar ini supaya tidak tercetak dobel waktu
# folder sesi dipakai bersama beberapa TIPE; --cetak-ulang-semua mengabaikannya.
FILE_SUDAH_DICETAK = FOLDER_LOG / "sudah_dicetak.txt"

POLA_TANGGAL_SESI = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# --semua-sesi: berapa hari terakhir (termasuk hari ini) yang ditelusuri. 2 = kemarin + hari ini,
# cukup untuk sesi malam yang baru dicetak pagi.
HARI_SEMUA_SESI = 2
# Penanda SPESIAL ini dibuat proses_label.py (lihat TAG_SPESIAL & _tag_spesial()) - HANYA
# alur SKU spesial yang menyisipkannya di nama file, jadi cukup cari pola ini saja. Kalau
# --kurir jnt/spx dipakai saat proses, tag-nya disisipi awalan JNT_/SPX_ (lihat
# _tag_spesial()) - pola ini menerima dengan atau tanpa awalan itu.
# Awalan kurir mode event (SPXHEMAT_/SPXHEMATPAGI_) ikut dikenali; dicoba dari yang terpanjang
# supaya "SPX" tidak menelan awal "SPXHEMAT".
_KODE_KURIR_POLA = "|".join(sorted(KURIR_KODE_FILE_SEMUA.values(), key=len, reverse=True))
POLA_SPESIAL = re.compile(
    rf"^PICK-0*(\d+)_(?:(?:{_KODE_KURIR_POLA})_)?SPESIAL_.*\.pdf$",
    re.IGNORECASE)
# Subfolder tempat label SPESIAL disimpan: tanpa --kurir di folder `SPESIAL`, dengan
# --kurir jnt/spx di folder `JNT_SPESIAL`/`SPX_SPESIAL` (lihat _tag_spesial()). Alur harian kini
# SELALU per kurir; folder polos `SPESIAL` hanya ada di sesi lama - tetap dicari supaya tercetak.
SUBFOLDER_SPESIAL = [TAG_SPESIAL] + [f"{v}_{TAG_SPESIAL}" for v in KURIR_LABEL_FILE.values()]

# Pola generik untuk jenis selain `spesial`: label gtl-sicepat/satuan/kombinasi TIDAK
# punya tag unik di nama file (variatif: GTL-SiCepat-BLOK-A, 1QTY-REGULER-BLOK-A,
# KOMBINASI-REGULER-BLOK-B, dst - lihat proses_label.py), jadi keanggotaan "ikut dicetak
# jenis ini" ditentukan LOKASI SUBFOLDER (lihat JENIS_LABEL & daftar_label() di bawah),
# ditambah FILTER_NAMA untuk subfolder yang dipakai bersama - pola ini cuma dipakai
# mengekstrak nomor PICK di awal nama file (selalu ada di semua label, lihat _nama_file()
# di proses_label.py) untuk urutan cetak & deteksi nomor terlompat.
POLA_PICK = re.compile(r"^PICK-0*(\d+)_.*\.pdf$", re.IGNORECASE)
# Subfolder URGENT dipakai bersama Lazada, GTL-SiCepat & JNE-LEX, jadi jenis gtl-sicepat/lazada
# disaring lewat nama file (memuat nama skenarionya, lihat SKENARIO_URGENT di proses_label.py).
POLA_LAZADA = re.compile(r"^PICK-\d+_LAZADA_", re.IGNORECASE)
POLA_SPX_STANDARD_SPESIAL = re.compile(r"^PICK-\d+_(?:SHOPEE-PAGI-)?SPX-STANDARD-SPESIAL-", re.IGNORECASE)
FILTER_NAMA = {"gtl-sicepat": re.compile(r"^PICK-\d+_GTL-SICEPAT", re.IGNORECASE),
               "lazada": POLA_LAZADA,
               # SPX Standard spesial: sesi baru di folder sendiri, sesi lama di SPX_STANDARD / SPX-PAGI-SPESIAL
               "spx-standard-spesial": POLA_SPX_STANDARD_SPESIAL}
# Jenis yang TIDAK boleh memuat file ini (SPX Standard spesial wajib terpisah dari SPX Standard & Shopee Pagi
# spesial, juga di sesi lama yang menaruhnya di folder yang sama).
FILTER_NAMA_KECUALI = {"spx-standard": POLA_SPX_STANDARD_SPESIAL, "spx-pagi-spesial": POLA_SPX_STANDARD_SPESIAL}

# Label Lazada (template "Label Pengiriman Lazada" = A5 148x210 mm, lihat isFromLz di
# proses_label.py) dicetak di kertas label 100x150 mm dengan skala 68% - sama dengan cetak
# manual tim (100/148 = 67,6%). SumatraPDF tidak punya opsi skala persen, jadi cetak() mengirim
# SALINAN sementara yang sudah diperkecil (buat_salinan_skala()) dengan -print-settings noscale.
SKALA_LAZADA = 0.68
KERTAS_LABEL_PT = (100 / 25.4 * 72, 150 / 25.4 * 72)   # 100 x 150 mm dalam point PDF

# Jenis label yang didukung cetak bulk -> daftar subfolder yang dicari & digabung
# di dalam folder sesi (lihat SUBFOLDER_URGENT/SUBFOLDER_SATUAN/SUBFOLDER_KOMBINASI
# & TAG_SPESIAL di proses_label.py). "gtl-sicepat" SENGAJA tanpa varian kurir -
# proses_urgent() di proses_label.py memanggil subfolder=SUBFOLDER_URGENT polos,
# tidak lewat _gabung_kurir(), jadi tidak ada JNT_URGENT/SPX_URGENT.
JENIS_LABEL: dict[str, list[str]] = {
    "spesial": SUBFOLDER_SPESIAL,
    "spx-instant": [SUBFOLDER_SPX_INSTANT],   # SPX Instant (--urgent --channel spx-instant), SEMUA PDF ikut
    "gtl-sicepat": [SUBFOLDER_URGENT],
    "gtl-spesial": [SUBFOLDER_GTL_SPESIAL],   # SKU spesial GTL-SiCepat (SEMUA PDF ikut)
    "satuan": [SUBFOLDER_SATUAN] + [f"{v}_{SUBFOLDER_SATUAN}"
                                     for v in KURIR_LABEL_FILE.values()],
    "kombinasi": [SUBFOLDER_KOMBINASI] + [f"{v}_{SUBFOLDER_KOMBINASI}"
                                           for v in KURIR_LABEL_FILE.values()],
    # Varian per kurir: HANYA subfolder kurir itu, supaya J&T dan SPX dicetak terpisah
    # (printer/rak/kurir pickup berbeda). Jenis tanpa akhiran kurir di atas memuat keduanya
    # (J&T dulu, lalu SPX) plus folder gabungan sesi lama.
    **{f"{dasar}-{kode}": [f"{KURIR_LABEL_FILE[kode]}_{sub}"]
       for dasar, sub in (("spesial", TAG_SPESIAL), ("satuan", SUBFOLDER_SATUAN),
                          ("kombinasi", SUBFOLDER_KOMBINASI))
       for kode in KURIR_LABEL_FILE},
    # Mode event: SPX Hemat (seharian) & SPX Hemat Shopee Pagi masing-masing punya jenis sendiri,
    # SENGAJA tidak masuk jenis gabungan di atas. J&T mode event = jenis "-jnt" di atas.
    **{f"{dasar}-{kode}": [f"{KURIR_LABEL_FILE_EVENT[kode]}_{sub}"]
       for dasar, sub in (("spesial", TAG_SPESIAL), ("satuan", SUBFOLDER_SATUAN),
                          ("kombinasi", SUBFOLDER_KOMBINASI))
       for kode in ("jnt-ndd", "spx-hemat", "spx-hemat-pagi", "jnt-kemarin", "spx-kemarin")},
    "spx-standard": [SUBFOLDER_SPX_STANDARD],   # SPX Standard seharian (--spx-standard), tanpa spesialnya
    # SKU spesial SPX Standard (seharian & pagi), SELALU terpisah dari spx-standard; folder lama ikut (disaring nama)
    "spx-standard-spesial": [SUBFOLDER_SPX_STANDARD_SPESIAL, SUBFOLDER_SPX_STANDARD, SUBFOLDER_SPX_PAGI_SPESIAL],
    "spx-pagi-spesial": [SUBFOLDER_SPX_PAGI_SPESIAL],   # SKU spesial Shopee Pagi (SEMUA PDF ikut)
    "satuan-spx-pagi": [SUBFOLDER_SPX_PAGI_SATUAN],   # satuan (1 qty) Shopee Pagi (SEMUA PDF ikut)
    "spx-pagi": [SUBFOLDER_SPX_PAGI],      # Shopee Pagi (--shopee-pagi), SEMUA PDF ikut
    "jnt-siang-spesial": [SUBFOLDER_JNT_SIANG_SPESIAL],   # SKU spesial J&T Resi Siang (SEMUA PDF ikut)
    "satuan-jnt-siang": [SUBFOLDER_JNT_SIANG_SATUAN],     # satuan (1 qty) J&T Resi Siang (SEMUA PDF ikut)
    "jnt-siang": [SUBFOLDER_JNT_SIANG],    # J&T Resi Siang (--jnt-siang), SEMUA PDF ikut
    "lazada": [SUBFOLDER_URGENT],          # Urgent Lazada, dicetak skala 68% (SKALA_LAZADA)
    # Hasil pilah satuan (pilah_satuan.py): folder SPESIAL-SATUAN-<sesi> / SISA-SATUAN-<sesi> ada di
    # tingkat TANGGAL, bukan di dalam folder sesi - lihat JENIS_HASIL_PILAH & daftar_label().
    "spesial-satuan": [],
    "sisa-satuan": [],
}
# Jenis yang foldernya di tingkat tanggal (kurasi_satuan.daftar_hasil), bukan subfolder sesi.
JENIS_HASIL_PILAH = {"spesial-satuan": kurasi_satuan.AWALAN_SPESIAL, "sisa-satuan": kurasi_satuan.AWALAN_SISA}

# ---------------------------------------------------------------------------------------
# PAKET = beberapa jenis dicetak berurutan dalam satu sesi cetak (printer dipilih SEKALI,
# konfirmasi SEKALI). Kunci = nilai --paket; nilai = (judul di menu, daftar jenis berurutan).
# Urutan di dalam paket = urutan cetak (tumpukan fisik per kelompok tidak tercampur).
# ---------------------------------------------------------------------------------------
_JNT = ["spesial-jnt", "satuan-jnt", "kombinasi-jnt"]
_SPX = ["spesial-spx", "satuan-spx", "kombinasi-spx"]
_JNT_NDD = ["spesial-jnt-ndd", "satuan-jnt-ndd", "kombinasi-jnt-ndd"]
_HEMAT = ["spesial-spx-hemat", "satuan-spx-hemat", "kombinasi-spx-hemat"]
_HEMAT_PAGI = ["spesial-spx-hemat-pagi", "satuan-spx-hemat-pagi", "kombinasi-spx-hemat-pagi"]
# Langkah "Kemarin" (pesanan sebelum hari ini): J&T dulu lalu SPX
_KEMARIN = ["spesial-jnt-kemarin", "satuan-jnt-kemarin", "kombinasi-jnt-kemarin",
            "spesial-spx-kemarin", "satuan-spx-kemarin", "kombinasi-spx-kemarin"]
_STANDARD = ["spx-standard-spesial", "spx-pagi", "spx-standard"]   # spesial (per SKU) dulu, tidak tercampur per blok
_PILAH = ["spesial-satuan", "sisa-satuan"]
# Urgent GTL/SiCepat + J&T Resi Siang (langkah event yang bukan per kurir): spesial dulu, lalu satuan, lalu per blok
_E_URGENT_SIANG = ["gtl-spesial", "gtl-sicepat", "jnt-siang-spesial", "satuan-jnt-siang", "jnt-siang"]
PAKET: dict[str, tuple[str, list[str]]] = {
    "pilah-satuan": ("Hasil pilah satuan (SPESIAL-SATUAN + SISA-SATUAN)", _PILAH),
    "jnt": ("Semua J&T (spesial + satuan + kombinasi)", _JNT),
    "spx": ("Semua SPX (spesial + satuan + kombinasi)", _SPX),
    "kemarin": ("Semua pesanan KEMARIN (J&T lalu SPX: spesial + satuan + kombinasi)", _KEMARIN),
    "jnt-ndd": ("Semua J&T NEXT-DAY DELIVERY (spesial + satuan + kombinasi)", _JNT_NDD),
    "spx-hemat": ("Semua SPX Hemat (spesial + satuan + kombinasi)", _HEMAT),
    "spx-hemat-pagi": ("Semua SPX Hemat Pagi (spesial + satuan + kombinasi)", _HEMAT_PAGI),
    "spx-standard": ("SPX Standard (spesial -> pagi -> seharian, dicetak terpisah)", _STANDARD),
    "event-urgent-siang": ("Urgent GTL & SiCepat + J&T Resi Siang (spesial -> satuan -> per blok)", _E_URGENT_SIANG),
    "event-semua": ("SEMUA EVENT berurutan: Kemarin -> J&T -> J&T NDD -> SPX Hemat Pagi -> SPX Hemat -> SPX Standard",
                    _KEMARIN + _JNT + _JNT_NDD + _HEMAT_PAGI + _HEMAT + _STANDARD),
}


def _paket(kode: str) -> tuple[str, list[str]]:
    return PAKET[kode]


# Menu bertingkat cetak-label.bat: (judul grup, [(judul pilihan, [jenis berurutan])]).
# Grup terakhir memuat SEMUA jenis satu per satu supaya tidak ada jenis yang tak terjangkau
# dari menu (dijaga tests/test_print_spesial.py).
MENU: list[tuple[str, list[tuple[str, list[str]]]]] = [
    ("HARIAN", [
        ("J&T SPESIAL", ["spesial-jnt"]),
        ("J&T SATUAN / 1 QTY REGULER", ["satuan-jnt"]),
        ("J&T KOMBINASI", ["kombinasi-jnt"]),
        ("SPX SPESIAL", ["spesial-spx"]),
        ("SPX SATUAN / 1 QTY REGULER", ["satuan-spx"]),
        ("SPX KOMBINASI", ["kombinasi-spx"]),
        ("GTL & SICEPAT SPESIAL (per SKU)", ["gtl-spesial"]),
        ("GTL & SICEPAT (per blok)", ["gtl-sicepat"]),
        ("SHOPEE PAGI SPESIAL (SPX s.d. 12.00, per SKU)", ["spx-pagi-spesial"]),
        ("SHOPEE PAGI SATUAN (SPX s.d. 12.00, per blok)", ["satuan-spx-pagi"]),
        ("SHOPEE PAGI (SPX s.d. 12.00, per blok)", ["spx-pagi"]),
        ("SPX STANDARD SPESIAL (per SKU, pagi + seharian)", ["spx-standard-spesial"]),
        ("J&T RESI SIANG SPESIAL (s.d. 15.00, per SKU)", ["jnt-siang-spesial"]),
        ("J&T RESI SIANG SATUAN (s.d. 15.00, per blok)", ["satuan-jnt-siang"]),
        ("J&T RESI SIANG (s.d. 15.00, per blok)", ["jnt-siang"]),
        _paket("pilah-satuan"),
        ("SPX INSTANT (cetak & kirim lebih dulu)", ["spx-instant"]),
    ]),
    ("EVENT (J&T / J&T NDD / SPX Hemat / SPX Standard dipisah)", [
        _paket("event-semua"), _paket("jnt"), _paket("jnt-ndd"), _paket("spx-hemat-pagi"),
        _paket("spx-hemat"), _paket("spx-standard"), _paket("event-urgent-siang"),
        ("SPX INSTANT (cetak & kirim lebih dulu)", ["spx-instant"]),
        _paket("kemarin"),
    ]),
    ("PER KURIR (semua J&T atau semua SPX)", [_paket("jnt"), _paket("spx")]),
    ("SATU JENIS (semua pilihan, satu per satu)",
     [(j, [j]) for j in sorted(JENIS_LABEL)]),
]

LOKASI_SUMATRA_UMUM = [
    r"%LOCALAPPDATA%\SumatraPDF\SumatraPDF.exe",
    r"C:\Program Files\SumatraPDF\SumatraPDF.exe",
    r"C:\Program Files (x86)\SumatraPDF\SumatraPDF.exe",
]

JEDA_ANTAR_CETAK_S = 0.5   # jeda antar print job, supaya spooler tidak kebanjiran


def _timeout_sumatra() -> int:
    """Batas tunggu SumatraPDF mengirim 1 dokumen ke spooler (detik). Bisa dinaikkan di PC
    yang lemah lewat environment variable SUMATRA_TIMEOUT_S; nilai tidak valid -> 300 (5 menit)."""
    try:
        nilai = int(os.environ.get("SUMATRA_TIMEOUT_S", "300"))
    except ValueError:
        return 300
    return nilai if nilai > 0 else 300


TIMEOUT_SUMATRA_S = _timeout_sumatra()
TIMEOUT_POWERSHELL_S = 20
TIMEOUT_MACET_JOB_S = 300      # job di antrean tanpa kemajuan halaman selama ini -> peringatan (pop up + suara)
BUNYI_SEKALI_MAKS_S = 30       # lama suara peringatan sekali-bunyi (timeout SumatraPDF) kalau pop up tak ditutup
TUNGGU_PRINTER_PULIH_S = 180   # tanpa konsol: tunggu printer pulih sebelum melewati 1 file
POTONG_HALAMAN = 50            # dokumen lebih panjang dari ini dicetak sebagai beberapa job (potongan)
PERCOBAAN_ULANG_CETAK = 2      # percobaan tambahan per file yang gagal (timeout/SumatraPDF error)
JEDA_ULANG_CETAK_S = 5
FILE_SEBAGIAN = FOLDER_LOG / "cetak_sebagian.json"   # file yang terputus di tengah jalan
LANJUT_SEBAGIAN = ["lanjut-sebagian"]                # sentinel hasil menu_pilih_jenis()
HARI_SUSUL_RESI = 3            # file bertanda tercetak tapi belum ada di catatan per resi disusulkan (umur maks)

# Status job (Get-PrintJob -> JobStatus, dari PrintManagement module) yang dianggap
# "printer butuh perhatian user" - job tidak akan maju sendiri sampai masalahnya
# diperbaiki fisik (isi kertas, buka pintu, dst). "Paused" sengaja TIDAK dimasukkan
# sendirian (banyak printer sebentar "Paused" normal saat baru menerima job).
STATUS_JOB_BERMASALAH = ("PaperOut", "Error", "UserIntervention", "Offline", "Blocked_DevQ")
STATUS_JOB_SELESAI = ("Complete", "Printed", "Deleted")

log = logging.getLogger("cetak-spesial")


class CetakError(RuntimeError):
    pass


def siapkan_log() -> logging.Logger:
    util_umum.atur_log(FOLDER_LOG, "cetak", "%Y-%m-%d %H:%M:%S")
    return log


# ============================================================== 1. cari file
def folder_sesi_terbaru(folder_label: Path = FOLDER_LABEL) -> Path:
    """Folder sesi (mis. `label-pengiriman/2026-10-01/3`) TERBARU: dibandingkan dari
    tanggal lalu nomor urut sesi di namanya (sejalan dengan sesi_label_baru() di
    main.py yang membuatnya), BUKAN dari waktu modifikasi file/folder. Sesi tanpa PDF sama sekali dilewati
    (kalau semuanya kosong, yang terbaru dikembalikan)."""
    semua: list[tuple] = []
    for folder_tanggal in folder_label.iterdir() if folder_label.is_dir() else []:
        if not folder_tanggal.is_dir() or not POLA_TANGGAL_SESI.match(folder_tanggal.name):
            continue
        for item in folder_tanggal.iterdir():
            urutan = nama_sesi.urutan_sesi(item.name)
            if not item.is_dir() or urutan is None:
                continue
            semua.append(((folder_tanggal.name, *urutan), item))
    if not semua:
        raise CetakError(f"Tidak ada folder sesi (YYYY-MM-DD/N) di {folder_label}")
    semua.sort(key=lambda x: x[0], reverse=True)
    return next((f for _, f in semua if nama_sesi.punya_label(f)), semua[0][1])


def daftar_folder_sesi(folder_label: Path = FOLDER_LABEL, hari: int = HARI_SEMUA_SESI,
                       hari_ini: date | None = None) -> list[Path]:
    """Semua folder sesi (`YYYY-MM-DD/N`) dari `hari` hari terakhir (termasuk hari ini; hari=2 ->
    kemarin + hari ini), urut dari TERLAMA ke terbaru (tanggal lalu nomor urut sebagai angka).
    Dipakai --semua-sesi: sesi malam yang menumpuk sampai pagi tercetak sekali jalan. Kosong
    (bukan error) kalau tidak ada."""
    batas = (hari_ini or date.today()) - timedelta(days=max(hari, 1) - 1)
    hasil = []
    for folder_tanggal in folder_label.iterdir() if folder_label.is_dir() else []:
        if not folder_tanggal.is_dir() or not POLA_TANGGAL_SESI.match(folder_tanggal.name):
            continue
        try:
            tanggal = date.fromisoformat(folder_tanggal.name)
        except ValueError:
            continue
        if tanggal < batas:
            continue
        for item in folder_tanggal.iterdir():
            if item.is_dir() and (urutan := nama_sesi.urutan_sesi(item.name)) is not None:
                hasil.append(((tanggal, *urutan), item))
    return [item for _, item in sorted(hasil, key=lambda x: x[0])]


def daftar_label(folder_sesi: Path, jenis: str, saring_nama: bool = True) -> list[Path]:
    """PDF label jenis `jenis` (salah satu key JENIS_LABEL) di subfolder-subfolder
    terkait folder_sesi (lihat JENIS_LABEL), urut per subfolder (urutan di JENIS_LABEL - jadi
    tumpukan J&T dan SPX tidak berselang-seling) lalu nomor PICK terkecil (urutan dibuat),
    BUKAN diurutkan abjad nama file apa adanya. Untuk jenis
    `spesial`, nama file juga divalidasi mengandung tag SPESIAL (POLA_SPESIAL) - untuk
    jenis lain, SEMUA *.pdf di subfolder ikut (POLA_PICK hanya mengekstrak nomor PICK,
    lihat catatan di atas POLA_PICK), kecuali jenis di FILTER_NAMA (subfolder dipakai
    bersama) yang disaring lagi lewat nama file. `saring_nama=False` melewati saringan itu -
    dipakai cek nomor terlompat, karena nomor PICK jenis lain di subfolder yang sama (mis.
    Lazada) bukan nomor yang hilang. Kosong (bukan error) kalau belum ada subfolder
    sama sekali."""
    if jenis in JENIS_HASIL_PILAH:
        return kurasi_satuan.daftar_hasil(folder_sesi, JENIS_HASIL_PILAH[jenis])
    pola = POLA_SPESIAL if jenis.startswith("spesial") else POLA_PICK
    filter_nama = FILTER_NAMA.get(jenis) if saring_nama else None
    kecuali = FILTER_NAMA_KECUALI.get(jenis) if saring_nama else None
    berlabel = []
    for urutan, nama_folder in enumerate(JENIS_LABEL[jenis]):
        folder = folder_sesi / nama_folder
        if not folder.is_dir():
            continue
        for f in folder.iterdir():
            if f.is_file() and (filter_nama is None or filter_nama.match(f.name)) \
                    and not (kecuali and kecuali.match(f.name)):
                cocok = pola.match(f.name)
                if cocok:
                    berlabel.append(((urutan, int(cocok.group(1))), f))
    berlabel.sort(key=lambda x: x[0])
    return [f for _, f in berlabel]


def kumpulkan_label(folder_sesi: Path, daftar_jenis: list[str], cetak_ulang_semua: bool = False,
                    sudah: set[str] | None = None) -> tuple[list[Path], list[dict]]:
    """Gabungkan label beberapa jenis (urut `daftar_jenis`; di dalam tiap jenis urut nomor PICK)
    jadi satu daftar cetak. File yang sama di >1 jenis dicetak sekali saja (di jenis pertama).
    File yang sudah tercatat tercetak dilewati kecuali `cetak_ulang_semua`. `sudah`: dipakai tes,
    default isi logs/sudah_dicetak.txt. Return (daftar cetak, laporan per jenis: jenis,
    ditemukan, sudah_tercetak, akan_dicetak)."""
    if cetak_ulang_semua:
        sudah = set()
    elif sudah is None:
        sudah = sudah_atau_dikurasi()
    hasil, terpakai, laporan = [], set(), []
    for jenis in daftar_jenis:
        ada = [f for f in daftar_label(folder_sesi, jenis) if f not in terpakai]
        belum, lewat = saring_belum_dicetak(ada, sudah)
        terpakai.update(ada)
        hasil += belum
        laporan.append({"jenis": jenis, "ditemukan": len(ada), "sudah_tercetak": len(lewat),
                        "akan_dicetak": len(belum)})
    return hasil, laporan


def nomor_terlompat_semua(folder_sesi: Path, daftar_jenis: list[str]) -> list[int]:
    """Gabungan nomor PICK terlompat (lihat cari_nomor_terlompat()) dari semua jenis, urut naik."""
    nomor_ada = nomor_pick_sesi(folder_sesi)
    hilang: set[int] = set()
    for jenis in daftar_jenis:
        hilang.update(cari_nomor_terlompat(
            daftar_label(folder_sesi, jenis, saring_nama=False), jenis, nomor_ada))
    return sorted(hilang)


def sudah_atau_dikurasi() -> set[str]:
    """Path yang tidak perlu dicetak lagi: sudah tercetak ATAU satuan asal yang sudah dikurasi
    (halamannya sudah ada di folder hasil pilah - mencetaknya lagi = dobel; lihat kurasi_satuan.py)."""
    return baca_sudah_dicetak() | set(kurasi_satuan.baca())


def lupakan_sudah_dicetak(files: list[Path], file_catatan: Path | None = None) -> int:
    """Hapus `files` dari catatan sudah-dicetak (mis. folder hasil pilah dibuat ulang dengan isi
    berbeda, jadi status "tercetak" file lama tidak berlaku lagi). Mengembalikan jumlah yang dihapus."""
    file_catatan = file_catatan or FILE_SUDAH_DICETAK
    if not file_catatan.is_file() or not files:
        return 0
    buang = {str(f.resolve()) for f in files}
    with _kunci_catatan(file_catatan):
        baris = [b for b in file_catatan.read_text(encoding="utf-8").splitlines() if b.strip()]
        sisa = [b for b in baris if b.strip() not in buang]
        if len(sisa) != len(baris):
            file_catatan.write_text("".join(b + "\n" for b in sisa), encoding="utf-8")
    return len(baris) - len(sisa)


def baca_sudah_dicetak(file_catatan: Path | None = None) -> set[str]:
    """Path (string absolut, hasil resolve()) label yang sudah tercatat berhasil dicetak."""
    file_catatan = file_catatan or FILE_SUDAH_DICETAK
    if not file_catatan.is_file():
        return set()
    return {b.strip() for b in file_catatan.read_text(encoding="utf-8").splitlines() if b.strip()}


@contextlib.contextmanager
def _kunci_catatan(file_catatan: Path, tunggu_s: float = 10.0):
    """Kunci antar-proses (file `<catatan>.lock`, dibuat atomik) supaya dua proses cetak yang
    jalan BERSAMAAN (printer berbeda, lihat server_ui.py) tidak saling menimpa catatan. Kunci
    basi (>30 detik, proses mati) dibuang; kalau tak kunjung dapat dalam `tunggu_s` detik, tetap
    lanjut tanpa kunci - kehilangan 1 baris catatan lebih murah daripada menggantung cetak."""
    kunci = file_catatan.with_name(file_catatan.name + ".lock")
    mulai, dipegang = time.monotonic(), False
    while not dipegang:
        try:
            os.close(os.open(kunci, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            dipegang = True
        except (FileExistsError, PermissionError):
            # Windows: kunci yang baru di-unlink pemegang lain berstatus delete-pending sesaat,
            # os.open(O_EXCL) saat itu melempar PermissionError (bukan FileExistsError) -> coba lagi.
            try:
                if time.time() - kunci.stat().st_mtime > 30:
                    kunci.unlink(missing_ok=True)
                    continue
            except OSError:
                pass
            if time.monotonic() - mulai > tunggu_s:
                break
            time.sleep(0.02)
    try:
        yield
    finally:
        if dipegang:
            with contextlib.suppress(OSError):
                kunci.unlink(missing_ok=True)


def catat_sudah_dicetak(file: Path, file_catatan: Path | None = None) -> None:
    file_catatan = file_catatan or FILE_SUDAH_DICETAK
    file_catatan.parent.mkdir(exist_ok=True)
    with _kunci_catatan(file_catatan), open(file_catatan, "a", encoding="utf-8") as f:
        f.write(str(file.resolve()) + "\n")


def saring_belum_dicetak(file_pdf: list[Path],
                         sudah: set[str]) -> tuple[list[Path], list[Path]]:
    """Pisahkan `file_pdf` (urutan dipertahankan) jadi (belum dicetak, sudah dicetak)."""
    belum, lewat = [], []
    for f in file_pdf:
        (lewat if str(f.resolve()) in sudah else belum).append(f)
    return belum, lewat


# ============================================================== catatan per resi (anti cetak dobel)
def catat_resi(file: Path, halaman: range | list[int], printer: str) -> None:
    """Catat resi di `halaman` (mulai 1) `file` sebagai sudah tercetak. Gagal mencatat tidak menggagalkan cetak.
    Label lebih dari satu halaman baru dicatat kalau halaman TERAKHIRNYA ikut keluar: kalau terputus di tengah
    label, sisa halamannya tidak boleh dianggap dobel (dan dilewati) saat dilanjutkan."""
    try:
        daftar = resi_tercetak.kunci_banyak([file], FOLDER_LOG)[file]
        kunci = list(dict.fromkeys(daftar[n - 1] for n in halaman
                                   if 0 < n <= len(daftar) and daftar[n - 1] and daftar[n:n + 1] != [daftar[n - 1]]))
        FOLDER_LOG.mkdir(parents=True, exist_ok=True)
        with _kunci_catatan(FOLDER_LOG / "resi-tercetak"):
            resi_tercetak.tulis(FOLDER_LOG, file, kunci, printer)
    except OSError as e:
        log.warning("Catatan resi %s tidak tersimpan: %s", file.name, e)


_kunci_susul = threading.Lock()   # server UI: permintaan cetak menunggu penyusulan di latar, tidak mengulangnya


def susulkan_catatan_resi() -> None:
    """File yang sudah bertanda tercetak tetapi belum punya catatan per resi (tercetak sebelum fitur ini, atau
    ditandai tanpa lewat cetak()) dicatatkan sekali, supaya resinya ikut terjaga."""
    batas = time.time() - HARI_SUSUL_RESI * 86400
    tercatat = {e["file"] for e in resi_tercetak.baca(FOLDER_LOG)}
    belum = []
    for p in baca_sudah_dicetak() - tercatat:
        with contextlib.suppress(OSError):
            if Path(p).stat().st_mtime >= batas:
                belum.append(Path(p))
    if not belum:
        return
    log.info("Menyusulkan catatan resi dari %d file yang sudah tercetak (sekali saja) ...", len(belum))
    FOLDER_LOG.mkdir(parents=True, exist_ok=True)
    for f, daftar in resi_tercetak.kunci_banyak(sorted(belum), FOLDER_LOG).items():
        with _kunci_catatan(FOLDER_LOG / "resi-tercetak"):
            resi_tercetak.tulis(FOLDER_LOG, f, list(dict.fromkeys(k for k in daftar if k)), "(catatan lama)")


def periksa_dobel(files: list[Path], rentang: dict[Path, tuple[int, int]] | None = None,
                  berjalan: dict[str, dict] | None = None) -> dict[Path, dict[int, dict]]:
    """resi_tercetak.periksa() dengan catatan folder log program + resi yang sedang dikirim proses cetak lain."""
    with _kunci_susul:
        susulkan_catatan_resi()
    lain = resi_tercetak.sedang_dicetak(FOLDER_LOG, serah_terima.nama_perangkat())
    return resi_tercetak.periksa(files, FOLDER_LOG, rentang, {**lain, **(berjalan or {})}, FOLDER_LABEL)


def _antre_resi(files: list[Path], printer: str, rentang: dict | None, temuan: dict, dobel_juga: bool) -> None:
    """Daftarkan resi yang akan dikirim proses ini (yang dobel hanya kalau memang dicetak ulang)."""
    resi = {}
    for f, daftar in resi_tercetak.kunci_banyak(files, FOLDER_LOG).items():
        awal, akhir = (rentang or {}).get(f, (1, len(daftar)))
        for no in range(max(1, awal), min(akhir, len(daftar)) + 1):
            if daftar[no - 1] and (no in temuan.get(f, {})) == dobel_juga:
                resi.setdefault(daftar[no - 1], {"printer": printer, "file": str(f.resolve()), "halaman": no})
    resi_tercetak.antre(FOLDER_LOG, serah_terima.nama_perangkat(), resi)


def lepas_antre_resi() -> None:
    if not (FOLDER_LOG / resi_tercetak.NAMA_ANTRE).exists():
        return
    try:
        with _kunci_catatan(FOLDER_LOG / "resi-antre"):
            resi_tercetak.lepas_antre(FOLDER_LOG, serah_terima.nama_perangkat())
    except OSError as e:
        log.warning("Antrean resi tidak bisa dibersihkan: %s", e)


def baris_dobel(temuan: dict[Path, dict[int, dict]]) -> list[dict]:
    """Temuan sebagai daftar rata (urut file lalu halaman), untuk konsol, file daftar, dan UI."""
    return [{"file": f, "halaman": no, "info": i, "no": resi_tercetak.nomor(i["kunci"])}
            for f, h in temuan.items() for no, i in sorted(h.items())]


def simpan_daftar_dobel(temuan: dict) -> Path:
    """Daftar resi dobel sebagai file teks: nomornya (untuk Ctrl+F di PDF) lalu rinciannya."""
    baris = baris_dobel(temuan)
    nomor = list(dict.fromkeys(b["no"] for b in baris if b["no"]))
    isi = [f"RESI DOBEL - {datetime.now():%Y-%m-%d %H:%M:%S}", "",
           f"Daftar nomor resi ({len(nomor)}) - cari di PDF dengan Ctrl+F:", *nomor, "", "Rincian:"]
    for b in baris:
        isi += [f"- {resi_tercetak.tampil(b['info']['kunci'])}",
                f"    akan dicetak : {b['file']} halaman {b['halaman']}",
                f"    keterangan   : {resi_tercetak.jelaskan(b['info'])}"]
        if b["info"].get("asal_file"):
            isi.append(f"    file asal    : {b['info']['asal_file']}")
    FOLDER_LOG.mkdir(parents=True, exist_ok=True)
    tujuan = FOLDER_LOG / f"resi-dobel_{datetime.now():%Y-%m-%d_%H%M%S}_p{os.getpid()}.txt"
    tujuan.write_text("\n".join(isi) + "\n", encoding="utf-8")
    return tujuan


MAKS_PDF_DIBUKA = 6


def _buka(path: Path) -> None:
    try:
        os.startfile(path)   # noqa: S606 - hanya daftar resi & PDF label milik program
    except (OSError, AttributeError) as e:
        log.warning("Tidak bisa membuka %s: %s", path, e)


def buka_pemeriksaan(daftar: Path, temuan: dict, tulis=print) -> None:
    """Buka daftar resi + PDF yang terlibat (yang akan dicetak dan asalnya) untuk dicek manual."""
    pdf = []
    for f, halaman in temuan.items():
        pdf += [f] + [Path(i["asal_file"]) for i in halaman.values() if i.get("asal_file")]
    pdf = list(dict.fromkeys(p.resolve() for p in pdf))
    for p in [daftar] + pdf[:MAKS_PDF_DIBUKA]:
        _buka(p)
    if len(pdf) > MAKS_PDF_DIBUKA:
        tulis(f"    Baru {MAKS_PDF_DIBUKA} dari {len(pdf)} PDF yang dibuka; sisanya ada di daftar.")
    tulis("    JANGAN mencetak dari penampil PDF itu - cetakannya tidak tercatat.")


def putuskan_dobel(files: list[Path], kebijakan: str | None = None, titipan: dict | None = None,
                   rentang: dict | None = None, baca=None, tulis=print, printer: str = ""
                   ) -> dict[Path, dict[int, dict]] | None:
    """Halaman yang harus DILEWATI ({file: {halaman: info}}; kosong = cetak semua), atau None = batal.
    `kebijakan` "skip"/"cetak" menjawab tanpa bertanya; None = tanya di konsol + pop up (tanpa konsol: lewati).
    `titipan`: temuan dari pemanggil (server UI memeriksa SELURUH pilihan lintas printer).
    Resi yang jadi dicetak didaftarkan sebagai "sedang dicetak" sampai lepas_antre_resi()."""
    resi_tercetak.kunci_banyak(files, FOLDER_LOG)   # baca PDF (lambat) di luar kunci
    FOLDER_LOG.mkdir(parents=True, exist_ok=True)
    # periksa + daftar dalam satu kunci: dua jendela cetak yang mulai bersamaan tidak sama-sama lolos
    with _kunci_catatan(FOLDER_LOG / "resi-antre", tunggu_s=60):
        temuan = periksa_dobel(files, rentang)
        for f in files:
            for no, info in (titipan or {}).get(str(f.resolve()), {}).items():
                temuan.setdefault(f, {}).setdefault(int(no), info)
        _antre_resi(files, printer, rentang, temuan, dobel_juga=False)
    if not temuan:
        return {}
    baris = baris_dobel(temuan)
    nomor = list(dict.fromkeys(b["no"] for b in baris if b["no"]))
    jumlah_resi = len({b["info"]["kunci"] for b in baris})
    log.warning("PERINGATAN RESI DOBEL: %d resi (%d halaman) di %d file sudah pernah dicetak / muncul dua kali",
                jumlah_resi, len(baris), len(temuan))
    for b in baris:
        log.warning("  %s | %s halaman %d - %s", resi_tercetak.tampil(b["info"]["kunci"]),
                    resi_tercetak.ringkas(b["file"]), b["halaman"], resi_tercetak.jelaskan(b["info"]))
    if kebijakan is None:
        daftar = simpan_daftar_dobel(temuan)
        tulis("")
        tulis(f"!!! PERINGATAN: {jumlah_resi} RESI SUDAH pernah dicetak / dobel (rincian di atas).")
        if nomor:
            tulis(f"    Nomor resi untuk dicari di PDF (Ctrl+F): {', '.join(nomor)}")
        tulis(f"    Daftar lengkap: {daftar}")
        tulis("    L = lewati yang dobel, cetak sisanya (Enter)")
        tulis("    C = cetak ULANG semuanya")
        tulis("    B = batal, tidak ada yang dicetak")
        tulis("    O = buka daftar & PDF-nya untuk dicek dulu")
        popup = Peringatan(bunyi_maks_s=BUNYI_SEKALI_MAKS_S)
        contoh = "\n".join(nomor[:15]) + (f"\n... dan {len(nomor) - 15} lagi" if len(nomor) > 15 else "")
        popup.nyalakan(f"{jumlah_resi} RESI SUDAH PERNAH DICETAK / DOBEL\n\n{contoh}\n\nDaftar lengkap:\n{daftar}"
                       "\n\nPilih di jendela cetak: lewati / cetak ulang / batal.",
                       judul="RESI DOBEL", catatan="PERINGATAN RESI DOBEL")
        try:
            while kebijakan is None:
                try:
                    jawab = (baca or input)("Pilih (L/C/B/O): ").strip().lower()
                except EOFError:
                    jawab = "l"
                if jawab in ("", "l"):
                    kebijakan = "skip"
                elif jawab == "c":
                    kebijakan = "cetak"
                elif jawab == "o":
                    popup.padamkan()
                    buka_pemeriksaan(daftar, temuan, tulis)
                elif jawab == "b":
                    log.info("Dibatalkan oleh user (resi dobel).")
                    lepas_antre_resi()
                    return None
        finally:
            popup.padamkan()
    log.info("Resi dobel: %s", "DILEWATI" if kebijakan == "skip" else "DICETAK ULANG")
    if kebijakan == "skip":
        return temuan
    with _kunci_catatan(FOLDER_LOG / "resi-antre"):
        _antre_resi(files, printer, rentang, temuan, dobel_juga=True)
    return {}


def _deret(nomor: list[int]) -> list[tuple[int, int]]:
    """[1,2,3,5,7,8] -> [(1,3),(5,5),(7,8)]."""
    hasil: list[tuple[int, int]] = []
    for n in nomor:
        if hasil and hasil[-1][1] == n - 1:
            hasil[-1] = (hasil[-1][0], n)
        else:
            hasil.append((n, n))
    return hasil


def bagi_ke_printer(file_pdf: list[Path], jumlah_printer: int,
                    bobot: dict[Path, float] | None = None) -> list[list[Path]]:
    """Bagi `file_pdf` (urutan dipertahankan) menjadi paling banyak `jumlah_printer` blok BERURUTAN
    dengan total bobot (halaman; bawaan ukuran file) seimbang - tiap printer mengeluarkan tumpukan
    label yang urut nomor PICK/rak, dan waktu selesai tiap printer berdekatan. File tidak
    dipecah. Blok kosong tidak dikembalikan (file lebih sedikit dari printer = printer berlebih
    tidak dipakai)."""
    if jumlah_printer < 1:
        raise CetakError("Jumlah printer harus >= 1")
    bobot = bobot or {}

    def berat(f: Path) -> float:
        b = bobot.get(f)
        if b is None:
            try:
                b = f.stat().st_size
            except OSError:
                b = 1
        return max(float(b), 1.0)

    jumlah_printer = min(jumlah_printer, len(file_pdf))
    if jumlah_printer <= 1:
        return [list(file_pdf)] if file_pdf else []
    # partisi linear (DP): k blok berurutan, minimalkan bobot blok TERBERAT (= printer terlambat)
    n, k = len(file_pdf), jumlah_printer
    awalan = [0.0]
    for f in file_pdf:
        awalan.append(awalan[-1] + berat(f))
    biaya = [[float("inf")] * (n + 1) for _ in range(k + 1)]   # biaya[j][i]: i file pertama dalam j blok
    potong = [[0] * (n + 1) for _ in range(k + 1)]
    biaya[0][0] = 0.0
    for j in range(1, k + 1):
        for i in range(j, n + 1):
            for m in range(j - 1, i):
                c = max(biaya[j - 1][m], awalan[i] - awalan[m])
                if c < biaya[j][i]:
                    biaya[j][i], potong[j][i] = c, m
    blok, i = [], n
    for j in range(k, 0, -1):
        m = potong[j][i]
        blok.append(list(file_pdf[m:i]))
        i = m
    return blok[::-1]


def nomor_pick_sesi(folder_sesi: Path) -> set[int]:
    """SEMUA nomor PICK yang ada di folder sesi (root & semua subfolder, jenis apa pun).
    Dipakai cari_nomor_terlompat(): nomor yang tidak ada di daftar satu jenis tapi ada di
    jenis/kurir lain di sesi yang sama BUKAN nomor hilang (nomor PICK dipakai bersama J&T,
    SPX, spesial, reguler, dst)."""
    nomor = set()
    for f in folder_sesi.rglob("*.pdf"):
        cocok = POLA_PICK.match(f.name)
        if cocok:
            nomor.add(int(cocok.group(1)))
    return nomor


def cari_nomor_terlompat(file_pdf: list[Path], jenis: str,
                         nomor_ada: set[int] | None = None) -> list[int]:
    """Cari nomor PICK yang terlompat (hilang) di antara nomor PICK terkecil dan
    terbesar pada `file_pdf` (hasil daftar_label()) - tanda
    kemungkinan ada label yang tidak ikut tercetak/tersalin ke folder ini. `jenis`
    menentukan pola ekstraksi nomor PICK (sama seperti daftar_label()). `nomor_ada`: nomor
    PICK yang ada di tempat lain di sesi yang sama (lihat nomor_pick_sesi()) - tidak dihitung
    hilang. Return list
    nomor yang hilang, urut naik (kosong kalau berurut sempurna atau <2 file)."""
    pola = POLA_SPESIAL if jenis.startswith("spesial") else POLA_PICK
    nomor = []
    for f in file_pdf:
        cocok = pola.match(f.name)
        if cocok:
            nomor.append(int(cocok.group(1)))
    if len(nomor) < 2:
        return []
    lengkap = set(range(min(nomor), max(nomor) + 1))
    return sorted(lengkap - set(nomor) - (nomor_ada or set()))


# ============================================================== 2. SumatraPDF & printer
def cari_sumatra() -> Path:
    manual = os.environ.get("SUMATRA_PDF_PATH")
    if manual:
        p = Path(manual)
        if p.is_file():
            return p
        raise CetakError(f"SUMATRA_PDF_PATH diset tapi file tidak ditemukan: {manual}")
    ditemukan = shutil.which("SumatraPDF.exe") or shutil.which("SumatraPDF")
    if ditemukan:
        return Path(ditemukan)
    for lokasi in LOKASI_SUMATRA_UMUM:
        p = Path(os.path.expandvars(lokasi))
        if p.is_file():
            return p
    raise CetakError(
        "SumatraPDF.exe tidak ditemukan. Install dari https://www.sumatrapdfreader.org/ "
        "atau set environment variable SUMATRA_PDF_PATH ke lokasi SumatraPDF.exe.")


def _ps(perintah: str, timeout: float = TIMEOUT_POWERSHELL_S) -> str:
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", perintah],
                       capture_output=True, text=True, timeout=timeout)
    return r.stdout


def _esc_ps(s: str) -> str:
    return s.replace("'", "''")


def daftar_printer() -> list[str]:
    """Daftar nama printer yang terhubung ke komputer ini (lewat PowerShell Get-Printer)."""
    out = _ps("Get-Printer | Select-Object -ExpandProperty Name")
    nama = [baris.strip() for baris in out.splitlines() if baris.strip()]
    if not nama:
        raise CetakError("Tidak ada printer terhubung ke komputer ini (Get-Printer kosong).")
    return nama


def pilih_printer(daftar: list[str]) -> str:
    print()
    print("Printer yang terhubung:")
    for i, nama in enumerate(daftar, 1):
        print(f"  {i}. {nama}")
    while True:
        pilih = input(f"Pilih printer (1-{len(daftar)}): ").strip()
        if pilih.isdigit() and 1 <= int(pilih) <= len(daftar):
            return daftar[int(pilih) - 1]
        print("Pilihan tidak valid, coba lagi.")


def dukungan_pemantauan_job() -> bool:
    """Cek sekali di awal apakah cmdlet Get-PrintJob (modul PrintManagement) tersedia di
    komputer ini - dipakai untuk deteksi kertas habis/printer bermasalah. Kalau tidak ada,
    program tetap jalan TANPA pemantauan (lihat catatan keterbatasan di docstring atas)."""
    out = _ps("if (Get-Command Get-PrintJob -ErrorAction SilentlyContinue) { 'ADA' } else { 'TIDAK' }")
    return "ADA" in out


# ============================================================== 2b. peringatan cetak terhenti
class Peringatan:
    """Pop up Windows (selalu di atas) + suara peringatan berulang supaya operator sadar cetak
    terhenti. Berjalan di thread terpisah - TIDAK memblokir proses cetak (kalau printer pulih
    sendiri, cetak jalan terus dan `padamkan()` menutup pop up + menghentikan suara). Suara
    berhenti saat pop up ditutup (OK), `padamkan()`, atau `bunyi_maks_s` habis. Nonaktif di
    selain Windows dan kalau env CETAK_TANPA_PERINGATAN diisi (dipakai tes)."""

    _nomor = 0
    _kunci = threading.Lock()

    def __init__(self, bunyi_maks_s: float | None = None):
        self.bunyi_maks_s = bunyi_maks_s
        self.aktif = False
        self._judul = ""
        self._berhenti = threading.Event()

    @staticmethod
    def _nonaktif() -> bool:
        return sys.platform != "win32" or bool(os.environ.get("CETAK_TANPA_PERINGATAN"))

    def nyalakan(self, teks: str, judul: str = "PERINGATAN CETAK TERHENTI",
                 catatan: str = "PERINGATAN CETAK TERHENTI") -> None:
        """Tampilkan pop up + bunyikan suara. Panggilan ulang saat masih aktif diabaikan."""
        if self.aktif:
            return
        self.aktif = True
        log.warning("%s: %s", catatan, teks.replace("\n", " | "))
        if self._nonaktif():
            return
        with Peringatan._kunci:
            Peringatan._nomor += 1
            self._judul = f"{judul} #{os.getpid()}-{Peringatan._nomor}"
        self._berhenti.clear()
        threading.Thread(target=self._popup, args=(teks,), daemon=True).start()
        threading.Thread(target=self._bunyi, daemon=True).start()

    def padamkan(self) -> None:
        """Masalah selesai: tutup pop up (kalau masih terbuka) dan hentikan suara."""
        if not self.aktif:
            return
        self.aktif = False
        self._berhenti.set()
        if self._nonaktif():
            return
        try:
            import ctypes
            hwnd = ctypes.windll.user32.FindWindowW(None, self._judul)
            if hwnd:
                ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)   # WM_CLOSE
        except Exception:
            pass

    def _popup(self, teks: str) -> None:
        try:
            import ctypes
            # MB_OK | MB_ICONWARNING | MB_SYSTEMMODAL | MB_SETFOREGROUND | MB_TOPMOST
            ctypes.windll.user32.MessageBoxW(0, teks, self._judul, 0x0 | 0x30 | 0x1000 | 0x10000 | 0x40000)
        except Exception:
            pass
        self._berhenti.set()   # operator menekan OK -> suara berhenti

    def _bunyi(self) -> None:
        try:
            import winsound
        except ImportError:
            return
        mulai = time.monotonic()
        while not self._berhenti.is_set():
            if self.bunyi_maks_s is not None and time.monotonic() - mulai > self.bunyi_maks_s:
                return
            try:
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
                for nada in (880, 660, 880, 660):   # sirene naik-turun
                    winsound.Beep(nada, 250)
            except Exception:
                return
            self._berhenti.wait(1.0)


# ============================================================== 3. cetak + pantau antrian
def _job_ids(printer: str) -> set[str]:
    out = _ps(f"Get-PrintJob -PrinterName '{_esc_ps(printer)}' -ErrorAction SilentlyContinue "
             "| Select-Object -ExpandProperty Id")
    return {baris.strip() for baris in out.splitlines() if baris.strip()}


def _job_info(printer: str, job_id: str) -> tuple[str, int, int] | None:
    """(status, halaman_tercetak, total_halaman) satu print job; None = job sudah tidak ada."""
    out = _ps(f"$j = Get-PrintJob -PrinterName '{_esc_ps(printer)}' -ID {job_id} "
              "-ErrorAction SilentlyContinue; if ($j) { \"$($j.JobStatus)|$($j.PagesPrinted)|"
              "$($j.TotalPages)\" }").strip()
    if not out:
        return None
    status, _, sisa = out.partition("|")
    dicetak, _, total = sisa.partition("|")
    return (status.strip(), int(dicetak) if dicetak.isdigit() else 0,
            int(total) if total.isdigit() else 0)


def _tunggu_job_bersih(printer: str, job_id: str, nama_file: str,
                       file: Path | None = None) -> bool:
    """Pantau 1 print job (lihat _pantau_job). Selama job bermasalah/macet, pop up + suara
    peringatan menyala; keduanya dipadamkan saat pemantauan selesai."""
    alarm = Peringatan()
    try:
        return _pantau_job(printer, job_id, nama_file, file, alarm)
    finally:
        alarm.padamkan()


def _pantau_job(printer: str, job_id: str, nama_file: str, file: Path | None,
                alarm: Peringatan) -> bool:
    """Pantau 1 print job sampai selesai/hilang dari antrian. True = lanjut normal
    (selesai atau tidak ada masalah), False = file TIDAK selesai (user pilih "lewati" karena
    printer tetap bermasalah, atau job hilang dari antrian di tengah jalan sesudah printer
    bermasalah). Pada False, halaman yang sudah tercetak dicatat ke FILE_SEBAGIAN supaya
    bisa dilanjutkan dari halaman sisanya (menu "Lanjutkan cetak yang terputus")."""
    pernah_bermasalah = False
    batas_tunggu = None   # hanya dipakai tanpa konsol interaktif (lihat EOFError di bawah)
    dicetak = total = 0
    terakhir_maju = time.monotonic()   # kapan halaman tercetak terakhir bertambah (deteksi macet)
    macet_diperingatkan = False

    def belum_selesai() -> bool:
        if file is not None and total and dicetak < total:
            catat_sebagian(file, printer, job_id, dicetak, total)
        return False

    while True:
        info = _job_info(printer, job_id)
        if info is None:
            if pernah_bermasalah and total and dicetak < total:
                log.warning("Job %s hilang dari antrian di tengah jalan (%d/%d halaman tercetak)",
                            nama_file, dicetak, total)
                return belum_selesai()
            return True   # job sudah tidak ada di antrian -> selesai dicetak
        status, dicetak_lama = info[0], dicetak
        dicetak, total = max(dicetak, info[1]), info[2] or total
        if dicetak > dicetak_lama:
            terakhir_maju = time.monotonic()
            if macet_diperingatkan:   # printer jalan lagi
                macet_diperingatkan = False
                alarm.padamkan()
        if any(k in status for k in STATUS_JOB_SELESAI):
            return True
        if not any(k in status for k in STATUS_JOB_BERMASALAH):
            if (not alarm.aktif and not macet_diperingatkan
                    and time.monotonic() - terakhir_maju > TIMEOUT_MACET_JOB_S):
                macet_diperingatkan = True
                alarm.nyalakan(
                    f"Cetak {nama_file} di printer \"{printer}\" tidak ada kemajuan "
                    f"lebih dari {TIMEOUT_MACET_JOB_S // 60} menit (status: {status}, "
                    f"{dicetak}/{total} halaman).\nCek printer: kertas, kabel/jaringan, antrean cetak.")
            elif alarm.aktif and not macet_diperingatkan:   # masalah printer tadi sudah pulih
                alarm.padamkan()
            time.sleep(1)
            continue
        if not pernah_bermasalah:
            log.warning('Printer "%s" bermasalah saat mencetak %s (status job: %s)',
                       printer, nama_file, status)
            pernah_bermasalah = True
        alarm.nyalakan(f'PRINTER BERMASALAH ({status}) saat mencetak {nama_file}\n'
                       f'Printer: {printer}\n\nCek printer: kertas habis / macet / offline / kabel.')
        if batas_tunggu is not None:
            aksi = None   # sudah diketahui tanpa konsol: jangan cetak pesan/prompt berulang
        else:
            print()
            print(f'!!! PRINTER BERMASALAH ({status}) saat mencetak: {nama_file}')
            print("    Perbaiki printer (isi kertas / buka yang macet, dst), lalu tekan ENTER untuk melanjutkan")
            print('    (ketik "lewati" lalu ENTER untuk melewati file ini saja dan lanjut ke berikutnya;')
            print('     halaman yang sudah tercetak dicatat, sisanya bisa dilanjutkan dari menu)')
            try:
                aksi = input("> ").strip().lower()
            except EOFError:
                aksi = None
        if aksi is None:
            # Tanpa konsol interaktif (dijalankan server_ui.py, stdin=DEVNULL): jangan langsung
            # melewati file - status Offline/Error sering hanya sesaat. Tunggu pulih dulu,
            # baru lewati kalau melebihi batas (insiden 2026-10-10: file LANTAI1/2 gagal beruntun).
            sekarang = time.monotonic()
            if batas_tunggu is None:
                batas_tunggu = sekarang + TUNGGU_PRINTER_PULIH_S
            if sekarang < batas_tunggu:
                time.sleep(3)
                continue
            aksi = "lewati"
        if aksi == "lewati":
            log.warning('File %s DILEWATI manual oleh user (status job terakhir: %s, %d/%d halaman)',
                        nama_file, status, dicetak, total)
            return belum_selesai()


def _matikan_sumatra(sumatra: Path, file: Path) -> None:
    """Bunuh sisa proses SumatraPDF yang menggantung supaya tidak memblokir file berikutnya.
    subprocess.run hanya mematikan proses induknya sendiri saat timeout. Yang dimatikan HANYA
    proses yang command line-nya memuat path `file` ini - JANGAN pakai `taskkill /IM`, itu
    mematikan SumatraPDF milik cetak lain yang berjalan bersamaan (printer berbeda)."""
    nama = Path(sumatra).name
    try:
        _ps(f"Get-CimInstance Win32_Process -Filter \"Name='{_esc_ps(nama)}'\" | "
            "Where-Object { $_.CommandLine -and $_.CommandLine.Contains('" + _esc_ps(str(file)) + "') } | "
            "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }")
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("Gagal mematikan sisa proses %s untuk %s: %s", nama, Path(file).name, e)


def buat_salinan_skala(sumber: Path, tujuan: Path, skala: float = SKALA_LAZADA,
                       kertas: tuple[float, float] = KERTAS_LABEL_PT) -> bool:
    """Tulis salinan `sumber` ke `tujuan`: tiap halaman yang lebih besar dari `kertas` (lebar,
    tinggi dalam point) diperkecil `skala` lalu ditaruh di tengah halaman seukuran `kertas`;
    halaman lain disalin apa adanya. Jumlah & urutan halaman tetap (nomor halaman cetak terputus
    tetap berlaku). Return False tanpa menulis apa pun kalau tidak ada halaman yang perlu
    diperkecil - mis. label Lazada lama (sebelum isFromLz) yang sudah 100x150 mm."""
    try:
        from pypdf import PdfWriter, Transformation
        from pypdf.generic import NameObject, RectangleObject
    except ImportError:
        raise CetakError("Modul pypdf belum terpasang (perlu untuk skala label Lazada) - jalankan "
                         ".venv\\Scripts\\python -m pip install -r requirements.txt") from None
    lebar_k, tinggi_k = kertas
    try:
        penulis = PdfWriter(clone_from=sumber)
        diubah = False
        for hal in penulis.pages:
            if hal.rotation % 360:
                hal.transfer_rotation_to_content()
            kotak = hal.cropbox
            lebar, tinggi = float(kotak.width), float(kotak.height)
            if lebar <= lebar_k + 1 and tinggi <= tinggi_k + 1:   # toleransi 1 pt pembulatan
                continue
            tx = (lebar_k - lebar * skala) / 2 - float(kotak.left) * skala
            ty = (tinggi_k - tinggi * skala) / 2 - float(kotak.bottom) * skala
            hal.add_transformation(Transformation().scale(skala, skala).translate(tx, ty))
            for kunci in ("/TrimBox", "/BleedBox", "/ArtBox"):
                hal.pop(NameObject(kunci), None)
            hal.mediabox = RectangleObject([0, 0, lebar_k, tinggi_k])
            hal.cropbox = RectangleObject([0, 0, lebar_k, tinggi_k])
            diubah = True
        if diubah:
            penulis.write(tujuan)
        return diubah
    except Exception as e:   # pypdf: PDF rusak/tidak terbaca dsb.
        raise CetakError(f"Gagal membuat salinan skala {sumber.name}: {e}") from e


@contextlib.contextmanager
def _file_kirim(file: Path):
    """(path yang dikirim ke SumatraPDF, opsi -print-settings tambahan). Label Lazada
    (POLA_LAZADA) -> salinan sementara berskala SKALA_LAZADA + "noscale" (supaya SumatraPDF
    tidak mengecilkannya lagi); salinan dihapus setelah cetak. File lain apa adanya."""
    if not POLA_LAZADA.match(file.name):
        yield file, []
        return
    with tempfile.TemporaryDirectory(prefix="cetak_skala_", ignore_cleanup_errors=True) as tmp:
        salinan = Path(tmp) / file.name
        if buat_salinan_skala(file, salinan):
            log.info("Skala %d%% (label Lazada -> kertas 100x150 mm): %s",
                     round(SKALA_LAZADA * 100), file.name)
            yield salinan, ["noscale"]
        else:
            yield file, []


def _jumlah_halaman(pdf: Path) -> int | None:
    """Jumlah halaman PDF; None kalau tidak terbaca (cetak tetap jalan sebagai 1 job utuh)."""
    try:
        from pypdf import PdfReader
        return len(PdfReader(pdf).pages)
    except Exception:
        return None


def _rentang_job(halaman: str | None, total: int) -> tuple[int, int]:
    """(awal, akhir) halaman yang dicetak dari `halaman` ("N", "N-M" atau None = semua)."""
    m = re.fullmatch(r"(\d+)(?:-(\d+))?", halaman or "")
    if not m:
        return 1, total
    awal = min(max(1, int(m.group(1))), total)
    akhir = min(max(awal, int(m.group(2) or awal)), total)
    return awal, akhir


def _potongan(awal: int, akhir: int, ukuran: int = POTONG_HALAMAN) -> list[tuple[int, int]]:
    """Bagi halaman awal..akhir menjadi potongan <= `ukuran` halaman."""
    return [(a, min(a + ukuran - 1, akhir)) for a in range(awal, akhir + 1, ukuran)]


def _kirim_satu_job(sumatra: Path, printer: str, kirim: Path, nama: str, file: Path,
                    pengaturan: str, pantau: bool) -> bool:
    """Kirim 1 print job ke SumatraPDF lalu pantau sampai selesai (lihat cetak())."""
    sebelum = _job_ids(printer) if pantau else set()
    try:
        r = subprocess.run(
            [str(sumatra), "-print-to", printer, "-silent", "-exit-when-done",
             *(["-print-settings", pengaturan] if pengaturan else []), str(kirim)],
            capture_output=True, text=True, timeout=TIMEOUT_SUMATRA_S)
    except subprocess.TimeoutExpired:
        _matikan_sumatra(sumatra, kirim)
        Peringatan(bunyi_maks_s=BUNYI_SEKALI_MAKS_S).nyalakan(
            f'CETAK TERHENTI: SumatraPDF tidak selesai dalam {TIMEOUT_SUMATRA_S} detik\n'
            f'File: {nama}\nPrinter: {printer}\n\n'
            'Cek printer (offline / antrean macet). Program mencoba ulang otomatis.')
        if pantau and (_job_ids(printer) - sebelum):
            # Sumatra sudah sempat mengirim ke spooler: jangan ulang (bisa tercetak dobel),
            # cukup pantau job-nya seperti biasa.
            return _tunggu_job_bersih(printer, next(iter(_job_ids(printer) - sebelum)),
                                      nama, file)
        raise CetakError(
            f"SumatraPDF tidak selesai dalam {TIMEOUT_SUMATRA_S} detik (printer offline/antrean "
            "macet/dialog menunggu?). Cek printer; naikkan batas lewat env SUMATRA_TIMEOUT_S "
            "kalau PC lambat.") from None
    if r.returncode != 0:
        raise CetakError(f"SumatraPDF gagal (kode {r.returncode}): "
                         f"{r.stderr.strip() or r.stdout.strip()}")
    if not pantau:
        return True
    baru = _job_ids(printer) - sebelum
    if not baru:
        return True   # keburu selesai sebelum sempat dicek -> anggap sukses
    return _tunggu_job_bersih(printer, next(iter(baru)), nama, file)


def _geser_catatan_sebagian(file: Path, geser: int, total: int) -> None:
    """Catatan terputus dari _pantau_job relatif terhadap 1 potongan -> jadikan relatif terhadap
    seluruh rentang cetak (geser = halaman rentang yang sudah tercetak sebelum potongan itu)."""
    with _kunci_catatan(FILE_SEBAGIAN):
        data = baca_sebagian()
        d = data.get(str(file.resolve()))
        if d:
            d["halaman_tercetak"] = min(total, geser + int(d["halaman_tercetak"]))
            d["total"] = total
            _simpan_sebagian(data)


def _kirim_dan_catat(sumatra: Path, printer: str, kirim: Path, file: Path, pengaturan: str, pantau: bool,
                     awal: int, akhir: int) -> bool:
    """_kirim_satu_job + catat resi halaman awal..akhir yang benar-benar keluar (semua kalau berhasil,
    sebanyak yang dilaporkan printer kalau terputus)."""
    _putus_terakhir.pop(str(file.resolve()), None)
    ok = _kirim_satu_job(sumatra, printer, kirim, file.name, file, pengaturan, pantau)
    keluar = akhir - awal + 1 if ok else _putus_terakhir.get(str(file.resolve()), 0)
    catat_resi(file, range(awal, awal + keluar), printer)
    return ok


def cetak(sumatra: Path, printer: str, file: Path, pantau: bool,
          halaman: str | None = None, lewati: set[int] | None = None) -> bool:
    """Kirim 1 file ke printer lewat SumatraPDF. True = berhasil, False = tidak selesai
    (dilewati manual user karena printer bermasalah berkelanjutan, lihat _tunggu_job_bersih,
    atau potongan gagal terus). Melempar CetakError kalau SumatraPDF sendiri gagal (mis. file
    rusak/printer tidak valid) - beda dengan "bermasalah di tengah jalan" yang ditangani
    _tunggu_job_bersih. Label Lazada dikirim sebagai salinan berskala 68% (lihat _file_kirim()).
    Dokumen > POTONG_HALAMAN halaman dikirim sebagai beberapa job berurutan (potongan),
    supaya satu job panjang tidak kena timeout/korup di spooler (insiden: cetak berhenti
    ~halaman 103); tiap potongan diulang sendiri sehingga potongan yang sudah tercetak
    tidak dicetak dobel. `lewati`: nomor halaman (mulai 1) yang tidak dicetak (resi sudah dicetak)."""
    with _file_kirim(file) as (kirim, opsi):
        total = _jumlah_halaman(kirim)
        awal, akhir = _rentang_job(halaman, total) if total else (1, 0)
        dibuang = {n for n in (lewati or ()) if awal <= n <= akhir}
        if dibuang and not total:
            raise CetakError(f"{file.name} tidak terbaca, halaman dobel tidak bisa dilewati")
        if not total or (not dibuang and akhir - awal + 1 <= POTONG_HALAMAN):
            pengaturan = ",".join(([halaman] if halaman else []) + opsi)
            return _kirim_dan_catat(sumatra, printer, kirim, file, pengaturan, pantau, awal, akhir)
        panjang = akhir - awal + 1
        if dibuang:
            log.info("%s: %d halaman dilewati (resi sudah dicetak)", file.name, len(dibuang))
        bagian = [p for d in _deret([n for n in range(awal, akhir + 1) if n not in dibuang])
                  for p in _potongan(*d)]
        for n, (a, b) in enumerate(bagian, 1):
            geser = a - awal   # halaman rentang yang sudah tercetak sebelum potongan ini
            log.info("%s: potongan %d/%d (halaman %d-%d dari %d)", file.name, n, len(bagian), a, b, total)
            pengaturan = ",".join([f"{a}-{b}"] + opsi)
            ok, error = False, None
            for percobaan in range(1 + PERCOBAAN_ULANG_CETAK):
                if percobaan:
                    log.warning("Mencoba ulang potongan %d/%d %s (percobaan %d/%d) ...", n, len(bagian),
                                file.name, percobaan + 1, 1 + PERCOBAAN_ULANG_CETAK)
                    time.sleep(JEDA_ULANG_CETAK_S)
                try:
                    ok, error = _kirim_dan_catat(sumatra, printer, kirim, file, pengaturan, pantau, a, b), None
                    break
                except CetakError as e:
                    error = e
                    log.error("GAGAL cetak potongan %d/%d %s: %s", n, len(bagian), file.name, e)
            if error is not None:
                catat_sebagian(file, printer, "", geser, panjang)   # job_id kosong: tak ada yang dibuang
                Peringatan(bunyi_maks_s=BUNYI_SEKALI_MAKS_S).nyalakan(
                    f'CETAK GAGAL: {file.name} (potongan {n}/{len(bagian)})\nPrinter: {printer}\n\n{error}')
                return False
            if not ok:   # dilewati: _pantau_job mencatat jumlah halaman relatif potongan
                _geser_catatan_sebagian(file, geser, panjang)
                return False
            time.sleep(JEDA_ANTAR_CETAK_S)
        return True


def cetak_semua(sumatra: Path, printer: str, file_pdf: list[Path], pantau: bool,
                lewati: dict[Path, dict[int, dict]] | None = None) -> tuple[list[Path], list[Path]]:
    """Cetak `file_pdf` berurut. Setiap hasil (berhasil/gagal) dicatat jelas ke log.
    `lewati` (hasil putuskan_dobel): halaman yang tidak dicetak; file yang SEMUA halamannya dilewati tidak
    dikirim dan tidak masuk berhasil/gagal. Return (berhasil, gagal) - urutan tetap dipertahankan."""
    berhasil, gagal = [], []
    for i, f in enumerate(file_pdf, 1):
        print(f"[{i}/{len(file_pdf)}] Mencetak {f.name} ...")
        dibuang = (lewati or {}).get(f, {})
        if dibuang and len(dibuang) >= (_jumlah_halaman(f) or 0):
            log.info("DILEWATI %s: semua %d resi sudah dicetak / ada di file lain", f.name, len(dibuang))
            if all(info["alasan"] == "tercetak" for info in dibuang.values()):
                catat_sudah_dicetak(f)   # tidak ada lagi yang perlu dicetak dari file ini
            continue
        mulai = time.monotonic()
        ok, error = None, None
        for percobaan in range(1 + PERCOBAAN_ULANG_CETAK):
            if percobaan:
                log.warning("Mencoba ulang %s (percobaan %d/%d) ...",
                            f.name, percobaan + 1, 1 + PERCOBAAN_ULANG_CETAK)
                time.sleep(JEDA_ULANG_CETAK_S)
            try:
                ok = cetak(sumatra, printer, f, pantau, lewati=set(dibuang)) if dibuang else cetak(
                    sumatra, printer, f, pantau)
                error = None
                break
            except CetakError as e:
                error = e
                log.error("GAGAL cetak %s: %s", f.name, e)
        if error is not None:
            Peringatan(bunyi_maks_s=BUNYI_SEKALI_MAKS_S).nyalakan(
                f'CETAK GAGAL: {f.name}\nPrinter: {printer}\n\n{error}')
            gagal.append(f)
            continue
        durasi = time.monotonic() - mulai
        if ok:
            log.info("OK cetak %s (%.1f detik) di %s", f.name, durasi, printer)
            catat_sudah_dicetak(f)
            hapus_sebagian(f)
            berhasil.append(f)
        else:
            log.warning("DILEWATI %s (printer bermasalah, dipilih lewati oleh user)", f.name)
            gagal.append(f)
        time.sleep(JEDA_ANTAR_CETAK_S)
    return berhasil, gagal


# ============================================================== 4b. cetak terputus (sebagian)
def baca_sebagian(file_catatan: Path | None = None) -> dict:
    """{path_pdf: {halaman_tercetak, total, printer, job_id, waktu}} file yang terputus."""
    import json
    try:
        return json.loads((file_catatan or FILE_SEBAGIAN).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _simpan_sebagian(data: dict, file_catatan: Path | None = None) -> None:
    util_umum.tulis_json_atomik(file_catatan or FILE_SEBAGIAN, data)


_putus_terakhir: dict[str, int] = {}   # halaman (relatif job) yang sempat keluar pada job terputus terakhir


def catat_sebagian(file: Path, printer: str, job_id: str, dicetak: int, total: int,
                   file_catatan: Path | None = None) -> None:
    # baca-ubah-tulis dikunci: beberapa printer mencetak bersamaan (proses terpisah) dan bisa
    # sama-sama terputus; tanpa kunci catatan salah satunya tertimpa.
    with _kunci_catatan(file_catatan or FILE_SEBAGIAN):
        data = baca_sebagian(file_catatan)
        data[str(file.resolve())] = {"halaman_tercetak": dicetak, "total": total, "printer": printer,
                                     "job_id": str(job_id), "waktu": f"{datetime.now():%Y-%m-%d %H:%M:%S}"}
        _simpan_sebagian(data, file_catatan)
    _putus_terakhir[str(file.resolve())] = dicetak
    log.warning("TERPUTUS %s: %d dari %d halaman tercetak - bisa dilanjutkan dari menu "
                '"Lanjutkan cetak yang terputus"', file.name, dicetak, total)


def hapus_sebagian(file: Path, file_catatan: Path | None = None) -> None:
    with _kunci_catatan(file_catatan or FILE_SEBAGIAN):
        data = baca_sebagian(file_catatan)
        if data.pop(str(file.resolve()), None) is not None:
            _simpan_sebagian(data, file_catatan)


def _buang_job_sisa(printer: str, job_id: str) -> None:
    """Hapus sisa job terputus dari antrian supaya tidak mencetak dobel saat dilanjutkan."""
    if not str(job_id).isdigit():
        return
    try:
        _ps(f"Remove-PrintJob -PrinterName '{_esc_ps(printer)}' -ID {job_id} -ErrorAction SilentlyContinue")
    except (OSError, subprocess.SubprocessError) as e:
        log.warning("Gagal membuang sisa job %s di antrian: %s", job_id, e)


def rentang_lanjut(mulai: int, total: int) -> str:
    return f"{mulai}-{total}" if mulai < total else str(total)


def lanjutkan_sebagian(sumatra: Path, printer: str, pantau: bool, interaktif: bool = True,
                       baca=input, tulis=print, mulai_dari: dict[str, int] | None = None,
                       dobel: str | None = None, titipan: dict | None = None) -> int:
    """Lanjutkan file yang terputus, hanya halaman yang belum tercetak (print-settings
    "N-total" di SumatraPDF). Default mulai = halaman tercetak + 1; user boleh menggantinya
    (mis. kalau halaman terakhir macet di printer). `mulai_dari` {path_pdf: halaman} (dari UI):
    HANYA file itu yang dilanjutkan, dari halaman yang ditentukan, tanpa tanya. Return jumlah
    file yang masih belum selesai."""
    data = baca_sebagian()
    antrean = []
    pilihan = {str(Path(k).resolve()): v for k, v in (mulai_dari or {}).items()}
    for p, d in data.items():
        if not Path(p).exists():
            hapus_sebagian(Path(p))
        elif mulai_dari is None or p in pilihan:
            antrean.append((Path(p), d))
    if not antrean:
        tulis("Tidak ada file terputus yang perlu dilanjutkan.")
        return 0
    tulis(f"\n{len(antrean)} file terputus:")
    for i, (f, d) in enumerate(antrean, 1):
        tulis(f"  {i}. {f.name} - {d['halaman_tercetak']} dari {d['total']} halaman tercetak "
              f"({d['waktu']}, printer {d['printer']})")
    if interaktif and baca("Lanjutkan semua dari halaman yang belum tercetak? (Y/N): ").strip().lower() != "y":
        return len(antrean)
    sisa = 0
    for f, d in antrean:
        total = int(d["total"])
        mulai = int(d["halaman_tercetak"]) + 1
        if pilihan:
            mulai = min(max(1, int(pilihan[str(f.resolve())])), total + 1)
        elif interaktif:
            teks = baca(f"{f.name}: mulai dari halaman [{mulai}] (Enter = {mulai}): ").strip()
            if teks.isdigit() and 1 <= int(teks) <= total:
                mulai = int(teks)
        if mulai > total:
            hapus_sebagian(f)
            catat_sudah_dicetak(f)
            continue
        temuan = putuskan_dobel([f], dobel, titipan, {f: (mulai, total)}, baca, tulis, printer)
        if temuan is None:
            sisa += 1
            continue
        dibuang = set(temuan.get(f, {}))
        _buang_job_sisa(d["printer"], d["job_id"])
        if dibuang >= set(range(mulai, total + 1)):
            log.info("DILEWATI %s: semua resi halaman %d-%d sudah dicetak", f.name, mulai, total)
            hapus_sebagian(f)
            catat_sudah_dicetak(f)
            continue
        halaman = rentang_lanjut(mulai, total)
        tulis(f"Melanjutkan {f.name} halaman {halaman} ...")
        try:
            ok = cetak(sumatra, printer, f, pantau, halaman, lewati=dibuang) if dibuang else cetak(
                sumatra, printer, f, pantau, halaman)
        except CetakError as e:
            log.error("GAGAL melanjutkan %s: %s", f.name, e)
            sisa += 1
            continue
        if ok:
            log.info("OK lanjut cetak %s (halaman %s)", f.name, halaman)
            hapus_sebagian(f)
            catat_sudah_dicetak(f)
        else:
            sisa += 1
            # catat_sebagian() menyimpan jumlah halaman relatif terhadap rentang job lanjutan
            # (job hanya berisi halaman mulai..total) -> geser ke nomor halaman asli dokumen.
            with _kunci_catatan(FILE_SEBAGIAN):
                data2 = baca_sebagian()
                baru = data2.get(str(f.resolve()))
                if baru:
                    baru["halaman_tercetak"] = min(total, mulai - 1 + int(baru["halaman_tercetak"]))
                    baru["total"] = total
                    _simpan_sebagian(data2)
        time.sleep(JEDA_ANTAR_CETAK_S)
    return sisa


# ============================================================== 4. daftar gagal (resume)
def simpan_daftar_gagal(gagal: list[Path]) -> Path:
    FOLDER_LOG.mkdir(exist_ok=True)
    # + PID: dua proses cetak bersamaan yang gagal di detik yang sama tidak saling menimpa
    tujuan = FOLDER_LOG / f"gagal_cetak_{datetime.now():%Y-%m-%d_%H%M%S}_p{os.getpid()}.txt"
    tujuan.write_text("\n".join(str(f.resolve()) for f in gagal) + "\n", encoding="utf-8")
    return tujuan


def baca_daftar_ulang(file_daftar: Path) -> list[Path]:
    if not file_daftar.is_file():
        raise CetakError(f"File daftar tidak ditemukan: {file_daftar}")
    hasil = []
    for baris in file_daftar.read_text(encoding="utf-8").splitlines():
        baris = baris.strip()
        if not baris:
            continue
        p = Path(baris)
        if not p.is_file():
            log.warning("Dilewati dari daftar ulang (file tidak ada lagi): %s", p)
            continue
        hasil.append(p)
    if not hasil:
        raise CetakError(f"Tidak ada file valid di daftar: {file_daftar}")
    return hasil


# ============================================================== menu & pilihan jenis
def _pilih_angka(baca, tulis, maks: int) -> int:
    """Minta angka 0..maks; salah ketik diulang; EOF (input habis) dianggap 0."""
    while True:
        try:
            teks = baca("Pilih (0-%d): " % maks).strip()
        except EOFError:
            return 0
        if teks.isdigit() and 0 <= int(teks) <= maks:
            return int(teks)
        tulis(f'Pilihan "{teks}" tidak dikenali, coba lagi.')


def menu_pilih_jenis(baca=input, tulis=print) -> list[str] | None:
    """Menu bertingkat (lihat MENU). Return daftar jenis berurutan yang dipilih, atau None kalau
    user memilih keluar. `baca`/`tulis`: dipakai tes (default input()/print())."""
    garis = "=" * 66
    while True:
        tulis(garis)
        tulis("  CETAK LABEL (BULK)")
        tulis(garis)
        for i, (judul, _) in enumerate(MENU, 1):
            tulis(f"  {i}. {judul}")
        tulis(f"  {len(MENU) + 1}. LANJUTKAN cetak yang terputus (dari halaman yang belum tercetak)")
        tulis("  0. Keluar")
        tulis(garis)
        pilih = _pilih_angka(baca, tulis, len(MENU) + 1)
        if pilih == 0:
            return None
        if pilih == len(MENU) + 1:
            return list(LANJUT_SEBAGIAN)
        judul, pilihan = MENU[pilih - 1]
        tulis("")
        tulis(f"--- {judul} ---")
        for i, (nama, jenis) in enumerate(pilihan, 1):
            tulis(f"  {i:>2}. {nama}")
            if len(jenis) > 1:
                tulis("      -> " + ", ".join(jenis))
        tulis("   0. Kembali")
        sub = _pilih_angka(baca, tulis, len(pilihan))
        if sub:
            return list(pilihan[sub - 1][1])


def tanya_cakupan_sesi(hari: int = HARI_SEMUA_SESI, baca=input, tulis=print) -> bool:
    """Setelah jenis dipilih dari menu: cetak dari sesi terbaru saja (False, default/Enter) atau
    dari SEMUA sesi `hari` hari terakhir (True) - untuk sesi malam yang menumpuk sampai pagi."""
    tulis("Cetak dari sesi mana?")
    tulis("  1. Sesi TERBARU saja")
    tulis(f"  2. SEMUA sesi {hari} hari terakhir yang belum tercetak (terlama -> terbaru)")
    while True:
        try:
            teks = baca("Pilih (1-2, Enter = 1): ").strip()
        except EOFError:
            return False
        if teks in ("", "1"):
            return False
        if teks == "2":
            return True
        tulis(f'Pilihan "{teks}" tidak dikenali, coba lagi.')


def parse_jenis(teks: str) -> list[str]:
    """Nilai --jenis: satu jenis atau daftar dipisah koma (urutan dipertahankan, duplikat dibuang)."""
    hasil = list(dict.fromkeys(j.strip() for j in teks.split(",") if j.strip()))
    salah = [j for j in hasil if j not in JENIS_LABEL]
    if not hasil or salah:
        raise argparse.ArgumentTypeError(
            f"jenis tidak dikenal: {', '.join(salah) or teks!r} (pilihan: "
            f"{', '.join(sorted(JENIS_LABEL))})")
    return hasil


def pilih_jenis(args, baca=input, tulis=print) -> list[str] | None:
    """Daftar jenis yang dicetak: dari --jenis, --paket, atau (tanpa keduanya) menu."""
    if args.jenis:
        return args.jenis
    if args.paket:
        return list(PAKET[args.paket][1])
    return menu_pilih_jenis(baca, tulis)

def pilih_file_spesifik(daftar: list[str], folder_label: Path | None = None) -> list[Path]:
    """Ubah daftar path pilihan user (`--file`/`--file-dari`) jadi list file PDF yang valid.
    Path boleh absolut atau relatif terhadap `folder_label` (mis.
    `2026-10-07/1/SPESIAL/PICK-000157494_SPESIAL_TRC1_....pdf`). Urutan sesuai pilihan, duplikat
    dibuang. Berbeda dengan baca_daftar_ulang(), file yang tidak ada = CetakError (user memilih
    file ini secara eksplisit, jangan diam-diam dilewati), dan file harus berada DI DALAM
    `folder_label` & berekstensi .pdf supaya program tidak bisa dipakai mencetak file sembarang."""
    folder_label = (folder_label or FOLDER_LABEL).resolve()
    hasil, terlihat = [], set()
    for teks in daftar:
        teks = teks.strip().strip('"')
        if not teks:
            continue
        p = Path(teks)
        p = (p if p.is_absolute() else folder_label / p).resolve()
        if folder_label not in p.parents:
            raise CetakError(f"File di luar folder label-pengiriman: {teks}")
        if p.suffix.lower() != ".pdf":
            raise CetakError(f"Bukan file PDF: {teks}")
        if not p.is_file():
            raise CetakError(f"File tidak ditemukan: {teks}")
        if p not in terlihat:
            terlihat.add(p)
            hasil.append(p)
    if not hasil:
        raise CetakError("Tidak ada file yang dipilih")
    return hasil


def baca_file_dari(file_daftar: Path) -> list[str]:
    """Baris-baris path dari `--file-dari` (satu path per baris, baris kosong diabaikan)."""
    if not file_daftar.is_file():
        raise CetakError(f"File daftar tidak ditemukan: {file_daftar}")
    return file_daftar.read_text(encoding="utf-8").splitlines()


# ============================================================== main
def main() -> int:
    ap = argparse.ArgumentParser(
        description="Cetak bulk label dari folder sesi label-pengiriman terbaru. Tanpa "
                    "--jenis/--paket tampil MENU pilihan jenis (cetak-label.bat).")
    grup = ap.add_mutually_exclusive_group()
    grup.add_argument("--jenis", type=parse_jenis, metavar="JENIS[,JENIS...]",
                      help="Jenis label yang dicetak bulk; boleh beberapa dipisah koma, dicetak "
                           "berurutan dalam satu sesi. Pilihan: " + ", ".join(sorted(JENIS_LABEL)))
    grup.add_argument("--paket", choices=sorted(PAKET),
                      help="Paket jenis yang dicetak berurutan dalam satu sesi (lihat PAKET)")
    ap.add_argument("--folder", type=Path,
                    help="Folder sesi label-pengiriman tertentu (default: paling baru)")
    ap.add_argument("--semua-sesi", action="store_true",
                    help="Cetak dari SEMUA folder sesi --hari hari terakhir (terlama -> terbaru), "
                         "bukan hanya yang terbaru; label yang sudah tercetak dilewati")
    ap.add_argument("--hari", type=int, default=HARI_SEMUA_SESI, metavar="N",
                    help="Untuk --semua-sesi: telusuri N hari terakhir termasuk hari ini "
                         f"(default {HARI_SEMUA_SESI})")
    ap.add_argument("--tanpa-konfirmasi", action="store_true",
                    help="Tanpa tanya Y/N sebelum mulai cetak (tetap tanya pilih printer; "
                         "tetap tanya juga kalau ada nomor PICK terlompat, lihat "
                         "cari_nomor_terlompat())")
    ap.add_argument("--cetak-ulang-semua", action="store_true",
                    help="Cetak juga label yang sudah tercatat tercetak (logs/sudah_dicetak.txt)")
    ap.add_argument("--ulang", type=Path,
                    help="Cetak ULANG hanya file dari daftar gagal sebelumnya "
                         "(logs/gagal_cetak_*.txt), lewati pencarian folder sesi")
    ap.add_argument("--file", action="append", metavar="PDF",
                    help="Cetak file PDF TERTENTU saja (path absolut, atau relatif terhadap "
                         "label-pengiriman); boleh diulang. Urutan cetak = urutan penulisan. "
                         "Yang sudah tercatat tercetak dilewati kecuali --cetak-ulang-semua")
    ap.add_argument("--file-dari", type=Path, metavar="DAFTAR.txt",
                    help="Seperti --file, tapi daftar path dibaca dari file teks (satu path per "
                         "baris) - dipakai kalau pilihan terlalu banyak untuk baris perintah")
    ap.add_argument("--printer", metavar="NAMA",
                    help="Nama printer persis seperti di Windows (lihat daftar saat pilih printer); "
                         "melewati tanya pilih printer. Dipakai UI desktop (server_ui.py)")
    ap.add_argument("--dobel", choices=["skip", "cetak"],
                    help="Jawaban untuk halaman yang resinya sudah dicetak: skip = lewati, cetak = cetak "
                         "ulang (tanpa opsi ini ditanya; tanpa konsol: lewati)")
    ap.add_argument("--dobel-dari", type=Path, metavar="TEMUAN.json",
                    help="Temuan resi dobel dari pemanggil (server UI, cetak banyak printer)")
    ap.add_argument("--lanjut-sebagian", action="store_true",
                    help="Lanjutkan file yang terputus di tengah cetak, hanya dari halaman yang "
                         "belum tercetak (logs/cetak_sebagian.json). Tidak bisa digabung opsi pilih file")
    ap.add_argument("--mulai-dari", action="append", metavar="PDF=HALAMAN",
                    help="Dengan --lanjut-sebagian: lanjutkan HANYA file ini mulai dari HALAMAN "
                         "itu (boleh diulang). Dipakai UI desktop")
    ap.add_argument("--abaikan-kunci", action="store_true",
                    help="ambil alih kunci serah-terima yang dipegang perangkat lain (hanya kalau "
                         "yakin perangkat itu sudah berhenti; lihat serah_terima.py)")
    args = ap.parse_args()
    per_file = bool(args.file or args.file_dari)
    if per_file and (args.jenis or args.paket or args.folder or args.semua_sesi or args.ulang):
        ap.error("--file/--file-dari tidak bisa digabung dengan --jenis, --paket, --folder, "
                 "--semua-sesi, atau --ulang")
    if args.mulai_dari and not args.lanjut_sebagian:
        ap.error("--mulai-dari hanya untuk --lanjut-sebagian")
    if args.lanjut_sebagian and (per_file or args.jenis or args.paket or args.folder
                                 or args.semua_sesi or args.ulang):
        ap.error("--lanjut-sebagian tidak bisa digabung dengan opsi pemilih file/jenis lain")
    if args.semua_sesi and (args.folder or args.ulang):
        ap.error("--semua-sesi tidak bisa digabung dengan --folder atau --ulang")
    if args.hari < 1:
        ap.error("--hari minimal 1")

    siapkan_log()
    serah_terima.atur_folder(FOLDER_LOG)
    galat, peringatan = serah_terima.ambil("cetak " + " ".join(sys.argv[1:])[:70],
                                           abaikan=args.abaikan_kunci)
    for p in peringatan:
        log.warning(p)
    if galat:
        log.error(galat)
        return 1
    try:
        return _cetak(args, per_file)
    finally:
        lepas_antre_resi()
        serah_terima.lepas()


def _baca_titipan(file: Path | None) -> dict:
    if not file:
        return {}
    import json
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise CetakError(f"Daftar resi dobel tidak terbaca: {e}") from None


def _lanjut_sebagian(args) -> int:
    if not baca_sebagian():
        print("Tidak ada file terputus yang perlu dilanjutkan.")
        return 0
    sumatra = cari_sumatra()
    if args.printer:
        printer = args.printer
    else:
        printer = pilih_printer(daftar_printer())
    mulai_dari = None
    if args.mulai_dari:
        mulai_dari = {}
        for item in args.mulai_dari:
            path, _, hal = item.rpartition("=")
            if not path or not hal.isdigit():
                raise CetakError(f"--mulai-dari harus berbentuk PDF=HALAMAN, bukan {item!r}")
            mulai_dari[path] = int(hal)
    sisa = lanjutkan_sebagian(sumatra, printer, dukungan_pemantauan_job(),
                              interaktif=not args.tanpa_konfirmasi and mulai_dari is None,
                              mulai_dari=mulai_dari, dobel=args.dobel,
                              titipan=_baca_titipan(args.dobel_dari))
    return 1 if sisa else 0


def _cetak(args, per_file: bool) -> int:
    try:
        if args.lanjut_sebagian:
            return _lanjut_sebagian(args)
        if args.ulang:
            file_pdf = baca_daftar_ulang(args.ulang)
            log.info("Cetak ULANG %d file dari daftar %s", len(file_pdf), args.ulang)
        elif per_file:
            pilihan = list(args.file or [])
            if args.file_dari:
                pilihan += baca_file_dari(args.file_dari)
            dipilih = pilih_file_spesifik(pilihan)
            sudah = set() if args.cetak_ulang_semua else sudah_atau_dikurasi()
            file_pdf, lewat = saring_belum_dicetak(dipilih, sudah)
            for f in lewat:
                log.info("Dilewati (sudah tercetak/dikurasi, pakai --cetak-ulang-semua untuk mencetak "
                         "ulang): %s", f.name)
            if not file_pdf:
                log.info("Semua %d file pilihan sudah tercetak.", len(dipilih))
                return 0
            log.info("Cetak %d file pilihan (urutan sesuai pilihan):", len(file_pdf))
            for f in file_pdf:
                log.info("  %s", f.name)
        else:
            jenis_list = pilih_jenis(args)
            if jenis_list is None:
                log.info("Keluar dari menu, tidak ada yang dicetak.")
                return 0
            if jenis_list == LANJUT_SEBAGIAN:
                return _lanjut_sebagian(args)
            nama_jenis = ", ".join(j.upper() for j in jenis_list)
            semua_sesi = args.semua_sesi
            if not semua_sesi and not args.folder and not (args.jenis or args.paket):
                semua_sesi = tanya_cakupan_sesi(args.hari)   # dari menu -> tanya sesi terbaru/semua
            if semua_sesi:
                folders = daftar_folder_sesi(FOLDER_LABEL, args.hari)
                if not folders:
                    raise CetakError(f"Tidak ada folder sesi (YYYY-MM-DD/N) dalam {args.hari} "
                                     f"hari terakhir di {FOLDER_LABEL}")
                log.info("Semua sesi %d hari terakhir (%d folder, terlama -> terbaru): %s",
                         args.hari, len(folders), ", ".join(f"{f.parent.name}/{f.name}" for f in folders))
            else:
                folders = [args.folder or folder_sesi_terbaru()]
                log.info("Folder sesi: %s", folders[0])
            log.info("Jenis dicetak (berurutan): %s", nama_jenis)
            sudah = set() if args.cetak_ulang_semua else sudah_atau_dikurasi()
            if not args.cetak_ulang_semua and kurasi_satuan.baca():
                log.info("%d file satuan asal sudah dikurasi (isinya di SPESIAL-SATUAN/SISA-SATUAN) - "
                         "dianggap sudah tercetak", len(kurasi_satuan.baca()))
            file_pdf, laporan, per_folder = [], [], []
            for folder in folders:
                file_folder, lap_folder = kumpulkan_label(folder, jenis_list,
                                                          args.cetak_ulang_semua, sudah)
                for lap in lap_folder:
                    log.info("%s%s: ditemukan %d, sudah tercetak %d, akan dicetak %d",
                             f"[{folder.parent.name}/{folder.name}] " if semua_sesi else "",
                             lap["jenis"].upper(), lap["ditemukan"], lap["sudah_tercetak"],
                             lap["akan_dicetak"])
                file_pdf += file_folder
                laporan += lap_folder
                if file_folder:
                    per_folder.append(folder)
            if not file_pdf:
                tempat = "di sesi-sesi ini" if semua_sesi else "di folder ini"
                if sum(lap["ditemukan"] for lap in laporan) == 0:
                    log.info("Tidak ada label %s %s.", nama_jenis, tempat)
                else:
                    log.info("Semua label %s %s sudah tercetak (pakai "
                             "--cetak-ulang-semua untuk mencetak ulang).", nama_jenis, tempat)
                return 0
            log.info("Ditemukan %d label (urut cetak):", len(file_pdf))
            for f in file_pdf:
                log.info("  %s", f.name)

            for folder in per_folder:
                terlompat = nomor_terlompat_semua(folder, jenis_list)
                if not terlompat:
                    continue
                nama_sesi = f"{folder.parent.name}/{folder.name}"
                log.warning("Nomor PICK TERLOMPAT di folder sesi %s (%d nomor): %s",
                            nama_sesi, len(terlompat), ", ".join(str(n) for n in terlompat))
                print()
                print(f"!!! PERINGATAN: ada {len(terlompat)} nomor PICK yang terlompat/hilang "
                      f"di antara label folder sesi {nama_sesi} "
                      "(nomor yang ada di jenis/kurir lain sudah tidak dihitung):")
                print("    " + ", ".join(str(n) for n in terlompat))
                print("    Kemungkinan ada label yang belum masuk folder ini (mis. masih dibuat, "
                      "gagal, atau beda folder sesi) - cek dulu sebelum lanjut.")
                lanjut = input("Tetap lanjut cetak yang ADA sekarang? (Y/N): ").strip().lower()
                if lanjut != "y":
                    log.info("Dibatalkan oleh user (nomor PICK terlompat).")
                    return 0

        sumatra = cari_sumatra()
        if args.printer:
            tersedia = daftar_printer()
            if args.printer not in tersedia:
                raise CetakError(f'Printer "{args.printer}" tidak ditemukan. Yang ada: '
                                 + ", ".join(tersedia))
            printer = args.printer
        else:
            printer = pilih_printer(daftar_printer())
        log.info("Printer dipilih: %s", printer)

        pantau = dukungan_pemantauan_job()
        if not pantau:
            log.warning("Get-PrintJob tidak tersedia di komputer ini - deteksi otomatis "
                       "kertas habis/printer bermasalah DIMATIKAN untuk sesi ini.")

        lewati = putuskan_dobel(file_pdf, args.dobel, _baca_titipan(args.dobel_dari), printer=printer)
        if lewati is None:
            return 0

        if not args.tanpa_konfirmasi:
            yakin = input(f'Cetak {len(file_pdf)} label ke "{printer}"? (Y/N): ').strip().lower()
            if yakin != "y":
                log.info("Dibatalkan oleh user.")
                return 0

        berhasil, gagal = cetak_semua(sumatra, printer, file_pdf, pantau, lewati)
        log.info("Selesai: %d berhasil, %d gagal dari %d total.",
                 len(berhasil), len(gagal), len(file_pdf))

        if not gagal:
            print(f"\nSelesai, {len(berhasil)} label berhasil dicetak.")
            return 0

        file_daftar_gagal = simpan_daftar_gagal(gagal)
        print(f"\n=== {len(gagal)} FILE GAGAL/DILEWATI SAAT CETAK ===")
        terputus = baca_sebagian()
        for f in gagal:
            d = terputus.get(str(f.resolve()))
            print(f"  {f.name}" + (f"  [TERPUTUS: {d['halaman_tercetak']}/{d['total']} halaman "
                                   "tercetak - lanjutkan lewat menu LANJUTKAN]" if d else ""))
        print(f"Daftar disimpan di: {file_daftar_gagal}")
        print("Rekomendasi: cetak ULANG hanya file yang gagal ini lewat:")
        print(f'  bat\\cetak-label.bat --ulang "{file_daftar_gagal}"')

        if args.tanpa_konfirmasi:
            return 1
        ulang_sekarang = input("Cetak ulang SEKARANG juga? (Y/N): ").strip().lower()
        if ulang_sekarang != "y":
            return 1

        sisa = gagal
        while sisa:
            log.info("Mencoba ulang %d file yang gagal ...", len(sisa))
            # halaman yang sempat keluar dari file terputus sudah tercatat: diperiksa lagi sebelum diulang
            lewati = putuskan_dobel(sisa, args.dobel, printer=printer)
            if lewati is None:
                return 1
            berhasil_ulang, sisa = cetak_semua(sumatra, printer, sisa, pantau, lewati)
            if not sisa:
                break
            file_daftar_gagal = simpan_daftar_gagal(sisa)
            print(f"\nMasih ada {len(sisa)} gagal, daftar disimpan di: {file_daftar_gagal}")
            lagi = input("Coba ulang lagi sekarang? (Y/N): ").strip().lower()
            if lagi != "y":
                print("Rekomendasi: jalankan ulang berikut setelah masalah diperbaiki:")
                print(f'  bat\\cetak-label.bat --ulang "{file_daftar_gagal}"')
                return 1
        log.info("Semua file berhasil dicetak setelah diulang.")
        print("\nSemua file berhasil dicetak setelah diulang.")
        return 0
    except CetakError as e:
        log.error("ERROR: %s", e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
