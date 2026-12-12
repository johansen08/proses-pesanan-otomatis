"""Ukur beban UI web & proses terkait (Fase 0 optimasi RAM 8 GB) - READ-ONLY, tidak mengubah data.

  python src/ukur_ui.py                       # tampilkan RAM sistem, memori per proses, waktu endpoint
  python src/ukur_ui.py --simpan sebelum.json # simpan hasil (untuk dibandingkan nanti)
  python src/ukur_ui.py --bandingkan sebelum.json sesudah.json
  python src/ukur_ui.py --port 48765 --ulang 10

Server UI (server_ui.py) harus sedang berjalan untuk bagian waktu endpoint; tanpa server bagian itu
dilewati. Jumlah node DOM & memori tab tidak bisa dibaca dari sini - lihat petunjuk di akhir keluaran.
"""
from __future__ import annotations

import argparse
import csv
import ctypes
import io
import json
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime

PROSES_DIPANTAU = ("python.exe", "pythonw.exe", "SumatraPDF.exe", "powershell.exe", "chrome.exe",
                   "msedge.exe", "firefox.exe", "GoogleDriveFS.exe")
ENDPOINT = ("/api/sesi", "/api/status", "/api/wajib-cek", "/api/operator", "/api/harian/info")
PETUNJUK_BROWSER = (
    "Di tab UI tekan F12 -> Console, jalankan:\n"
    "  document.querySelectorAll('*').length          (jumlah node DOM)\n"
    "  performance.memory.usedJSHeapSize/1048576      (MB heap JS, Chrome/Edge)\n"
    "Memori tab: Shift+Esc (Task Manager Chrome) atau edge://system.")


class _StatusMemori(ctypes.Structure):
    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]


def ram_sistem() -> dict:
    """RAM fisik total/bebas (MB) lewat GlobalMemoryStatusEx; kosong di luar Windows."""
    if sys.platform != "win32":
        return {}
    s = _StatusMemori()
    s.dwLength = ctypes.sizeof(_StatusMemori)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
    return {"total_mb": round(s.ullTotalPhys / 1048576), "bebas_mb": round(s.ullAvailPhys / 1048576),
            "terpakai_persen": int(s.dwMemoryLoad)}


def _angka_kb(teks: str) -> int:
    digit = "".join(c for c in teks if c.isdigit())
    return int(digit) if digit else 0


def memori_proses() -> dict[str, dict]:
    """{nama proses: {jumlah, mb (jumlah working set)}} dari `tasklist` (stdlib, tanpa psutil)."""
    if sys.platform != "win32":
        return {}
    try:
        keluar = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                                timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    hasil: dict[str, dict] = {}
    pantau = {n.lower(): n for n in PROSES_DIPANTAU}
    for baris in csv.reader(io.StringIO(keluar)):
        if len(baris) < 5 or baris[0].lower() not in pantau:
            continue
        d = hasil.setdefault(pantau[baris[0].lower()], {"jumlah": 0, "mb": 0.0})
        d["jumlah"] += 1
        d["mb"] += _angka_kb(baris[4]) / 1024
    for d in hasil.values():
        d["mb"] = round(d["mb"], 1)
    return hasil


def waktu_endpoint(port: int, ulang: int) -> dict[str, dict]:
    """Waktu (ms) & ukuran (byte) tiap endpoint GET; `ulang` kali berturut-turut. 404/mati dilewati."""
    hasil: dict[str, dict] = {}
    for path in ENDPOINT:
        ms, ukuran, kode = [], 0, None
        for _ in range(ulang):
            mulai = time.perf_counter()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=30) as r:
                    isi = r.read()
                    kode, ukuran = r.status, len(isi)
            except urllib.error.HTTPError as e:
                kode = e.code
                break
            except (urllib.error.URLError, OSError):
                return hasil           # server tidak berjalan
            ms.append((time.perf_counter() - mulai) * 1000)
        if ms:
            hasil[path] = {"kode": kode, "byte": ukuran, "pertama_ms": round(ms[0], 1),
                           "median_ms": round(statistics.median(ms), 1), "maks_ms": round(max(ms), 1)}
        else:
            hasil[path] = {"kode": kode}
    return hasil


def ukur(port: int, ulang: int) -> dict:
    return {"waktu": datetime.now().isoformat(timespec="seconds"), "ram": ram_sistem(),
            "proses": memori_proses(), "endpoint": waktu_endpoint(port, ulang)}


def tampilkan(h: dict) -> None:
    ram = h.get("ram") or {}
    if ram:
        print(f"RAM sistem: total {ram['total_mb']} MB, bebas {ram['bebas_mb']} MB, terpakai {ram['terpakai_persen']}%")
    print("\nProses (working set, jumlah semua instance):")
    for nama, d in sorted(h["proses"].items(), key=lambda x: -x[1]["mb"]):
        print(f"  {nama:<18} {d['jumlah']:>3} proses  {d['mb']:>8.1f} MB")
    if h["endpoint"]:
        print("\nEndpoint server UI:")
        for path, d in h["endpoint"].items():
            if "median_ms" in d:
                print(f"  {path:<20} HTTP {d['kode']}  {d['byte']:>8} B  pertama {d['pertama_ms']:>7} ms  "
                      f"median {d['median_ms']:>7} ms  maks {d['maks_ms']:>7} ms")
            else:
                print(f"  {path:<20} HTTP {d.get('kode')}")
    else:
        print("\n(Server UI tidak berjalan di port itu - waktu endpoint dilewati)")
    print("\n" + PETUNJUK_BROWSER)


def bandingkan(a: dict, b: dict) -> None:
    print(f"Sebelum: {a['waktu']}   Sesudah: {b['waktu']}\n")
    for nama in sorted(set(a["proses"]) | set(b["proses"])):
        x, y = a["proses"].get(nama, {"mb": 0, "jumlah": 0}), b["proses"].get(nama, {"mb": 0, "jumlah": 0})
        print(f"  {nama:<18} {x['mb']:>8.1f} MB ({x['jumlah']}) -> {y['mb']:>8.1f} MB ({y['jumlah']})  selisih {y['mb'] - x['mb']:+.1f}")
    for path in sorted(set(a["endpoint"]) | set(b["endpoint"])):
        x, y = a["endpoint"].get(path, {}), b["endpoint"].get(path, {})
        if "median_ms" in x and "median_ms" in y:
            print(f"  {path:<20} median {x['median_ms']:>7} ms -> {y['median_ms']:>7} ms   "
                  f"{x['byte']} B -> {y['byte']} B")


def main() -> int:
    ap = argparse.ArgumentParser(description="Ukur beban UI web & proses terkait (read-only).")
    ap.add_argument("--port", type=int, default=48765)
    ap.add_argument("--ulang", type=int, default=5, help="berapa kali tiap endpoint dipanggil (default 5)")
    ap.add_argument("--simpan", help="simpan hasil ke file JSON ini")
    ap.add_argument("--bandingkan", nargs=2, metavar=("SEBELUM", "SESUDAH"))
    args = ap.parse_args()
    if args.bandingkan:
        with open(args.bandingkan[0], encoding="utf-8") as f1, open(args.bandingkan[1], encoding="utf-8") as f2:
            bandingkan(json.load(f1), json.load(f2))
        return 0
    hasil = ukur(args.port, max(1, args.ulang))
    tampilkan(hasil)
    if args.simpan:
        with open(args.simpan, "w", encoding="utf-8") as f:
            json.dump(hasil, f, ensure_ascii=False, indent=1)
        print(f"\nDisimpan: {args.simpan}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
