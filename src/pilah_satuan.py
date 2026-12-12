"""Pilah ulang label SATUAN yang sudah dibuat/dicetak: cari SKU yang (digabung dari banyak
sesi/picklist) punya >= MIN_RESI resi sehingga bisa dikelompokkan seperti SKU spesial.

SEMUA jenis satuan ikut: satuan per kurir (JNT_SATUAN, SPX_SATUAN, event: SPXHEMAT_/SPXHEMATPAGI_/JNTNDD_SATUAN)
dan subfolder `SATUAN` lama. J&T dan SPX SELALU DIPISAH (kurir dibaca per resi dari Jubelio): ambang spesial
dihitung per kurir dan hasilnya folder sendiri-sendiri. Varian dalam satu kurir (NDD, SPX Hemat, ...) disatukan.
TIDAK ada batas jam: sesi dari jam berapa pun boleh dipilah (batas 07.00-12.00 / 20.00-07.00 dihapus 2026-10-24
supaya resi spesial yang terkumpul sebanyak mungkin). Resi berkurir selain J&T/SPX tidak dihitung spesial
(masuk SISA-SATUAN-<sesi>-LAIN).
Label di folder per kurir (JNT*_SATUAN / SPX*_SATUAN) yang kurir pesanannya di Jubelio KINI berbeda (kurir
diganti setelah label dibuat) DIKELUARKAN dari semua hasil dan diperingatkan - label lama itu tidak boleh dipakai.

Program ini READ-ONLY terhadap Jubelio (hanya GET `sales/picklists/{id}`) dan TIDAK membuat
picklist/resi baru. Alurnya:
  1. Cari PDF di subfolder SATUAN (dan JNT_SATUAN/SPX_SATUAN dst) semua sesi di folder tanggal.
  2. Tiap PDF -> nomor picklist dari nama file -> API Jubelio: SKU, nomor pesanan, resi per item.
  3. Tiap label PDF dicocokkan ke item lewat "No Resi" (cadangan: "No Pesanan") di teks label. Label lebih dari
     satu halaman (aturan resi_tercetak.kunci_halaman()) dipindah utuh dan dihitung satu resi.
  4. SKU dengan >= MIN_RESI halaman dikumpulkan: PDF label baru per SKU (halaman yang sama,
     urut sesi/picklist asal) + ringkasan Excel per resi (untuk menarik label cetak fisik).
Hasil di `<folder tanggal>/SPESIAL-SATUAN-<sesi>-<JNT|SPX>/` (mis. SPESIAL-SATUAN-1-2-3-JNT): PDF per SKU dan
`detail-resi-spesial-satuan-<sesi>-<JNT|SPX>.xlsx` (format sama persis dengan detail-resi-spesial.xlsx: 1 sheet, 4 kolom).
Halaman yang TIDAK terpilih jadi spesial masuk `<folder tanggal>/SISA-SATUAN-<sesi>-<JNT|SPX|LAIN>/`: PDF per sub-blok
rak (1QTY-REGULER-BLOK-A1/A2/.../LAINNYA; per lorong BLOK-A1-1, BLOK-A1-2, ... bila sku_spesial.TINGKAT_PECAH_SATUAN
= "lorong"; gabungan lintas sesi/picklist, urut nomor PICK).
Nama PDF satuan asal diperiksa dulu (skema_pdf): yang sudah sampai tingkat target dipakai apa adanya; yang masih lebih
kasar (BLOK-A, BLOK-A1 pada target lorong), LAINNYA, atau skema rak lama (2A, 1B, ...) dipecah per halaman memakai rak
master SKU (kelompok_dari_rak()); tidak pernah pindah ke luar kelompok asalnya.

Pemakaian:
  python src/pilah_satuan.py --tanggal 2026-10-13 [--sesi 1-2-3]   (tanpa --sesi: semua sesi)
  --analisis-saja (tanpa tulis file), --cache FILE, --json: dipakai server_ui.py (menu Pilah di UI)
  python src/pilah_satuan.py --folder label-pengiriman/2026-10-13 [--min-resi 3] [--tanpa-pdf]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook
from pypdf import PdfReader, PdfWriter

import kurasi_satuan
import nama_sesi as pola_sesi
import proses_label
import resi_tercetak
import sumber_daya
from sku_spesial import (AWALAN_KOMPONEN_DIABAIKAN, BLOK_RAK, KURIR_DIIZINKAN, LABEL_RAK_LAINNYA, MIN_RESI,
                         PECAH_SATUAN_PER_SUB_BLOK, TINGKAT_BLOK, TINGKAT_LORONG, blok_induk, kedalaman_kelompok,
                         kedalaman_tingkat, kunci_nama_kelompok, label_kelompok, lorong_rak,
                         sku_dikecualikan_spesial, sub_blok_rak, tingkat_pecah_satuan, turunan_atau_sama)

ROOT = Path(__file__).resolve().parent.parent
FOLDER_LABEL = ROOT / "label-pengiriman"
# Pilah berlaku untuk SEMUA subfolder satuan (JNT_SATUAN/SPX_SATUAN/SPXHEMAT_SATUAN/..., SATUAN lama); hasilnya
# dipisah lagi J&T vs SPX per resi. Tidak ada batas jam proses sesi.
# Hasil analisis di cache (--cache) hanya dipercaya selama ini: pesanan bisa dibatalkan di Jubelio
# di antara "Analisis" dan "Buat folder" - cache lama bisa memuat label pesanan yang sudah batal.
UMUR_CACHE_MAKS_S = 15 * 60
# Sesi yang file PDF-nya diubah dalam rentang ini dianggap MASIH ditulis proses harian: PDF-nya belum
# lengkap, jadi tidak boleh dipilah (0 = nonaktif, dipakai tes).
MASA_TENANG_S = 120
POLA_FOLDER_SATUAN = re.compile(r"^(?:[A-Za-z0-9]+_)?SATUAN$", re.IGNORECASE)   # SATUAN, JNT_SATUAN, SPXHEMAT_SATUAN, ...
FOLDER_SISA_TERPAKAI = "sudah-dipilah-lagi"   # di SISA-SATUAN-<lama>: PDF sisa yang digantikan pilah lanjutan
NAMA_FOLDER_HASIL = kurasi_satuan.AWALAN_SPESIAL
NAMA_FOLDER_SISA = kurasi_satuan.AWALAN_SISA
POLA_PICK = re.compile(r"^PICK-0*(\d+)_", re.IGNORECASE)
POLA_WAKTU_FILE = re.compile(r"_(\d{4}-\d{2}-\d{2})_(\d{2})(\d{2})(\d{2})\.pdf$", re.IGNORECASE)
POLA_PICK_PENUH = re.compile(r"^(PICK-\d+)_", re.IGNORECASE)
POLA_RESI = re.compile(r"No Resi:\s*([A-Za-z0-9]+)")
POLA_PESANAN = re.compile(r"No Pesanan\s*:\s*([A-Za-z0-9\-]+)")

log = logging.getLogger("pilah-satuan")


def parse_sesi(teks: str | None) -> list[str] | None:
    """"1-2-3" / "1,2,3" / "1 2 3" -> ["1", "2", "3"] (unik, urut); kosong -> None (semua sesi)."""
    if not teks or not teks.strip():
        return None
    bagian = [b for b in re.split(r"[-,\s]+", teks.strip().upper().replace("-PEMULIHAN", "P")) if b]
    if not all(pola_sesi.POLA_KODE.match(b.upper()) for b in bagian):
        raise ValueError(f"Sesi harus angka (P di belakang = folder N-PEMULIHAN) dipisah '-' atau ',': {teks!r}")
    return sorted({f"{int(b.rstrip('Pp'))}{'P' if b.upper().endswith('P') else ''}" for b in bagian},
                  key=pola_sesi.urutan_kode)


class SesiTidakValid(ValueError):
    """Sesi yang diminta tidak boleh dipilah (tidak ada label satuan / masih ditulis proses harian /
    pilihan sesi bentrok)."""


class KurasiBentrok(ValueError):
    """Sebagian PDF satuan sudah dikurasi ke folder hasil pilah LAIN yang masih ada."""


def pesan_bentrok(b: dict[str, list[str]]) -> str:
    return ("; ".join(f"{len(n)} PDF sudah dikurasi ke hasil pilah SPESIAL-SATUAN-{s} / SISA-SATUAN-{s}" for s, n in sorted(b.items()))
            + " - hapus folder hasil itu dulu atau pilih sesi yang persis sama")


def umur_file_terbaru(folder_sesi: Path) -> float | None:
    """Detik sejak PDF di folder sesi terakhir diubah (None kalau tak ada PDF)."""
    waktu = []
    for f in folder_sesi.rglob("*.pdf"):
        try:
            waktu.append(f.stat().st_mtime)
        except OSError:
            pass
    return time.time() - max(waktu) if waktu else None


def waktu_mulai_sesi(folder_sesi: Path) -> datetime | None:
    """Waktu sesi mulai diproses = cap waktu TERAWAL di nama file PDF mana pun di folder sesi
    (`..._2026-10-13_201932.pdf`); bukan mtime, yang berubah karena sinkron/salin. None kalau
    tak ada PDF bercap waktu."""
    waktu = []
    for f in folder_sesi.rglob("*.pdf"):
        m = POLA_WAKTU_FILE.search(f.name)
        if m:
            try:
                waktu.append(datetime.fromisoformat(f"{m.group(1)}T{m.group(2)}:{m.group(3)}:{m.group(4)}"))
            except ValueError:
                pass
    return min(waktu) if waktu else None


def sesi_asal(folder_sesi: Path) -> Path:
    """Folder N-PEMULIHAN dibuat ulang di jam pemulihan, padahal jam tampilan di UI menyangkut kapan sesi
    ASALNYA diproses. Penanda `pulihan.json`
    ({"asal": "YYYY-MM-DD/N"}, ditulis main.py --pulihkan-sesi) menunjuk sesi asal; tanpa penanda =
    folder itu sendiri."""
    try:
        asal = json.loads((folder_sesi / pola_sesi.NAMA_PENANDA_PULIHAN).read_text(encoding="utf-8"))["asal"]
        folder = folder_sesi.parent.parent / asal
        return folder if folder.is_dir() else folder_sesi
    except (OSError, ValueError, KeyError, TypeError):
        return folder_sesi


def pdf_satuan_sesi(folder_sesi: Path) -> list[Path]:
    """PDF SEMUA jenis satuan sebuah sesi: gabungan (`SATUAN`) + per kurir (`JNT_SATUAN`, `SPX_SATUAN`,
    `SPXHEMAT_SATUAN`, `JNTSIANG_SATUAN` ...), urut nomor PICK."""
    hasil = [f for d in folder_sesi.iterdir()
             if d.is_dir() and POLA_FOLDER_SATUAN.match(d.name)
             for f in d.glob("*.pdf") if POLA_PICK.match(f.name)] if folder_sesi.is_dir() else []
    return sorted(hasil, key=lambda f: int(POLA_PICK.match(f.name).group(1)))


def periksa_sesi(folder_sesi: Path) -> tuple[bool, str | None]:
    """(boleh dipilah, alasan kalau tidak). Tidak ada syarat jam; hanya perlu ada label satuan dan sesi tidak
    sedang ditulis proses harian."""
    if not pdf_satuan_sesi(folder_sesi):
        return False, "Tidak ada label satuan"
    umur = umur_file_terbaru(folder_sesi)
    if MASA_TENANG_S and umur is not None and umur < MASA_TENANG_S:
        return False, f"Sesi masih menulis label ({int(umur)} detik lalu) - tunggu proses selesai"
    return True, None


def pdf_terpilih(folder_tanggal: Path, sesi: list[str] | None = None) -> tuple[list[Path], list[str]]:
    """(PDF satuan, daftar sesi) yang BOLEH dipilah. `sesi` eksplisit: salah satu tidak boleh ->
    SesiTidakValid (tidak ada yang diproses diam-diam). Tanpa `sesi`: semua sesi yang boleh."""
    if sesi:
        kandidat = sesi
    else:
        kandidat = sorted((k for d in folder_tanggal.iterdir() if d.is_dir() and (k := pola_sesi.kode_sesi(d.name))),
                          key=pola_sesi.urutan_kode)
    ganda = sorted({k for k in kandidat if k.endswith("P") and k[:-1] in kandidat}, key=pola_sesi.urutan_kode)
    if sesi and ganda:   # sesi asal + hasil pemulihannya berisi resi yang sama -> dobel
        raise SesiTidakValid("Sesi " + ", ".join(f"{k[:-1]} dan {k}" for k in ganda) +
                             ": pilih salah satu (N-PEMULIHAN berisi ulang semua picklist sesi N)")
    kandidat = [k for k in kandidat if k not in {g[:-1] for g in ganda}] if not sesi else kandidat
    layak, ditolak = [], []
    for nomor in kandidat:
        ok, alasan = periksa_sesi(folder_tanggal / pola_sesi.folder_dari_kode(nomor))
        (layak if ok else ditolak).append(nomor if ok else (nomor, alasan))
    if sesi and ditolak:
        raise SesiTidakValid("; ".join(f"Sesi {n}: {a}" for n, a in ditolak))
    if not layak:
        raise SesiTidakValid("Tidak ada sesi yang boleh dipilah (tidak ada label satuan atau sesi masih menulis label)")
    return cari_pdf_satuan(folder_tanggal, layak), layak


def cari_pdf_satuan(folder_tanggal: Path, sesi: list[str] | None = None) -> list[Path]:
    """PDF SEMUA jenis satuan (gabungan `SATUAN` + per kurir `JNT_SATUAN` dst, lihat pdf_satuan_sesi())
    sesi terpilih (default semua sesi), urut nomor PICK."""
    folder = ([folder_tanggal / pola_sesi.folder_dari_kode(s) for s in sesi] if sesi
              else [d for d in folder_tanggal.iterdir() if d.is_dir()])
    hasil = [f for d in folder for f in pdf_satuan_sesi(d)]
    return sorted(hasil, key=lambda f: int(POLA_PICK.match(f.name).group(1)))


def kunci_halaman(teks: str) -> tuple[str | None, str | None]:
    """(No Resi, No Pesanan) dari teks satu halaman label; None kalau tidak ketemu."""
    resi = POLA_RESI.search(teks)
    pesanan = POLA_PESANAN.search(teks)
    return (resi.group(1) if resi else None, pesanan.group(1) if pesanan else None)


def _angka(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 1.0   # field tak ada/kosong: anggap qty 1 (picklist satuan memang 1 qty)


def sku_dikecualikan(sku: str) -> bool:
    """Awalan SKU yang tidak pernah jadi spesial (sama dengan spesial biasa, mis. C225-UB)."""
    return sku_dikecualikan_spesial(sku)


def item_picklist(k, nomor: int) -> list[dict]:
    """Item picklist (tanpa yang CANCELED) -> {sku, pesanan, resi, kurir, boleh_spesial}.
    `boleh_spesial` False (resi tetap jadi sisa) untuk pesanan yang di spesial biasa juga tidak lolos:
    bundle (item komponen ber-`bundle_item_id`; bundle PTAA pun tidak bisa dikenali dari kode komponen,
    jadi semua bundle ditolak - BD dst), lebih dari 1 item per pesanan, atau qty bukan 1."""
    p = k.get(f"sales/picklists/{nomor}")
    items = [i for i in p.get("items") or [] if i.get("wms_status") != "CANCELED"]
    jumlah = Counter(str(i.get("salesorder_no") or "") for i in items)
    sku_pesanan: dict[str, list[str]] = defaultdict(list)
    for i in items:
        sku_pesanan[str(i.get("salesorder_no") or "")].append(str(i.get("item_code") or ""))
    hasil = []
    for i in items:
        pesanan = str(i.get("salesorder_no") or "")
        boleh = (jumlah[pesanan] == 1 and not i.get("bundle_item_id")
                 and _angka(i.get("qty_ordered")) == 1)
        hasil.append({"sku": str(i.get("item_code") or ""), "pesanan": pesanan,
                      "resi": str(i.get("tracking_no") or ""), "kurir": str(i.get("shipper") or ""),
                      "boleh_spesial": boleh, "sku_pesanan": sku_pesanan[pesanan]})
    return hasil


def petakan_halaman(pdf: Path, items: list[dict]) -> tuple[list[dict], int]:
    """Cocokkan tiap label PDF ke item (resi dulu, lalu nomor pesanan). Halaman lanjutan satu label ikut di
    baris halaman pertamanya (b["lanjutan"]). Mengembalikan (baris per label yang cocok, jumlah halaman tak
    cocok)."""
    per_resi = {i["resi"]: i for i in items if i["resi"]}
    per_pesanan = {i["pesanan"]: i for i in items if i["pesanan"]}
    baris, tak_cocok = [], 0
    teks = [h.extract_text() or "" for h in PdfReader(str(pdf)).pages]
    kunci = resi_tercetak.kunci_halaman(teks)
    label: list[list[int]] = []
    for no, k in enumerate(kunci):
        if label and k and k == kunci[no - 1]:
            label[-1].append(no)
        else:
            label.append([no])
    for halaman in label:
        resi, pesanan = kunci_halaman(teks[halaman[0]])
        item = per_resi.get(resi) or per_pesanan.get(pesanan)
        if not item:
            tak_cocok += len(halaman)
            continue
        baris.append({**item, "pdf": pdf, "halaman": halaman[0], "lanjutan": halaman[1:]})
    return baris, tak_cocok


def kurir_diizinkan(kurir: str) -> bool:
    """Sama dengan R3 SKU spesial: teks kurir diawali J&T atau SPX (tak peka huruf besar/kecil)."""
    return str(kurir or "").strip().upper().startswith(tuple(a.upper() for a in KURIR_DIIZINKAN))


def kode_kurir(kurir: str) -> str:
    """"JNT" / "SPX" / "LAIN" dari teks kurir Jubelio (semua varian J&T = JNT, semua varian SPX = SPX)."""
    teks = str(kurir or "").strip().upper()
    if teks.startswith("J&T"):
        return "JNT"
    return "SPX" if teks.startswith("SPX") else "LAIN"


def kurir_folder_asal(pdf: Path) -> str | None:
    """"JNT"/"SPX" dari folder satuan per kurir (JNT_SATUAN, JNTSIANG_SATUAN, SPXHEMAT_SATUAN, ...);
    None untuk folder gabungan lama `SATUAN`."""
    return next((k for k in ("JNT", "SPX") if pdf.parent.name.upper().startswith(k)), None)


def pisah_salah_kurir(baris: list[dict]) -> tuple[list[dict], list[dict]]:
    """(baris yang kurirnya cocok, baris yang kurir Jubelio-nya BEDA dengan folder asal labelnya). Kurir
    kosong atau folder tanpa kurir tidak bisa dibandingkan -> dianggap cocok."""
    cocok, beda = [], []
    for b in baris:
        asal = kurir_folder_asal(b["pdf"])
        salah = asal and str(b.get("kurir") or "").strip() and kode_kurir(b["kurir"]) != asal
        (beda if salah else cocok).append(b)
    return cocok, beda


def teks_salah_kurir(b: dict) -> str:
    return (f"{b['pesanan']} (resi {b['resi'] or '-'}): label di {b['pdf'].parent.name}, kurir sekarang "
            f"{b['kurir']} - {b['pdf'].name} halaman {b['halaman'] + 1}")


def pisah_kurir(baris: list[dict]) -> dict[str, list[dict]]:
    """Baris per kurir, urut JNT, SPX, LAIN (yang kosong tidak ada)."""
    hasil: dict[str, list[dict]] = {k: [] for k in kurasi_satuan.KURIR_HASIL}
    for b in baris:
        hasil[kode_kurir(b.get("kurir"))].append(b)
    return {k: v for k, v in hasil.items() if v}


def kelompokkan(baris: list[dict], min_resi: int = MIN_RESI) -> tuple[dict[str, list[dict]], dict[str, int]]:
    """(SKU dengan >= min_resi halaman, jumlah resi SKU yang di bawah ambang). Resi dobel
    (halaman yang sama muncul 2x) hanya dihitung sekali. Resi berkurir selain J&T/SPX tidak
    pernah dihitung (tetap jadi sisa satuan)."""
    per_sku: dict[str, dict[str, dict]] = defaultdict(dict)
    for b in baris:
        if (not kurir_diizinkan(b.get("kurir")) or sku_dikecualikan(b["sku"])
                or not b.get("boleh_spesial", True)):
            continue
        per_sku[b["sku"]].setdefault(b["resi"] or b["pesanan"], b)
    layak = {s: list(d.values()) for s, d in per_sku.items() if len(d) >= min_resi}
    sisa = {s: len(d) for s, d in per_sku.items() if len(d) < min_resi}
    return layak, sisa


def skema_pdf(pdf: Path) -> str:
    """Skema kelompok rak di nama PDF satuan: "lorong" (BLOK-A1-12), "sub-blok" (BLOK-A1), "blok" (gabungan
    per blok, BLOK-A), "lainnya", atau "lama" (grup rak/lantai sebelum 2026-12-09: 2A, 1B, ...)."""
    kode = _kode_kelompok(nama_kelompok(pdf)).upper()
    if kode == LABEL_RAK_LAINNYA:
        return "lainnya"
    m = re.fullmatch(rf"BLOK-([{''.join(BLOK_RAK)}])(\d*)(?:-(\d+))?", kode)
    if not m or (m.group(3) and not m.group(2)):
        return "lama"
    return "lorong" if m.group(3) else "sub-blok" if m.group(2) else "blok"


def tingkat_target() -> str:
    """Tingkat hasil pilah: sku_spesial.tingkat_pecah_satuan() ("sub-blok" bawaan, "lorong" bila dinyalakan);
    sakelar lama PECAH_SATUAN_PER_SUB_BLOK False = "blok" (tidak ada pemecahan)."""
    return tingkat_pecah_satuan() if PECAH_SATUAN_PER_SUB_BLOK else TINGKAT_BLOK


def perlu_pecah(pdf: Path) -> bool:
    """PDF yang lebih KASAR dari tingkat target dipecah per rak master SKU: dengan target sub-blok = BLOK-A
    gabungan, LAINNYA, skema lama; dengan target lorong ditambah BLOK-A1. PDF yang sudah sekasar-rincinya
    atau lebih rinci (BLOK-A1-12) tidak pernah dipecah ulang."""
    target = tingkat_target()
    if target == TINGKAT_BLOK:
        return False
    skema = skema_pdf(pdf)
    return (kedalaman_kelompok(_kode_kelompok(nama_kelompok(pdf)).upper().removeprefix("BLOK-"))
            if skema in ("blok", "sub-blok", "lorong") else 0) < kedalaman_tingkat(target)


def kelompok_dari_rak(pdf: Path, skus: list[str], rak: dict[str, str]) -> str:
    """Kelompok satu halaman dari PDF gabungan/skema lama, berdasarkan rak master semua barang pesanannya
    (komponen TL diabaikan kalau ada barang lain). PDF blok/sub-blok (BLOK-A, BLOK-A1) hanya boleh turun ke
    kelompok di bawahnya (A -> A1 -> A1-3, sampai tingkat target); rak tidak lengkap/di luar kelompok itu ->
    tetap kelompok asal. PDF LAINNYA/skema lama: rak tidak diketahui atau lintas blok -> LAINNYA."""
    asal = _kode_kelompok(nama_kelompok(pdf)).upper()
    induk = asal.removeprefix("BLOK-") if skema_pdf(pdf) in ("blok", "sub-blok") else None
    lorong = tingkat_target() == TINGKAT_LORONG
    utama = [s for s in skus if not s.upper().startswith(AWALAN_KOMPONEN_DIABAIKAN)] or skus
    unit, lengkap = set(), bool(utama)
    for s in utama:
        for segmen in str(rak.get(s) or "").split(" - "):
            if b := ((lorong_rak(segmen) or sub_blok_rak(segmen)) if lorong else sub_blok_rak(segmen)):
                unit.add(b)
            else:
                lengkap = False
    label = label_kelompok(unit) if lengkap and unit else None
    if induk:
        kode = f"BLOK-{label}" if label and turunan_atau_sama(label, induk) else asal
    else:
        kode = f"BLOK-{label}" if label and blok_induk(label) in BLOK_RAK else LABEL_RAK_LAINNYA
    return f"1QTY-REGULER-{kode}"


def pasang_kelompok(k, baris: list[dict]) -> None:
    """Isi b["kelompok"] tiap halaman: dari nama PDF asal, kecuali PDF gabungan/skema lama yang dipecah
    memakai rak master (READ-ONLY, hanya untuk SKU di PDF seperti itu)."""
    pecah = [b for b in baris if perlu_pecah(b["pdf"])]
    skus = sorted({s for b in pecah for s in b["sku_pesanan"]})
    if skus:
        log.info("PDF satuan gabungan/skema lama: mencari rak %d SKU untuk %d halaman", len(skus), len(pecah))
    rak = proses_label._rak_per_sku(k, skus)
    for b in baris:
        b["kelompok"] = (kelompok_dari_rak(b["pdf"], b["sku_pesanan"], rak) if perlu_pecah(b["pdf"])
                         else nama_kelompok(b["pdf"]))


def kelompok_baris(b: dict) -> str:
    return b.get("kelompok") or nama_kelompok(b["pdf"])


def _kedalaman_kelompok_baris(b: dict) -> int:
    """Kedalaman kelompok halaman: BLOK-A 1, BLOK-A1 2, BLOK-A1-12 3; selain itu (LAINNYA, skema lama) 0."""
    m = re.search(r"BLOK-([A-Z]\d*(?:-\d+)?)$", kelompok_baris(b))
    return kedalaman_kelompok(m.group(1)) if m else 0


def belum_terpecah(baris: list[dict]) -> int:
    """Halaman PDF yang perlu dipecah (lihat perlu_pecah()) tetapi tetap tidak bisa dibawa ke tingkat target
    (rak SKU tidak diketahui, atau pesanannya terbukti tersebar sehingga sah tinggal di kelompok induk).
    PDF LAINNYA tidak dihitung: tetap LAINNYA memang wajar."""
    return sum(1 for b in baris if perlu_pecah(b["pdf"]) and skema_pdf(b["pdf"]) != "lainnya" and _kedalaman_kelompok_baris(b) < kedalaman_tingkat(tingkat_target()))


def kelompok_sisa(baris: list[dict], layak: dict[str, list[dict]]) -> dict[str, list[dict]]:
    """Halaman yang TIDAK dipindah ke SPESIAL-SATUAN, dikelompokkan per kelompok rak (b["kelompok"], mis.
    "1QTY-REGULER-BLOK-A1"; tanpa itu token di nama file), urut nomor PICK lalu halaman. Resi dobel
    hanya diambil sekali."""
    dipakai = {b["resi"] or b["pesanan"] for bs in layak.values() for b in bs}
    per_kelompok: dict[str, list[dict]] = defaultdict(list)
    for b in sorted(baris, key=lambda b: (int(POLA_PICK.match(b["pdf"].name).group(1)), b["halaman"])):
        kunci = b["resi"] or b["pesanan"]
        if kunci in dipakai:
            continue
        dipakai.add(kunci)
        per_kelompok[kelompok_baris(b)].append(b)
    return dict(per_kelompok)


POLA_BLOK_LAMA = re.compile(r"BLOK(?=[A-D])", re.IGNORECASE)   # label sebelum 2026-12-09 siang


def nama_kelompok(pdf: Path) -> str:
    """"PICK-000162177_1QTY-REGULER-BLOK-A_2026-...pdf" -> "1QTY-REGULER-BLOK-A". Satuan per kurir
    ("PICK-..._JNT-1QTY-REGULER-BLOK-A_...", "SPXHEMAT-1QTY-...") dinormalkan tanpa awalan kurir supaya
    satu kelompok rak dengan satuan gabungan. Label lama tanpa tanda hubung ("BLOKA") disamakan dengan
    "BLOK-A"."""
    bagian = pdf.stem.split("_")
    if len(bagian) < 2:
        return "LAINNYA"
    m = re.search(r"1QTY-REGULER-.+$", bagian[1], re.IGNORECASE)
    return POLA_BLOK_LAMA.sub("BLOK-", m.group(0) if m else bagian[1])


def tulis_pdf(folder: Path, sku: str, baris: list[dict], awalan: str = "SPESIAL-SATUAN",
              rak: str | None = None) -> Path:
    """`rak`: kelompok rak dominan, disisipkan di nama file (`SPESIAL-SATUAN_2A_<SKU>_3resi.pdf`) supaya
    urutan nama = urutan cetak (rak -> SKU)."""
    w = PdfWriter()
    sumber: dict[Path, PdfReader] = {}
    for b in baris:
        rd = sumber.setdefault(b["pdf"], PdfReader(str(b["pdf"])))
        for no in (b["halaman"], *b.get("lanjutan", ())):
            w.add_page(rd.pages[no])
    nama = re.sub(r'[\\/:*?"<>|\s]+', "_", sku)
    tujuan = folder / (f"{awalan}_{rak}_{nama}_{len(baris)}resi.pdf" if rak else f"{awalan}_{nama}_{len(baris)}resi.pdf")
    with open(tujuan, "wb") as f:
        w.write(f)
    return tujuan


def _kode_kelompok(kelompok: str) -> str:
    return kelompok.replace("1QTY-REGULER-", "")


def rak_dominan(baris: list[dict]) -> str:
    """Kelompok rak (BLOK-A1/.../LAINNYA) tempat paling banyak halaman SKU itu berasal."""
    hitung = Counter(_kode_kelompok(kelompok_baris(b)) for b in baris)
    return sorted(hitung.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]


def urutan_spesial(layak: dict[str, list[dict]]) -> list[tuple[str, list[dict]]]:
    """SKU spesial urut cetak: kelompok rak dulu (BLOK-A1, BLOK-A2, ..., BLOK-D1, LAINNYA), lalu SKU -
    seperti spesial biasa yang mengikuti urutan fisik rak, bukan abjad SKU saja."""
    return sorted(layak.items(), key=lambda kv: (kunci_nama_kelompok(rak_dominan(kv[1])), kv[0]))


def nama_sesi(pdfs: list[Path]) -> str:
    """Sesi yang benar-benar dipakai, mis. "1-2-3" (dari nama folder sesi PDF)."""
    kode = {pola_sesi.kode_sesi(f.parent.parent.name) or f.parent.parent.name for f in pdfs}
    return "-".join(sorted(kode, key=lambda n: (pola_sesi.POLA_KODE.match(n) is None, pola_sesi.urutan_kode(n), n)))


def tulis_excel(folder: Path, layak: dict[str, list[dict]], sesi: str, kurir: str) -> Path:
    """detail-resi-spesial-satuan-<sesi>-<kurir>.xlsx: FORMAT SAMA PERSIS dengan detail-resi-spesial.xlsx
    (proses_label.catat_detail_spesial) - satu sheet "Detail", kolom KOLOM_DETAIL_SPESIAL
    (No Picklist, SKU, No Pesanan, No Resi), lebar kolom sama, tanpa kolom/sheet tambahan.
    No Picklist = picklist satuan asal resi itu; baris terkelompok per SKU."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Detail"
    ws.append(list(proses_label.KOLOM_DETAIL_SPESIAL))
    for kol, lebar in zip("ABCD", (18, 16, 22, 18)):
        ws.column_dimensions[kol].width = lebar
    for sku, baris in urutan_spesial(layak):
        for b in baris:
            nilai = {"No Picklist": POLA_PICK_PENUH.match(b["pdf"].name).group(1), "SKU": sku,
                     "No Pesanan": b["pesanan"], "No Resi": b["resi"]}
            ws.append([nilai[kol] for kol in proses_label.KOLOM_DETAIL_SPESIAL])
    tujuan = folder / f"detail-resi-spesial-satuan-{sesi}-{kurir}.xlsx"
    wb.save(tujuan)
    return tujuan


PENANDA_JSON = "##HASIL## "      # baris stdout berisi ringkasan JSON (dibaca server_ui.py)


def tanda_pdf(pdfs: list[Path], folder_tanggal: Path) -> list[list]:
    """Tanda tangan daftar PDF (path relatif + ukuran) - penentu cache analisis masih berlaku."""
    return [[f.relative_to(folder_tanggal).as_posix(), f.stat().st_size] for f in pdfs]


def baca_cache(cache: Path | None, folder_tanggal: Path, pdfs: list[Path]) -> tuple[list[dict], int] | None:
    """Baris hasil pemetaan dari cache analisis kalau tanggal & daftar PDF-nya sama persis."""
    if not cache or not cache.is_file():
        return None
    try:
        d = json.loads(cache.read_text(encoding="utf-8"))
        if d.get("folder") != str(folder_tanggal) or d.get("tanda") != tanda_pdf(pdfs, folder_tanggal):
            return None
        if not 0 <= time.time() - float(d.get("dibuat", 0)) <= UMUR_CACHE_MAKS_S:
            return None   # kedaluwarsa (atau tanpa cap waktu): pesanan bisa sudah batal
        if any(kunci not in b for b in d["baris"] for kunci in ("boleh_spesial", "kelompok", "lanjutan")):
            return None   # cache dari versi lama (syarat bundle/qty, kelompok rak, atau halaman lanjutan)
        return [{**b, "pdf": folder_tanggal / b["pdf"]} for b in d["baris"]], int(d["tak_cocok"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def simpan_cache(cache: Path, folder_tanggal: Path, pdfs: list[Path], semua: list[dict], tak_cocok: int) -> None:
    cache.parent.mkdir(parents=True, exist_ok=True)
    sementara = cache.with_name(cache.name + ".tmp")
    sementara.write_text(json.dumps({
        "folder": str(folder_tanggal), "tanda": tanda_pdf(pdfs, folder_tanggal), "tak_cocok": tak_cocok,
        "dibuat": time.time(),
        "baris": [{**b, "pdf": b["pdf"].relative_to(folder_tanggal).as_posix()} for b in semua]},
        ensure_ascii=False), encoding="utf-8")
    sementara.replace(cache)


def kumpulkan(k, folder_tanggal: Path, pdfs: list[Path], cache: Path | None = None) -> tuple[list[dict], int]:
    """(baris halaman->SKU/resi, jumlah halaman tak cocok) dari semua `pdfs`; dari cache analisis
    bila masih berlaku (tanpa memanggil Jubelio), kalau tidak dari API lalu disimpan ke cache."""
    dari_cache = baca_cache(cache, folder_tanggal, pdfs)
    if dari_cache:
        log.info("Memakai hasil analisis sebelumnya (%d PDF) - Jubelio tidak dipanggil", len(pdfs))
        return dari_cache
    semua, tak_cocok_total = [], 0
    for pdf in pdfs:
        nomor = int(POLA_PICK.match(pdf.name).group(1))
        baris, tak_cocok = petakan_halaman(pdf, item_picklist(k, nomor))
        tak_cocok_total += tak_cocok
        semua += baris
        log.info("%s: %d label dipetakan%s", pdf.name, len(baris),
                 f", {tak_cocok} halaman TIDAK cocok" if tak_cocok else "")
    pasang_kelompok(k, semua)
    if cache:
        try:
            simpan_cache(cache, folder_tanggal, pdfs, semua, tak_cocok_total)
        except OSError as e:
            log.warning("Cache analisis tidak tersimpan: %s", e)
    return semua, tak_cocok_total


def _sidik(f: Path) -> str:
    return hashlib.sha256(f.read_bytes()).hexdigest()


def nomor_terlompat_satuan(pdfs: list[Path]) -> list[int]:
    """Nomor PICK yang terlompat DI ANTARA picklist satuan satu sesi (kelompok BLOK-A, BLOK-B, ... dibuat
    berurutan) dan tidak ada di folder sesi itu - tanda ada picklist satuan yang gagal/terhenti, jadi
    pesanannya tidak ikut terhitung. Hanya peringatan (hasil pilah tetap sah)."""
    per_sesi: dict[Path, list[int]] = defaultdict(list)
    for f in pdfs:
        per_sesi[f.parent.parent].append(int(POLA_PICK.match(f.name).group(1)))
    hilang: set[int] = set()
    for folder_sesi, nomor in per_sesi.items():
        ada = {int(m.group(1)) for f in folder_sesi.rglob("*.pdf") if (m := POLA_PICK.match(f.name))}
        hilang |= set(range(min(nomor), max(nomor) + 1)) - ada
    return sorted(hilang)


def bersihkan_hasil_lama(folder: Path) -> dict[Path, str]:
    """Hapus file keluaran program ini yang ada di `folder` (pilah ulang dengan pilihan lain
    tidak boleh menyisakan PDF lama). Hanya pola nama buatan sendiri. Mengembalikan {path: sidik
    isi} file yang dihapus, untuk membandingkan dengan hasil baru (lihat selesai_tulis())."""
    lama: dict[Path, str] = {}
    for pola in ("SPESIAL-SATUAN_*.pdf", "SISA-SATUAN_*.pdf", "detail-resi-spesial-satuan-*.xlsx"):
        for f in folder.glob(pola):
            lama[f] = _sidik(f)
            f.unlink()
    return lama


def selesai_tulis(lama: dict[Path, str], baru: list[Path]) -> int:
    """Status "sudah tercetak" file hasil yang ISINYA berubah atau yang hilang tidak boleh
    menempel (nama sama, isi beda = label lain); file dengan isi identik tetap tercetak
    (PDF dibuat deterministik). Mengembalikan jumlah catatan yang dilupakan."""
    import print_spesial
    sama = {f for f in baru if f in lama and f.suffix == ".pdf" and _sidik(f) == lama[f]}
    return print_spesial.lupakan_sudah_dicetak([f for f in lama if f not in sama])


def rantai_label(label: str) -> list[str]:
    """"1-2+3+4" -> ["1-2", "1-2+3", "1-2+3+4"]: label hasil pilah tiap putaran (pilah lanjutan bertingkat)."""
    bagian = label.split("+")
    return ["+".join(bagian[:i + 1]) for i in range(len(bagian))]


def periksa_lanjutan(folder_tanggal: Path, lama: str, sesi: list[str] | None) -> list[str]:
    """Validasi pilah LANJUTAN (satuan sesi baru `sesi` digabung dengan SISA hasil pilah `lama`, mis. "1-2").
    Mengembalikan kode sesi lama. SesiTidakValid kalau hasil lama tidak ada, sesi baru kosong/tumpang
    tindih, atau SISA-SATUAN lama sudah (sebagian) dicetak - dicetak lagi lewat putaran ini = label dobel."""
    if not sesi:
        raise SesiTidakValid("Pilah lanjutan butuh sesi baru (mis. --sesi 3)")
    try:
        sesi_lama = parse_sesi(lama.replace("+", "-"))
    except ValueError as e:
        raise SesiTidakValid(str(e)) from None
    if not sesi_lama:
        raise SesiTidakValid("Label hasil pilah sebelumnya kosong")
    if not any(kurasi_satuan.folder_hasil_ada(folder_tanggal, a, lama) for a in kurasi_satuan.AWALAN_HASIL):
        raise SesiTidakValid(f"Hasil pilah {lama} tidak ditemukan di {folder_tanggal.name} "
                             f"(SPESIAL-SATUAN-{lama} / SISA-SATUAN-{lama})")
    tumpang = sorted(set(sesi) & set(sesi_lama), key=pola_sesi.urutan_kode)
    if tumpang:
        raise SesiTidakValid(f"Sesi {', '.join(tumpang)} sudah termasuk hasil pilah {lama}")
    tercetak = pdf_tercetak(kurasi_satuan.folder_hasil_ada(folder_tanggal, NAMA_FOLDER_SISA, lama))
    if tercetak:
        raise SesiTidakValid(f"{len(tercetak)} PDF di SISA-SATUAN-{lama} sudah dicetak - pilah lanjutan hanya "
                             "untuk sisa yang belum dicetak (resi yang sama akan tercetak dobel)")
    return sesi_lama


def pdf_tercetak(folders: list[Path]) -> list[Path]:
    """PDF di `folders` yang sudah tercatat tercetak."""
    import print_spesial
    sudah = print_spesial.baca_sudah_dicetak()
    return [f for d in folders for f in d.glob("*.pdf") if str(f.resolve()) in sudah]


def resi_spesial_sebelumnya(folder_tanggal: Path, lama: str) -> set[str]:
    """No resi + No pesanan yang SUDAH masuk SPESIAL-SATUAN pada putaran-putaran sebelumnya (rantai `lama`):
    dari detail-resi-spesial-satuan-*.xlsx, atau - bila tak ada - dari teks halaman PDF-nya. Resi itu
    sudah dicetak sebagai spesial, jadi tidak boleh ikut dikelompokkan lagi di putaran lanjutan."""
    from openpyxl import load_workbook
    hasil: set[str] = set()
    for folder in (d for label in rantai_label(lama)
                   for d in kurasi_satuan.folder_hasil_ada(folder_tanggal, NAMA_FOLDER_HASIL, label)):
        excel = sorted(folder.glob("detail-resi-spesial-satuan-*.xlsx"))
        for f in excel:
            wb = load_workbook(f, read_only=True, data_only=True)
            try:
                baris = list(wb.active.iter_rows(values_only=True))
            finally:
                wb.close()
            if not baris:
                continue
            kolom = [i for i, h in enumerate(baris[0]) if h in ("No Resi", "No Pesanan")]
            for r in baris[1:]:
                hasil.update(str(r[i]).strip() for i in kolom if i < len(r) and r[i])
        if not excel:
            for f in folder.glob("*.pdf"):
                for halaman in PdfReader(str(f)).pages:
                    hasil.update(x for x in kunci_halaman(halaman.extract_text() or "") if x)
    return hasil


def pdf_untuk_pilah(folder_tanggal: Path, sesi: list[str] | None, lanjutan_dari: str | None = None) -> tuple[list[Path], list[Path], list[str]]:
    """(semua PDF yang dianalisis, PDF sesi BARU, kode sesi baru). Pilah biasa: keduanya sama. Pilah
    lanjutan: semua = satuan sesi lama (rantai `lanjutan_dari`) + satuan sesi baru, urut nomor PICK."""
    if not lanjutan_dari:
        pdfs, sesi_ok = pdf_terpilih(folder_tanggal, sesi)
        return pdfs, pdfs, sesi or sesi_ok
    sesi_lama = periksa_lanjutan(folder_tanggal, lanjutan_dari, sesi)
    pdfs_baru, sesi_ok = pdf_terpilih(folder_tanggal, sesi)
    pdfs_lama = cari_pdf_satuan(folder_tanggal, sesi_lama)
    if not pdfs_lama:
        raise SesiTidakValid(f"Tidak ada PDF satuan asal sesi {'-'.join(sesi_lama)} (hasil pilah {lanjutan_dari})")
    semua = sorted(pdfs_lama + pdfs_baru, key=lambda f: int(POLA_PICK.match(f.name).group(1)))
    return semua, pdfs_baru, sesi_ok


def pindahkan_sisa_terpakai(folder_tanggal: Path, lama: str) -> int:
    """PDF SISA-SATUAN-<lama> sudah digantikan hasil putaran lanjutan: dipindah ke subfolder (bukan dihapus -
    jejak masih ada, folder tetap ada supaya penanda "dikurasi" sesi lama tetap berlaku) agar tidak ikut
    tercetak bulk. Mengembalikan jumlah file yang dipindah."""
    jumlah = 0
    for folder in kurasi_satuan.folder_hasil_ada(folder_tanggal, NAMA_FOLDER_SISA, lama):
        pdfs = sorted(folder.glob("*.pdf"))
        if pdfs:
            tujuan = folder / FOLDER_SISA_TERPAKAI
            tujuan.mkdir(exist_ok=True)
            for f in pdfs:
                f.replace(tujuan / f.name)
        jumlah += len(pdfs)
    return jumlah


def pilah(k, folder_tanggal: Path, min_resi: int = MIN_RESI, buat_pdf: bool = True,
          sesi: list[str] | None = None, tulis: bool = True, cache: Path | None = None,
          lanjutan_dari: str | None = None) -> dict:
    """`tulis=False`: hanya analisis (tidak ada folder/file dibuat). Sesi tanpa label satuan atau yang
    masih menulis label ditolak: SesiTidakValid.

    J&T dan SPX dihitung & ditulis TERPISAH: hasil["layak"] = {kurir: {sku: baris}}, hasil["sisa"] =
    {kurir: {kelompok rak: baris}}, kurir = "JNT"/"SPX"/"LAIN".

    `lanjutan_dari` ("1-2"): pilah LANJUTAN - `sesi` adalah sesi BARU; satuan sesi lama digabung lagi
    TANPA resi yang sudah jadi SPESIAL-SATUAN-<lama> (sudah dicetak), lalu SKU yang kini >= min_resi jadi
    SPESIAL-SATUAN-<lama>+<sesi>, sisanya SISA-SATUAN-<lama>+<sesi>. Folder lama tidak dihapus; PDF
    SISA-SATUAN-<lama> dipindah ke subfolder `sudah-dipilah-lagi` (digantikan sisa baru)."""
    pdfs, pdfs_baru, sesi = pdf_untuk_pilah(folder_tanggal, sesi, lanjutan_dari)
    if not pdfs:
        raise SesiTidakValid(f"Tidak ada PDF satuan di {folder_tanggal} untuk sesi {'-'.join(sesi)}")
    semua, tak_cocok_total = kumpulkan(k, folder_tanggal, pdfs, cache)
    dikecualikan = 0
    if lanjutan_dari:
        sebelumnya = resi_spesial_sebelumnya(folder_tanggal, lanjutan_dari)
        sisa_baris = [b for b in semua if b["resi"] not in sebelumnya and b["pesanan"] not in sebelumnya]
        dikecualikan, semua = len(semua) - len(sisa_baris), sisa_baris
    semua, salah_kurir = pisah_salah_kurir(semua)
    layak: dict[str, dict[str, list[dict]]] = {}
    sisa_halaman: dict[str, dict[str, list[dict]]] = {}
    sisa_sku = 0
    for kurir, baris_kurir in pisah_kurir(semua).items():
        layak_kurir, sisa = kelompokkan(baris_kurir, min_resi)
        sisa_sku += len(sisa)
        if layak_kurir:
            layak[kurir] = layak_kurir
        if (kelompok := kelompok_sisa(baris_kurir, layak_kurir)):
            sisa_halaman[kurir] = kelompok
    label_sesi = f"{lanjutan_dari}+{'-'.join(sesi)}" if lanjutan_dari else "-".join(sesi)
    hasil = {"pdf": len(pdfs), "halaman": len(semua), "tak_cocok": tak_cocok_total,
             "kurir_lain": sum(1 for b in semua if not kurir_diizinkan(b.get("kurir"))),
             "layak": layak, "sisa_sku": sisa_sku, "file": [], "sesi": label_sesi,
             "lanjutan_dari": lanjutan_dari, "sudah_spesial": dikecualikan,
             "sisa": sisa_halaman, "salah_kurir": salah_kurir, "folder": [], "folder_sisa": [],
             "skema": dict(Counter(skema_pdf(f) for f in pdfs)), "belum_terpecah": belum_terpecah(semua)}
    hasil["terlompat"] = nomor_terlompat_satuan(pdfs)
    hasil["bentrok"] = kurasi_satuan.bentrok(pdfs, label_sesi)
    if lanjutan_dari:   # PDF sesi lama memang bertanda dikurasi ke hasil putaran sebelumnya: itu disengaja
        rantai = set(rantai_label(lanjutan_dari))
        hasil["bentrok"] = {s: n for s, n in hasil["bentrok"].items() if s not in rantai}
    if not tulis:
        return hasil
    if hasil["bentrok"] and buat_pdf:   # mode hanya-Excel tidak menandai dikurasi, jadi tidak bentrok
        raise KurasiBentrok(pesan_bentrok(hasil["bentrok"]))
    # Hasil versi lama (J&T+SPX digabung) yang sudah dicetak tidak boleh diganti folder per kurir:
    # nama filenya baru, jadi label yang sama akan dianggap belum tercetak (dobel).
    gabungan_lama = [kurasi_satuan.folder_hasil(folder_tanggal, a, label_sesi) for a in kurasi_satuan.AWALAN_HASIL]
    if buat_pdf and pdf_tercetak([d for d in gabungan_lama if d.is_dir()]):
        raise KurasiBentrok(f"Hasil pilah {label_sesi} versi lama (J&T & SPX digabung) sudah dicetak - jangan dibuat "
                            f"ulang; hapus folder SPESIAL-SATUAN-{label_sesi} / SISA-SATUAN-{label_sesi} dulu kalau "
                            "memang mau dicetak ulang")
    # Hasil pilah sebelumnya (sesi yang sama) selalu dibersihkan - termasuk folder yang kali ini tidak
    # terisi lagi (mis. ambang berubah sehingga tak ada sisa), supaya tidak tertinggal PDF usang.
    folder_lama = [d for a in kurasi_satuan.AWALAN_HASIL
                   for d in kurasi_satuan.folder_hasil_ada(folder_tanggal, a, label_sesi)]
    lama: dict[Path, str] = {}
    for f in folder_lama:
        lama.update(bersihkan_hasil_lama(f))
    for kurir, per_sku in layak.items():
        folder = kurasi_satuan.folder_hasil(folder_tanggal, NAMA_FOLDER_HASIL, label_sesi, kurir)
        folder.mkdir(parents=True, exist_ok=True)
        hasil["folder"].append(folder)
        hasil["file"].append(tulis_excel(folder, per_sku, label_sesi, kurir))
        if buat_pdf:
            for sku, baris in urutan_spesial(per_sku):
                hasil["file"].append(tulis_pdf(folder, sku, baris, f"{NAMA_FOLDER_HASIL}_{kurir}",
                                               rak=rak_dominan(baris)))
    if buat_pdf:
        for kurir, per_kelompok in sisa_halaman.items():
            folder = kurasi_satuan.folder_hasil(folder_tanggal, NAMA_FOLDER_SISA, label_sesi, kurir)
            folder.mkdir(parents=True, exist_ok=True)
            hasil["folder_sisa"].append(folder)
            for kelompok, baris in sorted(per_kelompok.items(), key=lambda kv: kunci_nama_kelompok(kv[0])):
                hasil["file"].append(tulis_pdf(folder, kelompok, baris, f"{NAMA_FOLDER_SISA}_{kurir}"))
    for f in folder_lama:   # folder yang kini kosong (tidak ada yang ditulis) dibuang
        if f.is_dir() and not any(f.iterdir()):
            f.rmdir()
    if lama:
        selesai_tulis(lama, hasil["file"])
    # Lanjutan: hanya PDF sesi BARU yang ditandai; PDF sesi lama tetap bertanda hasil putaran sebelumnya.
    if buat_pdf and (layak or sisa_halaman):
        kurasi_satuan.catat(pdfs_baru, label_sesi)   # PDF satuan asal ditandai "dikurasi" (jangan dicetak lagi)
        hasil["dikurasi"] = len(pdfs_baru)
        if lanjutan_dari:
            hasil["sisa_lama_dipindah"] = pindahkan_sisa_terpakai(folder_tanggal, lanjutan_dari)
    elif not buat_pdf:
        kurasi_satuan.hapus(pdfs_baru, label_sesi)   # hanya Excel: tak ada PDF pengganti -> asal tidak dikurasi
    return hasil


def ringkasan_json(h: dict) -> dict:
    """Ringkasan hasil untuk UI, per kurir: SKU spesial (jumlah, kelompok rak dominan, jumlah per sesi)
    dan jumlah resi sisa per kelompok rak ({kurir: {rak: n}})."""
    spesial = []
    for kurir, per_sku in h["layak"].items():
        for sku, baris in urutan_spesial(per_sku):   # urutan = urutan cetak (kurir -> rak -> SKU)
            per_sesi = Counter(b["pdf"].parent.parent.name for b in baris)
            spesial.append({"kurir": kurir, "sku": sku, "n": len(baris), "rak": rak_dominan(baris),
                            "sesi": dict(per_sesi)})
    return {"sesi": h["sesi"], "lanjutan_dari": h.get("lanjutan_dari"), "sudah_spesial": h.get("sudah_spesial", 0),
            "pdf": h["pdf"], "halaman": h["halaman"], "tak_cocok": h["tak_cocok"],
            "kurir_lain": h["kurir_lain"],
            "terlompat": [f"PICK-{n:09d}" for n in h["terlompat"]],
            "bentrok": {s: len(n) for s, n in h["bentrok"].items()},
            "tanpa_pdf": not any(f.suffix == ".pdf" for f in h["file"]) and bool(h["file"]),
            "spesial": spesial,
            "salah_kurir": [teks_salah_kurir(b) for b in h.get("salah_kurir", [])],
            "sisa": {kurir: {_kode_kelompok(k): len(b) for k, b in sorted(per.items(), key=lambda kv: kunci_nama_kelompok(kv[0]))}
                     for kurir, per in h["sisa"].items()},
            "skema": h.get("skema", {}), "belum_terpecah": h.get("belum_terpecah", 0),
            "folder": [f.name for f in (*h.get("folder", []), *h.get("folder_sisa", []))],
            "file": len(h["file"]), "n_pdf": sum(f.suffix == ".pdf" for f in h["file"])}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tanggal", help="YYYY-MM-DD (folder label-pengiriman/<tanggal>); default hari ini")
    ap.add_argument("--sesi", metavar="1-2-3", help="sesi yang dipilah, mis. 1-2-3 atau 1,3 (default semua)")
    ap.add_argument("--folder", type=Path, help="folder tanggal langsung (menggantikan --tanggal)")
    ap.add_argument("--lanjutan-dari", metavar="1-2",
                    help="pilah LANJUTAN: --sesi = sesi BARU (mis. 3); digabung dengan satuan sesi lama (hasil pilah "
                         "1-2) TANPA resi yang sudah jadi SPESIAL-SATUAN-1-2 -> SPESIAL/SISA-SATUAN-1-2+3")
    ap.add_argument("--min-resi", type=int, default=MIN_RESI)
    ap.add_argument("--tanpa-pdf", action="store_true", help="hanya Excel, tanpa PDF per SKU")
    ap.add_argument("--analisis-saja", action="store_true", help="hitung & tampilkan saja, tidak membuat file/folder")
    ap.add_argument("--cache", type=Path, metavar="FILE",
                    help="pakai/simpan hasil analisis di FILE (dipakai UI: 'Buat folder' tidak memanggil Jubelio lagi)")
    ap.add_argument("--json", action="store_true", help="cetak ringkasan JSON (untuk server_ui.py)")
    args = ap.parse_args()
    sumber_daya.turunkan_prioritas()      # pilah = pekerjaan latar; jangan memperlambat proses harian/cetak
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    import main as modul_main
    modul_main.muat_env(ROOT / ".env")
    folder = args.folder or FOLDER_LABEL / (args.tanggal or date.today().isoformat())
    if not folder.is_dir():
        print(f"Folder tidak ada: {folder}")
        return 1
    try:
        sesi = parse_sesi(args.sesi)
    except ValueError as e:
        print(e)
        return 1
    try:
        pdfs, _, sesi = pdf_untuk_pilah(folder, sesi, args.lanjutan_dari)
    except SesiTidakValid as e:
        print(f"DITOLAK: {e}")
        return 1
    # login hanya kalau cache analisis tidak bisa dipakai
    k = None if baca_cache(args.cache, folder, pdfs) else proses_label.Klien(modul_main.login(log))
    try:
        h = pilah(k, folder, args.min_resi, not args.tanpa_pdf, sesi, not args.analisis_saja, args.cache,
                  args.lanjutan_dari)
    except KurasiBentrok as e:
        print(f"DITOLAK: {e}")
        return 1
    print(f"\n{h['pdf']} PDF satuan, {h['halaman']} label dipetakan ke SKU"
          f" ({h['tak_cocok']} halaman tak cocok)")
    print("Skema PDF satuan asal: " + ", ".join(f"{n} PDF {s}" for s, n in sorted(h["skema"].items())))
    if h["belum_terpecah"]:
        print(f"PERINGATAN: {h['belum_terpecah']} halaman dari PDF gabungan/skema lama tidak bisa ditentukan "
              "tingkat target-nya (rak SKU tidak diketahui/lintas rak) - tetap di kelompok asal atau LAINNYA")
    if h.get("lanjutan_dari"):
        print(f"LANJUTAN dari {h['lanjutan_dari']} + sesi {'-'.join(sesi)}: {h['sudah_spesial']} halaman sudah jadi "
              f"SPESIAL-SATUAN sebelumnya (dikecualikan) -> hasil {h['sesi']}")
    print(f"SKU yang bisa dikelompokkan (>= {args.min_resi} resi, dihitung per kurir): "
          f"{sum(len(p) for p in h['layak'].values())} SKU, "
          f"{sum(len(b) for p in h['layak'].values() for b in p.values())} resi; "
          f"SKU lain di bawah ambang: {h['sisa_sku']}")
    for kurir, per_sku in h["layak"].items():
        for sku, baris in sorted(per_sku.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            print(f"  [{kurir}] {sku}: {len(baris)} resi")
    if h["kurir_lain"]:
        print(f"{h['kurir_lain']} resi berkurir selain J&T/SPX tidak dihitung spesial")
    if h["salah_kurir"]:
        print(f"PERINGATAN: {len(h['salah_kurir'])} label DIKELUARKAN karena kurirnya sudah berganti (tidak ada di "
              "folder hasil mana pun; jangan kirim dengan label lama, cetak ulang label dari Jubelio):")
        for b in h["salah_kurir"]:
            print("  -", teks_salah_kurir(b))
    if h["terlompat"]:
        print("PERINGATAN: nomor PICK terlompat di antara picklist satuan (picklist gagal/terhenti? pesanannya "
              "tidak ikut terhitung): " + ", ".join(f"PICK-{n:09d}" for n in h["terlompat"]))
    if h["bentrok"] and args.analisis_saja:
        print("PERINGATAN: " + pesan_bentrok(h["bentrok"]) + " (tidak bisa dibuat sebelum dibereskan)")
    for kurir, per in h["sisa"].items():
        print(f"Sisa satuan {kurir} per kelompok: " +
              ", ".join(f"{_kode_kelompok(k)}={len(b)}" for k, b in sorted(per.items(), key=lambda kv: kunci_nama_kelompok(kv[0]))))
    if not h["sisa"]:
        print("Sisa satuan per kelompok: -")
    for f in h["file"]:
        print("Dibuat:", f)
    if args.json:
        print(PENANDA_JSON + json.dumps(ringkasan_json(h), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
