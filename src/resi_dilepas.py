"""Catatan lintas-proses: pesanan SKU spesial yang TIDAK jadi picklist spesial ("dilepas") dan
harus dikembalikan ke picklist reguler.

Latar belakang (insiden 19-21/11/2026): SKU bundle bukan PTAA (mis. BD-MX-5054-3) selalu ditolak
dari picklist spesial ("kembali ke reguler"), tapi langkah menu memakai `--label --tanpa-reguler`
lalu `--reguler` sebagai proses TERPISAH. Proses `--reguler` menghitung ulang daftar resi
spesial dari Excel tanpa tahu pesanan mana yang sudah dilepas, sehingga pesanan itu dibuang dari
reguler juga dan menggantung di Siap Proses (peringatan "tidak ikut picklist" berulang).

Solusi: `main.py --label` menyimpan nomor pesanan yang dilepas ke `logs/resi_dilepas.json`
(per tanggal WIB, gabungan semua run hari itu); `main.py --reguler` membacanya dan TIDAK
mengeluarkan nomor-nomor itu dari reguler. Pesanan yang kemudian ternyata sudah ber-picklist
tidak lagi Siap Proses, jadi tidak ikut terambil (aman). Folder log diatur main.py lewat
atur_folder(); tanpa itu (mis. di test) catat() tidak menulis & baca() mengembalikan kosong.
"""
from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("sku-spesial")

WIB = timezone(timedelta(hours=7))

_file: Path | None = None
_lock = threading.Lock()


def atur_folder(folder_log: Path | None) -> None:
    """None = matikan penyimpanan (dipakai test)."""
    global _file
    _file = folder_log / "resi_dilepas.json" if folder_log else None


def _hari_ini() -> str:
    return datetime.now(WIB).strftime("%Y-%m-%d")


def _baca_file() -> dict:
    """Isi file (kunci = tanggal); file hilang/rusak = kosong (tidak boleh menghentikan proses)."""
    if _file is None or not _file.exists():
        return {}
    try:
        data = json.loads(_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def baca(hari: str | None = None) -> set[str]:
    """Nomor pesanan yang dilepas dari spesial pada `hari` (default hari ini WIB)."""
    with _lock:
        daftar = _baca_file().get(hari or _hari_ini()) or []
    return {str(no) for no in daftar}


def catat(resi: set[str], hari: str | None = None) -> None:
    """Gabungkan `resi` ke catatan hari ini; tanggal lain dibuang. Kegagalan tulis hanya warning."""
    if _file is None or not resi:
        return
    hari = hari or _hari_ini()
    with _lock:
        gabungan = sorted({str(no) for no in _baca_file().get(hari) or []} | {str(no) for no in resi})
        sementara = _file.with_name(f"{_file.name}.{os.getpid()}.tmp")
        try:
            _file.parent.mkdir(parents=True, exist_ok=True)
            sementara.write_text(json.dumps({hari: gabungan}, ensure_ascii=False), encoding="utf-8")
            os.replace(sementara, _file)
        except OSError as e:
            log.warning("Gagal menyimpan catatan pesanan dilepas dari spesial (%s) - reguler terpisah "
                        "tidak akan mengambilnya otomatis", e)
