"""Pop up "WAJIB CEK" setiap kali satu proses pesanan (satu TIPE/job) selesai.

Menampilkan 2 angka dari daftar "Siap Proses" Jubelio (SEMUA channel/kurir, read-only), diambil
SEGAR sesudah semua langkah selesai (bukan dari snapshot_siap_proses):
  1. Total pesanan yang BATAS KIRIM-nya hari ini (termasuk yang sudah lewat).
  2. Total pesanan yang TANGGAL PESANAN-nya kemarin (transaction_date, WIB).
Dipanggil paling akhir oleh rekap_waktu.py, jadi berlaku untuk menu konsol (bat\\proses-*.bat,
termasuk mode uji) dan menu Harian/Event di UI. Bisa juga manual: `python src/wajib_cek.py`.

Batas kirim (sniff 2026-11-26): API ready-to-process tidak memberi tanggal batas kirim, hanya
`due_date_minute` = SISA menit sampai batas kirim saat data diambil (web Jubelio menampilkannya
sebagai "1 Hari 8 Jam 32 Menit"), jadi tanggalnya = waktu ambil + sisa menit. Nilai 0 terlihat
pada Lazada berstatus Pending yang baru dipesan (web mengosongkan kolomnya): BUKAN lewat batas,
tapi "tanpa info batas kirim" - ditampilkan terpisah supaya dicek manual, tidak dibuang diam-diam.
Nilai negatif (belum pernah terlihat di sniff) dianggap sudah lewat batas.

Pop up berjalan di proses TERPISAH (lepas dari proses pemanggil): proses harian/job UI selesai
tanpa menunggu tombol OK, dan pop up tetap tampil walau jendela cmd ditutup.
Kegagalan apa pun tidak menggagalkan TIPE; pop up tetap muncul berisi ajakan CEK MANUAL supaya
tidak adanya angka tidak disangka "aman".
"""
from __future__ import annotations

import argparse
import logging
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import jubelio
import proses_label

log = logging.getLogger("sku-spesial")

ROOT = Path(__file__).resolve().parent.parent
WIB = proses_label.WIB
JUDUL_POPUP = "WAJIB CEK"
# due_date_minute dibulatkan Jubelio dan waktu ambil kita tidak persis sama dengan waktu
# hitung server: batas kirim 23.59 bisa terhitung 00.00 besoknya. Dimundurkan sedikit.
TOLERANSI_BATAS = timedelta(minutes=2)


def _sisa_menit(o: dict) -> int | None:
    """Sisa menit ke batas kirim; None = Jubelio tidak memberi info (kosong atau 0)."""
    try:
        menit = int(float(o.get("due_date_minute")))
    except (TypeError, ValueError):
        return None
    return menit or None


def hitung(pesanan: list[dict], sekarang: datetime) -> dict:
    """Murni logika data (tanpa API). `sekarang` = waktu data diambil (ber-zona waktu).
    Pesanan yang muncul dobel (daftar bergeser saat berpindah halaman) dihitung sekali."""
    sekarang = sekarang.astimezone(WIB)
    hari_ini = sekarang.date()
    kemarin = hari_ini - timedelta(days=1)
    unik: dict = {}
    for i, o in enumerate(pesanan):
        unik[o.get("salesorder_id") or o.get("salesorder_no") or f"baris-{i}"] = o

    h = {"total": len(unik), "batas_hari_ini": 0, "lewat_batas": 0, "tanpa_batas": 0,
         "kemarin": 0, "sebelum_kemarin": 0, "waktu": sekarang}
    for o in unik.values():
        menit = _sisa_menit(o)
        if menit is None:
            h["tanpa_batas"] += 1
        elif menit < 0:
            h["lewat_batas"] += 1
            h["batas_hari_ini"] += 1
        elif (sekarang + timedelta(minutes=menit) - TOLERANSI_BATAS).date() <= hari_ini:
            h["batas_hari_ini"] += 1
        waktu = proses_label.waktu_pesan(o)
        if waktu is not None:
            if waktu.date() == kemarin:
                h["kemarin"] += 1
            elif waktu.date() < kemarin:
                h["sebelum_kemarin"] += 1
    return h


def teks_hasil(h: dict, judul: str = "") -> str:
    waktu = h["waktu"]
    kemarin = waktu - timedelta(days=1)
    baris = [f"Proses {judul} selesai.".replace("  ", " "),
             f"Data Siap Proses Jubelio jam {waktu:%H.%M} ({waktu:%d/%m/%Y})",
             "",
             f"Total Pesanan Batas Kirim HARI INI ({waktu:%d/%m}): {h['batas_hari_ini']}"]
    if h["lewat_batas"]:
        baris.append(f"   termasuk SUDAH LEWAT batas kirim: {h['lewat_batas']}")
    baris += ["", f"Total Pesanan Tanggal Pesanan KEMARIN ({kemarin:%d/%m}): {h['kemarin']}"]
    catatan = []
    if h["sebelum_kemarin"]:
        catatan.append(f"Ada juga pesanan SEBELUM kemarin yang masih Siap Proses: "
                       f"{h['sebelum_kemarin']}")
    if h["tanpa_batas"]:
        catatan.append(f"Tanpa info batas kirim (cek manual di Jubelio): {h['tanpa_batas']}")
    if catatan:
        baris += ["", *catatan]
    baris += ["", f"Total semua pesanan Siap Proses: {h['total']}"]
    return "\n".join(baris)


def teks_gagal(sebab: str, judul: str = "") -> str:
    return "\n".join([
        f"Proses {judul} selesai.".replace("  ", " "), "",
        "GAGAL mengambil data pesanan dari Jubelio.",
        "CEK MANUAL di Jubelio (Siap Proses):",
        "- pesanan yang batas kirimnya HARI INI",
        "- pesanan yang tanggal pesanannya KEMARIN", "",
        f"Sebab: {sebab[:300]}"])


def ambil_pesanan() -> list[dict]:
    """Login lalu ambil SEMUA pesanan Siap Proses tanpa filter channel/kurir (read-only)."""
    import main

    main.muat_env(ROOT / ".env")
    email = os.environ.get("JUBELIO_EMAIL")
    password = os.environ.get("JUBELIO_PASSWORD")
    if not email or not password:
        raise jubelio.JubelioError("JUBELIO_EMAIL / JUBELIO_PASSWORD belum diisi di file .env")
    k = proses_label.Klien(jubelio.login(email, password))
    return proses_label._ambil_pesanan_channel_mentah(k, None, None)


def tampilkan_dialog(teks: str) -> None:
    """Pop up Windows (selalu di atas); memblokir sampai OK. Dijalankan di proses pop up."""
    import ctypes
    # MB_OK | MB_ICONWARNING | MB_SYSTEMMODAL | MB_SETFOREGROUND | MB_TOPMOST
    ctypes.windll.user32.MessageBoxW(0, teks, JUDUL_POPUP, 0x0 | 0x30 | 0x1000 | 0x10000 | 0x40000)


def popup(teks: str, luncurkan=subprocess.Popen) -> bool:
    """Tampilkan pop up lewat proses terpisah tanpa menunggu ditutup. False kalau tidak bisa
    (bukan Windows/gagal meluncurkan): teksnya tetap sudah tercetak di log."""
    if os.name != "nt":
        return False
    # pythonw = tanpa jendela konsol tambahan
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    program = str(pythonw if pythonw.exists() else sys.executable)
    try:
        # ketiga std handle WAJIB dilepas: kalau pop up mewarisi pipe stdout, job di UI
        # (jalankan_harian) menunggu sampai tombol OK ditekan.
        luncurkan([program, str(Path(__file__).resolve()), "--popup", teks],
                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                  close_fds=True,
                  creationflags=(getattr(subprocess, "CREATE_NO_WINDOW", 0)
                                 | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)))
    except OSError as e:
        log.warning("Pop up %s tidak bisa ditampilkan: %s", JUDUL_POPUP, e)
        return False
    return True


def jalankan(judul: str = "", ambil=ambil_pesanan, tampil_popup=popup, cetak=print,
             sekarang=None) -> dict | None:
    """Ambil data, cetak ke log, dan tampilkan pop up. Tidak pernah melempar error; None kalau
    data gagal diambil (pop up berisi ajakan cek manual)."""
    h = None
    try:
        # waktu dicatat SEBELUM mengambil data: sisa menit dihitung server saat request
        waktu = sekarang or datetime.now(WIB)
        h = hitung(ambil(), waktu)
        teks = teks_hasil(h, judul)
    except (Exception, SystemExit) as e:   # noqa: BLE001 - tidak boleh menggagalkan TIPE
        teks = teks_gagal(str(e) or type(e).__name__, judul)
    try:
        cetak("")
        cetak("=" * 60)
        cetak(f"  {JUDUL_POPUP}")
        cetak("=" * 60)
        for baris in teks.split("\n"):
            cetak(f"  {baris}")
        cetak("=" * 60)
    except (OSError, UnicodeError) as e:
        log.warning("Teks %s tidak bisa dicetak: %s", JUDUL_POPUP, e)
    try:
        tampil_popup(teks)
    except Exception as e:   # noqa: BLE001
        log.warning("Pop up %s tidak bisa ditampilkan: %s", JUDUL_POPUP, e)
    return h


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--judul", default="", help="nama proses yang baru selesai (mis. 'TIPE 1')")
    ap.add_argument("--tanpa-popup", action="store_true", help="hanya cetak angkanya")
    ap.add_argument("--popup", metavar="TEKS", help=argparse.SUPPRESS)   # dipakai popup()
    args = ap.parse_args(argv)
    if args.popup is not None:
        tampilkan_dialog(args.popup)
        return 0
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    tampil = (lambda teks: False) if args.tanpa_popup else popup
    return 0 if jalankan(args.judul, tampil_popup=tampil) is not None else 1


if __name__ == "__main__":
    sys.exit(main())
