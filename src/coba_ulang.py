"""Percobaan ulang OTOMATIS di akhir tiap TIPE: setelah semua langkah selesai (sebelum rekap
waktu), picklist yang TERHENTI/GAGAL selama TIPE itu (mis. gagal unduh label PDF, lihat
peringatan_gagal.catat_terhenti()) dilanjutkan SEKALI LAGI lewat `main.py --lanjut ... --jalankan`
- sama dengan tombol "Download ulang" di UI, tapi tanpa menunggu operator.

Dipakai menu_konsol.py dan jalankan_harian.py (satu perilaku). Hanya picklist op "tambah"
(benar-benar gagal) sejak awal TIPE yang dicoba; picklist yatim ("dibuat" tanpa catatan) tidak,
karena bisa saja masih diproses perangkat/proses lain. Mode uji tidak mencoba apa pun.
Satu kali saja per picklist: yang masih gagal tetap tercatat dan muncul di rekap akhir.

Sesudah ada download ulang, laporan faktur & pesanan Jubelio HARI INI saja diunggah ulang ke
IRESIS (upload_ulang_iresis(); juga dipakai tombol "Download ulang" UI & `--lanjut` manual) supaya
data pesanan yang tadi gagal ditarik resi/PDF-nya ikut terbarui. Menu tanpa IRESIS (MALAM)
melewatinya; jendela 20.00-05.00 tetap dilewati main.py.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import jam_instant
import peringatan_gagal

SRC = Path(__file__).resolve().parent
FOLDER_LOG = SRC.parent / "logs"
NAMA_LANGKAH = "COBA ULANG GAGAL"
NAMA_UPLOAD_ULANG = "UPLOAD ULANG IRESIS (HARI INI)"


def perintah_lanjut(d: dict) -> list[str]:
    """Argumen lengkap `main.py --lanjut ... --jalankan` untuk satu item daftar_terhenti()."""
    p = [sys.executable, str(SRC / "main.py"), "--lanjut", d["picklist"], "--nama", d["nama"]]
    if d.get("tag"):
        p += ["--tag", d["tag"]]
    if d.get("subfolder"):
        p += ["--subfolder", d["subfolder"]]
    return p + ["--sesi", d["sesi"], "--jalankan"]


def perintah_upload_iresis(hari_ini: date | None = None) -> list[str]:
    """Upload ulang faktur & pesanan tanggal hari ini saja. --tanpa-cek-sisa: penjaga pesanan tak
    tersentuh sudah jalan di langkah IRESIS TIPE-nya, jangan dicatat dua kali."""
    tanggal = (hari_ini or date.today()).isoformat()
    return [sys.executable, str(SRC / "main.py"), "--upload-iresis", "--tanpa-cek-sisa",
            "--dari", tanggal, "--sampai", tanggal, "--jalankan"]


def upload_ulang_iresis(jalankan_proses, cetak=print) -> bool:
    """Jalankan upload ulang. True kalau prosesnya berhasil (kegagalan upload juga muncul di rekap
    akhir lewat peringatan_gagal, ditulis main.py)."""
    cetak("")
    cetak(f"=== {NAMA_UPLOAD_ULANG} ===")
    perintah = perintah_upload_iresis()
    try:
        kode = jalankan_proses(perintah)
    except OSError as e:
        cetak(f"GAGAL menjalankan: {e}")
        kode = -1
    if kode != 0:
        cetak(f"{NAMA_UPLOAD_ULANG} GAGAL - jalankan manual: .\\bat\\jalankan.bat "
              + " ".join(perintah[2:]))
    return kode == 0


def terhenti_sejak(awal: float) -> list[dict]:
    """Picklist gagal (bukan yatim) yang tercatat sejak `awal`, urut paling lama dulu."""
    peringatan_gagal.atur_folder(FOLDER_LOG)
    return sorted((d for d in peringatan_gagal.daftar_terhenti()
                   if d.get("op") == "tambah" and d.get("epoch", 0) >= awal),
                  key=lambda d: d.get("epoch", 0))


def langkah_pulih(awal: float, akhir: float) -> bool:
    """True kalau langkah gagal yang berjalan antara `awal` dan `akhir` kini sudah beres: semua
    picklist gagalnya berhasil dilanjutkan (dipakai untuk memperbarui status langkah)."""
    peringatan_gagal.atur_folder(FOLDER_LOG)
    return peringatan_gagal.semua_pulih(awal, akhir)


def jalankan(awal: float, uji: bool, jalankan_proses, cetak=print,
             iresis: bool = True) -> tuple[int, int]:
    """Coba ulang sekali picklist gagal sejak `awal`. `jalankan_proses(argumen) -> kode`.
    Kalau ada yang dicoba dan `iresis`, sesudahnya upload ulang IRESIS hari ini.
    Mengembalikan (dicoba, pulih)."""
    if uji:
        return 0, 0
    antrean = terhenti_sejak(awal)
    if not jam_instant.boleh():      # resi SPX Instant tidak boleh diminta di luar jam prosesnya
        for d in [d for d in antrean if d.get("subfolder") == jam_instant.SUBFOLDER]:
            antrean.remove(d)
            cetak(f"{d['picklist']} (SPX Instant) TIDAK dicoba ulang: di luar jam {jam_instant.RENTANG} "
                  "- tangani manual")
    if not antrean:
        return 0, 0
    cetak("")
    cetak(f"=== {NAMA_LANGKAH}: {len(antrean)} picklist gagal/terhenti dicoba sekali lagi ===")
    pulih = 0
    for i, d in enumerate(antrean, 1):
        cetak(f"--- {i}/{len(antrean)} {d['picklist']} ({d.get('nama')}) ---")
        try:
            kode = jalankan_proses(perintah_lanjut(d))
        except OSError as e:
            cetak(f"GAGAL menjalankan: {e}")
            kode = -1
        if kode == 0:
            pulih += 1
        else:
            cetak(f"{d['picklist']} masih gagal (lihat peringatan di rekap akhir)")
    cetak(f"{NAMA_LANGKAH}: {pulih}/{len(antrean)} berhasil dilanjutkan.")
    if iresis:      # juga kalau semua masih gagal: resi bisa sudah keluar walau PDF-nya gagal
        upload_ulang_iresis(jalankan_proses, cetak)
    return len(antrean), pulih
