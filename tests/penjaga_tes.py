"""Penjaga tes: dipasang di proses tes (oleh jalankan_semua.py) supaya tes MUSTAHIL menyentuh data asli.

  1. JARINGAN: semua koneksi/DNS ke selain loopback (127.x, ::1, localhost) DIBLOKIR -> tes tidak bisa
     menghubungi Jubelio, IRESIS, Google, atau apa pun di internet/LAN. Tiap percobaan dicatat.
  2. TULIS: penulisan/penghapusan/pembuatan/pemindahan di jalur dilindungi DIBLOKIR: logs/, data/,
     label-pengiriman/, .env proyek, dan folder Drive for Desktop (label-pengiriman di dalamnya). Tulis di
     folder sementara (%TEMP%) tetap boleh. Tiap percobaan dicatat.

Pelanggaran memunculkan `PenjagaError` (turunan OSError) di kode yang diuji, jadi tes gagal dengan jelas, dan
dicatat ke berkas laporan (env PENJAGA_LAPORAN) untuk dirangkum runner. Penjaga mencegah; perbandingan hash
sebelum/sesudah di runner membuktikan hasilnya.
"""
from __future__ import annotations

import atexit
import builtins
import io
import json
import os
import shutil
import socket
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_LAPORAN = "PENJAGA_LAPORAN"
ENV_DRIVE = "PENJAGA_DRIVE"


class PenjagaError(OSError):
    """Tes mencoba menyentuh jaringan/data asli."""


_laporan: dict[str, list[str]] = {"koneksi": [], "tulis": []}
_dilindungi: list[str] = []
_asli: dict[str, object] = {}


def jalur_dilindungi(drive: Path | None = None) -> list[Path]:
    jalur = [ROOT / "logs", ROOT / "data", ROOT / "label-pengiriman", ROOT / ".env"]
    if drive:
        jalur.append(Path(drive) / "label-pengiriman")
    return jalur


def _norm(p) -> str:
    return os.path.normcase(os.path.realpath(os.fspath(p)))


def _terlindungi(path) -> bool:
    try:
        p = _norm(path)
    except (TypeError, ValueError, OSError):
        return False
    return any(p == r or p.startswith(r + os.sep) for r in _dilindungi)


def _catat(jenis: str, pesan: str) -> None:
    _laporan[jenis].append(pesan)


def _periksa_tulis(path, aksi: str) -> None:
    if isinstance(path, int) or not _terlindungi(path):
        return
    _catat("tulis", f"{aksi}: {os.fspath(path)}")
    raise PenjagaError(f"[PENJAGA TES] {aksi} ke data asli DIBLOKIR: {os.fspath(path)}")


def _host(alamat) -> str:
    return str(alamat[0] if isinstance(alamat, (tuple, list)) else alamat)


def _loopback(host: str) -> bool:
    h = host.strip("[]").lower()
    return h in ("localhost", "::1", "") or h.startswith("127.")


def _periksa_jaringan(alamat, aksi: str) -> None:
    host = _host(alamat)
    if _loopback(host):
        return
    _catat("koneksi", f"{aksi}: {host}")
    raise PenjagaError(f"[PENJAGA TES] {aksi} ke jaringan DIBLOKIR: {host}")


def _mode_tulis(mode) -> bool:
    return isinstance(mode, str) and any(c in mode for c in "wax+")


def pasang(drive: Path | None = None, laporan_ke: Path | None = None) -> None:
    """Pasang penjaga di proses ini (sekali)."""
    if _asli:
        return
    drive = drive or (Path(os.environ[ENV_DRIVE]) if os.environ.get(ENV_DRIVE) else None)
    _dilindungi[:] = [_norm(p) for p in jalur_dilindungi(drive)]
    laporan_ke = laporan_ke or (Path(os.environ[ENV_LAPORAN]) if os.environ.get(ENV_LAPORAN) else None)

    # ---- jaringan
    _asli["connect"], _asli["connect_ex"] = socket.socket.connect, socket.socket.connect_ex
    _asli["getaddrinfo"] = socket.getaddrinfo

    def connect(self, alamat):
        _periksa_jaringan(alamat, "connect")
        return _asli["connect"](self, alamat)

    def connect_ex(self, alamat):
        _periksa_jaringan(alamat, "connect_ex")
        return _asli["connect_ex"](self, alamat)

    def getaddrinfo(host, *a, **kw):
        if host is not None:
            _periksa_jaringan(host, "DNS")
        return _asli["getaddrinfo"](host, *a, **kw)

    socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo = connect, connect_ex, getaddrinfo

    # ---- tulis
    _asli["open"], _asli["io.open"] = builtins.open, io.open

    def buka(file, mode="r", *a, **kw):
        if _mode_tulis(mode):
            _periksa_tulis(file, f"open({mode})")
        return _asli["open"](file, mode, *a, **kw)

    def buka_io(file, mode="r", *a, **kw):
        if _mode_tulis(mode):
            _periksa_tulis(file, f"io.open({mode})")
        return _asli["io.open"](file, mode, *a, **kw)

    builtins.open, io.open = buka, buka_io
    for nama, jumlah in (("replace", 2), ("rename", 2), ("remove", 1), ("unlink", 1), ("rmdir", 1), ("mkdir", 1)):
        _asli[nama] = getattr(os, nama)

        def bungkus(nama=nama, jumlah=jumlah):
            asli = _asli[nama]

            def f(*a, **kw):
                for p in a[:jumlah]:
                    _periksa_tulis(p, f"os.{nama}")
                return asli(*a, **kw)
            return f
        setattr(os, nama, bungkus())
    _asli["os.open"] = os.open

    def os_open(path, flags, *a, **kw):
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC):
            _periksa_tulis(path, "os.open(tulis)")
        return _asli["os.open"](path, flags, *a, **kw)
    os.open = os_open
    _asli["rmtree"], _asli["copyfile"] = shutil.rmtree, shutil.copyfile

    def rmtree(path, *a, **kw):
        _periksa_tulis(path, "shutil.rmtree")
        return _asli["rmtree"](path, *a, **kw)

    def copyfile(src, dst, *a, **kw):
        _periksa_tulis(dst, "shutil.copyfile")
        return _asli["copyfile"](src, dst, *a, **kw)
    shutil.rmtree, shutil.copyfile = rmtree, copyfile

    if laporan_ke:
        buka_asli = _asli["open"]          # ditangkap sekarang: lepas() mengosongkan _asli sebelum atexit jalan

        def simpan():
            try:
                with buka_asli(laporan_ke, "w", encoding="utf-8") as f:
                    f.write(json.dumps(_laporan, ensure_ascii=False))
            except OSError:
                pass
        atexit.register(simpan)


def laporan() -> dict[str, list[str]]:
    return {k: list(v) for k, v in _laporan.items()}


def lepas() -> None:
    """Pulihkan semua fungsi asli (dipakai tes penjaga sendiri)."""
    if not _asli:
        return
    socket.socket.connect, socket.socket.connect_ex = _asli["connect"], _asli["connect_ex"]
    socket.getaddrinfo = _asli["getaddrinfo"]
    builtins.open, io.open = _asli["open"], _asli["io.open"]
    for nama in ("replace", "rename", "remove", "unlink", "rmdir", "mkdir"):
        setattr(os, nama, _asli[nama])
    os.open = _asli["os.open"]
    shutil.rmtree, shutil.copyfile = _asli["rmtree"], _asli["copyfile"]
    _asli.clear()
    _laporan["koneksi"].clear()
    _laporan["tulis"].clear()
