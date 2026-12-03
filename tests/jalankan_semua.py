"""Jalankan SEMUA tes offline dengan penjaga + bukti data tidak tersentuh (read-only terhadap data asli).

Urutan:
  1. SNAPSHOT SEBELUM: hash SHA-256 seluruh isi jalur dilindungi (logs/, data/, label-pengiriman/, .env,
     dan folder label-pengiriman di Drive for Desktop bila ada).
  2. Tiap file tests/test_*.py dijalankan di proses terpisah DENGAN penjaga_tes: koneksi non-loopback &
     penulisan ke jalur dilindungi diblokir dan dicatat.
  3. SNAPSHOT SESUDAH + perbandingan: tidak boleh ada file ditambah/dihapus/berubah.
Keluar 0 hanya kalau semua tes lulus, 0 percobaan terblokir, dan snapshot identik.

    python tests/jalankan_semua.py                 # semua tes
    python tests/jalankan_semua.py --hanya test_rekap_master_excel test_metrik
    python tests/jalankan_semua.py --simpan hasil.json      # simpan laporan lengkap (JSON)
    python tests/jalankan_semua.py --drive "G:\\My Drive"    # folder Drive (bawaan: deteksi otomatis)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "src"))

import penjaga_tes  # noqa: E402

MAKS_DETIK_TES = 900
# Tes yang MENGUJI penjaga itu sendiri (sengaja memicu pelanggaran & memasang/melepas penjaga): tidak boleh dibungkus
# penjaga runner. Semua yang dilakukannya terhadap jaringan/data asli berada di bawah penjaga miliknya sendiri.
TES_PENJAGA_SENDIRI = {"test_penjaga_tes.py"}


def sidik(file: Path) -> str:
    h = hashlib.sha256()
    with open(file, "rb") as f:
        for blok in iter(lambda: f.read(1 << 20), b""):
            h.update(blok)
    return h.hexdigest()


def snapshot(jalur: list[Path]) -> dict[str, str]:
    """{path mutlak: sha256 | "<DIR>"} untuk semua file/folder di bawah `jalur` (yang ada)."""
    hasil: dict[str, str] = {}
    for akar in jalur:
        if not akar.exists():
            continue
        if akar.is_file():
            hasil[str(akar)] = sidik(akar)
            continue
        hasil[str(akar)] = "<DIR>"
        for p in sorted(akar.rglob("*")):
            try:
                hasil[str(p)] = "<DIR>" if p.is_dir() else sidik(p)
            except OSError as e:
                hasil[str(p)] = f"<TIDAK-TERBACA:{e.__class__.__name__}>"
    return hasil


def bandingkan(a: dict[str, str], b: dict[str, str]) -> dict[str, list[str]]:
    return {"ditambah": sorted(set(b) - set(a)), "dihapus": sorted(set(a) - set(b)),
            "berubah": sorted(p for p in set(a) & set(b) if a[p] != b[p])}


def cari_drive(arg: str | None) -> Path | None:
    if arg:
        return Path(arg)
    try:
        import unggah_gdrive
        d = unggah_gdrive.cari_folder_drive()
        return d if d and d.is_dir() else None
    except Exception:       # noqa: BLE001 - deteksi Drive hanya pelengkap
        return None


def jalankan_tes(file: Path, drive: Path | None) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        laporan = Path(tmp) / "penjaga.json"
        env = {**os.environ, penjaga_tes.ENV_LAPORAN: str(laporan), "PYTHONIOENCODING": "utf-8"}
        if drive:
            env[penjaga_tes.ENV_DRIVE] = str(drive)
        pasang = "" if file.name in TES_PENJAGA_SENDIRI else "penjaga_tes.pasang(); "
        kode_peluncur = ("import runpy, sys; sys.path.insert(0, r'%s'); sys.path.insert(0, r'%s'); "
                         "import penjaga_tes; %s"
                         "runpy.run_path(r'%s', run_name='__main__')" % (ROOT / "tests", ROOT / "src", pasang, file))
        mulai = time.monotonic()
        try:
            p = subprocess.run([sys.executable, "-c", kode_peluncur], cwd=str(ROOT), env=env, capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=MAKS_DETIK_TES)
            kode, keluaran = p.returncode, (p.stdout or "") + (p.stderr or "")
        except subprocess.TimeoutExpired:
            kode, keluaran = -9, f"TIMEOUT {MAKS_DETIK_TES} detik"
        lap = {"koneksi": [], "tulis": []}
        if laporan.exists():
            try:
                lap = json.loads(laporan.read_text(encoding="utf-8"))
            except ValueError:
                pass
    return {"tes": file.name, "kode": kode, "detik": round(time.monotonic() - mulai, 1),
            "koneksi_diblokir": lap["koneksi"], "tulis_diblokir": lap["tulis"],
            "ekor_keluaran": keluaran.strip().splitlines()[-6:]}


def main(argv: list[str] | None = None, cetak=print) -> int:
    ap = argparse.ArgumentParser(description="Jalankan semua tes offline dengan penjaga + bukti data utuh.")
    ap.add_argument("--hanya", nargs="+", metavar="NAMA", help="hanya tes ini (tanpa .py)")
    ap.add_argument("--simpan", metavar="BERKAS.json", help="simpan laporan lengkap")
    ap.add_argument("--drive", metavar="FOLDER", help="folder 'My Drive' Drive for Desktop")
    args = ap.parse_args(argv)

    berkas = sorted((ROOT / "tests").glob("test_*.py"))
    if args.hanya:
        berkas = [f for f in berkas if f.stem in set(args.hanya)]
    drive = cari_drive(args.drive)
    jalur = penjaga_tes.jalur_dilindungi(drive)

    cetak(f"Jalur dilindungi: {', '.join(str(j) for j in jalur)}")
    sebelum = snapshot(jalur)
    cetak(f"SNAPSHOT SEBELUM: {sum(v != '<DIR>' for v in sebelum.values())} file, "
          f"{sum(v == '<DIR>' for v in sebelum.values())} folder dicatat")

    hasil = []
    for f in berkas:
        h = jalankan_tes(f, drive)
        hasil.append(h)
        status = "LULUS" if h["kode"] == 0 else "GAGAL"
        cetak(f"  {status:<6} {h['tes']:<34} {h['detik']:>6.1f}s  koneksi diblokir: {len(h['koneksi_diblokir'])}  "
              f"tulis diblokir: {len(h['tulis_diblokir'])}")
        if h["kode"] != 0:
            for baris in h["ekor_keluaran"]:
                cetak(f"         | {baris}")

    sesudah = snapshot(jalur)
    selisih = bandingkan(sebelum, sesudah)
    cetak(f"SNAPSHOT SESUDAH: {sum(v != '<DIR>' for v in sesudah.values())} file, "
          f"{sum(v == '<DIR>' for v in sesudah.values())} folder dicatat")

    gagal = [h["tes"] for h in hasil if h["kode"] != 0]
    koneksi = sum(len(h["koneksi_diblokir"]) for h in hasil)
    tulis = sum(len(h["tulis_diblokir"]) for h in hasil)
    utuh = not any(selisih.values())
    cetak("")
    cetak("=" * 70)
    cetak(f"  Tes lulus            : {len(hasil) - len(gagal)}/{len(hasil)}" + (f"   GAGAL: {', '.join(gagal)}" if gagal else ""))
    cetak(f"  Koneksi diblokir     : {koneksi}  (harus 0: tes tidak boleh menyentuh jaringan)")
    cetak(f"  Tulis data diblokir  : {tulis}  (harus 0: tes tidak boleh menulis ke data asli)")
    cetak(f"  Data asli sebelum==sesudah: {'YA, IDENTIK (tidak tersentuh)' if utuh else 'TIDAK - ADA PERUBAHAN!'}")
    for jenis, daftar in selisih.items():
        for p in daftar:
            cetak(f"     {jenis}: {p}")
    cetak("=" * 70)
    if args.simpan:
        Path(args.simpan).write_text(json.dumps({
            "waktu": time.strftime("%Y-%m-%d %H:%M:%S"), "jalur": [str(j) for j in jalur],
            "hasil": hasil, "selisih": selisih, "file_sebelum": len(sebelum), "file_sesudah": len(sesudah),
            "sidik_sebelum": sebelum}, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0 if not gagal and not koneksi and not tulis and utuh else 1


if __name__ == "__main__":
    sys.exit(main())
