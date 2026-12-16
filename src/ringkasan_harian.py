"""Ringkasan harian: SATU file yang menjawab "bagaimana proses hari ini?" tanpa membuka log satu per satu.

    python src/ringkasan_harian.py                       # hari ini, dicetak
    python src/ringkasan_harian.py --tanggal 2026-12-15  # hari lain
    python src/ringkasan_harian.py --tulis               # juga tulis label-pengiriman/<tanggal>/ringkasan-harian-<tanggal>.txt

Otomatis ditulis ulang di akhir tiap TIPE (`rekap_waktu._tulis_ringkasan_harian()`), jadi file hari ini selalu
mencerminkan semua TIPE sampai saat itu. READ-ONLY terhadap Jubelio & log: hanya membaca `logs/metrik-*.jsonl`,
`logs/gangguan_jaringan.jsonl`, `logs/wajib_cek.json` dan `laporan-sesi-N.txt` hari itu.

Isi (urut): proses per TIPE (mulai-selesai, durasi, dibanding biasanya) - langkah terlama - gangguan Jubelio per jam
(request lambat, koneksi menyerah/tidak pasti, fase/picklist gagal, pemutus arus) - ringkasan picklist - sisa pesanan
batas kirim hari ini (WAJIB CEK terakhir) - butir PERLU TINDAKAN tiap sesi.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import laporan_sesi
import metrik

ROOT = Path(__file__).resolve().parent.parent
HARI_PEMBANDING = 14
MIN_SAMPEL_PEMBANDING = 3
FAKTOR_MOLOR = 1.5          # durasi TIPE > 1,5x median biasanya ...
MIN_SELISIH_MOLOR_S = 300   # ... dan lebih lama minimal 5 menit = "molor"
MAKS_LANGKAH = 5
MAKS_BUTIR_PER_SESI = 4
BATAS_GANGGUAN_RAMAI = 10   # jam dengan >= sekian kejadian ditandai "ramai"


def _jam(epoch: float) -> str:
    return datetime.fromtimestamp(epoch).strftime("%H.%M")


def _durasi(detik: float) -> str:
    detik = int(round(detik or 0))
    if detik < 90:
        return f"{detik} dtk"
    menit = round(detik / 60)
    return f"{menit} mnt" if menit < 120 else f"{menit // 60} j {menit % 60:02d} mnt"


def _satu_baris(butir: str, maks: int = 120) -> str:
    """Kalimat pertama sebuah butir laporan (baris lanjutan digabung), dipotong rapi di `maks` karakter."""
    teks = " ".join(butir.split())
    if len(teks) <= maks:
        return teks
    return teks[:maks - 3].rsplit(" ", 1)[0] + "..."


def _rentang_hari(tanggal: str) -> tuple[float, float]:
    awal = datetime.strptime(tanggal, "%Y-%m-%d")
    return awal.timestamp(), (awal + timedelta(days=1) - timedelta(seconds=1)).timestamp()


# ------------------------------------------------------------------ pengumpulan data
def baca_gangguan(folder_log: Path, sejak: float, sampai: float) -> list[dict]:
    f = Path(folder_log) / "gangguan_jaringan.jsonl"
    hasil = []
    if not f.is_file():
        return hasil
    for baris in f.read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(baris)
        except ValueError:
            continue
        if sejak <= d.get("epoch", 0) <= sampai:
            hasil.append(d)
    return hasil


def baca_wajib_cek(folder_log: Path, tanggal: str) -> dict | None:
    f = Path(folder_log) / "wajib_cek.json"
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    # "tanggal" di wajib_cek.json = "YYYY-MM-DD" (hasil terakhir hari itu)
    return d if str(d.get("tanggal", ""))[:10] == tanggal else None


def baca_laporan_hari(folder_label: Path, tanggal: str) -> list[dict]:
    """[{sesi, judul, butir: [teks...]}] dari laporan-sesi-N.txt (bukan versi -wa) hari itu, urut nomor sesi."""
    hasil = []
    for f in sorted((Path(folder_label) / tanggal).glob("*/laporan-sesi-*.txt")):
        if f.name.endswith("-wa.txt"):
            continue
        try:
            isi = laporan_sesi.baca_laporan(f)
        except OSError:
            continue
        hasil.append({"sesi": f.parent.name, "judul": isi.get("judul") or "-", "butir": isi["butir"]})

    def kunci(x):
        angka = "".join(c for c in x["sesi"].split("-")[0] if c.isdigit())
        return (int(angka) if angka else 9999, x["sesi"])
    return sorted(hasil, key=kunci)


# ------------------------------------------------------------------ bagian laporan
def bagian_tipe(kejadian: list[dict], pembanding: list[dict]) -> list[str]:
    tipe = sorted((k for k in kejadian if k.get("jenis") == "tipe"), key=lambda k: k.get("mulai", 0))
    baris = ["PROSES PER TIPE"]
    if not tipe:
        return baris + ["  (tidak ada TIPE yang selesai pada hari ini)"]
    biasa: dict[str, list[float]] = {}
    for k in pembanding:
        if k.get("jenis") == "tipe" and k.get("durasi_s"):
            biasa.setdefault(k["nama"], []).append(k["durasi_s"])
    for k in tipe:
        d = k.get("durasi_s") or 0
        cat = []
        if not k.get("ok", True):
            cat.append("ADA LANGKAH GAGAL")
        nilai = biasa.get(k["nama"], [])
        if len(nilai) >= MIN_SAMPEL_PEMBANDING:
            med = statistics.median(nilai)
            if d > FAKTOR_MOLOR * med and d - med >= MIN_SELISIH_MOLOR_S:
                cat.append(f"MOLOR (biasanya ~{_durasi(med)})")
        sesi = f" sesi {str(k['sesi']).rsplit('/', 1)[-1]}" if k.get("sesi") else ""
        baris.append(f"  {_jam(k.get('mulai', k['epoch']))}-{_jam(k['epoch'])}  {k['nama']}{sesi}: {_durasi(d)}"
                     + (f"  <- {'; '.join(cat)}" if cat else ""))
    return baris


def bagian_langkah(kejadian: list[dict]) -> list[str]:
    langkah = [k for k in kejadian if k.get("jenis") == "langkah" and k.get("durasi_s")]
    baris = ["", f"LANGKAH TERLAMA (maks {MAKS_LANGKAH})"]
    if not langkah:
        return baris + ["  (tidak ada data langkah)"]
    for k in sorted(langkah, key=lambda k: -k["durasi_s"])[:MAKS_LANGKAH]:
        baris.append(f"  {_durasi(k['durasi_s']):>9}  {k['nama']}  (mulai {_jam(k.get('mulai', k['epoch']))})"
                     + ("" if k.get("ok", True) else "  <- GAGAL"))
    gagal = [k["nama"] for k in langkah if not k.get("ok", True)]
    if gagal:
        baris.append(f"  Langkah dengan exit code gagal: {len(gagal)} ({', '.join(dict.fromkeys(gagal))})")
    return baris


def bagian_gangguan(kejadian: list[dict], gangguan: list[dict]) -> list[str]:
    per_jam: dict[str, Counter] = {}

    def tambah(epoch, kolom):
        per_jam.setdefault(datetime.fromtimestamp(epoch).strftime("%H"), Counter())[kolom] += 1
    for k in kejadian:
        j, n = k.get("jenis"), k.get("nama")
        if j == "http_lambat":
            tambah(k["epoch"], "lambat")
        elif j == "fase" and not k.get("ok", True):
            tambah(k["epoch"], "gagal")
        elif j == "picklist" and n == "buat" and not k.get("ok", True):
            tambah(k["epoch"], "gagal")
        elif j == "pemutus" and n == "buka":
            tambah(k["epoch"], "pemutus")
    for g in gangguan:
        if g.get("hasil") in ("menyerah", "tidak-pasti"):
            tambah(g["epoch"], "putus")
    baris = ["", "GANGGUAN JUBELIO PER JAM  (lambat = request >5 dtk | putus = koneksi menyerah/tidak pasti | "
                 "gagal = fase/buat picklist gagal | pemutus = pemutus arus terbuka)"]
    if not per_jam:
        return baris + ["  Tidak ada gangguan tercatat."]
    baris.append(f"  {'jam':<6}{'lambat':>8}{'putus':>8}{'gagal':>8}{'pemutus':>9}")
    for jam in sorted(per_jam):
        c = per_jam[jam]
        total = sum(c.values())
        baris.append(f"  {jam + '.xx':<6}{c['lambat']:>8}{c['putus']:>8}{c['gagal']:>8}{c['pemutus']:>9}"
                     + ("  <- ramai" if total >= BATAS_GANGGUAN_RAMAI else ""))
    return baris


def bagian_picklist(kejadian: list[dict]) -> list[str]:
    buat = [k for k in kejadian if k.get("jenis") == "picklist" and k.get("nama") == "buat"]
    lanjut = [k for k in kejadian if k.get("jenis") == "picklist" and k.get("nama") == "langkah_3_6"]
    ketemu = [k for k in kejadian if k.get("jenis") == "picklist" and k.get("nama") == "ditemukan_setelah_putus"]
    return ["", "PICKLIST",
            f"  Dibuat: {sum(1 for k in buat if k.get('ok', True))}, gagal dibuat: "
            f"{sum(1 for k in buat if not k.get('ok', True))}",
            f"  Picking-resi-PDF selesai: {sum(1 for k in lanjut if k.get('ok', True))}, "
            f"terhenti di tengah: {sum(1 for k in lanjut if not k.get('ok', True))}"]\
        + ([f"  Picklist terbentuk dari request yang timeout lalu ditemukan & dipakai: {len(ketemu)}"] if ketemu else [])


def bagian_wajib(wajib: dict | None) -> list[str]:
    baris = ["", "SISA PESANAN BATAS KIRIM HARI INI (WAJIB CEK terakhir)"]
    if not wajib:
        return baris + ["  (belum ada hasil WAJIB CEK hari ini)"]
    baris.append(f"  {wajib.get('jam', '-')}  [{str(wajib.get('level', '-')).upper()}]  {wajib.get('pesan', '-')}")
    for kartu in wajib.get("kartu") or []:
        rincian = f" ({'; '.join(kartu['rincian'])})" if kartu.get("rincian") else ""
        baris.append(f"  - {str(kartu.get('label', '')).capitalize()} {kartu.get('tanggal', '')}: "
                     f"{kartu.get('angka', '?')} pesanan{rincian}")
    kirim = wajib.get("kirim") or {}
    if kirim.get("judul"):
        baris.append(f"  - {kirim['judul']}")
        baris += [f"      {r}" for r in kirim.get("rincian") or []]
    baris += [f"  - {c}" for c in wajib.get("catatan") or []]
    return baris


def bagian_laporan(laporan: list[dict]) -> list[str]:
    baris = ["", "PERLU TINDAKAN PER SESI (lengkap: laporan-sesi-N.txt di folder sesi)"]
    if not laporan:
        return baris + ["  (belum ada laporan sesi)"]
    for x in laporan:
        if not x["butir"]:
            baris.append(f"  Sesi {x['sesi']} ({x['judul']}): lancar")
            continue
        baris.append(f"  Sesi {x['sesi']} ({x['judul']}): {len(x['butir'])} butir")
        for b in x["butir"][:MAKS_BUTIR_PER_SESI]:
            baris.append(f"    - {_satu_baris(b)}")
        if len(x["butir"]) > MAKS_BUTIR_PER_SESI:
            baris.append(f"    - ... dan {len(x['butir']) - MAKS_BUTIR_PER_SESI} butir lain")
    return baris


# ------------------------------------------------------------------ rakit
def susun(tanggal: str, kejadian: list[dict], pembanding: list[dict], gangguan: list[dict],
          wajib: dict | None, laporan: list[dict], dibuat: datetime | None = None) -> str:
    dibuat = dibuat or datetime.now()
    judul = f"RINGKASAN HARIAN {tanggal}"
    baris = [judul, "=" * len(judul), f"Dibuat: {dibuat:%d-%m-%Y %H.%M}  |  {len(kejadian)} kejadian metrik", ""]
    baris += bagian_tipe(kejadian, pembanding)
    baris += bagian_langkah(kejadian)
    baris += bagian_gangguan(kejadian, gangguan)
    baris += bagian_picklist(kejadian)
    baris += bagian_wajib(wajib)
    baris += bagian_laporan(laporan)
    return "\n".join(baris) + "\n"


def buat(tanggal: str, folder_log: Path | None = None, folder_label: Path | None = None,
         dibuat: datetime | None = None) -> str:
    folder_log = Path(folder_log or ROOT / "logs")
    folder_label = Path(folder_label or laporan_sesi.FOLDER_LABEL)
    sejak, sampai = _rentang_hari(tanggal)
    kejadian = metrik.baca(sejak, sampai, folder_log)
    pembanding = metrik.baca(sejak - HARI_PEMBANDING * 86400, sejak - 1, folder_log, "tipe")
    return susun(tanggal, kejadian, pembanding, baca_gangguan(folder_log, sejak, sampai),
                 baca_wajib_cek(folder_log, tanggal), baca_laporan_hari(folder_label, tanggal), dibuat)


def nama_file(tanggal: str) -> str:
    return f"ringkasan-harian-{tanggal}.txt"


def tulis(tanggal: str, folder_log: Path | None = None, folder_label: Path | None = None) -> Path:
    """Tulis ke <folder_label>/<tanggal>/ringkasan-harian-<tanggal>.txt (atomik). Melempar error kalau gagal."""
    folder_label = Path(folder_label or laporan_sesi.FOLDER_LABEL)
    file = folder_label / tanggal / nama_file(tanggal)
    laporan_sesi.tulis_atomik(file, buat(tanggal, folder_log, folder_label))
    return file


def main(argv: list[str] | None = None, cetak=print) -> int:
    ap = argparse.ArgumentParser(description="Ringkasan harian proses pesanan (read-only).")
    ap.add_argument("--tanggal", metavar="YYYY-MM-DD", default=datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--tulis", action="store_true", help="tulis juga ke folder label-pengiriman/<tanggal>/")
    args = ap.parse_args(argv)
    cetak(buat(args.tanggal))
    if args.tulis:
        cetak(f"Ditulis: {tulis(args.tanggal)}")
    return 0


if __name__ == "__main__":
    for _aliran in (sys.stdout, sys.stderr):
        if hasattr(_aliran, "reconfigure"):
            _aliran.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
