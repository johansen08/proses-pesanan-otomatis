"""Sumber daya PC (RAM) untuk menjaga proses paralel tetap ringan di PC ber-RAM kecil (8 GB).

- `mode_hemat()`   : True kalau RAM fisik <= `BATAS_RAM_HEMAT_MB` (env `MODE_HEMAT=1|0` memaksa).
- `paralel_pulih()`: jumlah picklist pemulihan bersamaan (bawaan 5; mode hemat 3).
- `turunkan_prioritas()`: proses ini jadi BELOW_NORMAL supaya pekerjaan berat latar (pilah/pulih) tidak
  memperlambat proses harian & cetak yang sedang berjalan.
- `periksa_ram_cukup()`: tolak memulai pekerjaan berat bila RAM bebas < `RAM_BEBAS_MIN_MB` (env bisa diubah).
Hanya stdlib (modul ini diimpor server UI & print_spesial; jangan menambah impor berat).
"""
from __future__ import annotations

import ctypes
import os
import sys

BATAS_RAM_HEMAT_MB = 8704          # 8,5 GB: PC "8 GB" melapor sedikit di bawah/atas 8192 MB
PARALEL_PULIH_BAWAAN = 5
PARALEL_PULIH_HEMAT = 3
RAM_BEBAS_MIN_MB = 600             # di bawah ini pilah/pulih baru ditolak (sistem sudah hampir swap)
BELOW_NORMAL_PRIORITY_CLASS = 0x00004000


class _StatusMemori(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]


def ram_mb() -> tuple[int, int] | None:
    """(total, bebas) dalam MB; None kalau tidak bisa dibaca (bukan Windows)."""
    if sys.platform != "win32":
        return None
    try:
        s = _StatusMemori()
        s.dwLength = ctypes.sizeof(_StatusMemori)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)):
            return None
        return int(s.ullTotalPhys // 1048576), int(s.ullAvailPhys // 1048576)
    except (OSError, AttributeError):
        return None


def mode_hemat() -> bool:
    paksa = os.environ.get("MODE_HEMAT", "").strip()
    if paksa in ("0", "1"):
        return paksa == "1"
    ram = ram_mb()
    return bool(ram and ram[0] <= BATAS_RAM_HEMAT_MB)


def paralel_pulih() -> int:
    return PARALEL_PULIH_HEMAT if mode_hemat() else PARALEL_PULIH_BAWAAN


def turunkan_prioritas() -> bool:
    """Proses ini -> BELOW_NORMAL (Windows). True kalau berhasil; gagal/bukan Windows = diam saja."""
    if sys.platform != "win32":
        return False
    try:
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        return bool(k.SetPriorityClass(k.GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS))
    except (OSError, AttributeError):
        return False


def periksa_ram_cukup(pekerjaan: str) -> None:
    """RuntimeError kalau RAM bebas < batas (env RAM_BEBAS_MIN_MB; 0 = nonaktif). RAM tak terbaca = lolos."""
    try:
        batas = int(os.environ.get("RAM_BEBAS_MIN_MB", RAM_BEBAS_MIN_MB))
    except ValueError:
        batas = RAM_BEBAS_MIN_MB
    ram = ram_mb()
    if batas > 0 and ram and ram[1] < batas:
        raise RuntimeError(f"RAM bebas tinggal {ram[1]} MB (minimal {batas} MB) - {pekerjaan} ditunda. "
                           "Tutup aplikasi/tab yang tidak dipakai lalu coba lagi.")
