"""Deteksi pesanan yang sudah Picking > Selesai tapi belum dapat nomor resi setelah batas
tunggu (lihat minta_resi() di proses_label.py), padahal belum berstatus batal.

Ini biasanya tandanya ada request cancel dari customer/channel yang masih diproses Jubelio:
kalau request itu disetujui, status pesanan nanti jadi cancelled (resi memang tidak akan
pernah keluar); kalau ditolak, resi baru keluar belakangan dan pesanan jadi ready to ship.
Dicatat di sini (bukan cuma log.warning biasa) supaya tim resi langsung tahu nomor pesanan
mana saja yang begini dan bisa menginformasikannya ke tim admin/CS, tanpa perlu menelusuri
log atau riwayat_picklist.xlsx dulu.

Folder log diatur main.py lewat atur_folder(); tanpa itu (mis. di test) peringatan hanya
disimpan di memori proses ini.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path

import jurnal_peringatan

log = logging.getLogger("sku-spesial")

_file_peringatan: Path | None = None
_file_cek: Path | None = None       # hasil cek ulang status pesanan tanpa resi (logs/resi_dicek.json)
_sesi: list[str] = []      # peringatan yang muncul di proses python ini
# catat() bisa dipanggil dari beberapa thread worker sekaligus (lihat MAKS_WORKER_PARALEL di
# proses_label.proses()), jadi _sesi & penulisan file dikunci supaya tidak ada baris tertimpa.
_lock = threading.Lock()


def atur_folder(folder_log: Path) -> None:
    global _file_peringatan, _file_cek
    _file_peringatan = folder_log / "pesanan_tanpa_resi.jsonl"
    _file_cek = folder_log / "resi_dicek.json"


def catat(pesan: str) -> None:
    log.warning("  %s", pesan)
    with _lock:
        _sesi.append(pesan)
        jurnal_peringatan.catat_pesan(_file_peringatan, pesan)


def catat_tanpa_resi(picklist_no: str, sku: str, nomor_pesanan: list[str]) -> None:
    """Panggil tiap kali minta_resi() selesai tapi masih ada pesanan (bukan batal) tanpa resi."""
    if not nomor_pesanan:
        return
    catat(f"{len(nomor_pesanan)} pesanan picklist {picklist_no} (SKU {sku}) belum dapat resi: "
          f"{', '.join(nomor_pesanan)}. Kemungkinan ada request cancel yang masih diproses - "
          f"informasikan no pesanan ini ke tim admin/CS (kalau cancel disetujui nanti jadi "
          f"cancelled, kalau ditolak nanti jadi ready to ship dan resi keluar). Kalau resi sudah "
          f"keluar: .\\bat\\jalankan.bat --resi-susulan --jalankan (label tambahan).")


def baca_target(hari: int, sekarang: float | None = None) -> dict[str, list[str]]:
    """{no picklist: [no pesanan]} dari peringatan `hari` hari terakhir (untuk resi susulan,
    main.py --resi-susulan). Nomor pesanan dibaca dari teks peringatan catat_tanpa_resi()."""
    import re
    import time

    batas = (sekarang if sekarang is not None else time.time()) - hari * 86400
    hasil: dict[str, list[str]] = {}
    for d in jurnal_peringatan.baca_baris(_file_peringatan):
        if d.get("epoch", 0) < batas:
            continue
        m = re.search(r"picklist (PICK-\d+) \(SKU .*?\) belum dapat resi: (.*?)\. Kemungkinan",
                      d.get("pesan", ""))
        if m:
            for n in (x.strip() for x in m.group(2).split(",") if x.strip()):
                if n not in hasil.setdefault(m.group(1), []):
                    hasil[m.group(1)].append(n)
    return hasil


# Status hasil cek ulang satu pesanan (read-only, main.py --resi-susulan): lihat proses_label.resi_susulan()
STATUS_ADA = "ada"              # resi sudah keluar, label BELUM diunduh -> perlu resi susulan
STATUS_SELESAI = "selesai"      # label susulannya sudah pernah dibuat
STATUS_BATAL = "batal"          # dibatalkan / sedang proses batal: resi tidak akan keluar
STATUS_LANJUT = "lanjut"        # sudah tidak ada di Picking > Selesai (sudah lanjut ke pengiriman)
STATUS_KOSONG = "kosong"        # masih tanpa resi


def simpan_hasil_cek(status: dict[str, str], epoch: float | None = None) -> None:
    """Simpan {no pesanan: STATUS_*} hasil cek ulang (menimpa hasil sebelumnya). Gagal menulis = diam."""
    if _file_cek is None:
        return
    try:
        import util_umum
        util_umum.tulis_json_atomik(_file_cek, {"epoch": epoch if epoch is not None else time.time(),
                                                "pesanan": status})
    except Exception as e:      # noqa: BLE001 - hanya pelengkap laporan
        log.warning("Hasil cek ulang resi gagal disimpan: %s", e)


def baca_hasil_cek(sejak: float = 0.0) -> dict[str, str]:
    """{no pesanan: STATUS_*} dari cek ulang terakhir, atau {} kalau belum ada / lebih tua dari `sejak` (epoch)."""
    if _file_cek is None or not _file_cek.exists():
        return {}
    try:
        d = json.loads(_file_cek.read_text(encoding="utf-8"))
        return dict(d.get("pesanan") or {}) if float(d.get("epoch", 0)) >= sejak else {}
    except (OSError, ValueError, TypeError):
        return {}


def baca_sejak(epoch: float) -> list[str]:
    """Peringatan yang tercatat sejak `epoch` (dari file, lintas proses python)."""
    return jurnal_peringatan.baca_sejak(_file_peringatan, epoch)


def cetak(peringatan: list[str],
          judul: str = "PERHATIAN: PESANAN BELUM DAPAT RESI (CEK KEMUNGKINAN REQUEST CANCEL)") -> None:
    """Cetak blok peringatan yang mencolok (dipanggil paling akhir)."""
    jurnal_peringatan.cetak(peringatan, judul)


def cetak_sesi() -> None:
    cetak(_sesi)
