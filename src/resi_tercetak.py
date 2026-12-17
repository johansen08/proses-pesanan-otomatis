"""Catatan cetak PER RESI, penutup celah resi yang sama tercetak dua kali.

`logs/sudah_dicetak.txt` hanya tahu PATH file; resi yang sama bisa ada di file lain (folder N-PEMULIHAN,
hasil pilah SPESIAL/SISA-SATUAN, resi susulan, salinan) sehingga lolos. Di sini tiap HALAMAN yang tercetak
dicatat nomor resinya di `logs/resi-tercetak-YYYY-MM.jsonl`; sebelum mencetak, print_spesial.py & server_ui.py
mencocokkan halaman yang akan dicetak dan MEMINTA KEPUTUSAN (lewati / cetak ulang). Catatan tidak pernah dihapus
oleh program (kertasnya sudah keluar), dan yang dibaca BULAN_DIBACA bulan terakhir.

Kunci per halaman: resi ("No Resi:", atau label Lazada: nomor di bawah "Diantar oleh"), cadangan nomor pesanan,
lalu sidik teks halaman. Halaman tanpa teks sama sekali tidak bisa dilacak (None). Label lebih dari satu halaman:
semua halamannya berkunci sama (kunci_halaman()) dan baru dicatat tercetak setelah halaman TERAKHIRNYA keluar.
Hanya label yang dicetak LEWAT PROGRAM yang tercatat - PDF yang dibuka & dicetak manual tidak terlihat.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

import util_umum

# nomor harus sebaris & memuat angka: label SPX Instant tidak punya resi, kata di baris berikutnya ("PICK") bukan resi
POLA_RESI = re.compile(r"No Resi[ \t]*:[ \t]*([A-Za-z\-]*\d[A-Za-z0-9\-]*)")
POLA_RESI_LAZADA = re.compile(r"Diantar oleh[ \t]*\n\s*([A-Z0-9\-]*\d{8,}[A-Z0-9]*)")
POLA_PESANAN = re.compile(r"No Pesanan\s*:\s*([A-Za-z0-9\-]+)")
# bagian teks yang berubah tiap kali label yang SAMA diunduh ulang (tidak boleh ikut sidik)
POLA_BERUBAH = re.compile(r"Tgl Cetak\s*:?\s*[\d\-/: ]*|\d{2}-\d{2}-\d{4} \d{2}:\d{2}(:\d{2})?|Hal\s*:\s*\d+\s*of\s*\d+")
POLA_AWAL_LABEL = re.compile(r"Penerima|Diantar oleh")
BULAN_DIBACA = 3
VERSI_CACHE = 2     # naikkan kalau cara menentukan kunci berubah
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


def nomor(kunci: str) -> str | None:
    """Nomor yang bisa dicari (Ctrl+F) di PDF; None untuk halaman yang hanya dikenali dari isinya."""
    jenis, _, nilai = kunci.partition(":")
    return nilai if jenis in ("R", "O") else None


def ringkas(path: str | Path) -> str:
    """Path relatif terhadap label-pengiriman (nama file saja tidak cukup: sesi N dan N-PEMULIHAN bernama sama)."""
    bagian = Path(path).parts
    if "label-pengiriman" in bagian:
        i = len(bagian) - 1 - bagian[::-1].index("label-pengiriman")
        return "/".join(bagian[i + 1:])
    return Path(path).name


def lokasi(path: str | Path, folder_label: Path | None) -> Path | None:
    """File catatan di PC ini. Catatan dari perangkat lain (folder project disinkronkan) dicari lewat path
    relatifnya di `folder_label`. None = file sudah tidak ada."""
    p = Path(path)
    if p.is_file():
        return p
    if folder_label is not None:
        q = folder_label / ringkas(path)
        if q.is_file():
            return q
    return None


def kunci_halaman(teks_halaman: list[str]) -> list[str | None]:
    """kunci_teks() tiap halaman, dengan halaman LANJUTAN (label lebih dari satu halaman) memakai kunci halaman
    sebelumnya: halaman tanpa resi yang bukan awal label (tanpa blok penerima), atau yang hanya memuat nomor
    pesanan yang sama."""
    hasil: list[str | None] = []
    pesanan = None                              # no pesanan halaman awal label yang sedang berjalan
    for teks in teks_halaman:
        kunci = kunci_teks(teks)
        m = POLA_PESANAN.search(teks)
        no = m.group(1).upper() if m else None
        sebelum = hasil[-1] if hasil else None
        if sebelum and kunci and sebelum[0] != "S" and (
                (kunci[0] == "S" and not POLA_AWAL_LABEL.search(teks)) or (kunci[0] == "O" and no == pesanan)):
            kunci = sebelum
        else:
            pesanan = no
        hasil.append(kunci)
    return hasil


def _baca_pdf(pdf: Path) -> list[str | None]:
    from pypdf import PdfReader
    return kunci_halaman([h.extract_text() or "" for h in PdfReader(str(pdf)).pages])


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
        nama, cap = str(f.resolve()), [VERSI_CACHE, st.st_mtime_ns, st.st_size]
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


# ---------------------------------------------------------------- resi yang SEDANG dikirim proses lain
# Catatan cetak baru ditulis sesudah halamannya keluar; tanpa daftar ini dua jendela cetak yang dibuka
# bersamaan sama-sama lolos pemeriksaan.
NAMA_ANTRE = "resi-sedang-dicetak.json"
TTL_ANTRE_S = 6 * 3600


def _pid_hidup(pid: int) -> bool:
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except OSError:
            pass
        return True
    import ctypes   # di Windows os.kill(pid, 0) BUKAN sekadar memeriksa
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return False
    kode = ctypes.c_ulong()
    ok = k32.GetExitCodeProcess(h, ctypes.byref(kode))
    k32.CloseHandle(h)
    return bool(ok) and kode.value == 259     # STILL_ACTIVE


def _baca_antre(folder_log: Path, perangkat: str) -> dict:
    """{pid: {epoch, perangkat, resi}} milik proses di perangkat ini yang masih hidup."""
    try:
        data = json.loads((folder_log / NAMA_ANTRE).read_text(encoding="utf-8"))
        return {p: d for p, d in data.items() if d["perangkat"] == perangkat
                and time.time() - d["epoch"] < TTL_ANTRE_S and _pid_hidup(int(p))}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def antre(folder_log: Path, perangkat: str, resi: dict[str, dict]) -> None:
    """Tambahkan {kunci: {printer, file, halaman}} yang akan dikirim proses ini. Pemanggil yang mengunci."""
    if not resi:
        return
    data = _baca_antre(folder_log, perangkat)
    saya = data.get(str(os.getpid()), {}).get("resi", {})
    data[str(os.getpid())] = {"perangkat": perangkat, "epoch": time.time(), "resi": {**saya, **resi}}
    folder_log.mkdir(parents=True, exist_ok=True)
    util_umum.tulis_json_atomik(folder_log / NAMA_ANTRE, data)


def lepas_antre(folder_log: Path, perangkat: str) -> None:
    """Buang antrean proses ini (selesai / batal). Pemanggil yang mengunci."""
    if not (folder_log / NAMA_ANTRE).exists():
        return
    data = _baca_antre(folder_log, perangkat)
    data.pop(str(os.getpid()), None)
    util_umum.tulis_json_atomik(folder_log / NAMA_ANTRE, data)


def sedang_dicetak(folder_log: Path, perangkat: str) -> dict[str, dict]:
    """{kunci: {printer, file, halaman}} yang sedang dikirim proses LAIN di perangkat ini."""
    return {k: v for pid, d in _baca_antre(folder_log, perangkat).items() if pid != str(os.getpid())
            for k, v in d["resi"].items()}


def periksa(files: list[Path], folder_log: Path, rentang: dict[Path, tuple[int, int]] | None = None,
            berjalan: dict[str, dict] | None = None, folder_label: Path | None = None
            ) -> dict[Path, dict[int, dict]]:
    """Halaman yang akan dicetak padahal resinya sudah / sedang dicetak: {file: {halaman (mulai 1): info}}.
    info: kunci, alasan ("tercetak" = ada di catatan, "berjalan" = sedang dicetak printer lain, "pilihan" =
    muncul dua kali di pilihan ini - kemunculan KEDUA yang ditandai), asal (path relatif file sebelumnya),
    asal_file (path lengkapnya di PC ini, None = sudah tidak ada), asal_halaman, waktu, printer.
    `rentang` {file: (awal, akhir)}: hanya halaman itu yang akan dicetak. Halaman berurutan dalam SATU file
    dengan resi sama (label 2 halaman) bukan dobel."""
    tercetak = {e["kunci"]: e for e in baca(folder_log)}
    berjalan = berjalan or {}
    dipakai: dict[str, tuple[Path, int]] = {}
    hasil: dict[Path, dict[int, dict]] = {}

    def info_asal(alasan, path, halaman, waktu, printer):
        ada = lokasi(path, folder_label) if path else None
        return {"alasan": alasan, "asal": ringkas(path) if path else None, "asal_file": str(ada) if ada else None,
                "asal_halaman": halaman, "waktu": waktu, "printer": printer}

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
                info = info_asal("tercetak", e["file"], None, e.get("waktu"), e.get("printer"))
            elif kunci in berjalan:
                b = berjalan[kunci]
                info = info_asal("berjalan", b.get("file"), b.get("halaman"), None, b.get("printer"))
            elif sebelum == (f, no - 1):          # halaman lanjutan label yang sama: ikut nasib halaman sebelumnya
                info = hasil.get(f, {}).get(no - 1)
            elif sebelum:
                info = info_asal("pilihan", str(sebelum[0]), sebelum[1], None, None)
            dipakai[kunci] = (f, no)
            if info:
                hasil.setdefault(f, {})[no] = {**info, "kunci": kunci}
    # halaman di file asal (catatan hanya menyimpan filenya), supaya bisa langsung dibuka di halaman itu
    tanpa = [i for h in hasil.values() for i in h.values() if i["asal_file"] and not i["asal_halaman"]]
    isi = kunci_banyak(list({Path(i["asal_file"]) for i in tanpa}), folder_log)
    for i in tanpa:
        daftar = isi.get(Path(i["asal_file"]), [])
        i["asal_halaman"] = daftar.index(i["kunci"]) + 1 if i["kunci"] in daftar else None
    return hasil


def jelaskan(info: dict) -> str:
    asal = info.get("asal")
    if asal and info.get("asal_halaman"):
        asal += f" halaman {info['asal_halaman']}"
    if info["alasan"] == "tercetak":
        return f"sudah dicetak {info['waktu']} di {info['printer']} dari {asal}"
    if info["alasan"] == "berjalan":
        return f"sedang dicetak di {info['printer']}" + (f" dari {asal}" if asal else "")
    return f"juga ada di {asal} pada pilihan ini"
