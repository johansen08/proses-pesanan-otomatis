"""Catatan cetak PER RESI, penutup celah resi yang sama tercetak dua kali.

`logs/sudah_dicetak.txt` hanya tahu PATH file; resi yang sama bisa ada di file lain (folder N-PEMULIHAN,
hasil pilah SPESIAL/SISA-SATUAN, resi susulan, salinan) sehingga lolos. Di sini tiap HALAMAN yang tercetak
dicatat nomor resinya di `logs/resi-tercetak-YYYY-MM.jsonl`; sebelum mencetak, print_spesial.py & server_ui.py
mencocokkan halaman yang akan dicetak dan MEMINTA KEPUTUSAN (lewati / cetak ulang). Catatan tidak pernah dihapus
oleh program (kertasnya sudah keluar), dan yang dibaca BULAN_DIBACA bulan terakhir.

Kunci per halaman: resi ("No Resi:", atau label Lazada: nomor di bawah "Diantar oleh"), cadangan nomor pesanan,
lalu sidik teks halaman. Halaman tanpa teks sama sekali tidak bisa dilacak (None). Hanya label yang dicetak LEWAT
PROGRAM yang tercatat - PDF yang dibuka & dicetak manual tidak terlihat.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

import util_umum

POLA_RESI = re.compile(r"No Resi\s*:\s*([A-Za-z0-9\-]+)")
POLA_RESI_LAZADA = re.compile(r"Diantar oleh[ \t]*\n\s*([A-Z0-9\-]*\d{8,}[A-Z0-9]*)")
POLA_PESANAN = re.compile(r"No Pesanan\s*:\s*([A-Za-z0-9\-]+)")
# bagian teks yang berubah tiap kali label yang SAMA diunduh ulang (tidak boleh ikut sidik)
POLA_BERUBAH = re.compile(r"Tgl Cetak\s*:?\s*[\d\-/: ]*|\d{2}-\d{2}-\d{4} \d{2}:\d{2}(:\d{2})?|Hal\s*:\s*\d+\s*of\s*\d+")
BULAN_DIBACA = 3
NAMA_CACHE = "resi_halaman_cache.json"
MAKS_CACHE = 3000   # file


def kunci_teks(teks: str) -> str | None:
    """"R:<resi>" / "O:<no pesanan>" / "S:<sidik teks>" dari teks satu halaman label; None kalau kosong."""
    for awalan, pola in (("R", POLA_RESI), ("R", POLA_RESI_LAZADA), ("O", POLA_PESANAN)):
        m = pola.search(teks)
        if m:
            return f"{awalan}:{m.group(1).upper()}"
    isi = " ".join(POLA_BERUBAH.sub("", teks).split())
    return f"S:{hashlib.sha256(isi.encode('utf-8')).hexdigest()[:24]}" if isi else None


def tampil(kunci: str) -> str:
    jenis, _, nilai = kunci.partition(":")
    return {"R": f"resi {nilai}", "O": f"pesanan {nilai}"}.get(jenis, "halaman tanpa nomor resi (isi sama)")


def _baca_pdf(pdf: Path) -> list[str | None]:
    from pypdf import PdfReader
    return [kunci_teks(h.extract_text() or "") for h in PdfReader(str(pdf)).pages]


def kunci_banyak(files: list[Path], folder_log: Path) -> dict[Path, list[str | None]]:
    """{file: [kunci tiap halaman]}. Hasil baca di-cache (path + waktu ubah + ukuran) di folder_log karena
    membaca teks PDF lambat dan server UI serta proses cetaknya membaca file yang sama. PDF yang tak terbaca
    = daftar kosong (cetak tetap jalan, tidak dilacak)."""
    file_cache = folder_log / NAMA_CACHE
    try:
        cache = json.loads(file_cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    hasil, berubah = {}, False
    for f in files:
        try:
            st = f.stat()
        except OSError:
            hasil[f] = []
            continue
        nama, cap = str(f.resolve()), [st.st_mtime_ns, st.st_size]
        lama = cache.get(nama)
        if lama and lama.get("cap") == cap:
            hasil[f] = lama["kunci"]
            continue
        try:
            hasil[f] = _baca_pdf(f)
        except Exception:   # PDF rusak / bukan PDF
            hasil[f] = []
            continue
        cache[nama] = {"cap": cap, "kunci": hasil[f]}
        berubah = True
    if berubah:
        for nama in list(cache)[:-MAKS_CACHE]:
            del cache[nama]
        try:
            util_umum.tulis_json_atomik(file_cache, cache)
        except OSError:
            pass
    return hasil


def _file_bulan(folder_log: Path, tahun: int, bulan: int) -> Path:
    return folder_log / f"resi-tercetak-{tahun:04d}-{bulan:02d}.jsonl"


def baca(folder_log: Path, saat: datetime | None = None) -> list[dict]:
    """Semua entri catatan BULAN_DIBACA bulan terakhir, terlama -> terbaru."""
    saat = saat or datetime.now()
    hasil = []
    for mundur in range(BULAN_DIBACA - 1, -1, -1):
        n = saat.year * 12 + saat.month - 1 - mundur
        try:
            baris = _file_bulan(folder_log, n // 12, n % 12 + 1).read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for b in baris:
            try:
                e = json.loads(b)
                e["kunci"], e["file"]
                hasil.append(e)
            except (ValueError, KeyError, TypeError):
                continue   # baris terpotong (PC mati saat menulis)
    return hasil


def tulis(folder_log: Path, file: Path, kunci: list[str], printer: str, saat: datetime | None = None) -> None:
    """Tambah entri (satu per kunci). Pemanggil yang mengunci antar-proses."""
    if not kunci:
        return
    saat = saat or datetime.now()
    folder_log.mkdir(parents=True, exist_ok=True)
    teks = "".join(json.dumps({"kunci": k, "file": str(file.resolve()), "printer": printer,
                               "waktu": f"{saat:%Y-%m-%d %H:%M:%S}"}, ensure_ascii=False) + "\n" for k in kunci)
    with open(_file_bulan(folder_log, saat.year, saat.month), "a", encoding="utf-8") as f:
        f.write(teks)


def periksa(files: list[Path], folder_log: Path, rentang: dict[Path, tuple[int, int]] | None = None,
            berjalan: dict[str, str] | None = None) -> dict[Path, dict[int, dict]]:
    """Halaman yang akan dicetak padahal resinya sudah / sedang dicetak: {file: {halaman (mulai 1): info}}.
    info: kunci, alasan ("tercetak" = ada di catatan, "berjalan" = sedang dicetak printer lain, "pilihan" =
    muncul dua kali di pilihan ini - kemunculan KEDUA yang ditandai), asal (nama file sebelumnya), waktu, printer.
    `rentang` {file: (awal, akhir)}: hanya halaman itu yang akan dicetak. Halaman berurutan dalam SATU file
    dengan resi sama (label 2 halaman) bukan dobel."""
    tercetak = {e["kunci"]: e for e in baca(folder_log)}
    berjalan = berjalan or {}
    dipakai: dict[str, tuple[Path, int]] = {}
    hasil: dict[Path, dict[int, dict]] = {}
    for f, daftar in kunci_banyak(files, folder_log).items():
        awal, akhir = (rentang or {}).get(f, (1, len(daftar)))
        for no in range(max(1, awal), min(akhir, len(daftar)) + 1):
            kunci = daftar[no - 1]
            if not kunci:
                continue
            sebelum = dipakai.get(kunci)
            info = None
            if kunci in tercetak:
                e = tercetak[kunci]
                info = {"alasan": "tercetak", "asal": Path(e["file"]).name, "waktu": e.get("waktu"),
                        "printer": e.get("printer")}
            elif kunci in berjalan:
                info = {"alasan": "berjalan", "asal": None, "waktu": None, "printer": berjalan[kunci]}
            elif sebelum == (f, no - 1):          # halaman lanjutan label yang sama: ikut nasib halaman sebelumnya
                info = hasil.get(f, {}).get(no - 1)
            elif sebelum:
                info = {"alasan": "pilihan", "asal": sebelum[0].name, "waktu": None, "printer": None}
            dipakai[kunci] = (f, no)
            if info:
                hasil.setdefault(f, {})[no] = {"kunci": kunci, **info}
    return hasil


def jelaskan(info: dict) -> str:
    if info["alasan"] == "tercetak":
        return f"sudah dicetak {info['waktu']} dari {info['asal']} di {info['printer']}"
    if info["alasan"] == "berjalan":
        return f"sedang dicetak di {info['printer']}"
    return f"juga ada di {info['asal']} pada pilihan ini"
