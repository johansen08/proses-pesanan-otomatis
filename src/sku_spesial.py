"""Buat laporan daftar SKU spesial (PDF) dari Excel 'laporan siap proses'.

Pemakaian:
    python src/sku_spesial.py "laporan siap proses.xlsx" --out laporan_sku_spesial.pdf
"""
from __future__ import annotations

import argparse
import re
import sys
import warnings
from datetime import datetime
from itertools import combinations
from pathlib import Path



class _PandasMalas:
    """Pengganti `pd` yang baru memuat pandas (+numpy, ±50 MB RAM, beberapa detik) saat dipakai pertama kali.
    Langkah yang tidak membaca Excel (--lanjut, --pulihkan-sesi, --resi-susulan, --upload-iresis, cetak) tidak
    membayarnya. Anotasi tipe aman karena `from __future__ import annotations`."""

    def __getattr__(self, nama):
        import pandas
        globals()["pd"] = pandas     # pemakaian berikutnya langsung ke modul asli
        return getattr(pandas, nama)


pd = _PandasMalas()

# File Excel dari Jubelio tidak punya default style -> openpyxl selalu warning saat dibaca.
# Tidak berpengaruh ke hasil (openpyxl otomatis pakai style default-nya sendiri).
warnings.filterwarnings("ignore", message="Workbook contains no default style, apply openpyxl's default",
                        category=UserWarning, module="openpyxl.*")

# ---------------------------------------------------------------- konfigurasi
KOLOM_WAJIB = ["No pesanan", "SKU", "qty", "Kurir"]
KURIR_DIIZINKAN = ("J&T", "SPX")   # dicocokkan dengan awalan teks kolom Kurir
MIN_RESI = 3                       # minimal resi per SKU, dihitung per kurir (J&T dan SPX terpisah)

# Mode EVENT (proses-event.bat, lihat docs/jadwal-proses.md): penentuan SKU spesial dihitung
# PER KURIR, bukan digabung - J&T dan SPX Hemat masing-masing punya ambang MIN_RESI sendiri dan
# daftar resi spesial sendiri; SPX Standard tidak punya jalur spesial sama sekali (volumenya
# kecil, hanya dipecah per blok - lihat proses_label.proses_spx_standard()). Kunci = nilai
# --kurir CLI (sama dengan proses_label.KURIR_PILIHAN), nilai = awalan teks kolom Kurir Excel
# (huruf besar). Alur harian juga SELALU per kurir ("jnt"/"spx", sejak 2026-12-07); None = keduanya,
# hanya dipakai untuk mengumpulkan kandidat yang perlu dicek nilainya.
#
# J&T NEXT-DAY DELIVERY (NDD) dipisah dari J&T lain (Standard/Hemat) di mode event: "jnt-ndd" hanya
# NDD, sedangkan "jnt-event" (nilai --kurir jnt + --event, lihat main.terapkan_kurir_event()) =
# J&T tanpa NDD (KURIR_KECUALI_HITUNG). "jnt" polos (harian) tetap menyertakan NDD.
AWALAN_JNT_NDD = "J&T EXPRESS NEXT-DAY"
KURIR_AWALAN_HITUNG = {"jnt": "J&T", "spx": "SPX", "spx-hemat": "SPX HEMAT",
                       "spx-hemat-pagi": "SPX HEMAT", "spx-standard": "SPX STANDARD",
                       "jnt-event": "J&T", "jnt-ndd": AWALAN_JNT_NDD,
                       # langkah "Kemarin" mode event: J&T & SPX digabung; batas tanggal disaring main.py
                       "jnt-kemarin": "J&T", "spx-kemarin": "SPX"}
# SPX Instant ("SPX Instant"/"SPX Instant Prioritas") punya langkah SENDIRI (--urgent --channel spx-instant) sebelum
# langkah Shopee mana pun, jadi tidak pernah ikut spesial/satuan/kombinasi/Shopee Pagi.
AWALAN_SPX_INSTANT = "SPX INSTANT"
KURIR_KECUALI_HITUNG = {"jnt-event": AWALAN_JNT_NDD, "spx": AWALAN_SPX_INSTANT,
                        "spx-kemarin": AWALAN_SPX_INSTANT}

# Awalan SKU yang SENGAJA tidak pernah dihitung spesial walau jumlah resinya >= MIN_RESI -
# dicocokkan dengan awalan teks SKU (bukan exact match), jadi semua varian seperti
# "C225-UB11-1"/"C225-UB11-2"/"C225-UB10-1" ikut dikecualikan. Resinya tetap mengalir ke jalur
# "satuan" (1qty reguler) lewat pisah_reguler() di proses_label.py, karena tidak termasuk
# resi_spesial_semua (kondisi khusus tim, 06-10-2026).
#
# "BM-MK" (mis. BM-MK01, BM-MK02, BM-MK02A) juga dikecualikan (permintaan tim 09-11-2026), TETAPI
# awalan yang lebih spesifik di AWALAN_SKU_BOLEH_SPESIAL tetap boleh jadi spesial: "BM-MKB"
# (mis. BM-MKB02) boleh, sedangkan BM-MK02 tidak. Selalu pakai sku_dikecualikan_spesial().
AWALAN_SKU_DIKECUALIKAN_SPESIAL = ("C225-UB", "BM-MK")
AWALAN_SKU_BOLEH_SPESIAL = ("BM-MKB",)


def sku_dikecualikan_spesial(sku) -> bool:
    """True kalau SKU tidak boleh jadi spesial (awalan di AWALAN_SKU_DIKECUALIKAN_SPESIAL, kecuali
    ada pengecualian di AWALAN_SKU_BOLEH_SPESIAL). Tidak peka huruf besar/kecil."""
    s = str(sku or "").strip().upper()
    if s.startswith(tuple(a.upper() for a in AWALAN_SKU_BOLEH_SPESIAL)):
        return False
    return s.startswith(tuple(a.upper() for a in AWALAN_SKU_DIKECUALIKAN_SPESIAL))


# ---------------------------------------------------------------- 1. baca data
def _cari_baris_header(path: Path) -> int:
    """Cari baris header (bisa bukan baris pertama jika export berisi judul)."""
    awal = pd.read_excel(path, sheet_name=0, header=None, nrows=30)
    for i, baris in awal.iterrows():
        isi = {str(v).strip() for v in baris if pd.notna(v)}
        if {"No pesanan", "SKU"} <= isi:
            return i
    raise ValueError("Header 'No pesanan' / 'SKU' tidak ditemukan di 30 baris pertama")


def baca_excel(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path, sheet_name=0, header=_cari_baris_header(path))
    df.columns = [str(c).strip() for c in df.columns]

    hilang = [c for c in KOLOM_WAJIB if c not in df.columns]
    if hilang:
        raise ValueError(f"Kolom wajib tidak ditemukan: {hilang}")

    for c in ["No pesanan", "SKU", "Kurir"]:
        df[c] = df[c].astype("string").str.strip()
    df["qty"] = pd.to_numeric(df["qty"], errors="coerce")

    if "Rak" not in df.columns:
        df["Rak"] = pd.NA
    df["Rak"] = df["Rak"].astype("string").str.strip()

    df = df.dropna(subset=["No pesanan"])
    df = df[df["No pesanan"] != ""]
    return df


# ---------------------------------------------------------------- 2. hitung
def grup_kurir(kurir: pd.Series) -> pd.Series:
    hasil = pd.Series("Lain", index=kurir.index)
    for awalan in KURIR_DIIZINKAN:
        hasil[kurir.fillna("").str.upper().str.startswith(awalan.upper())] = awalan
    return hasil


def _tandai(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["jml_baris_resi"] = df.groupby("No pesanan")["No pesanan"].transform("size")
    df["grup_kurir"] = grup_kurir(df["Kurir"])
    return df


def _lolos_kurir(df: pd.DataFrame, kurir_hitung: str | None = None) -> pd.Series:
    """Baris yang kurirnya ikut dihitung. `kurir_hitung` None = J&T atau SPX (digabung, seperti
    semula); selain itu salah satu kunci KURIR_AWALAN_HITUNG = hanya kurir/varian itu."""
    if kurir_hitung is None:
        instant = df["Kurir"].fillna("").str.upper().str.startswith(AWALAN_SPX_INSTANT)
        return (df["grup_kurir"] != "Lain") & ~instant
    if kurir_hitung not in KURIR_AWALAN_HITUNG:
        raise ValueError(f"kurir_hitung tidak dikenal: {kurir_hitung!r} "
                         f"(pilihan: {sorted(KURIR_AWALAN_HITUNG)})")
    teks = df["Kurir"].fillna("").str.upper()
    lolos = teks.str.startswith(KURIR_AWALAN_HITUNG[kurir_hitung])
    kecuali = KURIR_KECUALI_HITUNG.get(kurir_hitung)
    return lolos & ~teks.str.startswith(kecuali) if kecuali else lolos


def resi_kandidat(df: pd.DataFrame, kurir_hitung: str | None = None) -> set[str]:
    """No pesanan yang lolos R1-R3; hanya ini yang perlu dicek nilainya ke API.
    `kurir_hitung`: lihat _lolos_kurir() - harus sama dengan yang dipakai hitung_sku_spesial()."""
    df = _tandai(df)
    lolos = (df["jml_baris_resi"] == 1) & (df["qty"] == 1) & _lolos_kurir(df, kurir_hitung)
    return set(df.loc[lolos, "No pesanan"])


def _rak_dominan(rak: pd.Series) -> str:
    """Rak yang paling sering dipakai SKU ini (biasanya cuma 1 rak per SKU). Kalau beberapa rak sama sering,
    dipilih yang PALING KECIL menurut urutan rak alami (A1-2 sebelum A1-10), bukan urutan huruf."""
    terisi = rak.dropna()
    terisi = terisi[terisi != ""]
    if terisi.empty:
        return "-"
    hitung = terisi.value_counts()
    return min(hitung[hitung == hitung.max()].index, key=kunci_rak)


def _rak_terkecil(rak: pd.Series) -> str:
    """Rak PALING KECIL menurut urutan rak alami (A1-2 sebelum A1-10) dari semua rak SKU ini - dasar urutan
    pembuatan picklist spesial (SKU yang punya rak di A1-1 dibuat lebih dulu walau rak utamanya di tempat lain)
    dan kolom "No Rak" daftar spesial. "-" kalau tidak ada rak sama sekali."""
    terisi = rak.dropna()
    terisi = terisi[terisi != ""]
    return "-" if terisi.empty else min(terisi.unique(), key=kunci_rak)


# Prefix SKU komponen "tali/strap" pada bundle PTAA (mis. TL001, TL003) - item ini SUDAH ada
# di meja packer (dipasok terpisah), jadi raknya TIDAK dipertimbangkan saat menentukan
# blok bundle PTAA (picker kadang tidak perlu ambil lagi) - dikonfirmasi tim 03-10-2026
# (contoh: PTAA-71 = TL001 blok A + PTAA-22 blok B -> blok yang dipakai B, abaikan TL001).
AWALAN_KOMPONEN_DIABAIKAN = ("TL",)
# Prefix bundle yang SKU dasarnya didapat dengan membuang prefix ini (mis. "BD-MX-5054-2" ->
# "MX-5054-2") - dipakai saat baris pesanan si bundle sendiri tidak py Rak sama sekali (belum
# dialokasikan Jubelio), fallback ke rak yang paling sering dipakai SKU dasar itu di SKU lain
# (lihat _rak_dominan_per_sku()) - dikonfirmasi tim 03-10-2026.
AWALAN_BUNDLE_SKU_DASAR = ("BD-",)


def _rak_dominan_per_sku(df: pd.DataFrame) -> dict[str, str]:
    """SKU -> rak yang paling sering dipakai SKU itu, diagregasi dari SEMUA baris Excel (lintas
    pesanan) - dipakai blok_per_pesanan() sebagai fallback kedua utk bundle yang baris
    pesanannya sendiri tidak py Rak (mis. "BD-MX-5054-2" tidak py Rak, tapi SKU dasarnya
    "MX-5054-2" muncul dgn Rak asli di pesanan lain)."""
    return df.groupby("SKU")["Rak"].agg(_rak_dominan).to_dict()


# Rak gudang diberi nomor per BLOK (A, B, C, D), mis. "A1-1-1 /1" atau "C2-5-6 /9": huruf pertama =
# blok (dikonfirmasi dari data Jubelio 09-12-2026; format lama berawalan nomor lantai "2A-B1-1" sudah
# tidak dipakai). Urutan BLOK_RAK = urutan pembuatan picklist.
BLOK_RAK = ["A", "B", "C", "D"]
# Gabungan blok ("AB" .. "ABCD") untuk pesanan yang barangnya tersebar di >1 blok - hanya jadi picklist
# tersendiri di bagian Kombinasi reguler; alur lain memasukkannya ke LABEL_RAK_LAINNYA.
GABUNGAN_BLOK = ["".join(c) for n in range(2, len(BLOK_RAK) + 1) for c in combinations(BLOK_RAK, n)]
POLA_BLOK = re.compile(r"^\s*([A-Z])(\d+)", re.IGNORECASE)
# Picklist SATUAN (1 Qty Reguler & satuan J&T Resi Siang) dipecah lebih rinci per sub-blok (A1, A2, ...);
# False = kembali per blok. Alur lain selalu per blok. Lihat docs/desain-pecah-per-blok-rak.md.
PECAH_SATUAN_PER_SUB_BLOK = True
LABEL_RAK_LAINNYA = "LAINNYA"       # rak kosong/tak dikenal (dan campur blok di luar Kombinasi)


def sub_blok_rak(rak) -> str | None:
    """Sub-blok (huruf blok + angka pertama, "A1-12-4 /1" -> "A1") dari satu nomor rak; None kalau kosong
    atau bukan format blok."""
    if rak is None or pd.isna(rak):
        return None
    m = POLA_BLOK.match(str(rak))
    if not m or m.group(1).upper() not in BLOK_RAK:
        return None
    return f"{m.group(1).upper()}{int(m.group(2))}"


# --- Tingkat ketiga (rencana: docs/rencana-pecah-satuan-per-lorong.md, tahap 1) -------------------------
# Nomor rak "A1-12-4 /1": huruf = blok (A), angka pertama = sub-blok (A1), angka kedua = lorong (A1-12).
# Rantai kelompok: A -> A1 -> A1-12. Fungsi di bawah baru fondasi; belum dipakai alur pembuatan picklist
# selama TINGKAT_PECAH_SATUAN = "sub-blok" (perilaku produksi tidak berubah).
TINGKAT_BLOK, TINGKAT_SUB_BLOK, TINGKAT_LORONG = "blok", "sub-blok", "lorong"
TINGKAT_PECAH_SATUAN = TINGKAT_LORONG         # "blok" | "sub-blok" | "lorong": seberapa rinci picklist SATUAN
POLA_LORONG = re.compile(r"^\s*([A-Z])(\d+)-(\d+)", re.IGNORECASE)
POLA_KELOMPOK = re.compile(r"^([A-Z]+)(?:(\d+)(?:-(\d+))?)?$")      # "A", "AB", "A1", "A1-12"


def tingkat_pecah_satuan() -> str:
    """Tingkat efektif picklist satuan. PECAH_SATUAN_PER_SUB_BLOK False (sakelar lama) = paksa "blok"."""
    return TINGKAT_PECAH_SATUAN if PECAH_SATUAN_PER_SUB_BLOK else TINGKAT_BLOK


def lorong_rak(rak) -> str | None:
    """Lorong (blok + angka pertama + "-" + angka kedua, "A1-12-4 /1" -> "A1-12") dari satu nomor rak; None
    kalau kosong, bukan format blok, atau tidak punya angka kedua."""
    if rak is None or pd.isna(rak):
        return None
    m = POLA_LORONG.match(str(rak))
    if not m or m.group(1).upper() not in BLOK_RAK:
        return None
    return f"{m.group(1).upper()}{int(m.group(2))}-{int(m.group(3))}"


def blok_induk(label: str) -> str:
    """"A1" / "A1-12" -> "A"; label tanpa angka ("A", "AB", LABEL_RAK_LAINNYA) apa adanya."""
    m = re.match(r"[A-Za-z]+", label)
    return m.group(0) if m else label


def induk_kelompok(label: str) -> str | None:
    """Satu tingkat di atas: "A1-12" -> "A1", "A1" -> "A", "A" -> None (juga gabungan "AB" dan
    LABEL_RAK_LAINNYA, yang tidak punya induk)."""
    m = POLA_KELOMPOK.match(label)
    if not m or m.group(2) is None:
        return None
    return f"{m.group(1)}{m.group(2)}" if m.group(3) is not None else m.group(1)


def tingkat_kelompok(label: str) -> str:
    """"A1-12" -> "lorong", "A1" -> "sub-blok", "A" -> "blok", "AB" -> "gabungan", lainnya -> "lainnya"."""
    m = POLA_KELOMPOK.match(label)
    if not m or label == LABEL_RAK_LAINNYA:
        return "lainnya"
    if m.group(3) is not None:
        return TINGKAT_LORONG
    if m.group(2) is not None:
        return TINGKAT_SUB_BLOK
    return TINGKAT_BLOK if len(m.group(1)) == 1 else "gabungan"


def kedalaman_kelompok(label: str) -> int:
    """Kedalaman label dalam rantai kelompok: "A" 1, "A1" 2, "A1-12" 3; gabungan "AB"/LAINNYA 0 (bukan rantai)."""
    return {TINGKAT_BLOK: 1, TINGKAT_SUB_BLOK: 2, TINGKAT_LORONG: 3}.get(tingkat_kelompok(label), 0)


def kedalaman_tingkat(tingkat: str) -> int:
    return {TINGKAT_BLOK: 1, TINGKAT_SUB_BLOK: 2, TINGKAT_LORONG: 3}[tingkat]


def potong_tingkat(label: str, tingkat: str) -> str:
    """Naikkan `label` ke induknya sampai tidak lebih rinci dari `tingkat` ("A1-3" pada tingkat sub-blok
    -> "A1"); label lain (gabungan blok, LAINNYA) apa adanya."""
    while kedalaman_kelompok(label) > kedalaman_tingkat(tingkat):
        label = induk_kelompok(label)
    return label


def turunan_atau_sama(label: str, induk: str) -> bool:
    """True kalau `label` sama dengan `induk` atau salah satu turunannya ("A1-3" turunan "A1" dan "A")."""
    while label is not None:
        if label == induk:
            return True
        label = induk_kelompok(label)
    return False


def label_kelompok(lorong: set[str]) -> str:
    """Label PALING RINCI yang mencakup semua `lorong` (boleh campur lorong "A1-12", sub-blok "A1", blok
    "A"): satu lorong "A1-12"; beberapa lorong satu sub-blok "A1"; beberapa sub-blok satu blok "A";
    lintas blok "AB"."""
    daftar = set(lorong)
    if len(daftar) == 1:
        return next(iter(daftar))
    sub = {s.split("-")[0] for s in daftar}
    if len(sub) == 1:
        return next(iter(sub))
    return label_sub_blok(daftar)


POLA_KELOMPOK_DI_NAMA = re.compile(r"BLOK-([A-Z]+\d*(?:-\d+)?)", re.IGNORECASE)


def kunci_nama_kelompok(nama: str) -> tuple:
    """Kunci urut NAMA file/folder/kelompok yang memuat "BLOK-<label>" (mis. "1QTY-REGULER-BLOK-A1-12",
    "SPESIAL-SATUAN_JNT_BLOK-A1_SKU_3resi.pdf"): bagian sebelum label (kunci_rak), label, lalu bagian
    sesudahnya. Urutan label = urutan kunci_rak() yang sudah berlaku di hasil pilah: INDUK DULU, angka
    alami (BLOK-A < BLOK-A1 < BLOK-A1-2 < BLOK-A1-10 < BLOK-A2); berbeda dari kunci_urut_kelompok()
    (urutan pembuatan picklist: anak dulu). Nama tanpa "BLOK-" memakai kunci_rak() apa adanya."""
    m = POLA_KELOMPOK_DI_NAMA.search(nama)
    if not m:
        return (kunci_rak(nama), ("", 0, 0), [])
    huruf, sub, lorong = POLA_KELOMPOK.match(m.group(1).upper()).groups()
    return (kunci_rak(nama[:m.start()]), (huruf, int(sub or 0), int(lorong or 0)), kunci_rak(nama[m.end():]))


def kunci_urut_kelompok(label: str) -> tuple:
    """Kunci urut angka-alami: A1-1 < A1-2 < A1-10 < A1 (sisa sub-blok) < A2-1 < ... < A (sisa blok) < B1-1 ...
    ("AB" menyusul blok A, LABEL_RAK_LAINNYA di akhir)."""
    m = POLA_KELOMPOK.match(label)
    if not m or label == LABEL_RAK_LAINNYA:
        return ("￿", 0, 0)
    inf = float("inf")
    return (m.group(1), int(m.group(2)) if m.group(2) else inf, int(m.group(3)) if m.group(3) else inf)


def blok_rak(rak) -> str | None:
    """Blok (huruf di BLOK_RAK) dari satu nomor rak; None kalau kosong atau bukan format blok."""
    sub = sub_blok_rak(rak)
    return blok_induk(sub) if sub else None


def label_sub_blok(sub_blok: set[str]) -> str:
    """Label PALING RINCI untuk barang-barang di `sub_blok`: satu sub-blok "A1"; beberapa sub-blok satu
    blok "A"; lintas blok "AB"."""
    if len(sub_blok) == 1:
        return next(iter(sub_blok))
    return "".join(sorted({blok_induk(s) for s in sub_blok}))


def kunci_rak(rak) -> list:
    """Kunci urut nomor rak: angka dibandingkan sebagai angka ("A1-2-1" sebelum "A1-10-1"), spasi
    diabaikan - supaya urutan SKU spesial mengikuti jalur picker."""
    bagian = re.split(r"(\d+)", re.sub(r"\s+", "", str(rak)).upper())
    return [int(b) if i % 2 else b for i, b in enumerate(bagian)]


def _rak_kosong(rak) -> bool:
    return rak is None or pd.isna(rak) or str(rak).strip() in ("", "-")


def kunci_urut_spesial(rak) -> tuple:
    """Kunci urut SKU spesial = urutan PEMBUATAN picklist spesial: rak paling kecil dulu (A1-1-1, A1-1-2, A1-2-1,
    ..., A2-1-1, ..., B1-..., angka dibandingkan sebagai angka); SKU tanpa rak/rak tak diketahui (mis. bundle)
    SELALU di akhir. Satu-satunya sumber urutan spesial: Excel (hitung_sku_spesial) & items-to-pick
    (proses_label.pisah_spesial_per_sku). Pengambilan pesanannya tetap per SKU."""
    return (1, []) if _rak_kosong(rak) else (0, kunci_rak(rak))


def sku_tanpa_rak(df: pd.DataFrame) -> list[str]:
    """SKU yang punya baris Excel tanpa Rak - ciri khas SKU bundle (Excel cuma punya 1 baris SKU bundle itu
    sendiri, tidak pernah meledak jadi baris komponen). Kandidat untuk proses_label.rak_bundle_live()."""
    return sorted(set(df.loc[df["Rak"].map(_rak_kosong).astype(bool), "SKU"].dropna().astype(str)))


def blok_per_pesanan(df: pd.DataFrame, rak_bundle: dict[str, list] | None = None,
                     lorong: bool = False) -> dict[str, str]:
    """"No pesanan" -> sub-blok "A1" (lihat sub_blok_rak()), blok "A" (barangnya di beberapa sub-blok satu
    blok), gabungan blok (GABUNGAN_BLOK) atau LABEL_RAK_LAINNYA, dari SEMUA barang pesanan itu.
    Dipakai proses_label.pisah_per_blok(): blok = cadangan kalau API live tidak mencocokkan pesanan (SKU
    bundling selalu location_id -1/virtual di sana); gabungan blok / LABEL_RAK_LAINNYA = terbukti campur
    blok / rak di luar A-D, mengalahkan API live. Campur blok tapi masih ada barang tanpa rak =
    LABEL_RAK_LAINNYA (gabungannya belum pasti).
    Rak tiap baris: kolom Rak; kalau kosong, rak komponen bundle dari `rak_bundle` (SKU -> rack_no, lihat
    proses_label.rak_bundle_live()); kalau tetap tidak ada, rak dominan SKU dasarnya (buang
    AWALAN_BUNDLE_SKU_DASAR). Baris berawalan AWALAN_KOMPONEN_DIABAIKAN (TL) diabaikan kalau ada baris lain.
    Pesanan yang bloknya baru diketahui sebagian (ada barang tanpa rak) TIDAK dimasukkan - jangan ditebak.
    `lorong` (satuan pada tingkat TINGKAT_LORONG): label sampai lorong ("A1-12"); beberapa lorong satu
    sub-blok -> "A1", beberapa sub-blok -> "A", lintas blok -> gabungan (lihat label_kelompok())."""
    rak_bundle = rak_bundle or {}
    rak_dominan_sku = _rak_dominan_per_sku(df)
    hasil = {}
    for no, grup_df in df.groupby("No pesanan"):
        tanpa_diabaikan = grup_df[~grup_df["SKU"].astype(str).str.upper()
                                  .str.startswith(AWALAN_KOMPONEN_DIABAIKAN)]
        baris = tanpa_diabaikan if not tanpa_diabaikan.empty else grup_df

        blok, di_luar, belum_tahu = set(), False, False
        for sku, rak in zip(baris["SKU"].astype(str), baris["Rak"]):
            if not _rak_kosong(rak):
                daftar = [rak]
            elif rak_bundle.get(sku):
                daftar = rak_bundle[sku]
            else:
                awalan = next((a for a in AWALAN_BUNDLE_SKU_DASAR if sku.upper().startswith(a)), "")
                daftar = [rak_dominan_sku.get(sku[len(awalan):])]
            for r in daftar:
                if _rak_kosong(r):
                    belum_tahu = True
                    continue
                for segmen in str(r).split(" - "):      # satu sel bisa gabungan multi-rak
                    if b := ((lorong_rak(segmen) or sub_blok_rak(segmen)) if lorong else sub_blok_rak(segmen)):
                        blok.add(b)
                    else:
                        di_luar = True
        if di_luar or (len({blok_induk(b) for b in blok}) > 1 and belum_tahu):
            hasil[str(no)] = LABEL_RAK_LAINNYA
        elif blok and not belum_tahu:
            hasil[str(no)] = label_kelompok(blok) if lorong else label_sub_blok(blok)
    return hasil


def hitung_sku_spesial(df: pd.DataFrame, nilai_pesanan: dict[str, float] | None = None,
                       kurir_hitung: str | None = None):
    """nilai_pesanan: {No pesanan: grand_total}. None = aturan nilai 0 tidak dipakai.
    `kurir_hitung`: None (default) = J&T + SPX digabung; atau kunci KURIR_AWALAN_HITUNG untuk
    menghitung SATU kurir/varian saja (mode event) - resi kurir lain tidak ikut dihitung
    sehingga tidak menambah jumlah resi SKU maupun masuk daftar resi spesial."""
    df = _tandai(df)

    f1 = df[df["jml_baris_resi"] == 1]          # resi hanya 1 baris = 1 SKU
    f2 = f1[f1["qty"] == 1]                     # qty tepat 1
    f3 = f2[_lolos_kurir(f2, kurir_hitung)]     # kurir J&T / SPX (atau 1 kurir, mode event)

    if nilai_pesanan is None:
        f4, resi_nilai_0, resi_tanpa_nilai = f3, 0, 0
    else:
        nilai = f3["No pesanan"].map(nilai_pesanan)
        # nilai 0 = pesanan kreator; nilai tidak ditemukan juga dikeluarkan
        f4 = f3[nilai.notna() & (nilai != 0)]
        resi_nilai_0 = int((nilai == 0).sum())
        resi_tanpa_nilai = int(nilai.isna().sum())

    # lihat AWALAN_SKU_DIKECUALIKAN_SPESIAL
    f4 = f4[~f4["SKU"].map(sku_dikecualikan_spesial).astype(bool)]

    per_sku = f4.groupby("SKU").size().rename("Jumlah Resi").reset_index()
    rak_per_sku = f4.groupby("SKU")["Rak"].agg(_rak_terkecil).rename("No Rak").reset_index()
    per_sku = per_sku.merge(rak_per_sku, on="SKU", how="left")
    tabel = per_sku[per_sku["Jumlah Resi"] >= MIN_RESI]
    urutan = sorted(zip(tabel["No Rak"], tabel["SKU"], tabel.index),
                    key=lambda x: (kunci_urut_spesial(x[0]), x[1]))
    tabel = tabel.loc[[x[2] for x in urutan]].reset_index(drop=True)[["No Rak", "SKU", "Jumlah Resi"]]

    resi_spesial = f4[f4["SKU"].isin(tabel["SKU"])]
    # Pengaman: tidak boleh ada resi multi-baris yang lolos
    if not (resi_spesial["jml_baris_resi"] == 1).all() or not resi_spesial["No pesanan"].is_unique:
        raise RuntimeError("Validasi gagal: ada resi multi-baris di daftar spesial")

    ringkasan = {
        "total_baris": len(df),
        "total_resi": df["No pesanan"].nunique(),
        "resi_1_baris": len(f1),
        "resi_1_baris_qty1": len(f2),
        "resi_lolos_kurir": len(f3),
        "kurir_hitung": kurir_hitung,
        "resi_nilai_0": resi_nilai_0,
        "resi_tanpa_nilai": resi_tanpa_nilai,
        "resi_lolos_nilai": len(f4),
        "total_sku_spesial": len(tabel),
        "total_resi_spesial": int(tabel["Jumlah Resi"].sum()),
        # {SKU: [No pesanan, ...]} - resi yang akan diproses sampai label
        "resi_per_sku": {sku: sorted(g["No pesanan"])
                         for sku, g in resi_spesial.groupby("SKU")},
    }
    return tabel, ringkasan


# ---------------------------------------------------------------- 3. PDF
WARNA_BLOK = {
    "A": "#dbe9f6",   # biru soft
    "B": "#dcefdc",   # hijau soft
    "C": "#fdecd2",   # oranye soft
    "D": "#eadcf4",   # ungu soft
}


def buat_pdf(tabel: pd.DataFrame, ringkasan: dict, out: Path, waktu: datetime) -> None:
    """PDF hanya berisi tanggal & jam, lalu tabel SKU spesial beserta totalnya."""
    from reportlab.lib import colors     # reportlab dimuat saat dibutuhkan saja (hemat RAM/startup)
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    gaya = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(out), pagesize=A4,
                            leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm,
                            title="SKU Spesial")
    isi = [
        Paragraph(f"Tanggal: {waktu:%d-%m-%Y}<br/>Jam: {waktu:%H:%M}", gaya["Normal"]),
        Spacer(1, 0.5 * cm),
    ]

    data = [["No Rak", "SKU", "Jumlah Resi"]]
    data += [[rak, sku, int(jml)] for rak, sku, jml
             in zip(tabel["No Rak"], tabel["SKU"], tabel["Jumlah Resi"])]
    data += [["Total SKU Spesial", "", ringkasan["total_sku_spesial"]],
             ["Total Resi Spesial", "", ringkasan["total_resi_spesial"]]]

    t = Table(data, colWidths=[4 * cm, 7 * cm, 3 * cm], repeatRows=1, hAlign="LEFT")
    gaya_tabel = [
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d9d9d9")),
        ("FONTNAME", (0, -2), (-1, -1), "Helvetica-Bold"),
        ("SPAN", (0, -2), (1, -2)),
        ("SPAN", (0, -1), (1, -1)),
        ("ALIGN", (2, 0), (2, -1), "RIGHT"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
    ]
    for i, rak in enumerate(tabel["No Rak"], start=1):     # baris 1..n = baris data (0 = header)
        warna = WARNA_BLOK.get(blok_rak(rak))
        if warna:
            gaya_tabel.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor(warna)))
    t.setStyle(TableStyle(gaya_tabel))
    isi.append(t)
    doc.build(isi)


# ---------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("excel", type=Path)
    ap.add_argument("--out", type=Path, default=Path("laporan_sku_spesial.pdf"))
    args = ap.parse_args()

    df = baca_excel(args.excel)
    tabel, ringkasan = hitung_sku_spesial(df)
    buat_pdf(tabel, ringkasan, args.out, datetime.now())

    print(tabel.to_string(index=False))
    print(f"Total SKU Spesial : {ringkasan['total_sku_spesial']}")
    print(f"Total Resi Spesial: {ringkasan['total_resi_spesial']}")
    print(f"PDF disimpan di   : {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
