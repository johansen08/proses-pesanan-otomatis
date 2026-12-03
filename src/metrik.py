"""Metrik & log terstruktur (JSONL) untuk telusur masalah dan analisis performa.

Log teks biasa (`logs/run_YYYY-MM.log`) enak dibaca orang tapi sulit dihitung. File ini melengkapinya dengan
SATU baris JSON per kejadian yang mengukur: berapa lama, berhasil/tidak, galatnya apa, dan konteks lengkap
(sesi, picklist, SKU, jumlah pesanan, ...). Dari sini `analisis_metrik.py` menghitung rata-rata/median/p95 per
proses, mendeteksi kejadian yang jauh di atas biasanya (anomali), dan membandingkan dua periode (sebelum/sesudah
optimasi).

File: `logs/metrik-YYYY-MM.jsonl` (satu file per bulan). Baris:
    {"v": 1, "waktu": "2026-12-03T10:45:12+07:00", "mulai": 1764..., "epoch": 1764..., "pid": 123,
     "perangkat": "PC-KANTOR", "sesi": "2026-12-03/1", "jenis": "fase", "nama": "pdf", "durasi_s": 12.3,
     "ok": true, "galat": null | {"tipe": "ProsesError", "pesan": "..."}, "ctx": {...}}

`jenis` yang dipakai program: tipe, langkah, main, fase, picklist, http_lambat, excel, gdrive, laporan.
Tanpa `atur_folder()` semua fungsi di sini TIDAK menulis apa pun (aman untuk tes). Menulis metrik tidak pernah
boleh menggagalkan proses utama: semua galat tulis ditelan.
"""
from __future__ import annotations

import json
import logging
import os
import socket
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

log = logging.getLogger("sku-spesial")

VERSI = 1
ENV_SESI = "LABEL_SESI_DIR"
MAKS_PESAN = 500             # pesan galat dipotong supaya satu baris tidak membengkak

_folder: Path | None = None
_lock = threading.Lock()
_perangkat = os.environ.get("PERANGKAT") or socket.gethostname()


def atur_folder(folder_log: Path | None) -> None:
    """None = matikan penulisan (bawaan; dipakai tes)."""
    global _folder
    _folder = Path(folder_log) if folder_log else None


def nama_file(epoch: float | None = None, folder: Path | None = None) -> Path | None:
    f = folder or _folder
    if f is None:
        return None
    return Path(f) / f"metrik-{datetime.fromtimestamp(epoch or time.time()):%Y-%m}.jsonl"


def _ringkas_galat(galat) -> dict | None:
    if galat is None or galat is False:
        return None
    if isinstance(galat, BaseException):
        return {"tipe": type(galat).__name__, "pesan": str(galat)[:MAKS_PESAN]}
    return {"tipe": "str", "pesan": str(galat)[:MAKS_PESAN]}


def _aman(nilai):
    """Nilai konteks yang tidak bisa jadi JSON diubah ke teks (Path, set, dsb)."""
    if isinstance(nilai, (str, int, float, bool)) or nilai is None:
        return nilai
    if isinstance(nilai, dict):
        return {str(k): _aman(v) for k, v in nilai.items()}
    if isinstance(nilai, (list, tuple, set)):
        return [_aman(v) for v in nilai]
    return str(nilai)


def catat(jenis: str, nama: str, durasi_s: float | None = None, ok: bool = True, galat=None,
          mulai: float | None = None, **ctx) -> dict | None:
    """Tulis satu kejadian. `durasi_s` None = kejadian tanpa durasi (mis. peringatan). Mengembalikan baris
    yang ditulis (atau None kalau penulisan mati/gagal). Tidak pernah melempar error."""
    sekarang = time.time()
    baris = {"v": VERSI,
             "waktu": datetime.fromtimestamp(sekarang).astimezone().isoformat(timespec="seconds"),
             "mulai": round(mulai if mulai is not None else sekarang - (durasi_s or 0.0), 3),
             "epoch": round(sekarang, 3), "pid": os.getpid(), "perangkat": _perangkat,
             "sesi": os.environ.get(ENV_SESI) or None, "jenis": jenis, "nama": nama,
             "durasi_s": None if durasi_s is None else round(float(durasi_s), 3),
             "ok": bool(ok), "galat": _ringkas_galat(galat), "ctx": _aman(ctx)}
    f = nama_file(sekarang)
    if f is None:
        return None
    try:
        teks = json.dumps(baris, ensure_ascii=False) + "\n"
        with _lock:
            f.parent.mkdir(parents=True, exist_ok=True)
            with open(f, "a", encoding="utf-8") as h:
                h.write(teks)
        return baris
    except (OSError, TypeError, ValueError) as e:
        log.debug("Metrik tidak tertulis: %s", e)
        return None


@contextmanager
def ukur(jenis: str, nama: str, **ctx):
    """Ukur blok kode: tulis satu kejadian berisi durasi, ok, dan galat (kalau blok melempar; galatnya
    dilempar ulang). Yang di-yield adalah dict konteks yang boleh diisi di dalam blok (hasil, jumlah, dll)."""
    konteks = dict(ctx)
    awal_epoch, awal = time.time(), time.monotonic()
    try:
        yield konteks
    except BaseException as e:
        catat(jenis, nama, time.monotonic() - awal, ok=False, galat=e, mulai=awal_epoch, **konteks)
        raise
    catat(jenis, nama, time.monotonic() - awal, ok=konteks.pop("_ok", True), mulai=awal_epoch, **konteks)


def baca(sejak: float | None = None, sampai: float | None = None, folder: Path | None = None,
         jenis: str | None = None) -> list[dict]:
    """Semua kejadian di `folder` (bawaan folder aktif) pada rentang epoch [sejak, sampai]; baris rusak dilewati.
    Membaca semua file bulanan yang bersinggungan dengan rentang."""
    f = folder or _folder
    if f is None or not Path(f).is_dir():
        return []
    hasil: list[dict] = []
    for berkas in sorted(Path(f).glob("metrik-*.jsonl")):
        try:
            isi = berkas.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for baris in isi:
            try:
                d = json.loads(baris)
            except ValueError:
                continue
            e = d.get("epoch", 0)
            if (sejak is not None and e < sejak) or (sampai is not None and e > sampai):
                continue
            if jenis and d.get("jenis") != jenis:
                continue
            hasil.append(d)
    return hasil
