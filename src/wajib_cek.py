"""Pop up "WAJIB CEK" setiap kali satu proses pesanan (satu TIPE/job) selesai.

Menampilkan 2 angka dari daftar "Siap Proses" Jubelio (SEMUA channel/kurir, read-only), diambil
SEGAR sesudah semua langkah selesai (bukan dari snapshot_siap_proses):
  1. Total pesanan yang BATAS KIRIM-nya hari ini (termasuk yang sudah lewat).
  2. Total pesanan yang TANGGAL PESANAN-nya kemarin (transaction_date, WIB).
Dipanggil paling akhir oleh rekap_waktu.py, jadi berlaku untuk menu konsol (bat\\proses-*.bat,
termasuk mode uji) dan menu Harian/Event di UI. Bisa juga manual: `python src/wajib_cek.py`.

Batas kirim (sniff 2026-11-26): API ready-to-process tidak memberi tanggal batas kirim, hanya
`due_date_minute` = SISA menit sampai batas kirim saat data diambil (web Jubelio menampilkannya
sebagai "1 Hari 8 Jam 32 Menit"), jadi tanggalnya = waktu ambil + sisa menit. Nilai 0 terlihat
pada Lazada berstatus Pending yang baru dipesan (web mengosongkan kolomnya): BUKAN lewat batas,
tapi "tanpa info batas kirim" - ditampilkan terpisah supaya dicek manual, tidak dibuang diam-diam.
Nilai negatif (belum pernah terlihat di sniff) dianggap sudah lewat batas.

Hasilnya ditampilkan di DUA tempat dari SATU data (susun()):
  - pop up desktop (wajib_cek_desktop.py) di proses TERPISAH (lepas dari proses pemanggil): proses
    harian/job UI selesai tanpa menunggu tombol, dan pop up tetap tampil walau cmd ditutup;
  - pop up di halaman UI web (index.html lewat GET /api/wajib-cek di server_ui.py), juga muncul
    kalau tab baru dibuka/di-refresh selama hasil hari ini belum dikonfirmasi.
Data disimpan di logs/wajib_cek.json; tombol "SUDAH SAYA CEK" di salah satu tampilan menulis id-nya
ke logs/wajib_cek_dikonfirmasi.txt (file terpisah supaya konfirmasi lama tidak menimpa hasil baru)
dan menutup tampilan satunya.
Kegagalan apa pun tidak menggagalkan TIPE; pop up tetap muncul berisi ajakan CEK MANUAL supaya
tidak adanya angka tidak disangka "aman".
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import jubelio
import proses_label

log = logging.getLogger("sku-spesial")

ROOT = Path(__file__).resolve().parent.parent
WIB = proses_label.WIB
JUDUL_POPUP = "WAJIB CEK"
FILE_HASIL = ROOT / "logs" / "wajib_cek.json"
MAKS_SEBAB_POPUP = 150
MAKS_COBA_TULIS = 5     # os.replace di Windows gagal sesaat kalau file sedang dibaca proses lain
# due_date_minute dibulatkan Jubelio dan waktu ambil kita tidak persis sama dengan waktu
# hitung server: batas kirim 23.59 bisa terhitung 00.00 besoknya. Dimundurkan sedikit.
TOLERANSI_BATAS = timedelta(minutes=2)


def _sisa_menit(o: dict) -> int | None:
    """Sisa menit ke batas kirim; None = Jubelio tidak memberi info (kosong atau 0)."""
    try:
        menit = int(float(o.get("due_date_minute")))
    except (TypeError, ValueError):
        return None
    return menit or None


def hitung(pesanan: list[dict], sekarang: datetime) -> dict:
    """Murni logika data (tanpa API). `sekarang` = waktu data diambil (ber-zona waktu).
    Pesanan yang muncul dobel (daftar bergeser saat berpindah halaman) dihitung sekali."""
    sekarang = sekarang.astimezone(WIB)
    hari_ini = sekarang.date()
    kemarin = hari_ini - timedelta(days=1)
    unik: dict = {}
    for i, o in enumerate(pesanan):
        unik[o.get("salesorder_id") or o.get("salesorder_no") or f"baris-{i}"] = o

    h = {"total": len(unik), "batas_hari_ini": 0, "lewat_batas": 0, "tanpa_batas": 0,
         "kemarin": 0, "sebelum_kemarin": 0, "waktu": sekarang}
    for o in unik.values():
        menit = _sisa_menit(o)
        if menit is None:
            h["tanpa_batas"] += 1
        elif menit < 0:
            h["lewat_batas"] += 1
            h["batas_hari_ini"] += 1
        elif (sekarang + timedelta(minutes=menit) - TOLERANSI_BATAS).date() <= hari_ini:
            h["batas_hari_ini"] += 1
        waktu = proses_label.waktu_pesan(o)
        if waktu is not None:
            if waktu.date() == kemarin:
                h["kemarin"] += 1
            elif waktu.date() < kemarin:
                h["sebelum_kemarin"] += 1
    return h


def teks_hasil(h: dict, judul: str = "") -> str:
    waktu = h["waktu"]
    kemarin = waktu - timedelta(days=1)
    baris = [f"Proses {judul} selesai.".replace("  ", " "),
             f"Data Siap Proses Jubelio jam {waktu:%H.%M} ({waktu:%d/%m/%Y})",
             "",
             f"Total Pesanan Batas Kirim HARI INI ({waktu:%d/%m}): {h['batas_hari_ini']}"]
    if h["lewat_batas"]:
        baris.append(f"   termasuk SUDAH LEWAT batas kirim: {h['lewat_batas']}")
    baris += ["", f"Total Pesanan Tanggal Pesanan KEMARIN ({kemarin:%d/%m}): {h['kemarin']}"]
    catatan = _catatan(h)
    if catatan:
        baris += ["", *catatan]
    baris += ["", f"Total semua pesanan Siap Proses: {h['total']}"]
    return "\n".join(baris)


def teks_gagal(sebab: str, judul: str = "") -> str:
    return "\n".join([
        f"Proses {judul} selesai.".replace("  ", " "), "",
        "GAGAL mengambil data pesanan dari Jubelio.",
        "CEK MANUAL di Jubelio (Siap Proses):",
        "- pesanan yang batas kirimnya HARI INI",
        "- pesanan yang tanggal pesanannya KEMARIN", "",
        f"Sebab: {sebab[:300]}"])


def _ringkas(sebab: str) -> str:
    """Sebab kegagalan dipendekkan supaya pop up tetap muat di layar (lengkapnya ada di log)."""
    teks = " ".join(sebab.split())
    return teks if len(teks) <= MAKS_SEBAB_POPUP else teks[:MAKS_SEBAB_POPUP - 1] + "…"


def _catatan(h: dict) -> list[str]:
    catatan = []
    if h["sebelum_kemarin"]:
        catatan.append(f"Ada juga pesanan SEBELUM kemarin yang masih Siap Proses: "
                       f"{h['sebelum_kemarin']}")
    if h["tanpa_batas"]:
        catatan.append(f"Tanpa info batas kirim (cek manual di Jubelio): {h['tanpa_batas']}")
    return catatan


def _tingkat(h: dict) -> tuple[str, str]:
    """(level, kalimat utama). Level menentukan warna/kedipan/suara: "bahaya" = salah satu angka
    wajib cek (atau pesanan lama) > 0; "waspada" = hanya ada yang tanpa info batas kirim;
    "aman" = semua 0 (tetap muncul, tapi tidak berkedip supaya warna merah tetap berarti)."""
    if h["batas_hari_ini"]:
        return "bahaya", f"{h['batas_hari_ini']} PESANAN WAJIB KELUAR HARI INI - PROSES SEKARANG!"
    if h["kemarin"]:
        return "bahaya", f"{h['kemarin']} PESANAN KEMARIN BELUM KELUAR - PERIKSA SEKARANG!"
    if h["sebelum_kemarin"]:
        return "bahaya", f"{h['sebelum_kemarin']} PESANAN LAMA BELUM KELUAR - PERIKSA SEKARANG!"
    if h["tanpa_batas"]:
        return "waspada", "ADA PESANAN YANG HARUS DICEK MANUAL DI JUBELIO"
    return "aman", "Tidak ada pesanan mendesak di Siap Proses"


def susun(judul: str, waktu: datetime, h: dict | None = None, sebab: str = "") -> dict:
    """Data tampilan pop up (desktop & web). `h` None = gagal mengambil data (angka tidak
    diketahui, ditampilkan "?" - bukan 0)."""
    waktu = waktu.astimezone(WIB)
    kemarin = waktu - timedelta(days=1)
    kartu = [
        {"label": "BATAS KIRIM HARI INI", "tanggal": f"{waktu:%d/%m}",
         "angka": None if h is None else h["batas_hari_ini"],
         "keterangan": (f"{h['lewat_batas']} SUDAH LEWAT batas kirim!"
                        if h and h["lewat_batas"] else "")},
        {"label": "TANGGAL PESANAN KEMARIN", "tanggal": f"{kemarin:%d/%m}",
         "angka": None if h is None else h["kemarin"], "keterangan": ""},
    ]
    if h is None:
        level, utama = "gagal", "DATA GAGAL DIAMBIL - CEK MANUAL DI JUBELIO SEKARANG!"
        catatan = ["Buka Jubelio > Siap Proses, periksa pesanan yang batas kirimnya HARI INI "
                   "dan yang tanggal pesanannya KEMARIN.", f"Sebab: {_ringkas(sebab)}"]
    else:
        level, utama = _tingkat(h)
        catatan = _catatan(h)
    return {"id": uuid.uuid4().hex, "epoch": time.time(), "tanggal": waktu.date().isoformat(),
            "jam": f"{waktu:%H.%M}", "judul": judul, "level": level, "pesan": utama,
            "kartu": kartu, "catatan": catatan, "total": None if h is None else h["total"],
            "popup_desktop": True}


def _file_konfirmasi() -> Path:
    return FILE_HASIL.with_name(FILE_HASIL.stem + "_dikonfirmasi.txt")


def _tulis_atomik(file: Path, isi: str) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    sementara = file.with_name(f"{file.name}.{os.getpid()}.tmp")
    sementara.write_text(isi, encoding="utf-8")
    for coba in range(1, MAKS_COBA_TULIS + 1):
        try:
            os.replace(sementara, file)
            return
        except PermissionError:
            if coba == MAKS_COBA_TULIS:
                sementara.unlink(missing_ok=True)
                raise
            time.sleep(0.05 * coba)


def simpan(data: dict) -> bool:
    """Simpan hasil terbaru untuk UI web. False (hanya warning) kalau tidak bisa ditulis."""
    try:
        _tulis_atomik(FILE_HASIL, json.dumps(data, ensure_ascii=False))
    except OSError as e:
        log.warning("Hasil %s tidak bisa disimpan untuk UI web: %s", JUDUL_POPUP, e)
        return False
    return True


def baca() -> dict | None:
    """Hasil terbaru; None kalau belum ada / file rusak."""
    try:
        data = json.loads(FILE_HASIL.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    wajib = ("id", "epoch", "tanggal", "level", "pesan", "kartu", "catatan")
    return data if isinstance(data, dict) and all(k in data for k in wajib) else None


def sudah_dikonfirmasi(id_hasil: str) -> bool:
    try:
        return _file_konfirmasi().read_text(encoding="utf-8").strip() == id_hasil
    except (OSError, ValueError):
        return False


def belum_dikonfirmasi(sekarang: datetime | None = None) -> dict | None:
    """Hasil yang masih harus ditampilkan: terbaru, dari HARI INI (angka kemarin sudah basi),
    dan belum ditekan "SUDAH SAYA CEK"."""
    data = baca()
    hari_ini = (sekarang or datetime.now(WIB)).astimezone(WIB).date().isoformat()
    if data is None or data["tanggal"] != hari_ini or sudah_dikonfirmasi(data["id"]):
        return None
    return data


def konfirmasi(id_hasil: str) -> bool:
    """Tandai hasil `id_hasil` sudah dicek. False kalau bukan hasil terbaru (jangan sampai
    konfirmasi pop up lama menimpa tanda hasil baru) atau tidak bisa ditulis."""
    data = baca()
    if data is None or data["id"] != id_hasil:
        return False
    try:
        _tulis_atomik(_file_konfirmasi(), id_hasil)
    except OSError as e:
        log.warning("Konfirmasi %s tidak bisa disimpan: %s", JUDUL_POPUP, e)
        return False
    return True


def ambil_pesanan() -> list[dict]:
    """Login lalu ambil SEMUA pesanan Siap Proses tanpa filter channel/kurir (read-only)."""
    import main

    main.muat_env(ROOT / ".env")
    email = os.environ.get("JUBELIO_EMAIL")
    password = os.environ.get("JUBELIO_PASSWORD")
    if not email or not password:
        raise jubelio.JubelioError("JUBELIO_EMAIL / JUBELIO_PASSWORD belum diisi di file .env")
    k = proses_label.Klien(jubelio.login(email, password))
    return proses_label._ambil_pesanan_channel_mentah(k, None, None)


def popup(data: dict, luncurkan=subprocess.Popen) -> bool:
    """Tampilkan pop up desktop lewat proses terpisah tanpa menunggu ditutup. False kalau tidak
    bisa (bukan Windows/gagal meluncurkan): teksnya tetap tercetak di log & tampil di UI web."""
    if os.name != "nt":
        return False
    # pythonw = tanpa jendela konsol tambahan
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    program = str(pythonw if pythonw.exists() else sys.executable)
    try:
        # ketiga std handle WAJIB dilepas: kalau pop up mewarisi pipe stdout, job di UI
        # (jalankan_harian) menunggu sampai tombol pop up ditekan.
        luncurkan([program, str(Path(__file__).resolve()), "--popup",
                   json.dumps(data, ensure_ascii=False)],
                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                  close_fds=True,
                  creationflags=(getattr(subprocess, "CREATE_NO_WINDOW", 0)
                                 | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)))
    except OSError as e:
        log.warning("Pop up %s tidak bisa ditampilkan: %s", JUDUL_POPUP, e)
        return False
    return True


def jalankan(judul: str = "", ambil=ambil_pesanan, tampil_popup=popup, cetak=print,
             sekarang=None, simpan_hasil=simpan) -> dict | None:
    """Ambil data, cetak ke log, simpan untuk UI web, dan tampilkan pop up desktop. Tidak pernah
    melempar error; None kalau data gagal diambil (pop up berisi ajakan cek manual)."""
    # waktu dicatat SEBELUM mengambil data: sisa menit dihitung server saat request
    waktu = sekarang or datetime.now(WIB)
    h, sebab = None, ""
    try:
        h = hitung(ambil(), waktu)
        teks = teks_hasil(h, judul)
    except (Exception, SystemExit) as e:   # noqa: BLE001 - tidak boleh menggagalkan TIPE
        h, sebab = None, str(e) or type(e).__name__
        teks = teks_gagal(sebab, judul)
    try:
        cetak("")
        cetak("=" * 60)
        cetak(f"  {JUDUL_POPUP}")
        cetak("=" * 60)
        for baris in teks.split("\n"):
            cetak(f"  {baris}")
        cetak("=" * 60)
    except (OSError, UnicodeError) as e:
        log.warning("Teks %s tidak bisa dicetak: %s", JUDUL_POPUP, e)
    try:
        data = susun(judul, waktu, h, sebab)
        # disimpan SEBELUM pop up diluncurkan: pop up memeriksa file ini untuk menutup diri
        simpan_hasil(data)
        try:
            tampil = tampil_popup(data)
        except Exception as e:   # noqa: BLE001
            log.warning("Pop up %s tidak bisa ditampilkan: %s", JUDUL_POPUP, e)
            tampil = False
        if not tampil:
            data["popup_desktop"] = False      # UI web yang membunyikan alarm
            simpan_hasil(data)
    except Exception as e:   # noqa: BLE001
        log.warning("Pop up %s tidak bisa disiapkan: %s", JUDUL_POPUP, e)
    return h


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--judul", default="", help="nama proses yang baru selesai (mis. 'TIPE 1')")
    ap.add_argument("--tanpa-popup", action="store_true",
                    help="hanya cetak angkanya (tanpa pop up desktop maupun UI web)")
    ap.add_argument("--popup", metavar="JSON", help=argparse.SUPPRESS)   # dipakai popup()
    args = ap.parse_args(argv)
    if args.popup is not None:
        import wajib_cek_desktop

        wajib_cek_desktop.tampilkan(json.loads(args.popup))
        return 0
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    if args.tanpa_popup:
        hasil = jalankan(args.judul, tampil_popup=lambda data: True,
                         simpan_hasil=lambda data: True)
    else:
        hasil = jalankan(args.judul)
    return 0 if hasil is not None else 1


if __name__ == "__main__":
    sys.exit(main())
