"""Jendela waktu Transfer Stok: pesanan TIDAK boleh diproses (picklist/picking/resi/label)
karena stok sedang dipindahkan antar gudang/rak. Dipakai `main.py` (--jalankan/--lanjut) dan
`jalankan_harian.py` (UI). Mode uji (read-only) tidak terpengaruh."""
from __future__ import annotations

import os
import time
from datetime import datetime, time as jam

# (mulai, selesai) WIB, batas dalam: mulai <= sekarang < selesai
JENDELA = [
    (jam(7, 50), jam(8, 0)),
    (jam(9, 0), jam(9, 10)),
    (jam(11, 0), jam(11, 10)),
    (jam(13, 0), jam(13, 10)),
    (jam(15, 0), jam(15, 10)),
    (jam(16, 0), jam(16, 10)),
]


def jendela_aktif(sekarang: datetime | None = None) -> tuple[jam, jam] | None:
    """Jendela Transfer Stok yang sedang berlangsung, atau None."""
    t = (sekarang or datetime.now()).time().replace(second=0, microsecond=0)
    for mulai, selesai in JENDELA:
        if mulai <= t < selesai:
            return mulai, selesai
    return None


def pesan(sekarang: datetime | None = None) -> str | None:
    """Teks peringatan kalau sedang jendela Transfer Stok, selain itu None."""
    j = jendela_aktif(sekarang)
    if not j:
        return None
    return (f"WAKTU TRANSFER STOK ({j[0]:%H.%M}-{j[1]:%H.%M}) - JANGAN PROSES PESANAN.\n"
            f"Tunggu sampai jam {j[1]:%H.%M}, lalu jalankan lagi.")


ENV_TANPA_TUNGGU = "TRANSFER_STOK_TUNGGU"   # "0" = perilaku lama: langsung ditolak, tidak menunggu
JEDA_TUNGGU_S = 5
JEDA_LOG_S = 60


def mau_tunggu() -> bool:
    return os.environ.get(ENV_TANPA_TUNGGU, "1").strip() != "0"


def tunggu_selesai(log=None, *, sekarang=None, tidur=None) -> float:
    """Kalau sedang jendela Transfer Stok: TUNGGU sampai jendela selesai (bukan gagal), lalu kembali.
    Insiden 2026-12-15: langkah SPX gagal dalam detik karena kena jendela 11.00-11.10 dan semua
    percobaan ulang otomatis ikut terbuang. Mengembalikan detik yang ditunggu (0 = tidak menunggu).
    `sekarang`/`tidur` bisa ditiru tes."""
    sekarang = sekarang or datetime.now
    tidur = tidur or time.sleep
    j = jendela_aktif(sekarang())
    if not j:
        return 0.0
    if log:
        log.warning("WAKTU TRANSFER STOK (%s-%s): menunggu sampai %s, lalu proses dilanjutkan otomatis.",
                    f"{j[0]:%H.%M}", f"{j[1]:%H.%M}", f"{j[1]:%H.%M}")
    mulai = time.monotonic()
    terakhir_log = mulai
    while (j := jendela_aktif(sekarang())):
        tidur(JEDA_TUNGGU_S)
        if log and time.monotonic() - terakhir_log >= JEDA_LOG_S:
            terakhir_log = time.monotonic()
            log.info("  masih menunggu Transfer Stok selesai jam %s ...", f"{j[1]:%H.%M}")
    lama = time.monotonic() - mulai
    if log:
        log.info("Transfer Stok selesai - melanjutkan proses (menunggu %.0f detik).", lama)
    return lama


def popup(teks: str) -> None:
    """Pop up Windows (selalu di atas). Gagal/bukan Windows: diam saja (pesan tetap dicetak di log)."""
    try:
        import ctypes
        # MB_OK | MB_ICONWARNING | MB_SYSTEMMODAL | MB_SETFOREGROUND | MB_TOPMOST
        ctypes.windll.user32.MessageBoxW(0, teks, "Transfer Stok", 0x0 | 0x30 | 0x1000 | 0x10000 | 0x40000)
    except Exception:
        pass
