"""Ketahanan jaringan: ulangi request yang gagal karena koneksi putus sesaat (wifi berganti,
sinyal naik-turun) supaya satu kedipan koneksi tidak menggagalkan satu langkah/picklist penuh.

Satu pembungkus untuk SEMUA jalur HTTP (`jubelio.py`, `proses_label.Klien`, `iresis.py`):
`kirim_tahan_putus(panggil, idempoten=...)`.

- Batas tunggu total per request `BATAS_TUNGGU_S` (120 dtk) DAN maks `MAKS_COBA` percobaan.
- Jeda bertahap (`jeda_awal` x2 tiap percobaan, maks `JEDA_MAKS_S`) + jitter, supaya banyak pekerja
  paralel tidak mengulang serempak. Selama koneksi masih mati (cek ringan `koneksi_hidup()`),
  program menunggu pulih tanpa memakai jatah percobaan.
- Request yang MENGUBAH data (`idempoten=False`, mis. buat picklist) hanya diulang kalau pasti
  belum sampai ke server (gagal menyambung / DNS). Kalau putus SETELAH terkirim (read timeout,
  RemoteDisconnected, reset) hasilnya tidak pasti: dilempar `HasilTidakPasti` supaya pemanggil
  memeriksa status dulu sebelum mengulang - bukan mengulang buta (risiko picklist/resi ganda).
- Tiap episode gangguan dicatat ke `logs/gangguan_jaringan.jsonl` (bahan laporan sesi).
"""
import json
import logging
import random
import socket
import time
from datetime import datetime
from pathlib import Path

import requests
import urllib3

log = logging.getLogger("sku-spesial")

BATAS_TUNGGU_S = 120        # total menunggu satu request pulih (user: "sampai 2 menit")
MAKS_COBA = 8
JEDA_AWAL_S = 2
JEDA_MAKS_S = 15
JITTER = 0.2                # +0-20% pada tiap jeda
JEDA_CEK_KONEKSI_S = 2
TIMEOUT_CEK_KONEKSI_S = 3.0

# Cek koneksi: cukup SATU yang tersambung (jaringan hidup walau Jubelio sendiri sedang bermasalah).
TARGET_BAWAAN = [("open.jubelio.com", 443), ("1.1.1.1", 443), ("8.8.8.8", 443)]

# Galat yang dianggap gangguan jaringan (SSLError, ProxyError, ConnectTimeout, ReadTimeout adalah
# turunan ConnectionError/Timeout). ChunkedEncodingError = respons terpotong di tengah jalan.
GALAT_JARINGAN = (requests.exceptions.ConnectionError, requests.exceptions.Timeout,
                  requests.exceptions.ChunkedEncodingError)

_GALAT_BELUM_TERKIRIM = tuple(
    getattr(urllib3.exceptions, nama) for nama in ("NewConnectionError", "NameResolutionError")
    if hasattr(urllib3.exceptions, nama)) + (socket.gaierror, ConnectionRefusedError)


class HasilTidakPasti(RuntimeError):
    """Request yang mengubah data putus SETELAH mungkin sampai ke server: efeknya belum diketahui.
    Pemanggil WAJIB memeriksa status di server sebelum mengulang."""


def belum_terkirim(galat: BaseException) -> bool:
    """True kalau `galat` pasti terjadi SEBELUM request sampai ke server (gagal menyambung/DNS),
    jadi aman diulang walau request-nya mengubah data. Read timeout/putus di tengah = False."""
    if isinstance(galat, requests.exceptions.ReadTimeout):
        return False
    if isinstance(galat, requests.exceptions.ConnectTimeout):
        return True
    terlihat = set()
    antrean = [galat]
    while antrean:
        e = antrean.pop()
        if id(e) in terlihat:
            continue
        terlihat.add(id(e))
        if isinstance(e, _GALAT_BELUM_TERKIRIM):
            return True
        antrean.extend(x for x in (e.__cause__, e.__context__) if x is not None)
        antrean.extend(a for a in getattr(e, "args", ()) if isinstance(a, BaseException))
        reason = getattr(e, "reason", None)
        if isinstance(reason, BaseException):
            antrean.append(reason)
    return False


def jeda_backoff(coba: int, jeda_awal: float = JEDA_AWAL_S, jitter: float | None = None) -> float:
    """Jeda sebelum percobaan ke-(coba+1): jeda_awal x 2^(coba-1), maks JEDA_MAKS_S, + jitter."""
    dasar = min(jeda_awal * (2 ** (coba - 1)), max(JEDA_MAKS_S, jeda_awal))
    j = JITTER if jitter is None else jitter
    return dasar + random.uniform(0, dasar * j)


def koneksi_hidup(targets=None, timeout: float = TIMEOUT_CEK_KONEKSI_S) -> bool:
    """True kalau salah satu `targets` ((host, port), ...) bisa disambungi TCP. Ringan, tanpa HTTP."""
    for host, port in (targets or TARGET_BAWAAN):
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


# Titik ganti untuk tes (tes tidak boleh menyentuh jaringan sungguhan).
probe_bawaan = koneksi_hidup


# ------------------------------------------------------------ catatan gangguan
_file_catatan: Path | None = None


def atur_folder(folder_log: Path) -> None:
    global _file_catatan
    _file_catatan = Path(folder_log) / "gangguan_jaringan.jsonl"


def _catat(nama: str, percobaan: int, lama_s: float, hasil: str, galat: BaseException) -> None:
    if _file_catatan is None:
        return
    try:
        _file_catatan.parent.mkdir(parents=True, exist_ok=True)
        baris = {"waktu": datetime.now().astimezone().isoformat(timespec="seconds"),
                 "epoch": time.time(), "nama": nama, "percobaan": percobaan,
                 "lama_s": round(lama_s, 1), "hasil": hasil,
                 "galat": f"{type(galat).__name__}: {galat}"[:200]}
        with open(_file_catatan, "a", encoding="utf-8") as f:
            f.write(json.dumps(baris, ensure_ascii=False) + "\n")
    except OSError:
        pass        # catatan hanya pelengkap laporan, jangan sampai menggagalkan request


def baca_sejak(epoch: float, file: Path | None = None) -> list[dict]:
    """Catatan gangguan sejak `epoch` (untuk laporan sesi)."""
    f = file or _file_catatan
    if f is None or not Path(f).exists():
        return []
    hasil = []
    for baris in Path(f).read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(baris)
        except ValueError:
            continue
        if d.get("epoch", 0) >= epoch:
            hasil.append(d)
    return hasil


# ------------------------------------------------------------------ pembungkus
def kirim_tahan_putus(panggil, *, idempoten: bool = True, nama: str = "request",
                      tidur=None, jam=time.monotonic, batas_s: float | None = None,
                      maks_coba: int | None = None, jeda_awal: float = JEDA_AWAL_S,
                      targets=None, probe=None):
    """Jalankan `panggil()` (callable tanpa argumen yang mengirim 1 request), ulangi kalau koneksi
    putus. Melempar galat asli setelah batas habis; `HasilTidakPasti` bila request yang mengubah
    data (`idempoten=False`) putus setelah mungkin terkirim."""
    batas_s = BATAS_TUNGGU_S if batas_s is None else batas_s
    maks_coba = MAKS_COBA if maks_coba is None else maks_coba
    mulai = None        # saat gangguan PERTAMA (bukan saat request mulai: request lambat tetap boleh diulang)
    coba = 0
    while True:
        coba += 1
        try:
            hasil = panggil()
        except GALAT_JARINGAN as e:
            if mulai is None:
                mulai = jam()
            if not idempoten and not belum_terkirim(e):
                _catat(nama, coba, jam() - mulai, "tidak-pasti", e)
                raise HasilTidakPasti(
                    f"{nama}: koneksi putus setelah request mungkin sampai ke server ({e}) - "
                    "hasil tidak pasti, tidak diulang buta") from e
            if coba >= maks_coba or jam() - mulai >= batas_s:
                _catat(nama, coba, jam() - mulai, "menyerah", e)
                raise
            jeda = jeda_backoff(coba, jeda_awal)
            log.warning("  Koneksi %s putus/tidak stabil (percobaan %d/%d): %s -> ulangi %.0f "
                        "detik lagi", nama, coba, maks_coba, e, jeda)
            (tidur or time.sleep)(jeda)
            _tunggu_pulih(mulai, batas_s, jam, tidur, targets, probe, nama)
            continue
        if mulai is not None:
            lama = jam() - mulai
            log.info("  Koneksi %s pulih setelah %d percobaan (%.0f detik)", nama, coba, lama)
            _catat(nama, coba, lama, "pulih", RuntimeError("pulih"))
        return hasil


def _tunggu_pulih(mulai, batas_s, jam, tidur, targets, probe, nama) -> None:
    """Selama koneksi masih mati, tunggu (tanpa memakai jatah percobaan) sampai batas total habis."""
    cek = probe or probe_bawaan
    sempat_log = False
    while not cek(targets) and jam() - mulai < batas_s:
        if not sempat_log:
            log.warning("  %s: koneksi belum pulih, menunggu (maks %.0f detik total)...",
                        nama, batas_s)
            sempat_log = True
        (tidur or time.sleep)(JEDA_CEK_KONEKSI_S)
