"""Pop up "WAJIB CEK" setiap kali satu proses pesanan selesai (atau dihentikan).

Dua angka utama = pesanan yang BELUM DIPROSES di Jubelio (semua channel/kurir, read-only), gabungan
status TAB_BELUM_DIPROSES (Stok Kosong, Request Cancel, Siap Proses, Picklist Belum Selesai, Gagal):
  1. Total pesanan yang BATAS KIRIM-nya hari ini (termasuk yang sudah/kemungkinan sudah lewat).
  2. Total pesanan yang TANGGAL PESANAN-nya kemarin (transaction_date, WIB).
Ditampilkan TERPISAH (tidak ikut angka utama): pesanan "sudah diproses tapi BELUM TERKIRIM"
(ready-to-ship) yang batas kirimnya hari ini, termasuk yang belum punya nomor resi.
Data diambil SEGAR sesudah semua langkah selesai (bukan dari snapshot_siap_proses).

Pemicu: rekap_waktu.py (akhir tiap TIPE, menu konsol & UI), job UI yang dihentikan / Ctrl+C di
menu konsol, Download ulang & Pulih sungguhan di UI (server_ui.py), dan main.py --jalankan/--lanjut
yang dijalankan langsung. Pemanggil yang memicu sendiri di akhir mengisi env ENV_PEMANGGIL supaya
main.py per langkah tidak ikut memunculkan pop up. Manual: `python src/wajib_cek.py`.

Batas kirim (sniff 2026-11-26): API tidak memberi tanggal batas kirim, hanya `due_date_minute` =
SISA menit saat data diambil, jadi tanggalnya = waktu ambil + sisa menit. Nilai 0:
  - channel_status "Pending" (Lazada baru dipesan) = belum ada batas -> "tanpa info batas kirim";
  - status lain = KEMUNGKINAN SUDAH LEWAT (diperiksa 2026-11-26/27: pesanan lama yang belum
    terkirim, sampai berumur berbulan-bulan, bernilai 0, bukan negatif).
Nilai negatif (belum pernah terlihat) dianggap lewat.

Daftar diambil per halaman (lihat ambil_daftar()): dari halaman TERAKHIR ke halaman 1, lalu
dicek kelengkapannya - daftar yang bergeser saat diambil tidak boleh membuat pesanan hilang diam-diam.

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
# diisi menu/UI yang memanggil pop up sendiri di akhir: main.py per langkah jangan ikut memunculkan
ENV_PEMANGGIL = "WAJIB_CEK_OLEH_PEMANGGIL"
MAKS_SEBAB_POPUP = 150
MAKS_COBA_TULIS = 5     # os.replace di Windows gagal sesaat kalau file sedang dibaca proses lain
# due_date_minute dibulatkan Jubelio dan waktu ambil kita tidak persis sama dengan waktu
# hitung server: batas kirim 23.59 bisa terhitung 00.00 besoknya. Dimundurkan sedikit.
TOLERANSI_BATAS = timedelta(minutes=2)

STATUS_UTAMA = "Siap Proses"
# (nama endpoint wms/sales/v2/orders/<nama>/, label). Urutan ambil: Stok Kosong sebelum Siap
# Proses (recheck stok memindahkan ke sana) dan semuanya sebelum "belum terkirim", supaya pesanan
# yang maju status saat diambil muncul dobel (disaring), bukan hilang.
TAB_BELUM_DIPROSES = (
    ("empty-stock", "Stok Kosong"),
    ("request-cancel", "Request Cancel"),
    ("ready-to-process", STATUS_UTAMA),
    ("ready-to-pick", "Picklist Belum Selesai"),
    ("failed", "Gagal Proses"),
)
TAB_BELUM_TERKIRIM = ("ready-to-ship", "Sudah Diproses Belum Terkirim")
UKURAN_HALAMAN = 200
MAKS_BARIS = 30000      # pengaman per status
# (arah urut, ukuran halaman) tiap putaran; putaran berikut hanya kalau daftar masih kurang, hasilnya
# digabung. HARUS berbeda-beda: pesanan berjam pesan sama persis di batas halaman membuat Jubelio
# menampilkan satu pesanan dua kali dan MENYEMBUNYIKAN yang lain secara tetap (nyata 27/11/2026:
# ASC selalu 6792 unik dari 6793; yang tersembunyi baru muncul di DESC).
PUTARAN = (("ASC", UKURAN_HALAMAN), ("DESC", UKURAN_HALAMAN), ("ASC", 150))


# ---------------------------------------------------------------- pengambilan data

def _halaman(k, tab: str, page: int, arah: str, ukuran: int) -> tuple[list[dict], int]:
    j = k.get(f"wms/sales/v2/orders/{tab}/",
              {"page": page, "page_size": ukuran, "q": "",
               "sort_by": "transaction_date", "sort_direction": arah})
    return j.get("data") or [], int(j.get("totalCount") or 0)


def _kunci_pesanan(o: dict):
    return o.get("salesorder_id") or o.get("salesorder_no") or id(o)


def ambil_daftar(k, tab: str) -> tuple[list[dict], int]:
    """Ambil SEMUA pesanan satu status. Return (pesanan, jumlah yang KURANG; 0 = lengkap).

    Halaman diambil dari yang TERAKHIR ke halaman 1: pada urutan ASC, kalau ada pesanan keluar
    dari daftar di tengah pengambilan, pesanan lain bergeser ke halaman yang BELUM diambil
    (dobel, disaring) - bukan ke halaman yang sudah lewat (hilang). Pesanan baru menempel di
    belakang. Pergeseran lain (jam pesan seri di batas halaman, pesanan lama masuk di tengah)
    tertangkap karena jumlah unik < totalCount awal -> putaran berikut (lihat PUTARAN)."""
    unik: dict = {}
    kurang = 0
    for putaran, (arah, ukuran) in enumerate(PUTARAN, 1):
        data, total = _halaman(k, tab, 1, arah, ukuran)
        unik.update((_kunci_pesanan(o), o) for o in data)
        halaman, maks = -(-total // ukuran), -(-MAKS_BARIS // ukuran)
        if halaman > 1:
            for page in range(min(halaman, maks), 0, -1):
                data, _ = _halaman(k, tab, page, arah, ukuran)
                unik.update((_kunci_pesanan(o), o) for o in data)
        kurang = max(0, total - len(unik))
        if not kurang or halaman > maks:
            break
        log.info("%s: daftar %s kurang %d pesanan sesudah putaran %d/%d", JUDUL_POPUP, tab,
                 kurang, putaran, len(PUTARAN))
    return list(unik.values()), kurang


def ambil_semua(k) -> dict:
    """{label status: {"data": [...], "kurang": int, "galat": str}}. Kegagalan Siap Proses
    dilempar (tanpa itu angkanya tidak berarti); kegagalan status lain dicatat di "galat"."""
    hasil = {}
    for tab, label in (*TAB_BELUM_DIPROSES, TAB_BELUM_TERKIRIM):
        try:
            data, kurang = ambil_daftar(k, tab)
            hasil[label] = {"data": data, "kurang": kurang, "galat": ""}
        except Exception as e:   # noqa: BLE001
            if label == STATUS_UTAMA:
                raise
            log.warning("%s: gagal mengambil %s: %s", JUDUL_POPUP, label, e)
            hasil[label] = {"data": [], "kurang": 0, "galat": str(e) or type(e).__name__}
    return hasil


def ambil_pesanan() -> dict:
    """Login lalu ambil semua status tanpa filter channel/kurir (read-only)."""
    import main

    main.muat_env(ROOT / ".env")
    email = os.environ.get("JUBELIO_EMAIL")
    password = os.environ.get("JUBELIO_PASSWORD")
    if not email or not password:
        raise jubelio.JubelioError("JUBELIO_EMAIL / JUBELIO_PASSWORD belum diisi di file .env")
    return ambil_semua(proses_label.Klien(jubelio.login(email, password)))


# ---------------------------------------------------------------- hitungan (murni data)

def _sisa_menit(o: dict) -> int | None:
    """Sisa menit ke batas kirim. None = belum ada info; <= 0 = (kemungkinan) sudah lewat."""
    try:
        menit = int(float(o.get("due_date_minute")))
    except (TypeError, ValueError):
        return None
    if menit == 0 and str(o.get("channel_status") or "").strip().lower() == "pending":
        return None
    return menit


def _batas_hari_ini(menit: int, sekarang: datetime) -> bool:
    return (sekarang + timedelta(minutes=menit) - TOLERANSI_BATAS).date() <= sekarang.date()


def hitung(pesanan: list[dict], sekarang: datetime) -> dict:
    """Angka utama dari pesanan BELUM DIPROSES. `sekarang` = waktu data diambil (ber-zona waktu).
    Kunci "_status" (opsional) = label status untuk rincian. Pesanan dobel dihitung sekali."""
    sekarang = sekarang.astimezone(WIB)
    kemarin = sekarang.date() - timedelta(days=1)
    unik: dict = {}
    for o in pesanan:
        unik.setdefault(_kunci_pesanan(o), o)

    h = {"total": len(unik), "batas_hari_ini": 0, "lewat_batas": 0, "tanpa_batas": 0,
         "kemarin": 0, "sebelum_kemarin": 0, "waktu": sekarang,
         "rincian_batas": {}, "rincian_kemarin": {}, "kirim": None, "galat": {}, "kurang": {}}

    def tambah(kunci: str, status: str):
        h[kunci][status] = h[kunci].get(status, 0) + 1

    for o in unik.values():
        status = o.get("_status", STATUS_UTAMA)
        menit = _sisa_menit(o)
        if menit is None:
            h["tanpa_batas"] += 1
        elif menit <= 0 or _batas_hari_ini(menit, sekarang):
            h["batas_hari_ini"] += 1
            h["lewat_batas"] += menit <= 0
            tambah("rincian_batas", status)
        waktu = proses_label.waktu_pesan(o)
        if waktu is not None:
            if waktu.date() == kemarin:
                h["kemarin"] += 1
                tambah("rincian_kemarin", status)
            elif waktu.date() < kemarin:
                h["sebelum_kemarin"] += 1
    return h


def hitung_kirim(pesanan: list[dict], sekarang: datetime) -> dict:
    """Pesanan sudah diproses tapi belum terkirim. "batas" = batas kirim hari ini (sisa > 0);
    "nol" = bernilai 0/negatif (kemungkinan sudah lewat ATAU data lama), "nol_baru" bagian dari
    "nol" yang dipesan kemarin/hari ini; "tanpa_resi" = tanpa nomor resi di antara "batas" dan
    "nol_baru" (data lama tidak diikutkan supaya tidak jadi alarm palsu terus-menerus)."""
    sekarang = sekarang.astimezone(WIB)
    kemarin = sekarang.date() - timedelta(days=1)
    h = {"batas": 0, "tanpa_resi": 0, "nol": 0, "nol_baru": 0}
    for o in {_kunci_pesanan(o): o for o in pesanan}.values():
        menit = _sisa_menit(o)
        if menit is None:
            continue
        if menit <= 0:
            h["nol"] += 1
            waktu = proses_label.waktu_pesan(o)
            if waktu is None or waktu.date() < kemarin:
                continue
            h["nol_baru"] += 1
        elif _batas_hari_ini(menit, sekarang):
            h["batas"] += 1
        else:
            continue
        if not (o.get("tracking_number") or o.get("tracking_no")):
            h["tanpa_resi"] += 1
    return h


def hitung_semua(hasil: dict, sekarang: datetime) -> dict:
    """Gabungkan hasil ambil_semua() menjadi satu hitungan."""
    belum = []
    for _, label in TAB_BELUM_DIPROSES:
        belum += [{**o, "_status": label} for o in (hasil.get(label) or {}).get("data", [])]
    h = hitung(belum, sekarang)
    kirim = hasil.get(TAB_BELUM_TERKIRIM[1])
    if kirim and not kirim.get("galat"):
        sudah_dihitung = {_kunci_pesanan(o) for o in belum}
        h["kirim"] = hitung_kirim([o for o in kirim["data"]
                                   if _kunci_pesanan(o) not in sudah_dihitung], sekarang)
    h["galat"] = {label: v["galat"] for label, v in hasil.items() if v.get("galat")}
    h["kurang"] = {label: v["kurang"] for label, v in hasil.items() if v.get("kurang")}
    return h


# ---------------------------------------------------------------- data tampilan

def _ringkas(sebab: str) -> str:
    """Sebab kegagalan dipendekkan supaya pop up tetap muat di layar (lengkapnya ada di log)."""
    teks = " ".join(sebab.split())
    return teks if len(teks) <= MAKS_SEBAB_POPUP else teks[:MAKS_SEBAB_POPUP - 1] + "…"


def _tingkat(h: dict) -> tuple[str, str]:
    """(level, kalimat utama). Level menentukan warna/kedipan/suara: "bahaya" = ada yang mendesak
    belum diproses / belum punya resi; "gagal" = sebagian data tidak didapat; "waspada" = perlu
    dicek tapi bukan antrean proses; "aman" = tidak ada apa pun (tetap muncul, tidak berkedip)."""
    kirim = h["kirim"] or {}
    if h["batas_hari_ini"]:
        return "bahaya", (f"{h['batas_hari_ini']} PESANAN BATAS HARI INI BELUM DIPROSES - "
                          "PROSES SEKARANG!")
    if h["kemarin"]:
        return "bahaya", f"{h['kemarin']} PESANAN KEMARIN BELUM DIPROSES - PERIKSA SEKARANG!"
    if h["sebelum_kemarin"]:
        return "bahaya", f"{h['sebelum_kemarin']} PESANAN LAMA BELUM DIPROSES - PERIKSA SEKARANG!"
    if kirim.get("tanpa_resi"):
        return "bahaya", f"{kirim['tanpa_resi']} PESANAN MENDESAK BELUM PUNYA NOMOR RESI!"
    if h["galat"]:
        return "gagal", "SEBAGIAN DATA GAGAL DIAMBIL - CEK MANUAL DI JUBELIO SEKARANG!"
    if h["kurang"]:
        return "waspada", "DATA MUNGKIN TIDAK LENGKAP - CEK MANUAL DI JUBELIO"
    if kirim.get("batas"):
        return "waspada", f"{kirim['batas']} PESANAN BATAS HARI INI BELUM TERKIRIM"
    if h["tanpa_batas"] or kirim.get("nol_baru"):
        return "waspada", "ADA PESANAN YANG HARUS DICEK MANUAL DI JUBELIO"
    return "aman", "Tidak ada pesanan mendesak di Jubelio"


def _rincian(angka: dict) -> list[str]:
    urutan = (STATUS_UTAMA, *(label for _, label in TAB_BELUM_DIPROSES if label != STATUS_UTAMA))
    return [f"{label}: {angka[label]}" for label in urutan if angka.get(label)]


def _catatan(h: dict) -> list[str]:
    catatan = []
    for label, sebab in h["galat"].items():
        catatan.append(f"GAGAL mengambil {label} (angka BELUM termasuk status ini, cek manual): "
                       f"{_ringkas(sebab)[:70]}")
    for label, jumlah in h["kurang"].items():
        catatan.append(f"Data {label} mungkin kurang {jumlah} pesanan (daftar berubah saat "
                       "diambil) - cek manual di Jubelio.")
    if h["sebelum_kemarin"]:
        catatan.append(f"Ada juga pesanan SEBELUM kemarin yang belum diproses: "
                       f"{h['sebelum_kemarin']}")
    if h["tanpa_batas"]:
        catatan.append(f"Tanpa info batas kirim (cek manual di Jubelio): {h['tanpa_batas']}")
    return catatan


def _kotak_kirim(h: dict) -> dict | None:
    """Kotak terpisah "belum terkirim"; None kalau datanya tidak ada atau tidak ada isinya."""
    kirim = h["kirim"]
    if not kirim or not (kirim["batas"] or kirim["nol"] or kirim["tanpa_resi"]):
        return None
    rincian = []
    if kirim["tanpa_resi"]:
        rincian.append(f"{kirim['tanpa_resi']} di antaranya BELUM PUNYA NOMOR RESI - periksa!")
    if kirim["nol"]:
        rincian.append(f"{kirim['nol']} lagi bernilai 0 (mungkin sudah lewat / data lama), "
                       f"{kirim['nol_baru']} di antaranya pesanan kemarin/hari ini")
    return {"judul": f"SUDAH DIPROSES, BELUM TERKIRIM - batas hari ini: {kirim['batas']}",
            "rincian": rincian, "genting": bool(kirim["tanpa_resi"])}


def susun(judul: str, waktu: datetime, h: dict | None = None, sebab: str = "") -> dict:
    """Data tampilan pop up (desktop & web). `h` None = gagal mengambil data (angka tidak
    diketahui, ditampilkan "?" - bukan 0)."""
    waktu = waktu.astimezone(WIB)
    kemarin = waktu - timedelta(days=1)
    belum_lengkap = bool(h and (set(h["galat"]) - {TAB_BELUM_TERKIRIM[1]}))

    def angka(kunci: str):
        # 0 dari data yang tidak utuh tidak boleh terlihat "aman"
        if h is None or (belum_lengkap and not h[kunci]):
            return None
        return h[kunci]

    lewat = h["lewat_batas"] if h else 0
    kartu = [
        {"label": "BATAS KIRIM HARI INI", "tanggal": f"{waktu:%d/%m}",
         "angka": angka("batas_hari_ini"),
         "keterangan": f"{lewat} SUDAH / MUNGKIN SUDAH LEWAT batas!" if lewat else "",
         "rincian": _rincian(h["rincian_batas"]) if h else []},
        {"label": "TANGGAL PESANAN KEMARIN", "tanggal": f"{kemarin:%d/%m}",
         "angka": angka("kemarin"), "keterangan": "",
         "rincian": _rincian(h["rincian_kemarin"]) if h else []},
    ]
    if h is None:
        level, utama = "gagal", "DATA GAGAL DIAMBIL - CEK MANUAL DI JUBELIO SEKARANG!"
        catatan = ["Buka Jubelio (Siap Proses, Stok Kosong, Request Cancel), periksa pesanan yang "
                   "batas kirimnya HARI INI dan yang tanggal pesanannya KEMARIN.",
                   f"Sebab: {_ringkas(sebab)}"]
        kirim = None
    else:
        level, utama = _tingkat(h)
        catatan = _catatan(h)
        kirim = _kotak_kirim(h)
    return {"id": uuid.uuid4().hex, "epoch": time.time(), "tanggal": waktu.date().isoformat(),
            "jam": f"{waktu:%H.%M}", "judul": judul, "level": level, "pesan": utama,
            "kartu": kartu, "kirim": kirim, "catatan": catatan,
            "total": None if h is None else h["total"], "popup_desktop": True}


def kalimat_proses(judul: str) -> str:
    """"Proses TIPE 1 selesai"; yang dihentikan tidak boleh disebut selesai."""
    akhir = "" if "DIHENTIKAN" in judul else " selesai"
    return " ".join(f"Proses {judul}{akhir}".split())


def teks_log(data: dict) -> str:
    """Isi pop up sebagai teks (log, konsol, dan MessageBox cadangan)."""
    baris = [kalimat_proses(data["judul"]) + ".", f"Data Jubelio jam {data['jam']} ({data['tanggal']})", "", data["pesan"], ""]
    for k in data["kartu"]:
        baris.append(f"Total Pesanan {k['label']} ({k['tanggal']}): "
                     f"{'?' if k['angka'] is None else k['angka']}")
        if k["keterangan"]:
            baris.append(f"   {k['keterangan']}")
        baris += [f"   - {r}" for r in k["rincian"]]
    if data["kirim"]:
        baris += ["", data["kirim"]["judul"], *(f"   - {r}" for r in data["kirim"]["rincian"])]
    if data["catatan"]:
        baris += ["", *data["catatan"]]
    if data["total"] is not None:
        baris += ["", f"Total semua pesanan belum diproses: {data['total']}"]
    return "\n".join(baris)


# ---------------------------------------------------------------- simpan & konfirmasi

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
    """Hasil terbaru; None kalau belum ada / file rusak / format versi lama."""
    try:
        data = json.loads(FILE_HASIL.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    wajib = ("id", "epoch", "tanggal", "level", "pesan", "kartu", "kirim", "catatan")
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


# ---------------------------------------------------------------- menjalankan

def perintah(judul: str) -> list[str]:
    """Perintah untuk memunculkan WAJIB CEK sebagai proses terpisah (dipakai menu/UI)."""
    return [sys.executable, str(Path(__file__).resolve()), "--judul", judul]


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
        h = hitung_semua(ambil(), waktu)
    except (Exception, SystemExit) as e:   # noqa: BLE001 - tidak boleh menggagalkan TIPE
        h, sebab = None, str(e) or type(e).__name__
    try:
        data = susun(judul, waktu, h, sebab)
    except Exception as e:   # noqa: BLE001 - bentuk data tak terduga tetap harus memunculkan pop up
        log.warning("%s: data tidak bisa diolah: %s", JUDUL_POPUP, e)
        h = None
        data = susun(judul, waktu, None, str(e))
    try:
        cetak("")
        cetak("=" * 60)
        cetak(f"  {JUDUL_POPUP}")
        cetak("=" * 60)
        for baris in teks_log(data).split("\n"):
            cetak(f"  {baris}")
        cetak("=" * 60)
    except (OSError, UnicodeError) as e:
        log.warning("Teks %s tidak bisa dicetak: %s", JUDUL_POPUP, e)
    try:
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
