"""Otomatisasi: download Laporan Siap Proses (Jubelio) -> PDF daftar SKU spesial.

Pemakaian:
    python src/main.py                      # download dari Jubelio lalu buat PDF J&T & PDF SPX
    python src/main.py --excel file.xlsx    # lewati download, proses file yang ada
    python src/main.py --excel file.xlsx --tanpa-cek-nilai   # tanpa akses API sama sekali

Proses sampai label pengiriman (proses_label.py):
    python src/main.py --label --kurir jnt                  # MODE UJI: hanya tampilkan rencana
    python src/main.py --label --kurir jnt --sku T01-BSBI-5     # mode uji untuk 1 SKU saja
    python src/main.py --label --kurir jnt --jalankan           # sungguhan semua SKU spesial J&T
    python src/main.py --label --kurir spx --sku T01-BSBI-5 --jalankan
    python src/main.py --label --kurir spx --tanpa-reguler --jalankan   # spesial saja, tanpa reguler
    python src/main.py --lanjut PICK-000154839 --jalankan   # lanjutkan picklist yang terhenti
    python src/main.py --lanjut PICK-000157269 --nama KOMBINASI-REGULER-BLOK-B \
        --subfolder KOMBINASI --sesi 2026-10-06/11 --jalankan
        # nama file/subfolder/folder sesi sama dengan alur asalnya - perintah lengkap ini
        # sudah tercantum di Catatan TERHENTI (riwayat & blok PERHATIAN), tinggal disalin

Dengan "--label --jalankan", PDF BARU dibuat setelah proses selesai, dari jumlah pesanan
yang benar-benar berhasil dipicklist per SKU (bukan daftar kandidat awal).

Picklist sampel (proses_label.py): pesanan channel TikTok Shop ("Shop | Tokopedia") nilainya
0/kosong (kreator/sampel) - TIDAK bagian dari alur "--label --jalankan", dijalankan PALING
PERTAMA di tiap TIPE proses-harian.bat (sebelum urgent). Berdiri sendiri lewat --sampel:
    python src/main.py --sampel                          # MODE UJI: hanya tampilkan rencana
    python src/main.py --sampel --jalankan

Picklist urgent (proses_label.py): TIDAK bagian dari alur "--label --jalankan" (`--label`
hanya untuk kurir J&T/SPX). 3 skenario: channel Lazada (1 picklist gabungan), dan
kurir GTL/SiCepat (lintas channel - baik dari Tokopedia asli maupun "Shop | Tokopedia"/TikTok,
urgent-nya ditentukan kurir bukan channel), dipecah per BLOK rak gudang (A/B/C/D/LAINNYA) sama
pola dengan bagian kombinasi picklist sisa reguler; terakhir kurir JNE/LEX (1 picklist gabungan
lintas channel, tanpa jam tunda). Berdiri sendiri lewat --urgent (sampai
label PDF juga), boleh dibatasi 1 skenario saja lewat --channel:
    python src/main.py --urgent                          # MODE UJI: hanya tampilkan rencana
    python src/main.py --urgent --channel lazada --jalankan
    python src/main.py --urgent --channel gtl-sicepat --jalankan
    python src/main.py --urgent --channel jne-lex --jalankan
    python src/main.py --urgent --channel spx-instant --jalankan   # SPX Instant: cetak label saja, tanpa resi

J&T dan SPX SELALU DIPISAH: --label dan --reguler WAJIB --kurir (jnt atau spx; mode event lihat
di bawah). SKU spesial dihitung PER KURIR, jadi hasilnya SPESIAL/SATUAN/KOMBINASI J&T dan
SPESIAL/SATUAN/KOMBINASI SPX (subfolder JNT_* dan SPX_*):
    python src/main.py --label --kurir jnt --tanpa-reguler --jalankan
    python src/main.py --label --kurir spx --tanpa-reguler --jalankan

Picklist sisa reguler (proses_label.py): pesanan channel TikTok Shop ("Shop | Tokopedia" &
"TOKOPEDIA" TP-...) & Shopee, kurir J&T/SPX, yang BUKAN bagian SKU spesial hari itu - dipecah 2: (1) 1 SKU 1 qty
yang tidak spesial, (2) kombinasi/multi-baris. Lewat "--label --jalankan" dijalankan otomatis
SETELAH proses SKU spesial (perlu tahu SKU mana yang sudah spesial) - DILEWATI kalau dipakai
bersama --sku (proses cuma sebagian SKU, daftar SKU spesial belum lengkap utk pengecualian).
Bisa juga berdiri sendiri lewat --reguler, boleh dibatasi 1 bagian saja lewat --bagian:
    python src/main.py --reguler --kurir jnt               # MODE UJI: hanya tampilkan rencana
    python src/main.py --reguler --bagian 1qty --kurir jnt --jalankan
    python src/main.py --reguler --bagian kombinasi --kurir spx --jalankan

Mode EVENT (hari 10.10/11.11/12.12 dst, lihat docs/jadwal-proses.md; proses-event.bat): J&T,
SPX Hemat, dan SPX Standard dipisah SEPANJANG HARI. Berdiri sendiri dari alur harian. J&T dan SPX Hemat: spesial, satuan, kombinasi
(penentuan SKU spesial dihitung per kurir) lewat --event + --kurir jnt|jnt-ndd|spx-hemat
(jnt = J&T Standard+Hemat TANPA NEXT-DAY DELIVERY; jnt-ndd = hanya J&T NEXT-DAY DELIVERY);
SPX Standard: hanya dipecah per blok (A/B/C/D/LAINNYA) lewat --spx-standard. Versi Shopee Pagi
(jam pesan s.d. 12:00, folder hasil TERPISAH): --kurir spx-hemat-pagi dan --spx-standard --pagi:
    python src/main.py --label --event --kurir jnt --tanpa-reguler --jalankan
    python src/main.py --label --event --kurir jnt-ndd --tanpa-reguler --jalankan
    python src/main.py --reguler --event --kurir spx-hemat --bagian 1qty --jalankan
    python src/main.py --label --event --kurir spx-hemat-pagi --tanpa-reguler --jalankan
    python src/main.py --spx-standard --jalankan
    python src/main.py --spx-standard --pagi --jalankan

Picklist Shopee Pagi (proses_label.py): dijalankan MANUAL 1x sehari (mis. jam 13:00), BUKAN
bagian alur otomatis --label --jalankan. Semua pesanan channel Shopee yang jam pesannya (WIB)
maksimal jam 12 siang hari ini, dipecah per BLOK rak gudang (A/B/C/D/LAINNYA) - sama pola
dengan bagian kombinasi picklist sisa reguler/urgent GTL-SiCepat:
    python src/main.py --shopee-pagi                      # MODE UJI: hanya tampilkan rencana
    python src/main.py --shopee-pagi --jalankan

Picklist J&T Resi Siang (proses_label.py): dijalankan MANUAL 1x sehari (mis. jam 15:00), BUKAN
bagian alur otomatis --label --jalankan. Semua pesanan channel TikTok Shop, kurir J&T, yang
jam pesannya (WIB) maksimal jam 15 siang hari ini, dipecah per BLOK rak gudang (A/B/C/D/
LAINNYA, sama pola dengan Shopee Pagi di atas) - aturan bisnis J&T: wajib keluar TikTok Shop
paling lambat jam 15.00, lihat docs/jadwal-proses.md:
    python src/main.py --jnt-siang                        # MODE UJI: hanya tampilkan rencana
    python src/main.py --jnt-siang --jalankan

Recheck stok (jubelio.py): cek ulang stok SEMUA pesanan yang berstatus stok kosong (tombol
"Recheck Stok" di web) - pesanan yang stoknya sudah tersedia lagi otomatis kembali ke proses
normal. Dijalankan PALING PERTAMA di tiap TIPE proses-harian.bat (sebelum picklist sampel),
supaya pesanan yang pulih ikut terhitung di langkah-langkah berikutnya:
    python src/main.py --recheck-stok                    # MODE UJI: hanya tampilkan daftar
    python src/main.py --recheck-stok --jalankan

Rekap PICKLIST.xlsx (rekap_master_excel.py): otomatis, tiap picklist langsung ditulis ke
PICKLIST.xlsx di folder sesi label (dari data/template/picklist-form-kosong.xlsx) - tidak ada langkah
atau flag terpisah.

Upload faktur ke IRESIS (iresis.py; dulu manual setelah proses pesanan selesai):
    python src/main.py --upload-iresis                   # MODE UJI: hanya unduh faktur
    python src/main.py --upload-iresis --jalankan [--hari 2] [--hari-pesanan 4]
    python src/main.py --upload-iresis --jalankan --dari 2026-10-01 [--sampai 2026-10-31]   # rentang tetap
(mengunggah 2 file berurutan: faktur N hari, lalu pesanan N hari)
"""
import argparse
import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path

import coba_ulang
import nama_sesi
import jaringan
import metrik
import peringatan_gagal
import peringatan_picklist
import peringatan_resi
import peringatan_sisa
import rekap_master_excel
import resi_dilepas
import serah_terima
import snapshot_siap_proses
import sumber_daya
import transfer_stok
import util_umum
import wajib_cek
from proses_label import durasi
from sku_spesial import (TINGKAT_LORONG, baca_excel, blok_per_pesanan, buat_pdf, hitung_sku_spesial,
                         resi_kandidat, sku_tanpa_rak, tingkat_pecah_satuan)

ROOT = Path(__file__).resolve().parent.parent   # root project, bukan folder src/ ini
FOLDER_DATA = ROOT / "data"       # laporan hasil unduh & riwayat picklist (tidak dikomit); template/ & prototype-desktop/ di dalamnya dikomit
FOLDER_EXCEL = FOLDER_DATA / "laporan-siap-proses"
FOLDER_FAKTUR = FOLDER_DATA / "laporan-faktur"
FOLDER_PDF = FOLDER_DATA / "laporan-sku-spesial"
FOLDER_LOG = ROOT / "logs"
FOLDER_LABEL = ROOT / "label-pengiriman"
FILE_RIWAYAT = FOLDER_DATA / "riwayat_picklist.xlsx"
HARI_CEK_TANPA_RESI = 7      # peringatan "tanpa resi" sejauh ini ikut menahan picklist dari jalur salin pemulihan
MASA_SIMPAN_LAPORAN_HARI = 3   # laporan unduhan lebih tua dari ini dihapus otomatis (hari ini + 2 hari sebelumnya disimpan)

# Folder sesi aktif di dalam FOLDER_LABEL, mis. "label-pengiriman/2026-09-30/4" (folder
# tanggal berisi subfolder bernomor per sesi). Diisi sekali oleh main() lewat
# folder_label_sesi(). Semua langkah dalam satu TIPE (menu_konsol.py / jalankan_harian.py)
# memakai folder sesi yang sama lewat environment variable LABEL_SESI_DIR.
FOLDER_LABEL_SESI = FOLDER_LABEL


def sesi_label_baru(buat: bool = True) -> str:
    """Cari nomor sesi terbesar untuk tanggal hari ini di FOLDER_LABEL/<tanggal>, lalu buat
    folder sesi berikutnya (mis. sudah ada 2026-09-30/1..2026-09-30/3 -> buat 2026-09-30/4).
    `buat` False (mode uji): hanya mengembalikan namanya, tidak membuat folder apa pun."""
    tanggal = datetime.now().strftime("%Y-%m-%d")
    folder_tanggal = FOLDER_LABEL / tanggal
    urutan_terbesar = 0
    for item in folder_tanggal.iterdir() if folder_tanggal.is_dir() else []:
        if item.is_dir() and (nomor := nama_sesi.nomor_sesi(item.name)) is not None:
            urutan_terbesar = max(urutan_terbesar, nomor)
    nama = f"{tanggal}/{urutan_terbesar + 1}"
    if buat:
        (FOLDER_LABEL / nama).mkdir(parents=True, exist_ok=True)
    return nama


def _sesi_valid(teks: str) -> str:
    """Validasi --sesi: harus pola folder sesi `YYYY-MM-DD/N` (lihat sesi_label_baru())."""
    teks = teks.replace("\\", "/").strip("/")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}/\d+(-PEMULIHAN)?", teks):
        raise argparse.ArgumentTypeError(f"format sesi harus YYYY-MM-DD/N, bukan {teks!r}")
    return teks


def _tanggal_valid(teks: str):
    """Validasi --dari/--sampai: tanggal `YYYY-MM-DD`."""
    try:
        return datetime.strptime(teks.strip(), "%Y-%m-%d").date()
    except ValueError:
        raise argparse.ArgumentTypeError(f"format tanggal harus YYYY-MM-DD, bukan {teks!r}") from None


def rentang_laporan_iresis(args, hari_ini) -> tuple:
    """(dari_faktur, dari_pesanan, sampai) laporan --upload-iresis. Dengan --dari: kedua laporan
    memakai `--dari`..`--sampai` (bawaan hari ini); tanpa itu: N hari terakhir (--hari/--hari-pesanan).
    Melempar ValueError kalau rentang tidak masuk akal."""
    dari, sampai = getattr(args, "dari", None), getattr(args, "sampai", None)
    if sampai and not dari:
        raise ValueError("--sampai harus disertai --dari")
    if dari:
        sampai = sampai or hari_ini
        if dari > sampai:
            raise ValueError(f"--dari ({dari}) lebih besar dari --sampai ({sampai})")
        if sampai > hari_ini:
            raise ValueError(f"--sampai ({sampai}) di masa depan")
        return dari, dari, sampai
    hari_pesanan = getattr(args, "hari_pesanan", 4)
    return (hari_ini - timedelta(days=max(args.hari, 1) - 1),
            hari_ini - timedelta(days=max(hari_pesanan, 1) - 1), hari_ini)


def folder_label_sesi(buat: bool = True) -> Path:
    """Folder sesi label aktif: pakai LABEL_SESI_DIR dari environment kalau ada (diset
    menu_konsol.py / jalankan_harian.py), kalau tidak buat sesi baru (mis. main.py dipanggil
    langsung). `buat` False (mode uji): folder tidak dibuat."""
    nama = os.environ.get("LABEL_SESI_DIR") or sesi_label_baru(buat)
    folder = FOLDER_LABEL / nama
    if buat:
        folder.mkdir(parents=True, exist_ok=True)
    return folder


def cetak_bermasalah(hasil: list[dict],
                     judul: str = "PERHATIAN: PICKLIST TERHENTI/GAGAL") -> list[dict]:
    """Cetak blok peringatan mencolok untuk baris hasil proses yang Catatan-nya diawali
    GAGAL/TERHENTI (mis. error koneksi saat unduh label, lihat proses_label.lanjutkan_picklist())
    - supaya tidak tenggelam di log yang panjang, sejajar dengan
    peringatan_picklist.cetak()/peringatan_resi.cetak(). Juga dicatat lewat peringatan_gagal
    (lintas proses python, dibaca ulang di rekap_waktu.py) supaya tidak hilang dari rekap akhir
    TIPE proses-harian.bat kalau langkah ini bukan langkah terakhir (lihat insiden 2026-10-06:
    picklist urgent bermasalah tidak muncul di rekap karena ketenggelam langkah berikutnya).
    Mengembalikan baris yang bermasalah (dipakai caller untuk exit code)."""
    bermasalah = [h for h in hasil if str(h.get("Catatan", "")).startswith(("GAGAL", "TERHENTI"))]
    if not bermasalah:
        return bermasalah
    print()
    print("!" * 60)
    print(f"  {judul}")
    print("!" * 60)
    for h in bermasalah:
        pesan = f"{h.get('No Picklist') or h.get('SKU', '-')}: {h.get('Catatan', '')}"
        print(f"  - {pesan}")
        peringatan_gagal.catat(pesan)
    print("!" * 60)
    return bermasalah


def dalam_jam_menu(menu: str) -> bool:
    """Cek apakah jam sekarang ada dalam jendela jam menu proses-harian.bat. Jendela di sini
    cuma SANITY CHECK (soft warning via konfirmasi Y/N, bukan blokir) - tim tetap yang
    menentukan urutan kerja sebenarnya. 4 tipe (lihat docs/jadwal-proses.md untuk urutan
    langkah & alasan bisnis tiap tipe):
      "1"=TIPE 1, gabung J&T+SPX (07.00-12.00 pagi, DAN 16.00-17.00 sore setelah TIPE 4
          selesai; malam/dini hari 17.00-07.00 pakai proses-malam.bat, bukan menu ini)
      "2"=TIPE 2, dipisah + SPX Resi Pagi, dipicu TEPAT jam 13.00 (12.00-13.00 sengaja
          dikosongkan dari jendela menu mana pun = jam istirahat, bukan celah)
      "3"=TIPE 3, dipisah tanpa SPX Resi Pagi (13.00-15.00, setelah TIPE 2 & sebelum TIPE 4)
      "4"=TIPE 4, gabung lagi + J&T Resi Siang, dipicu TEPAT jam 15.00 (15.00-16.00)
    Jendela menu 2/3 (13.00-13.59 vs 13.00-14.59) SENGAJA tumpang tindih - di rentang itu
    dua tipe sama-sama valid dipilih tim, tergantung mana yang sudah/belum dijalankan hari
    itu. TIPE 1 (menu "1") punya 2 jendela (pagi & sore), dicek dengan membandingkan
    jam-dalam-sehari saja (berulang tiap hari, tidak peduli tanggal)."""
    sekarang = datetime.now().hour * 60 + datetime.now().minute
    jendela = {
        "1": [(7 * 60, 12 * 60 - 1), (16 * 60, 17 * 60 - 1)],
        "2": [(13 * 60, 13 * 60 + 59)],
        "3": [(13 * 60, 14 * 60 + 59)],
        "4": [(15 * 60, 15 * 60 + 59)],
        # proses-event.bat pilihan 2 (Shopee Pagi, picklist jam pesan s.d. 12.00): baru masuk
        # akal SETELAH jam 12.00 (semua pesanan s.d. 12.00 sudah masuk), kapan pun sesudahnya
        # sampai sore. Pilihan 1 (sesi biasa) tidak punya jendela - boleh kapan saja.
        "E2": [(12 * 60, 15 * 60 + 59)],
    }
    return any(awal <= sekarang <= akhir for awal, akhir in jendela[menu])


def jam_malam(sekarang: datetime | None = None) -> bool:
    """True kalau jam sekarang 16.00-06.59, yaitu jendela malam TIPE 1 (lihat dalam_jam_menu).
    Di jendela ini langkah urgent Lazada & GTL-SiCepat dilewati (`--urgent --lewati-malam`)."""
    jam = (sekarang or datetime.now()).hour
    return jam >= 16 or jam < 7


TEKS_NON_WAJIB = "NON WAJIB KELUAR"


def menu_mulai_setelah_16(mulai: datetime) -> bool:
    """True kalau menu dimulai 16.01 atau lebih (16.00 pas masih wajib keluar). Dihitung dari
    waktu MENU dimulai (bukan waktu tiap picklist), supaya satu TIPE tidak berisi sebagian
    picklist bertulisan dan sebagian tidak walau langkah terakhirnya selesai lewat 17.00."""
    return mulai.hour * 60 + mulai.minute > 16 * 60


def waktu_menu_mulai() -> datetime:
    """Waktu menu mulai dari env WAKTU_MENU_MULAI (epoch detik; diisi sekali per menu oleh
    proses-harian.bat / jalankan_harian.py); kosong atau tidak valid = sekarang."""
    try:
        return datetime.fromtimestamp(float(os.environ["WAKTU_MENU_MULAI"]))
    except (KeyError, ValueError, OverflowError, OSError):
        return datetime.now()


def atur_catatan_non_wajib(args) -> bool:
    """Aktifkan tulisan NON WAJIB KELUAR di kolom U PICKLIST.xlsx untuk proses ini kalau
    --non-wajib, atau --non-wajib-sore dan menunya dimulai setelah 16.00."""
    aktif = bool(args.non_wajib or (args.non_wajib_sore and menu_mulai_setelah_16(waktu_menu_mulai())))
    rekap_master_excel.atur_catatan_proses(TEKS_NON_WAJIB if aktif else "")
    return aktif


def jam_tanpa_iresis(sekarang: datetime | None = None) -> bool:
    """True kalau jam sekarang 20.00-04.59: semua yang terkait IRESIS (unduh faktur/pesanan
    & upload) dilewati di jendela ini. Bisa dipaksa manual lewat `--upload-iresis --paksa`."""
    jam = (sekarang or datetime.now()).hour
    return jam >= 20 or jam < 5


def muat_env(path: Path) -> None:
    """Baca file .env sederhana (KUNCI=nilai) ke environment."""
    if not path.exists():
        return
    for baris in path.read_text(encoding="utf-8").splitlines():
        baris = baris.strip()
        if not baris or baris.startswith("#") or "=" not in baris:
            continue
        kunci, nilai = baris.split("=", 1)
        os.environ.setdefault(kunci.strip(), nilai.strip().strip('"').strip("'"))


def siapkan_log() -> logging.Logger:
    util_umum.atur_log(FOLDER_LOG, "run", "%Y-%m-%d %H:%M")
    return logging.getLogger("sku-spesial")


def bersihkan_laporan_lama(log: logging.Logger, sekarang: datetime | None = None,
                           folder: tuple[Path, ...] | None = None) -> int:
    """Hapus file unduhan laporan (Excel siap proses, faktur, PDF SKU spesial) yang waktu ubahnya
    sebelum 00:00 (MASA_SIMPAN_LAPORAN_HARI - 1) hari lalu. Hanya file langsung di folder laporan
    itu (tanpa subfolder); folder sesi label & riwayat tidak disentuh. Kegagalan hapus (file dibuka
    di Excel, dll) hanya jadi warning. Mengembalikan jumlah file yang terhapus."""
    sekarang = sekarang or datetime.now()
    batas = (sekarang.replace(hour=0, minute=0, second=0, microsecond=0)
             - timedelta(days=MASA_SIMPAN_LAPORAN_HARI - 1)).timestamp()
    terhapus = 0
    for f in folder or (FOLDER_EXCEL, FOLDER_FAKTUR, FOLDER_PDF):
        if not f.is_dir():
            continue
        for berkas in f.iterdir():
            try:
                if berkas.is_file() and berkas.stat().st_mtime < batas:
                    berkas.unlink()
                    terhapus += 1
            except OSError as e:
                log.warning("Laporan lama %s tidak bisa dihapus: %s", berkas.name, e)
    if terhapus:
        log.info("Membersihkan %d file laporan lama (disimpan %d hari terakhir)", terhapus,
                 MASA_SIMPAN_LAPORAN_HARI)
    return terhapus


def login(log: logging.Logger) -> str:
    import jubelio

    email = os.environ.get("JUBELIO_EMAIL")
    password = os.environ.get("JUBELIO_PASSWORD")
    if not email or not password:
        raise SystemExit("JUBELIO_EMAIL / JUBELIO_PASSWORD belum diisi di file .env")
    log.info("Login ke Jubelio sebagai %s", email)
    import proses_label
    proses_label.Klien.login_ulang = staticmethod(lambda: jubelio.login(email, password))
    with metrik.ukur("awal", "login"):
        return jubelio.login(email, password)


def cek_pesanan_tak_tersentuh(log: logging.Logger) -> None:
    """Peringatkan pesanan Siap Proses dari hari sebelumnya yang belum masuk picklist mana pun
    (lihat peringatan_sisa.py). Read-only; kegagalan apa pun hanya dicatat sebagai warning."""
    import proses_label

    try:
        peringatan_sisa.periksa(proses_label.Klien(login(log)))
    except (Exception, SystemExit) as e:   # noqa: BLE001 - penjaga tidak boleh menggagalkan TIPE
        log.warning("Cek pesanan tak tersentuh dilewati (gagal): %s", e)


def download(log: logging.Logger, token: str) -> Path:
    import jubelio

    log.info("Meminta URL Laporan Siap Proses")
    with metrik.ukur("awal", "excel_url"):
        url = jubelio.ambil_url_laporan(token)
    log.info("Mengunduh Excel")
    with metrik.ukur("awal", "excel_unduh"):
        return jubelio.unduh_excel(token, url, FOLDER_EXCEL)


def atur_operator(args) -> int:
    """--operator [NAMA] / --tambah-operator NAMA: kelola daftar operator, tanpa menyentuh Jubelio."""
    import operator_aktif
    try:
        if args.tambah_operator:
            operator_aktif.tambah(args.tambah_operator)
            print(f"Operator {operator_aktif.normalkan(args.tambah_operator)} ditambahkan.")
        if args.operator:
            operator_aktif.set_aktif(args.operator)
    except operator_aktif.OperatorError as e:
        print(f"GAGAL: {e}")
        return 1
    d = operator_aktif.info()
    print("Operator aktif:", d["aktif"])
    print("Daftar        :", ", ".join(d["daftar"]))
    return 0


def cek_sinkron() -> int:
    """--cek-sinkron: status kunci serah-terima + file konflik sinkron. 1 kalau ada masalah."""
    print(serah_terima.status())
    d = serah_terima._baca()
    dipegang_lain = (serah_terima._aktif(d, time.time())
                     and d.get("perangkat") != serah_terima.nama_perangkat())
    konflik = serah_terima.laporan_konflik(ROOT)
    print(chr(10).join(konflik) if konflik else "Tidak ada file konflik sinkron.")
    return 1 if konflik or dipegang_lain else 0


def ambil_kunci(log: logging.Logger, args) -> str | None:
    """Ambil kunci serah-terima untuk proses yang mengubah data (--jalankan/--lanjut) dan cetak
    peringatan konflik sinkron. Mode uji tidak mengambil kunci. Return pesan galat kalau ditolak."""
    for baris in serah_terima.laporan_konflik(ROOT):
        log.warning(baris)
    if not (args.jalankan or args.lanjut):
        return None
    galat, peringatan = serah_terima.ambil(" ".join(sys.argv[1:])[:80],
                                           abaikan=args.abaikan_kunci)
    for p in peringatan:
        log.warning(p)
    return galat


def main() -> int:
    """Jalankan _main(), lalu cetak peringatan picklist terlompat/batal & pesanan tanpa resi
    PALING AKHIR supaya tidak tenggelam di log yang panjang."""
    peringatan_picklist.atur_folder(FOLDER_LOG)
    peringatan_resi.atur_folder(FOLDER_LOG)
    peringatan_gagal.atur_folder(FOLDER_LOG)
    peringatan_sisa.atur_folder(FOLDER_LOG)
    jaringan.atur_folder(FOLDER_LOG)
    metrik.atur_folder(FOLDER_LOG)
    resi_dilepas.atur_folder(FOLDER_LOG)
    serah_terima.atur_folder(FOLDER_LOG)
    peringatan_gagal.cetak(peringatan_gagal.pesan_yatim(),
                           "PERHATIAN: PICKLIST YATIM (PROSES SEBELUMNYA MATI MENDADAK)")
    mulai, mulai_epoch, kode, galat = time.monotonic(), time.time(), None, None
    try:
        kode = _main()
        return kode
    except BaseException as e:      # termasuk SystemExit (argparse/exit) - dicatat lalu dilempar ulang
        galat = e
        raise
    finally:
        # metrik satu proses main.py: durasi, kode keluar, argumen (hanya flag, tanpa kredensial) - lihat metrik.py
        metrik.catat("main", _nama_langkah(sys.argv[1:]), time.monotonic() - mulai, mulai=mulai_epoch,
                     ok=galat is None and kode in (0, None), galat=galat if not isinstance(galat, SystemExit) else None,
                     kode=kode if galat is None else getattr(galat, "code", -1),
                     argumen=sys.argv[1:], judul=_judul_wajib_cek)
        serah_terima.lepas()
        import proses_label

        proses_label.tutup_riwayat()
        rekap_master_excel.selesai()
        peringatan_picklist.cetak_sesi()
        peringatan_resi.cetak_sesi()
        peringatan_sisa.cetak(peringatan_sisa._sesi)


def _nama_langkah(argv: list[str]) -> str:
    """Nama ringkas langkah dari argumen: flag saja (tanpa nilai), mis. "--label --reguler --jalankan"."""
    return " ".join(a for a in argv if a.startswith("--")) or "main.py"


def _versi_kode() -> str:
    """Hash commit git singkat (untuk melacak versi kode saat kejadian); "?" kalau tidak bisa dibaca."""
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(ROOT), capture_output=True,
                              text=True, timeout=5).stdout.strip() or "?"
    except (OSError, subprocess.SubprocessError):
        return "?"


def _catat_awal(log: logging.Logger, args) -> None:
    """Satu baris log pembuka tiap proses: apa yang dijalankan, di sesi mana, di perangkat apa, versi kode apa -
    supaya log yang panjang bisa dipetakan ke kejadian saat mencari penyebab masalah."""
    log.info("=== Mulai main.py | argumen: %s | sesi: %s | perangkat: %s | versi kode: %s | python %s | PID %d",
             " ".join(sys.argv[1:]) or "-", os.environ.get("LABEL_SESI_DIR") or "-",
             os.environ.get("PERANGKAT") or os.environ.get("COMPUTERNAME") or "?", _versi_kode(),
             sys.version.split()[0], os.getpid())
    metrik.catat("main", "mulai", None, argumen=sys.argv[1:], versi_kode=_versi_kode(), jalankan=bool(getattr(args, "jalankan", False)))


# diisi _main() kalau proses ini SUNGGUHAN memproses pesanan (dipakai jalankan_cli())
_judul_wajib_cek: str | None = None
# diisi _main() kalau proses ini download ulang SUNGGUHAN (--lanjut ... --jalankan)
_upload_sesudah_lanjut = False


def judul_wajib_cek(args) -> str | None:
    """Judul pop up WAJIB CEK untuk argumen ini; None = bukan proses pesanan sungguhan (mode uji,
    atau hanya upload IRESIS)."""
    if not (args.jalankan or args.lanjut) or args.upload_iresis:
        return None
    if args.lanjut:
        return f"download ulang {args.lanjut}"
    if args.pulihkan_sesi:
        return "pemulihan sesi"
    return "resi susulan" if args.resi_susulan else "main.py"


def jalankan_cli() -> int:
    """Entry point command line: main(), lalu kalau dijalankan LANGSUNG (bukan langkah milik
    menu/UI, yang mengurusnya sendiri): upload ulang IRESIS sesudah --lanjut (juga saat gagal,
    tidak saat Ctrl+C) dan pop up WAJIB CEK kalau pesanan diproses sungguhan (juga saat
    error/Ctrl+C)."""
    global _upload_sesudah_lanjut
    langsung = not os.environ.get(wajib_cek.ENV_PEMANGGIL)
    try:
        return main()
    except KeyboardInterrupt:
        _upload_sesudah_lanjut = False
        raise
    finally:
        try:
            if _upload_sesudah_lanjut and langsung:
                coba_ulang.upload_ulang_iresis(
                    lambda argumen: subprocess.call(argumen, cwd=str(ROOT)))
        finally:
            if _judul_wajib_cek and langsung:
                wajib_cek.jalankan(_judul_wajib_cek)


def _main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--excel", type=Path, help="proses file Excel ini tanpa download")
    ap.add_argument("--tanpa-cek-nilai", action="store_true",
                    help="jangan cek nilai pesanan ke API (pesanan nilai 0 tidak dikeluarkan)")
    ap.add_argument("--label", action="store_true",
                    help="lanjut proses SKU spesial sampai label PDF (tanpa --jalankan = mode uji)")
    ap.add_argument("--tanpa-reguler", action="store_true",
                    help="dipakai bersama --label: lewati picklist sisa reguler otomatis "
                        "setelah SKU spesial selesai (SKU spesial saja)")
    ap.add_argument("--sampel", action="store_true",
                    help="hanya buat picklist sampel (channel TikTok Shop, nilai pesanan "
                        "0/kosong - kreator/sampel) sampai label PDF, tanpa proses lain "
                        "(dijalankan paling pertama di tiap TIPE proses-harian.bat, sebelum "
                        "urgent; tanpa --jalankan = mode uji)")
    ap.add_argument("--urgent", action="store_true",
                    help="hanya buat picklist urgent (channel Lazada, kurir GTL/SiCepat lintas "
                        "channel - GTL/SiCepat dipecah per blok rak gudang; kurir JNE/LEX 1 "
                        "picklist gabungan) sampai label "
                        "PDF, tanpa proses SKU spesial (tanpa --jalankan = mode uji)")
    ap.add_argument("--channel", choices=["spx-instant", "lazada", "gtl-sicepat-spesial", "gtl-sicepat", "jne-lex"],
                    help="dipakai bersama --urgent: batasi ke 1 skenario saja")
    ap.add_argument("--lewati-malam", action="store_true",
                    help="dipakai bersama --urgent: lewati (tidak memproses apa pun) kalau "
                        "jam sekarang 16.00-06.59 (jendela malam TIPE 1)")
    ap.add_argument("--non-wajib", action="store_true",
                    help="dipakai bersama --label/--reguler: tulis 'NON WAJIB KELUAR' di kolom U "
                        "PICKLIST.xlsx tiap picklist proses ini (TIPE 2/3 langkah SPX, TIPE 4 "
                        "langkah J&T & SPX)")
    ap.add_argument("--non-wajib-sore", action="store_true",
                    help="seperti --non-wajib, tapi hanya kalau menu mulai dijalankan setelah "
                        "16.00 (16.01 dst; jam menu dibaca dari env WAKTU_MENU_MULAI, epoch detik, "
                        "diisi sekali oleh proses-harian.bat/jalankan_harian.py; kosong = sekarang) "
                        "- dipakai TIPE 1 yang juga berjalan pagi 07.00-12.00 (wajib keluar)")
    ap.add_argument("--reguler", action="store_true",
                    help="hanya buat picklist sisa reguler (TikTok Shop & Shopee, bukan SKU "
                        "spesial) sampai label PDF, tanpa proses SKU spesial "
                        "(tanpa --jalankan = mode uji)")
    ap.add_argument("--bagian", choices=["1qty", "kombinasi"],
                    help="dipakai bersama --reguler: batasi ke 1 bagian saja")
    ap.add_argument("--kurir", choices=["jnt", "spx", "jnt-ndd", "spx-hemat", "spx-hemat-pagi",
                                      "jnt-kemarin", "spx-kemarin"],
                    help="WAJIB bersama --label atau --reguler: J&T dan SPX selalu jadi picklist "
                        "sendiri-sendiri, dan SKU spesial dihitung per kurir (lihat "
                        "docs/jadwal-proses.md). Tanpa --label/--reguler: batasi laporan SKU "
                        "spesial ke 1 kurir (kosong = laporan J&T dan SPX terpisah). jnt-ndd (J&T "
                        "NEXT-DAY DELIVERY), spx-hemat & spx-hemat-pagi (s.d. jam 12:00, "
                        "folder hasil terpisah) hanya untuk mode event dan WAJIB bersama "
                        "--event; di mode event --kurir jnt = J&T TANPA NEXT-DAY DELIVERY. jnt-kemarin & "
                        "spx-kemarin (mode event): pesanan sebelum hari ini 00.00, kurir digabung")
    ap.add_argument("--event", action="store_true",
                    help="mode event, dipakai bersama --label atau --reguler dan --kurir jnt|"
                        "jnt-ndd|spx-hemat|spx-hemat-pagi|jnt-kemarin|spx-kemarin: penentuan SKU spesial dihitung hanya "
                        "dari kurir itu (bukan J&T+SPX digabung). Dengan --jnt-siang: pesanan J&T NDD "
                        "dibuang (NDD punya langkah sendiri). Tanpa --event perilaku harian")
    ap.add_argument("--spx-standard", action="store_true",
                    help="hanya buat picklist SPX Standard (mode event): semua pesanan SPX "
                        "Standard, TANPA dipisah spesial/satuan/kombinasi, dipecah per blok "
                        "rak gudang (A/B/C/D/LAINNYA) sampai label PDF (tanpa --jalankan = mode "
                        "uji)")
    ap.add_argument("--pagi", action="store_true",
                    help="dipakai bersama --spx-standard: versi Shopee Pagi (hanya Shopee, jam "
                        "pesan s.d. 12:00 WIB hari ini, folder hasil SPX_PAGI)")
    ap.add_argument("--shopee-pagi", action="store_true",
                    help="hanya buat picklist Shopee Pagi (channel Shopee, jam pesan s.d. "
                        "12:00 WIB hari ini, dipecah per blok rak gudang) sampai label PDF "
                        "- dijalankan manual 1x sehari, BUKAN bagian alur otomatis --label "
                        "(tanpa --jalankan = mode uji)")
    ap.add_argument("--spesial-saja", action="store_true",
                    help="dipakai bersama --shopee-pagi, --jnt-siang atau --spx-standard: HANYA SKU spesial (>= 3 "
                        "pesanan/SKU; folder SPX-PAGI-SPESIAL / JNT-SIANG-SPESIAL); tanpa flag ini "
                        "langkah itu hanya membuat picklist per blok")
    ap.add_argument("--satuan-saja", action="store_true",
                    help="dipakai bersama --jnt-siang atau --shopee-pagi: HANYA satuan (1 qty) per blok rak, "
                        "folder JNTSIANG_SATUAN / SPXPAGI_SATUAN (ikut pilah_satuan)")
    ap.add_argument("--jnt-siang", action="store_true",
                    help="hanya buat picklist J&T Resi Siang (channel TikTok Shop, kurir "
                        "J&T, jam pesan s.d. 15:00 WIB hari ini, dipecah per blok rak "
                        "gudang) sampai label PDF - dijalankan manual 1x sehari, BUKAN "
                        "bagian alur otomatis --label (tanpa --jalankan = mode uji)")
    ap.add_argument("--recheck-stok", action="store_true",
                    help="cek ulang stok untuk SEMUA pesanan yang berstatus stok kosong "
                        "(tombol 'Recheck Stok' di web) - pesanan yang stoknya sudah "
                        "tersedia lagi otomatis kembali diproses normal (dijalankan paling "
                        "pertama di tiap TIPE proses-harian.bat; tanpa --jalankan = mode uji)")
    ap.add_argument("--upload-iresis", action="store_true",
                    help="unduh Excel 'Daftar Penjualan Faktur' terbaru dari Jubelio lalu upload "
                        "ke menu Upload Resi IRESIS (dulu manual, setelah proses pesanan "
                        "selesai) - langkah terakhir tiap TIPE proses-harian.bat; tanpa "
                        "--jalankan = mode uji, hanya unduh & tampilkan rencana")
    ap.add_argument("--resi-susulan", action="store_true",
                    help="cek ulang pesanan yang dulu 'belum dapat resi' (peringatan --hari N hari "
                         "terakhir); yang kini sudah punya resi diunduh labelnya ke "
                         "label-pengiriman/<hari ini>/SUSULAN. Tanpa --jalankan hanya melapor")
    ap.add_argument("--pulihkan-sesi", metavar="YYYY-MM-DD/N", type=_sesi_valid,
                    help="pemulihan satu sesi: untuk SEMUA picklist yang sudah dibuat di sesi itu "
                         "(yang bermasalah maupun tidak) ulangi tahap sesudah picklist dibuat (resi, "
                         "unduh ulang PDF, isi Excel) ke folder baru N-PEMULIHAN yang lengkap; TIDAK "
                         "membuat picklist baru. Tanpa --jalankan hanya melapor")
    ap.add_argument("--paralel", type=int, default=None, metavar="N",
                    help="dengan --pulihkan-sesi: jumlah picklist yang dipulihkan bersamaan (1-10, bawaan 5; "
                         "3 di PC ber-RAM <= 8 GB, lihat sumber_daya.py)")
    ap.add_argument("--tanpa-salin", action="store_true",
                    help="dengan --pulihkan-sesi: jangan menyalin picklist yang sudah lengkap, pulihkan SEMUA "
                         "lewat Jubelio (bawaan: yang lengkap cukup disalin dari sesi asal = jauh lebih cepat)")
    ap.add_argument("--tanpa-cek-sisa", action="store_true",
                    help="dipakai bersama --upload-iresis: lewati cek pesanan tak tersentuh (dipakai "
                        "upload ulang otomatis sesudah download ulang picklist gagal)")
    ap.add_argument("--paksa", action="store_true",
                    help="dipakai bersama --upload-iresis: tetap jalan walau jam 20.00-04.59 "
                        "(jendela yang biasanya melewati IRESIS)")
    ap.add_argument("--hari", type=int, default=2, metavar="N",
                    help="dipakai bersama --upload-iresis: rentang laporan faktur N hari "
                        "terakhir termasuk hari ini (bawaan 2, seperti kebiasaan tim)")
    ap.add_argument("--hari-pesanan", type=int, default=4, metavar="N",
                    help="dipakai bersama --upload-iresis: rentang laporan PESANAN N hari "
                        "terakhir termasuk hari ini (bawaan 4 = 3 hari ke belakang + hari ini, "
                        "sesuai sniff 07-10-2026)")
    ap.add_argument("--dari", metavar="YYYY-MM-DD", type=_tanggal_valid,
                    help="dipakai bersama --upload-iresis: tanggal AWAL laporan faktur & pesanan "
                        "(menggantikan --hari/--hari-pesanan; keduanya memakai rentang yang sama)")
    ap.add_argument("--sampai", metavar="YYYY-MM-DD", type=_tanggal_valid,
                    help="dipakai bersama --upload-iresis dan --dari: tanggal AKHIR laporan "
                        "(bawaan hari ini)")
    ap.add_argument("--operator", metavar="NAMA", nargs="?", const="",
                    help="ganti operator aktif (nama harus sudah ada di daftar) lalu selesai; "
                        "tanpa NAMA = tampilkan daftar & operator aktif. Operator ini yang ditulis "
                        "di kolom F PICKLIST.xlsx (lihat operator_aktif.py)")
    ap.add_argument("--tambah-operator", metavar="NAMA",
                    help="tambah NAMA ke daftar operator (tidak mengganti operator aktif) lalu selesai")
    ap.add_argument("--cek-sinkron", action="store_true",
                    help="tampilkan status kunci serah-terima antar perangkat & cek file konflik "
                        "sinkron (OneDrive/Google Drive/Syncthing) lalu selesai; exit 1 kalau "
                        "ada konflik atau kunci dipegang perangkat lain (lihat serah_terima.py)")
    ap.add_argument("--abaikan-kunci", action="store_true",
                    help="ambil alih kunci serah-terima yang dipegang perangkat lain (hanya kalau "
                        "yakin perangkat itu sudah berhenti)")
    ap.add_argument("--abaikan-transfer-stok", action="store_true",
                    help="tetap proses walau sedang jendela Transfer Stok (lihat transfer_stok.py)")
    ap.add_argument("--sku", action="append",
                    help="hanya proses SKU ini (boleh diulang)")
    ap.add_argument("--jalankan", action="store_true",
                    help="benar-benar buat picklist, selesaikan picking, minta resi, cetak label")
    ap.add_argument("--lanjut", metavar="PICK-000xxxxxx",
                    help="lanjutkan picklist yang prosesnya terhenti")
    ap.add_argument("--nama", metavar="LABEL",
                    help="dipakai bersama --lanjut: nama label di nama file PDF & kolom SKU "
                        "riwayat (mis. KOMBINASI-REGULER-BLOK-B, atau SKU-nya utk SKU spesial)")
    ap.add_argument("--tag", metavar="TAG",
                    help="dipakai bersama --lanjut: penanda SKU spesial (SPESIAL/JNT_SPESIAL/"
                        "SPX_SPESIAL/SPXHEMAT_SPESIAL/SPXHEMATPAGI_SPESIAL) - disisipkan di nama file & jadi subfolder")
    ap.add_argument("--subfolder", metavar="SUBFOLDER",
                    help="dipakai bersama --lanjut: subfolder tujuan PDF (URGENT, SATUAN, "
                        "KOMBINASI, JNT_SATUAN, dst)")
    ap.add_argument("--sesi", metavar="YYYY-MM-DD/N", type=_sesi_valid,
                    help="simpan label ke folder sesi ini (mis. 2026-10-06/12, folder sesi "
                        "asal picklist yang terhenti), bukan folder sesi baru")
    args = ap.parse_args()
    if (pesan := pesan_salah_mode_event(args)):
        ap.error(pesan)
    terapkan_kurir_event(args)

    if args.operator is not None or args.tambah_operator:
        return atur_operator(args)

    muat_env(ROOT / ".env")
    if args.cek_sinkron:
        return cek_sinkron()
    log = siapkan_log()
    _catat_awal(log, args)
    bersihkan_laporan_lama(log)
    if (args.jalankan or args.lanjut) and not args.upload_iresis and not args.abaikan_transfer_stok \
            and (teks := transfer_stok.pesan()):
        if transfer_stok.mau_tunggu():
            # tunggu jendela selesai lalu lanjut (insiden 2026-12-15: gagal beruntun di 11.00-11.10)
            transfer_stok.tunggu_selesai(log)
        else:
            log.error(teks.replace(chr(10), " "))
            transfer_stok.popup(teks)
            return 1
    if (galat := ambil_kunci(log, args)):
        log.error(galat)
        return 1
    global _judul_wajib_cek
    _judul_wajib_cek = judul_wajib_cek(args)
    if args.resi_susulan:
        return resi_susulan(log, args)
    if args.pulihkan_sesi:
        return pulihkan_sesi_cli(log, args)
    if args.upload_iresis and not args.tanpa_cek_sisa:
        # penjaga pesanan tak tersentuh: langkah terakhir tiap TIPE, TETAP jalan walau upload
        # IRESIS dilewati di jendela malam (jam_tanpa_iresis()) - tidak pernah menggagalkan TIPE
        cek_pesanan_tak_tersentuh(log)
    if args.upload_iresis and not args.paksa and jam_tanpa_iresis():
        log.info("IRESIS DILEWATI: jam %s masuk jendela 20.00-05.00 (unduh & upload faktur/pesanan "
                 "tidak dijalankan). Paksa manual: --upload-iresis --jalankan --paksa.",
                 datetime.now().strftime("%H.%M"))
        return 0
    if args.upload_iresis:
        # bukan proses picklist - jangan buat folder sesi label baru yang kosong
        return upload_faktur_iresis(log, args)
    if args.urgent and args.lewati_malam and jam_malam():
        # dicek sebelum folder sesi dibuat supaya tidak ada folder sesi kosong (nomor sesi bergeser)
        log.info("Urgent DILEWATI: jam %s masuk jendela malam 16.00-07.00 (Lazada & GTL-SiCepat "
                 "tidak diproses di TIPE 1 sore/malam/dini hari).",
                 datetime.now().strftime("%H.%M"))
        return 0
    global FOLDER_LABEL_SESI
    # mode uji tidak menulis label, jadi tidak membuat folder sesi (folder kosong menggeser "sesi terbaru")
    FOLDER_LABEL_SESI = FOLDER_LABEL / args.sesi if args.sesi else folder_label_sesi(args.jalankan)
    if args.jalankan:
        FOLDER_LABEL_SESI.mkdir(parents=True, exist_ok=True)
    log.info("Folder sesi label: %s", FOLDER_LABEL_SESI)
    if atur_catatan_non_wajib(args):
        log.info("Catatan kolom U PICKLIST.xlsx: %s", TEKS_NON_WAJIB)
    try:
        if args.lanjut:
            global _upload_sesudah_lanjut
            _upload_sesudah_lanjut = args.jalankan
            return lanjut_picklist(log, args)
        if args.recheck_stok:
            return recheck_stok_pesanan(log, args)
        if args.sampel:
            return sampel_picklist(log, args)
        if args.spx_standard:
            return spx_standard_picklist(log, args)
        if args.urgent:
            return urgent_picklist(log, args)
        if args.reguler:
            return reguler_picklist(log, args)
        if args.shopee_pagi:
            return shopee_pagi_picklist(log, args)
        if args.jnt_siang:
            return jnt_siang_picklist(log, args)

        waktu, mulai = datetime.now(), time.monotonic()
        perlu_api = not args.excel or not args.tanpa_cek_nilai or args.label
        token = login(log) if perlu_api else None
        if token and (alasan := pracek_lewati(_klien_pracek(token), args)):
            log.info("PRA-CEK: %s", alasan)
            return 0

        proses_sungguhan = args.label and args.jalankan

        df, nilai = muat_data_excel(log, args, token)
        df = saring_df_kemarin(log, token, df, args)

        for kurir in kurir_laporan(args):      # --label selalu 1 kurir (wajib --kurir)
            args_kurir = argparse.Namespace(**{**vars(args), "kurir": kurir})
            with metrik.ukur("awal", "hitung_spesial", kurir=kurir):
                tabel, ringkasan = hitung_sku_spesial(df, nilai, kurir_hitung(args_kurir))
            log.info("[%s] Baris %d | resi %d | lolos 1 baris %d | qty1 %d | lolos kurir %d | "
                     "nilai 0 (kreator) %d | lolos nilai %d", kurir,
                     ringkasan["total_baris"], ringkasan["total_resi"], ringkasan["resi_1_baris"],
                     ringkasan["resi_1_baris_qty1"], ringkasan["resi_lolos_kurir"],
                     ringkasan["resi_nilai_0"], ringkasan["resi_lolos_nilai"])
            if ringkasan["resi_tanpa_nilai"]:
                log.warning("%d resi kandidat tidak ada di Siap Proses (misalnya Stok Kosong) "
                            "- dikeluarkan dari hitungan spesial", ringkasan["resi_tanpa_nilai"])
            log.info("[%s] Kandidat (rencana): %d SKU spesial, %d resi spesial", kurir,
                     ringkasan["total_sku_spesial"], ringkasan["total_resi_spesial"])
            lama_daftar = time.monotonic() - mulai

            if proses_sungguhan:
                # PDF BELUM dibuat di sini: dibuat proses_label_sku() setelah proses SKU spesial
                # betul-betul jalan, dari jumlah pesanan AKTUAL yang berhasil dipicklist (bisa
                # beda dari kandidat di atas kalau ada yang dilewati/gagal/stok kosong).
                return proses_label_sku(log, token, df, tabel, ringkasan, args, lama_daftar, waktu)

            FOLDER_PDF.mkdir(parents=True, exist_ok=True)
            pdf = FOLDER_PDF / nama_pdf_spesial(waktu, args_kurir)
            buat_pdf(tabel, ringkasan, pdf, waktu)
            log.info("[%s] SELESAI: %d SKU spesial, %d resi spesial -> %s", kurir,
                     ringkasan["total_sku_spesial"], ringkasan["total_resi_spesial"], pdf)
            log.info("Daftar resi spesial (urut rak) dibuat dalam %s", durasi(lama_daftar))

            if args.label:
                return proses_label_sku(log, token, df, tabel, ringkasan, args, lama_daftar, waktu)
        return 0
    except Exception as e:   # noqa: BLE001 - catat semua kegagalan ke log
        log.exception("GAGAL: %s", e)
        return 1


def _lengkapi_fallback_bundle(k, df) -> dict:
    """sku_spesial.blok_per_pesanan() dengan rak komponen SKU bundle dari master data Jubelio
    (proses_label.rak_bundle_live()) untuk baris Excel yang Rak-nya kosong."""
    import proses_label

    lorong = tingkat_pecah_satuan() == TINGKAT_LORONG       # label Excel sampai lorong hanya bila satuan per lorong
    skus = sku_tanpa_rak(df)
    if not skus:
        return blok_per_pesanan(df, lorong=lorong)
    proses_label.FILE_CACHE_RAK_BUNDLE = ROOT / "data" / "cache-rak-bundle.json"
    mulai = time.monotonic()
    rak_bundle = proses_label.rak_bundle_live(k, skus)
    logging.getLogger("sku-spesial").info("Fallback rak SKU bundle: %d SKU dalam %s",
                                   len(skus), durasi(time.monotonic() - mulai))
    return blok_per_pesanan(df, rak_bundle, lorong=lorong)


def proses_label_sku(log: logging.Logger, token: str, df, tabel, ringkasan: dict, args,
                     lama_daftar: float, waktu: datetime) -> int:
    import proses_label

    urutan = list(tabel["SKU"])                      # tabel sudah urut No Rak
    if args.sku:
        tidak_ada = [s for s in args.sku if s not in urutan]
        if tidak_ada:
            log.warning("SKU bukan SKU spesial, diabaikan: %s", ", ".join(tidak_ada))
        urutan = [s for s in urutan if s in args.sku]
    resi_per_sku = {s: ringkasan["resi_per_sku"][s] for s in urutan}

    k = proses_label.Klien(token)
    batas = proses_label.batas_untuk_kurir(args.kurir)      # None kecuali spx-hemat-pagi
    rak_per_sku = dict(zip(tabel["SKU"], tabel["No Rak"]))
    # Fallback khusus SKU bundling utk picklist 1qty reguler (lihat proses_reguler()):
    # live API Jubelio selalu melaporkan location_id -1/virtual utk item bundle, padahal kolom
    # Rak di Excel ini tetap berisi rak fisik asli komponennya (ditemukan 03-10-2026).
    mulai_bundle = time.monotonic()
    with metrik.ukur("awal", "fallback_bundle"):
        blok_dari_excel = _lengkapi_fallback_bundle(k, df)
    lama_daftar += time.monotonic() - mulai_bundle      # dulu tidak terhitung di "Total waktu"
    if not args.jalankan:
        if not resi_per_sku:
            log.info("Tidak ada SKU spesial untuk diproses")
            return 0
        log.info("MODE UJI - tidak ada perubahan di Jubelio. Tambahkan --jalankan untuk memproses.")
        proses_label.rencana(k, resi_per_sku, rak_per_sku, args.kurir, batas)
        if not args.sku and not args.tanpa_reguler:
            resi_spesial_semua = {no for daftar in ringkasan["resi_per_sku"].values() for no in daftar}
            proses_label.rencana_reguler(k, resi_spesial_semua, kurir=args.kurir,
                                         blok_dari_excel=blok_dari_excel, batas=batas)
        return 0

    # Gelombang bersama: semua picklist (spesial dulu, lalu reguler) dibuat SERIAL di sini, tapi
    # langkah tunggu picking/resi/PDF tiap picklist langsung jalan di latar belakang - picklist
    # reguler tidak perlu menunggu PDF SKU spesial selesai. Urutan pembuatan (dan deteksi nomor
    # picklist terlompat) sama seperti sebelumnya.
    gelombang = proses_label.Gelombang()
    dilepas: set[str] = set()       # pesanan SKU spesial yang tidak jadi picklist spesial -> kembali ke reguler
    hasil, hasil_reguler, lama_proses = [], [], 0.0
    mulai = time.monotonic()
    try:
        if resi_per_sku:
            log.info("MEMPROSES %d SKU spesial per rak sampai label PDF", len(resi_per_sku))
            hasil = proses_label.proses(k, resi_per_sku, FOLDER_LABEL_SESI, FILE_RIWAYAT,
                                        rak_per_sku, args.kurir, batas, gelombang=gelombang,
                                        dilepas=dilepas)
            # proses --reguler TERPISAH (langkah menu) tidak tahu pesanan mana yang dilepas: simpan
            resi_dilepas.catat(dilepas)
        else:
            log.info("Tidak ada SKU spesial untuk diproses")

        if not args.sku and not args.tanpa_reguler:
            # Sisa reguler (TikTok Shop & Shopee, bukan SKU spesial) baru bisa dipisah dengan
            # benar SETELAH tahu daftar SKU spesial hari itu -> dijalankan di sini, bukan sebelum
            # download seperti urgent. Dilewati kalau --sku dipakai (proses cuma sebagian SKU,
            # daftar SKU spesial belum lengkap utk pengecualian), atau --tanpa-reguler (SKU
            # spesial saja).
            resi_spesial_semua = {no for daftar in ringkasan["resi_per_sku"].values()
                                  for no in daftar} - dilepas
            if dilepas:
                log.info("%d pesanan SKU spesial yang tidak jadi picklist spesial dikembalikan ke picklist "
                         "reguler", len(dilepas))
            log.info("MEMPROSES picklist sisa reguler (TikTok Shop & Shopee, bukan SKU spesial)")
            hasil_reguler = proses_label.proses_reguler(
                k, resi_spesial_semua, FILE_RIWAYAT, FOLDER_LABEL_SESI, kurir=args.kurir,
                blok_dari_excel=blok_dari_excel,
                batas=batas, gelombang=gelombang)
    finally:
        gelombang.tunggu()      # catat riwayat/PICKLIST.xlsx semua picklist, walau ada error
    lama_proses = time.monotonic() - mulai

    if hasil:
        log.info("RINGKASAN (urut rak):")
        for h in hasil:
            log.info("  %-8s %-14s %-16s pesanan %-3s resi %-3s %-18s %s", h["Rak"], h["SKU"],
                     h.get("No Picklist", "-"), h.get("Total Pesanan", "-"), h.get("Resi Keluar", "-"),
                     h["Durasi"], h.get("Catatan", ""))

    # PDF dibuat SETELAH proses, dari hasil AKTUAL (SKU yang benar-benar berhasil dipicklist),
    # bukan dari daftar kandidat -> total di PDF selalu sama dengan yang benar-benar diproses.
    baris_aktual = [{"No Rak": h["Rak"], "SKU": h["SKU"], "Jumlah Resi": h["Total Pesanan"]}
                    for h in hasil if h.get("No Picklist")]
    import pandas as pd      # dimuat saat dibutuhkan (lihat sku_spesial._PandasMalas)
    tabel_aktual = pd.DataFrame(baris_aktual, columns=["No Rak", "SKU", "Jumlah Resi"])
    ringkasan_aktual = {
        "total_sku_spesial": len(tabel_aktual),
        "total_resi_spesial": int(tabel_aktual["Jumlah Resi"].sum()) if len(tabel_aktual) else 0,
    }
    FOLDER_PDF.mkdir(parents=True, exist_ok=True)
    pdf = FOLDER_PDF / nama_pdf_spesial(waktu, args)
    buat_pdf(tabel_aktual, ringkasan_aktual, pdf, waktu)
    log.info("SELESAI: %d SKU spesial (benar-benar diproses), %d resi -> %s",
             ringkasan_aktual["total_sku_spesial"], ringkasan_aktual["total_resi_spesial"], pdf)

    diproses = [h["detik"] for h in hasil if h.get("No Picklist")]
    log.info("Waktu buat daftar resi spesial : %s", durasi(lama_daftar))
    log.info("Waktu proses %d SKU spesial    : %s (%d dibuat picklist, rata-rata %s per SKU)",
             len(hasil), durasi(lama_proses), len(diproses),
             durasi(sum(diproses) / len(diproses)) if diproses else "-")
    log.info("Total waktu                    : %s", durasi(lama_daftar + lama_proses))
    log.info("Riwayat: %s", FILE_RIWAYAT)
    bermasalah = cetak_bermasalah(hasil + hasil_reguler)
    return 1 if bermasalah else 0


def recheck_stok_pesanan(log: logging.Logger, args) -> int:
    import jubelio

    token = login(log)
    sebelum = jubelio.ambil_stok_kosong(token)
    log.info("%d pesanan berstatus stok kosong saat ini", len(sebelum))
    if not sebelum:
        log.info("Tidak ada pesanan stok kosong untuk di-recheck")
        return 0
    for o in sebelum:
        log.info("  - %s (%s)", o.get("salesorder_no"), o.get("store_name", "-"))

    if not args.jalankan:
        log.info("MODE UJI - tidak ada perubahan di Jubelio. Tambahkan --jalankan untuk memproses.")
        return 0

    jubelio.recheck_stok(token)
    sesudah = jubelio.ambil_stok_kosong(token)
    nomor_sebelum = {o.get("salesorder_no") for o in sebelum}
    nomor_sesudah = {o.get("salesorder_no") for o in sesudah}
    pulih = nomor_sebelum - nomor_sesudah
    log.info("SELESAI recheck stok: %d pesanan kembali normal, %d masih stok kosong",
             len(pulih), len(sesudah))
    for o in sesudah:
        log.info("  - masih stok kosong: %s (%s)", o.get("salesorder_no"), o.get("store_name", "-"))
    return 0


def muat_data_excel(log: logging.Logger, args, token: str | None):
    """Excel laporan Siap Proses (`--excel` atau diunduh) + nilai pesanan kandidat dari API
    (None kalau --tanpa-cek-nilai). Return (DataFrame, nilai)."""
    snap = None if args.excel else snapshot_siap_proses.dari_env()
    data = snap.baca() if snap else None
    excel = args.excel
    if not excel and data:
        excel = Path(data["excel"])
        log.info("Snapshot Siap Proses dipakai ulang (Excel tidak diunduh lagi)")
    elif not excel:
        excel = download(log, token)
    log.info("Excel: %s", excel)
    with metrik.ukur("awal", "excel_baca"):
        df = baca_excel(excel)
    nilai = None
    simpan_nilai, tak_ketemu = (data or {}).get("nilai"), (data or {}).get("tak_ketemu", [])
    if not args.tanpa_cek_nilai:
        import jubelio
        # nilai diambil untuk SEMUA kandidat J&T + SPX walau langkah ini satu kurir: snapshot dipakai
        # ulang langkah kurir berikutnya (tanpa ini nilainya dicari satu per satu lagi)
        kandidat = resi_kandidat(df)
        if simpan_nilai is not None:        # nilai semua pesanan Siap Proses sudah ada di snapshot
            nilai = {no: v for no, v in simpan_nilai.items() if no in kandidat}
            belum = kandidat - nilai.keys() - set(tak_ketemu)
            if belum:
                log.info("Mencari nilai %d resi kandidat yang belum ada di snapshot", len(belum))
                with metrik.ukur("awal", "nilai_pesanan_tambahan", kandidat=len(belum)):
                    tambahan = jubelio.ambil_nilai_pesanan(token, belum, semua_halaman=False)
                nilai.update(tambahan)
                simpan_nilai.update(tambahan)
                tak_ketemu = sorted(set(tak_ketemu) | (belum - tambahan.keys()))
            log.info("Nilai pesanan dari snapshot untuk %d resi kandidat", len(kandidat))
        else:
            log.info("Mengambil nilai pesanan dari API untuk %d resi kandidat", len(kandidat))
            with metrik.ukur("awal", "nilai_pesanan", kandidat=len(kandidat)):
                nilai = simpan_nilai = jubelio.ambil_nilai_pesanan(token, kandidat)
            tak_ketemu = sorted(kandidat - nilai.keys())
    if snap:
        snap.simpan(str(excel), simpan_nilai, tak_ketemu)
    return df, nilai


def _jalankan_picklist(log: logging.Logger, args, nama: str, rencana, proses) -> int:
    """Kerangka alur picklist berdiri sendiri (sampel, urgent, Shopee Pagi, J&T Siang, SPX
    Standard): login, mode uji -> `rencana(proses_label, k)` saja, sungguhan ->
    `proses(proses_label, k)` lalu laporkan picklist bermasalah. Exit 1 kalau ada yang bermasalah."""
    import proses_label

    k = proses_label.Klien(login(log))
    if not args.jalankan:
        log.info("MODE UJI - tidak ada perubahan di Jubelio. Tambahkan --jalankan untuk memproses.")
        rencana(proses_label, k)
        return 0
    hasil = proses(proses_label, k)
    gagal = cetak_bermasalah(hasil)
    log.info("SELESAI %s: %d picklist dibuat%s", nama, len(hasil) - len(gagal),
             f", {len(gagal)} bermasalah" if gagal else "")
    return 1 if gagal else 0


def sampel_picklist(log: logging.Logger, args) -> int:
    return _jalankan_picklist(
        log, args, "sampel", lambda pl, k: pl.rencana_sampel(k),
        lambda pl, k: pl.proses_sampel(k, FILE_RIWAYAT, FOLDER_LABEL_SESI))


def urgent_picklist(log: logging.Logger, args) -> int:
    import proses_label

    skenario = ([s for s in proses_label.SKENARIO_URGENT if s[0].lower() == args.channel]
               if args.channel else None)
    if args.channel and not skenario:
        raise SystemExit(f"Channel tidak dikenal: {args.channel}")
    return _jalankan_picklist(
        log, args, "urgent", lambda pl, k: pl.rencana_urgent(k, skenario),
        lambda pl, k: pl.proses_urgent(k, FILE_RIWAYAT, FOLDER_LABEL_SESI, skenario))


def reguler_picklist(log: logging.Logger, args) -> int:
    import proses_label

    token = login(log)
    if (alasan := pracek_lewati(_klien_pracek(token), args)):
        log.info("PRA-CEK: %s", alasan)
        return 0
    df, nilai = muat_data_excel(log, args, token)
    df = saring_df_kemarin(log, token, df, args)
    _, ringkasan = hitung_sku_spesial(df, nilai, kurir_hitung(args))
    resi_spesial_semua = {no for daftar in ringkasan["resi_per_sku"].values() for no in daftar}
    dilepas = resi_dilepas.baca() & resi_spesial_semua
    resi_spesial_semua -= dilepas      # ditolak dari picklist spesial (mis. bundle bukan PTAA) -> reguler
    log.info("%d resi SKU spesial hari ini (dikeluarkan dari picklist reguler)",
             len(resi_spesial_semua))
    if dilepas:
        log.info("%d pesanan SKU spesial yang dilepas dari picklist spesial hari ini dikembalikan ke "
                 "reguler", len(dilepas))
    # Fallback khusus SKU bundling utk picklist 1qty reguler (lihat proses_reguler()):
    # live API Jubelio selalu melaporkan location_id -1/virtual utk item bundle, padahal kolom
    # Rak di Excel ini tetap berisi rak fisik asli komponennya (ditemukan 03-10-2026).

    k = proses_label.Klien(token)
    batas = proses_label.batas_untuk_kurir(args.kurir)      # None kecuali spx-hemat-pagi
    blok_dari_excel = _lengkapi_fallback_bundle(k, df)
    if not args.jalankan:
        log.info("MODE UJI - tidak ada perubahan di Jubelio. Tambahkan --jalankan untuk memproses.")
        proses_label.rencana_reguler(k, resi_spesial_semua, args.bagian, args.kurir,
                                     blok_dari_excel=blok_dari_excel, batas=batas)
        return 0
    hasil = proses_label.proses_reguler(k, resi_spesial_semua, FILE_RIWAYAT, FOLDER_LABEL_SESI,
                                        args.bagian, args.kurir, blok_dari_excel=blok_dari_excel, batas=batas)
    gagal = cetak_bermasalah(hasil)
    log.info("SELESAI reguler: %d picklist dibuat%s", len(hasil) - len(gagal),
             f", {len(gagal)} bermasalah" if gagal else "")
    return 1 if gagal else 0


KURIR_HARIAN = ("jnt", "spx")   # dua kurir alur harian, selalu diproses terpisah
KURIR_KEMARIN = ("jnt-kemarin", "spx-kemarin")   # sama dengan proses_label.KURIR_KEMARIN (dikunci tes)
KURIR_HANYA_EVENT = ("jnt-ndd", "spx-hemat", "spx-hemat-pagi", *KURIR_KEMARIN)   # nilai --kurir yang WAJIB --event
KURIR_MODE_EVENT = ("jnt", *KURIR_HANYA_EVENT)                                  # nilai --kurir yang sah dgn --event


def terapkan_kurir_event(args) -> None:
    """Mode event: `--kurir jnt` berarti J&T TANPA NEXT-DAY DELIVERY (NDD punya `--kurir jnt-ndd`
    sendiri), jadi diterjemahkan ke kunci internal "jnt-event" (filter j&t, NDD dibuang - lihat
    proses_label.KURIR_KECUALI_SHIPPER & sku_spesial.KURIR_KECUALI_HITUNG). Tanpa --event "jnt"
    TETAP menyertakan NDD (alur harian). Dipanggil sekali setelah validasi flag."""
    if args.event and args.kurir == "jnt":
        args.kurir = "jnt-event"


def pesan_salah_mode_event(args) -> str | None:
    """Pesan error kalau kombinasi flag kurir/mode event salah, None kalau sah. --label/--reguler
    WAJIB --kurir (J&T dan SPX tidak pernah digabung). Dipisah dari argparse
    supaya mudah diuji. SPX Hemat tanpa --event DITOLAK (bukan diam-diam dihitung digabung):
    penentuan SKU spesial per kurir hanya berlaku dengan --event, jadi salah ketik di .bat tidak
    boleh menghasilkan picklist dengan hitungan yang tidak dimaksud."""
    if args.kurir in KURIR_HANYA_EVENT and not args.event:
        return f"--kurir {args.kurir} hanya untuk mode event: tambahkan --event"
    if args.event and getattr(args, "jnt_siang", False):
        return None   # J&T Resi Siang mode event: hanya membuang NDD, tidak butuh --kurir
    if args.event:
        if not (args.label or args.reguler):
            return "--event dipakai bersama --label atau --reguler (atau --jnt-siang)"
        if args.kurir not in KURIR_MODE_EVENT:
            return "--event butuh --kurir " + " atau ".join(KURIR_MODE_EVENT)
    if (args.label or args.reguler) and not args.kurir:
        return "J&T dan SPX wajib dipisah: tambahkan --kurir jnt atau --kurir spx"
    if (args.non_wajib or args.non_wajib_sore) and not (args.label or args.reguler):
        return "--non-wajib/--non-wajib-sore dipakai bersama --label atau --reguler"
    if args.pagi and not args.spx_standard:
        return "--pagi hanya dipakai bersama --spx-standard"
    if args.spx_standard and (args.label or args.reguler or args.event):
        return "--spx-standard berdiri sendiri (tidak bersama --label/--reguler/--event)"
    return None


def _klien_pracek(token: str):
    import proses_label
    return proses_label.Klien(token)


def pracek_lewati(k, args) -> str | None:
    """Alasan melewati langkah label/reguler tanpa mengunduh Excel (hemat ~10 detik per langkah), atau None
    kalau harus lanjut. Hanya `--label --tanpa-reguler` (butuh >= MIN_RESI pesanan) dan `--reguler` (butuh >= 1):
    jumlah pesanan Siap Proses kurir itu dari SATU request ringan (batas atas, lihat
    proses_label.jumlah_siap_proses()); gagal/tidak diketahui = lanjut. `--sku`/`--excel` tidak dipra-cek."""
    from sku_spesial import MIN_RESI
    if args.excel or args.sku:
        return None
    if args.label and args.tanpa_reguler:
        minimal, apa = MIN_RESI, "spesial"
    elif args.reguler and not args.label:
        minimal, apa = 1, "reguler"
    else:
        return None
    import proses_label
    with metrik.ukur("awal", "pracek", kurir=args.kurir):
        if args.kurir in KURIR_KEMARIN:      # totalCount tidak bisa dibatasi tanggal: hitung pesanannya
            try:
                args.nomor_kemarin = proses_label.nomor_pesanan_kemarin(k, args.kurir)
                n = len(args.nomor_kemarin)
            except Exception as e:      # noqa: BLE001 - pra-cek hanya optimasi
                logging.getLogger("sku-spesial").warning("  Pra-cek pesanan kemarin gagal (%s) - "
                                                         "langkah dilanjutkan", e)
                n = None
        else:
            n = proses_label.jumlah_siap_proses(k, args.kurir)
    if n is not None and n < minimal:
        return (f"hanya {n} pesanan Siap Proses untuk kurir {args.kurir} "
                f"(butuh >= {minimal} untuk {apa}) - langkah dilewati")
    return None


def saring_df_kemarin(log: logging.Logger, token: str, df, args):
    """`--kurir jnt-kemarin|spx-kemarin`: sisakan baris Excel milik pesanan sebelum hari ini, SEBELUM SKU
    spesial dihitung (ambang MIN_RESI tidak boleh ikut menghitung pesanan hari ini). Kurir lain: apa adanya."""
    if args.kurir not in KURIR_KEMARIN:
        return df
    nomor = getattr(args, "nomor_kemarin", None)      # sudah diambil pra-cek
    if nomor is None:
        import proses_label
        nomor = proses_label.nomor_pesanan_kemarin(proses_label.Klien(token), args.kurir)
    hasil = df[df["No pesanan"].isin(nomor)]
    log.info("[%s] %d pesanan dipesan sebelum hari ini (%d baris Excel)", args.kurir, len(nomor), len(hasil))
    return hasil


def kurir_hitung(args) -> str | None:
    """Kurir untuk penentuan SKU spesial (sku_spesial.hitung_sku_spesial): selalu nilai --kurir,
    harian maupun event - J&T dan SPX tidak pernah dijumlahkan."""
    return args.kurir


def kurir_laporan(args) -> list:
    """Kurir yang dibuatkan daftar SKU spesial: --kurir, atau J&T lalu SPX (laporan tanpa --kurir)."""
    return [args.kurir] if args.kurir else list(KURIR_HARIAN)


def nama_pdf_spesial(waktu: datetime, args) -> str:
    """Nama PDF ringkasan SKU spesial, berakhiran kurir supaya hitungan J&T dan SPX (dijalankan
    berturut-turut, bisa dalam menit yang sama) tidak saling menimpa."""
    akhiran = f"_{args.kurir.removesuffix('-event')}" if kurir_hitung(args) else ""
    return f"SKU_Spesial_{waktu:%Y-%m-%d_%H%M}{akhiran}.pdf"


def spx_standard_picklist(log: logging.Logger, args) -> int:
    return _jalankan_picklist(
        log, args, "SPX Standard" + (" (Shopee Pagi)" if args.pagi else "")
        + (" (spesial)" if args.spesial_saja else ""),
        lambda pl, k: pl.rencana_spx_standard(k, args.pagi, spesial_saja=args.spesial_saja),
        lambda pl, k: pl.proses_spx_standard(k, FILE_RIWAYAT, FOLDER_LABEL_SESI, args.pagi,
                                             spesial_saja=args.spesial_saja))


def shopee_pagi_picklist(log: logging.Logger, args) -> int:
    if args.spesial_saja and args.satuan_saja:
        raise SystemExit("--spesial-saja dan --satuan-saja tidak bisa dipakai bersamaan")
    bagian = "spesial" if args.spesial_saja else "satuan" if args.satuan_saja else None
    return _jalankan_picklist(
        log, args, "Shopee Pagi" + (f" ({bagian})" if bagian else ""),
        lambda pl, k: pl.rencana_shopee_pagi(k, args.spesial_saja, args.satuan_saja),
        lambda pl, k: pl.proses_shopee_pagi(k, FILE_RIWAYAT, FOLDER_LABEL_SESI, args.spesial_saja,
                                            args.satuan_saja))


def jnt_siang_picklist(log: logging.Logger, args) -> int:
    if args.spesial_saja and args.satuan_saja:
        raise SystemExit("--spesial-saja dan --satuan-saja tidak bisa dipakai bersamaan")
    bagian = "spesial" if args.spesial_saja else "satuan" if args.satuan_saja else None
    return _jalankan_picklist(
        log, args, "J&T Resi Siang" + (f" ({bagian})" if bagian else ""),
        lambda pl, k: pl.rencana_jnt_siang(k, bagian, args.event),
        lambda pl, k: pl.proses_jnt_siang(k, FILE_RIWAYAT, FOLDER_LABEL_SESI, bagian, args.event))


def lanjut_picklist(log: logging.Logger, args) -> int:
    import proses_label

    k = proses_label.Klien(login(log))
    if not args.jalankan:
        p = k.get(f"sales/picklists/{int(args.lanjut.upper().replace('PICK-', ''))}")
        status = sorted({str(i.get('wms_status')) for i in p['items']})
        log.info("MODE UJI: %s berisi %d pesanan, status %s, is_completed=%s. "
                 "Tambahkan --jalankan untuk melanjutkan.", p["picklist_no"],
                 len({i['salesorder_id'] for i in p['items']}), status, p.get("is_completed"))
        return 0
    baris = proses_label.lanjutkan(k, args.lanjut, FOLDER_LABEL_SESI, FILE_RIWAYAT,
                                   nama=args.nama, tag=args.tag, subfolder=args.subfolder)
    log.info("SELESAI: %s", baris)
    return 0


def resi_susulan(log: logging.Logger, args) -> int:
    """Label tambahan untuk pesanan yang saat proses belum dapat resi tapi kini sudah (lihat
    proses_label.resi_susulan()). Bukan proses picklist: tidak membuat folder sesi bernomor;
    label ke label-pengiriman/<hari ini>/SUSULAN. Pesanan yang sudah dibuat susulannya
    dicatat di logs/resi_susulan.jsonl supaya tidak diunduh dua kali."""
    import jurnal_peringatan
    import proses_label

    target = peringatan_resi.baca_target(args.hari)
    jurnal = FOLDER_LOG / "resi_susulan.jsonl"
    sudah = {d.get("pesanan") for d in jurnal_peringatan.baca_baris(jurnal)}
    baru = {p: [n for n in ns if n not in sudah] for p, ns in target.items()}
    baru = {p: ns for p, ns in baru.items() if ns}
    log.info("Resi susulan: %d pesanan di %d picklist (peringatan %d hari terakhir)",
             sum(len(v) for v in baru.values()), len(baru), args.hari)
    status = {n: peringatan_resi.STATUS_SELESAI for ns in target.values() for n in ns if n in sudah}
    if not baru:
        peringatan_resi.simpan_hasil_cek(status)
        return 0
    k = proses_label.Klien(login(log))
    folder = FOLDER_LABEL / datetime.now().strftime("%Y-%m-%d") / "SUSULAN"
    hasil = proses_label.resi_susulan(k, baru, folder, args.jalankan)
    # simpan hasil cek (juga mode uji; hanya membaca Jubelio) -> laporan sesi tidak lagi menyebut pesanan yang sudah beres
    status.update({n: peringatan_resi.STATUS_KOSONG for n in hasil["masih_kosong"]})
    status.update({n: peringatan_resi.STATUS_LANJUT for n in hasil.get("hilang", [])})
    status.update({n: peringatan_resi.STATUS_BATAL for n in hasil["batal"]})
    status.update({b["pesanan"]: (peringatan_resi.STATUS_SELESAI if args.jalankan and b["file"]
                                   else peringatan_resi.STATUS_ADA) for b in hasil["label"]})
    peringatan_resi.simpan_hasil_cek(status)
    for b in hasil["label"]:
        if args.jalankan and b["file"]:
            jurnal_peringatan.tambah_baris(jurnal, {"pesanan": b["pesanan"], "picklist": b["picklist"],
                                                    "file": b["file"], "waktu": datetime.now().isoformat()})
    if args.jalankan:
        _perbarui_excel_resi_susulan(log, hasil, args.hari)
    log.info("SELESAI resi susulan: %d sudah punya resi%s, %d masih kosong, %d batal",
             len(hasil["label"]), "" if args.jalankan else " (mode uji; tambahkan --jalankan untuk unduh)",
             len(hasil["masih_kosong"]), len(hasil["batal"]))
    if hasil["masih_kosong"]:
        log.warning("Masih tanpa resi: %s", ", ".join(hasil["masih_kosong"]))
    return 0


def _perbarui_excel_resi_susulan(log: logging.Logger, hasil: dict, hari: int) -> None:
    """Sesudah label susulan SUNGGUHAN terunduh: perbarui baris tiap picklist di PICKLIST.xlsx sesi asalnya
    (Resi Keluar bertambah, daftar tanpa resi dicoret, warna kuning dihapus kalau sudah sesuai) - lihat
    rekap_master_excel.perbarui_resi_susulan(). Mode uji TIDAK memanggil ini."""
    for picklist, info in hasil.get("per_picklist", {}).items():
        ada = [b["pesanan"] for b in hasil["label"] if b["picklist"] == picklist and b["file"]]
        if not ada and not info["batal"]:
            continue
        rekap_master_excel.perbarui_resi_susulan(FOLDER_LABEL, picklist, ada, info["batal"], info["masih_kosong"], hari)


def pulihkan_sesi_cli(log: logging.Logger, args) -> int:
    """Pemulihan satu sesi (lihat pulihkan_sesi.py): tidak membuat picklist baru. Picklist dikerjakan
    PARALEL (--paralel, bawaan MAKS_WORKER_PARALEL); Excel ditulis berurutan nomor picklist. Hasil ke folder BARU label-pengiriman/<tanggal sesi>/N-PEMULIHAN (dibuat hanya
    saat --jalankan); sesi asal tidak diubah."""
    import proses_label
    import pulihkan_sesi

    folder = FOLDER_LABEL / args.pulihkan_sesi
    if not folder.is_dir():
        log.error("Folder sesi %s tidak ada", folder)
        return 1
    daftar = pulihkan_sesi.daftar_picklist(FOLDER_LOG / "picklist_terhenti.jsonl", folder,
                                           args.pulihkan_sesi)
    log.info("Pemulihan sesi %s: %d picklist%s", args.pulihkan_sesi, len(daftar),
             "" if args.jalankan else " (MODE UJI - tambahkan --jalankan untuk memulihkan)")
    if not daftar:
        return 1
    # Picklist yang sudah LENGKAP di sesi asal cukup disalin (PDF + baris Excel + detail resi), tanpa Jubelio
    salinan: dict[str, dict] = {}
    if not getattr(args, "tanpa_salin", False):
        try:
            terhenti = {d["picklist"]: d.get("alasan") or "Terhenti" for d in peringatan_gagal.daftar_terhenti()}
            tanpa_resi = set(peringatan_resi.baca_target(HARI_CEK_TANPA_RESI))
        except Exception as e:      # noqa: BLE001 - tak bisa memastikan lengkap = semua lewat Jubelio
            log.warning("Jurnal peringatan tak terbaca (%s) - semua picklist dipulihkan lewat Jubelio", e)
        else:
            salinan = pulihkan_sesi.siapkan_salinan(folder, daftar, terhenti, tanpa_resi)
    if salinan:
        log.info("%d dari %d picklist sudah lengkap: cukup DISALIN dari sesi asal (tanpa Jubelio), %d dipulihkan "
                 "lewat Jubelio", len(salinan), len(daftar), len(daftar) - len(salinan))
    klien_cache: list = []
    kunci_klien = threading.Lock()

    def klien():
        with kunci_klien:        # login & Klien hanya dibuat kalau ada picklist yang butuh Jubelio
            if not klien_cache:
                klien_cache.append(proses_label.Klien(login(log)))
            return klien_cache[0]

    tujuan = (pulihkan_sesi.folder_pemulihan(FOLDER_LABEL, args.pulihkan_sesi.split("/")[0])
              if args.jalankan else None)
    if tujuan:
        log.info("Hasil pemulihan ke folder: %s", tujuan)
        # penanda sesi asal: Pilah memakai jam proses sesi ASAL untuk syarat jendela satuan gabungan
        (tujuan / nama_sesi.NAMA_PENANDA_PULIHAN).write_text(
            json.dumps({"asal": args.pulihkan_sesi}), encoding="utf-8")
    pekerja = max(1, min(args.paralel if args.paralel is not None else sumber_daya.paralel_pulih(), 10))
    sumber_daya.turunkan_prioritas()      # pemulihan = pekerjaan latar; jangan memperlambat proses harian/cetak
    log.info("Dikerjakan paralel: %d picklist sekaligus", pekerja)

    def kerja(no: str, v: dict) -> dict:
        paket = salinan.get(no)
        if not args.jalankan:
            if paket:
                return {"total": paket["total"], "ada": paket["resi"], "salin": True}
            total, ada = proses_label.cek_picklist(klien(), no)
            return {"total": total, "ada": ada}
        if paket:
            log.info("=== Salin %s (%s): sudah lengkap, tanpa Jubelio", no, v["nama"])
            return pulihkan_sesi.salin_picklist(folder, tujuan, no, v["nama"], paket)
        log.info("=== Pulihkan %s (%s)", no, v["nama"])
        return proses_label.pulihkan_picklist(
            klien(), no, tujuan, FILE_RIWAYAT, nama=v["nama"], tag=v["tag"], subfolder=v["subfolder"], tulis=False,
            **({"cek_kurir": v["cek_kurir"]} if "cek_kurir" in v else {}))

    urut = list(daftar)
    selesai: dict[str, dict | Exception] = {}
    tertulis = 0       # Excel ditulis berurutan nomor picklist (awalan yang sudah selesai), bukan urutan selesai
    gagal = 0
    with ThreadPoolExecutor(max_workers=pekerja) as ex:
        masa = {ex.submit(kerja, no, v): no for no, v in daftar.items()}
        for f in as_completed(masa):
            no = masa[f]
            try:
                hasil = f.result()
            except Exception as e:      # noqa: BLE001 - picklist lain tetap dipulihkan
                gagal += 1
                selesai[no] = e
                log.error("  GAGAL %s: %s", no, e)
            else:
                selesai[no] = hasil
                if not args.jalankan:
                    log.info("  CEK %s: kini %d/%d (%s)%s", no, hasil["ada"], hasil["total"], daftar[no]["nama"],
                             " - lengkap, akan DISALIN" if hasil.get("salin") else "")
                else:
                    log.info("  OK %s: resi %s/%s%s%s", no, hasil["Resi Keluar"], hasil["Total Pesanan"],
                             " (disalin)" if no in salinan else "",
                             f" - belum dapat resi: {', '.join(hasil['Tanpa Resi'])}" if hasil["Tanpa Resi"] else "")
            while args.jalankan and tertulis < len(urut) and urut[tertulis] in selesai:
                h = selesai[urut[tertulis]]
                if isinstance(h, dict):
                    proses_label.tulis_hasil_pulihan(tujuan, h, FILE_RIWAYAT)
                else:       # gagal tetap tercatat (baris kuning), tidak hilang diam-diam dari Excel
                    no = urut[tertulis]
                    total = pulihkan_sesi.total_pesanan(folder, no)
                    rekap_master_excel.catat(tujuan, {
                        "Waktu": datetime.now().strftime("%d-%m-%Y %H:%M"), "SKU": daftar[no]["nama"],
                        "No Picklist": no, "Total Pesanan": total,
                        "Catatan": f"GAGAL dipulihkan: {h}"})
                tertulis += 1
    if args.jalankan:
        log.info("SELESAI pemulihan sesi %s -> %s: %d picklist, %d gagal", args.pulihkan_sesi,
                 tujuan.name, len(daftar), gagal)
    return 1 if gagal else 0


def upload_faktur_iresis(log: logging.Logger, args) -> int:
    """Langkah UPLOAD IRESIS (akhir tiap TIPE proses-harian.bat): unduh 'Daftar Penjualan
    Faktur' lalu upload ke IRESIS. Kegagalan TIDAK menghentikan TIPE - dicetak mencolok lewat
    cetak_bermasalah() (juga muncul lagi di rekap waktu) dan exit code 1. Mode uji (tanpa
    --jalankan): hanya unduh, upload tidak dilakukan."""
    import iresis
    import jubelio

    username = os.environ.get("IRESIS_USERNAME")
    password = os.environ.get("IRESIS_PASSWORD")
    if args.jalankan and not (username and password):
        log.error("IRESIS_USERNAME / IRESIS_PASSWORD belum diisi di file .env")
        cetak_bermasalah([{"SKU": "UPLOAD IRESIS", "Catatan": "GAGAL: IRESIS_USERNAME/"
                           "IRESIS_PASSWORD belum diisi di .env"}], "PERHATIAN: UPLOAD IRESIS GAGAL")
        return 1
    hari_ini = datetime.now().date()
    try:
        dari_faktur, dari_pesanan, sampai = rentang_laporan_iresis(args, hari_ini)
    except ValueError as e:
        log.error("Rentang laporan IRESIS tidak valid: %s", e)
        return 1
    laporan = [("Faktur", jubelio.ambil_url_faktur, dari_faktur, "daftar_penjualan_faktur"),
               ("Pesanan", jubelio.ambil_url_pesanan, dari_pesanan, "daftar_penjualan_pesanan")]
    gagal = False
    upload_ok = False
    token = None
    for nama, ambil_url, dari, awalan in laporan:
        # tiap laporan berdiri sendiri: gagalnya faktur tidak membatalkan upload pesanan
        try:
            token = token or login(log)
            log.info("Meminta URL laporan Daftar Penjualan %s %s s.d. %s", nama, dari, sampai)
            url = ambil_url(token, dari, sampai)
            file = jubelio.unduh_excel(token, url, FOLDER_FAKTUR, awalan=awalan)
            log.info("%s diunduh: %s", nama, file.name)
            if not args.jalankan:
                log.info("MODE UJI - upload %s ke IRESIS (%s) tidak dilakukan. Tambahkan "
                         "--jalankan untuk upload.", nama.lower(), iresis._url_dasar())
                continue
            log.info("Upload %s ke IRESIS", file.name)
            ringkasan = iresis.unggah(file, username, password)
        except Exception as e:   # noqa: BLE001 - catat semua kegagalan, jangan hentikan TIPE
            log.exception("GAGAL upload %s ke IRESIS: %s", nama.lower(), e)
            cetak_bermasalah([{"SKU": "UPLOAD IRESIS", "Catatan": f"GAGAL ({nama}): {e}"}],
                             "PERHATIAN: UPLOAD IRESIS GAGAL")
            gagal = True
            continue
        log.info("IRESIS (%s): %s", nama.lower(), ringkasan)
        upload_ok = True
    if upload_ok:
        # --dari: kolom SCAN diisi untuk semua folder sesi sejak tanggal itu
        hari_scan = (hari_ini - dari_faktur).days + 1 if getattr(args, "dari", None) else args.hari
        gagal = isi_scan_picklist(log, username, password, hari_scan, hari_ini) or gagal
    return 1 if gagal else 0


def isi_scan_picklist(log: logging.Logger, username: str, password: str, hari: int,
                      hari_ini) -> bool:
    """Setelah upload: isi kolom P (SCAN) PICKLIST.xlsx dari laporan Total Picklist IRESIS untuk
    folder sesi `hari` hari terakhir. Mengembalikan True kalau GAGAL (tidak menghentikan TIPE)."""
    import iresis

    dari = hari_ini - timedelta(days=max(hari, 1) - 1)
    try:
        total = iresis.ambil_total_picklist(iresis.login(username, password), dari,
                                            datetime.now())
        berubah = 0
        for h in range(max(hari, 1)):
            folder_tgl = FOLDER_LABEL / str(dari + timedelta(days=h))
            for folder in sorted(folder_tgl.glob("*")) if folder_tgl.is_dir() else []:
                berubah += rekap_master_excel.isi_scan(folder, total)
        log.info("IRESIS: kolom SCAN PICKLIST.xlsx diisi/diperbarui di %d baris (laporan %d "
                 "picklist)", berubah, len(total))
        return False
    except Exception as e:   # noqa: BLE001 - jangan hentikan TIPE
        log.exception("GAGAL mengisi SCAN dari IRESIS: %s", e)
        cetak_bermasalah([{"SKU": "UPLOAD IRESIS", "Catatan": f"GAGAL (isi SCAN picklist): {e}"}],
                         "PERHATIAN: UPLOAD IRESIS GAGAL")
        return True


if __name__ == "__main__":
    sys.exit(jalankan_cli())
