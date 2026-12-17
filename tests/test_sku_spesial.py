"""Uji sku_spesial.py (logika murni berbasis pandas, tanpa API/Excel sungguhan dari Jubelio).

Jalankan:  .venv\\Scripts\\python tests\\test_sku_spesial.py
"""
import sys
import tempfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sku_spesial as ss  # noqa: E402


def _df(baris):
    """baris: list of (No pesanan, SKU, qty, Kurir[, Rak])."""
    kolom = ["No pesanan", "SKU", "qty", "Kurir", "Rak"]
    data = [list(b) + [None] * (5 - len(b)) for b in baris]
    return pd.DataFrame(data, columns=kolom)


# -------------------------------------------------- kasus uji kecil dari docs/panduan-sku-spesial.md §6
def uji_kasus_kecil_dari_dokumentasi():
    df = _df([
        ("A", "X", 1, "SPX Hemat"),
        ("B", "X", 1, "J&T Express Hemat"),
        ("C", "X", 1, "spx standard"),
        ("D", "X", 1, "SPX Hemat"),
        ("D", "Y", 1, "SPX Hemat"),
        ("E", "X", 2, "SPX Hemat"),
        ("F", "X", 1, ""),
        ("G", "X", 1, "GoTo Logistics GTL Hemat"),
        (" H", "Z", 1, "SPX Hemat"),
        ("I", "Z", 1, "SPX Hemat"),
    ])
    tabel, ringkasan = ss.hitung_sku_spesial(df)
    assert list(tabel["SKU"]) == ["X"], tabel
    assert int(tabel.loc[tabel["SKU"] == "X", "Jumlah Resi"].iat[0]) == 3, tabel
    assert ringkasan["total_sku_spesial"] == 1
    assert ringkasan["total_resi_spesial"] == 3
    print("  kasus kecil dokumentasi: X = 3 resi -> spesial, Z = 2 resi -> tidak spesial")


def uji_resi_multibaris_gugur_r1():
    # D muncul 2 baris -> gugur untuk SEMUA SKU di baris itu, apa pun isinya
    df = _df([
        ("D", "X", 1, "SPX Hemat"),
        ("D", "Y", 1, "SPX Hemat"),
        ("A", "X", 1, "SPX Hemat"),
        ("B", "X", 1, "SPX Hemat"),
    ])
    kandidat = ss.resi_kandidat(df)
    assert kandidat == {"A", "B"}, kandidat
    print("  resi 2 baris (D): gugur untuk kedua SKU, tidak dihitung sama sekali")


def uji_r2_dicek_setelah_r1():
    # resi 1 baris dengan qty >= 2 -> gugur meski kurir & SKU valid
    df = _df([("A", "X", 2, "SPX Hemat")])
    kandidat = ss.resi_kandidat(df)
    assert kandidat == set(), kandidat
    print("  resi 1 baris qty 2: gugur di R2")


def uji_r4_digabung_bukan_per_kurir():
    # BM-LCB009: 2 J&T + 2 SPX = 4 digabung -> spesial (>=3), bukan per-kurir yang masing2 < 3
    baris = [(f"R{i}", "BM-LCB009", 1, "J&T Express Hemat") for i in range(2)] + \
            [(f"R{i}", "BM-LCB009", 1, "SPX Hemat") for i in range(2, 4)]
    df = _df(baris)
    tabel, ringkasan = ss.hitung_sku_spesial(df)
    assert list(tabel["SKU"]) == ["BM-LCB009"]
    assert int(tabel["Jumlah Resi"].iat[0]) == 4
    print("  R4 digabung: 2 J&T + 2 SPX = 4 resi -> spesial (bukan dihitung terpisah per kurir)")


def uji_r3b_nilai_pesanan_nol_atau_tidak_ditemukan_dikeluarkan():
    df = _df([(f"R{i}", "X", 1, "SPX Hemat") for i in range(4)])
    nilai_pesanan = {"R0": 10000.0, "R1": 0.0, "R2": 10000.0}   # R3 sengaja tidak ada di dict
    tabel, ringkasan = ss.hitung_sku_spesial(df, nilai_pesanan)
    assert ringkasan["resi_nilai_0"] == 1 and ringkasan["resi_tanpa_nilai"] == 1
    assert ringkasan["resi_lolos_nilai"] == 2
    assert tabel.empty, "cuma 2 resi valid (< MIN_RESI 3) -> X tidak spesial"
    print("  R3b: nilai 0 (kreator) dan nilai tidak ditemukan sama-sama dikeluarkan dari hitungan")


def uji_grup_kurir_tidak_peka_huruf_besar_kecil_dan_awalan():
    kurir = pd.Series(["J&T Express Hemat", "spx hemat", "SPX Instant", "GoTo Logistics GTL", None, ""])
    hasil = ss.grup_kurir(kurir)
    assert list(hasil) == ["J&T", "SPX", "SPX", "Lain", "Lain", "Lain"], list(hasil)
    print("  grup_kurir: varian layanan baru (SPX Instant) & huruf kecil tetap kecocok awalan")


def uji_urutan_tabel_no_rak_naik_lalu_sku_naik():
    baris = []
    for sku, rak in [("E-SKU", "B1-1-1 /1"), ("B-SKU", "A1-10-1 /1"), ("A-SKU", "A1-2-1 /1"), ("C-SKU", "A1-2-1 /1")]:
        baris += [(f"{sku}-{i}", sku, 1, "SPX Hemat", rak) for i in range(3)]
    tabel, _ = ss.hitung_sku_spesial(_df(baris))
    assert list(tabel["SKU"]) == ["A-SKU", "C-SKU", "B-SKU", "E-SKU"], tabel
    assert list(tabel["No Rak"]) == ["A1-2-1 /1", "A1-2-1 /1", "A1-10-1 /1", "B1-1-1 /1"], tabel
    print("  urutan tabel: No Rak naik (angka sebagai angka: A1-2 sebelum A1-10), lalu SKU A-Z")


def uji_no_rak_spesial_pakai_rak_terkecil_bukan_dominan():
    """SKU X paling sering di B1-1-1 tetapi juga punya rak A1-1-1: No Rak = A1-1-1 sehingga X dibuat lebih dulu
    dari SKU Y (rak A1-2-1)."""
    baris = [(f"R{i}", "X", 1, "SPX Hemat", "B1-1-1 /1") for i in range(3)] + \
            [("R3", "X", 1, "SPX Hemat", "A1-1-1 /1")] + \
            [(f"S{i}", "Y", 1, "SPX Hemat", "A1-2-1 /1") for i in range(3)]
    tabel, _ = ss.hitung_sku_spesial(_df(baris))
    assert list(tabel["SKU"]) == ["X", "Y"], tabel
    assert tabel.loc[tabel["SKU"] == "X", "No Rak"].iat[0] == "A1-1-1 /1", tabel
    assert ss._rak_dominan(_df(baris)["Rak"].iloc[:4]) == "B1-1-1 /1"      # rak dominan tetap dipakai fallback bundle
    print("  No Rak spesial = rak terkecil SKU (bukan rak dominan); rak dominan tetap untuk fallback bundle")


def uji_rak_spesial_pakai_rak_terkecil_bila_sering_sama():
    baris = [(f"R{i}", "X", 1, "SPX Hemat", "A1-1-1 /1") for i in range(3)] + \
            [("R3", "X", 1, "SPX Hemat", "B1-1-1 /1")]
    df = _df(baris)
    tabel, _ = ss.hitung_sku_spesial(df)
    assert tabel.loc[tabel["SKU"] == "X", "No Rak"].iat[0] == "A1-1-1 /1", tabel
    print("  rak terkecil: SKU dengan rak A1-1-1 dan B1-1-1 -> A1-1-1")


def uji_rak_dominan_kosong_jadi_strip():
    df = _df([(f"R{i}", "X", 1, "SPX Hemat", None) for i in range(3)])
    tabel, _ = ss.hitung_sku_spesial(df)
    assert tabel.loc[tabel["SKU"] == "X", "No Rak"].iat[0] == "-", tabel
    print("  rak kosong untuk semua resi SKU itu: No Rak jadi '-'")


def uji_blok_rak_dari_format_baru():
    assert [ss.blok_rak(r) for r in ("A1-1-1 /1", "B3-8-5 /6", "C9-9-9/9", "d1-1-1 /1")] == ["A", "B", "C", "D"]
    assert all(ss.blok_rak(r) is None for r in ("2A-B1-1", "E1-1-1", "-", "", None, "BAWAH"))
    assert set(ss.WARNA_BLOK) == set(ss.BLOK_RAK), "tiap blok punya warna di PDF SKU spesial"
    print("  blok_rak: huruf pertama (diikuti angka) = blok A-D; format lama/kosong -> None")


def uji_sub_blok_rak_dan_label():
    assert [ss.sub_blok_rak(r) for r in ("A1-12-4 /1&2", "a2-1-1", "C10-1-1", "2A-B1-1", "E1-1", None)] == \
        ["A1", "A2", "C10", None, None, None]
    assert [ss.label_sub_blok(s) for s in ({"A1"}, {"A1", "A2"}, {"A1", "B2"})] == ["A1", "A", "AB"]
    assert [ss.blok_induk(x) for x in ("A10", "A", "AB", "LAINNYA")] == ["A", "A", "AB", "LAINNYA"]
    print("  sub_blok_rak: huruf + angka pertama; beberapa sub-blok satu blok -> blok; lintas blok -> gabungan")


def uji_lorong_rak_dan_rantai_kelompok():
    assert [ss.lorong_rak(r) for r in ("A1-12-4 /1&2", "a2-01-1", "C10-3-1", "A1", "2A-B1-1", "E1-1-1", "-", None)] == \
        ["A1-12", "A2-1", "C10-3", None, None, None, None, None]
    assert [ss.induk_kelompok(x) for x in ("A1-12", "A1", "A", "AB", "LAINNYA")] == ["A1", "A", None, None, None]
    assert [ss.tingkat_kelompok(x) for x in ("A1-12", "A1", "A", "AB", "LAINNYA")] == \
        ["lorong", "sub-blok", "blok", "gabungan", "lainnya"]
    assert [ss.blok_induk(x) for x in ("A1-12", "A10", "A", "AB", "LAINNYA")] == ["A", "A", "A", "AB", "LAINNYA"]
    # label paling rinci yang mencakup semua barang
    assert [ss.label_kelompok(s) for s in ({"A1-3"}, {"A1-3", "A1-5"}, {"A1-3", "A1"}, {"A1-3", "A2-1"},
                                           {"A1-3", "B2-1"}, {"A1", "A2"})] == ["A1-3", "A1", "A1", "A", "AB", "A"]
    print("  lorong_rak/induk/tingkat/label_kelompok: A1-12 -> A1 -> A, cadangan bertingkat, blok_induk tahan A1-12")


def uji_urutan_alami_kelompok():
    acak = ["B1-1", "A", "A1", "A1-10", "A2-1", "LAINNYA", "A1-2", "AB", "A1-1", "A10-1", "B1"]
    assert sorted(acak, key=ss.kunci_urut_kelompok) == \
        ["A1-1", "A1-2", "A1-10", "A1", "A2-1", "A10-1", "A", "AB", "B1-1", "B1", "LAINNYA"], \
        sorted(acak, key=ss.kunci_urut_kelompok)
    print("  kunci_urut_kelompok: A1-2 < A1-10 < A1 < A2-1 < A < AB < B1-1; LAINNYA terakhir")


def uji_kunci_nama_kelompok_urut_nama_file():
    nama = ["SPESIAL-SATUAN_JNT_BLOK-A1-10_X_3resi.pdf", "SPESIAL-SATUAN_JNT_BLOK-A1_X_3resi.pdf",
            "SPESIAL-SATUAN_JNT_BLOK-A1-2_Z_3resi.pdf", "SPESIAL-SATUAN_JNT_BLOK-A2_X_3resi.pdf",
            "SPESIAL-SATUAN_JNT_BLOK-A1-2_A_3resi.pdf", "SPESIAL-SATUAN_JNT_LAINNYA_X_3resi.pdf",
            "SPESIAL-SATUAN_JNT_BLOK-B1-1_X_3resi.pdf"]
    assert sorted(nama, key=ss.kunci_nama_kelompok) == [
        "SPESIAL-SATUAN_JNT_BLOK-A1_X_3resi.pdf", "SPESIAL-SATUAN_JNT_BLOK-A1-2_A_3resi.pdf",
        "SPESIAL-SATUAN_JNT_BLOK-A1-2_Z_3resi.pdf", "SPESIAL-SATUAN_JNT_BLOK-A1-10_X_3resi.pdf",
        "SPESIAL-SATUAN_JNT_BLOK-A2_X_3resi.pdf", "SPESIAL-SATUAN_JNT_BLOK-B1-1_X_3resi.pdf",
        "SPESIAL-SATUAN_JNT_LAINNYA_X_3resi.pdf"], sorted(nama, key=ss.kunci_nama_kelompok)
    assert sorted(["1QTY-REGULER-BLOK-A1-10", "1QTY-REGULER-BLOK-A1-3"], key=ss.kunci_nama_kelompok)[0].endswith("A1-3")
    print("  kunci_nama_kelompok: urut nama file per label kelompok (angka alami), tanpa BLOK- = kunci_rak")


def uji_urutan_spesial_rak_terkecil_dulu_tanpa_rak_terakhir():
    # SKU 1..8: 3 resi tiap SKU (ambang spesial). Rak sengaja diacak; "A1-10" harus SETELAH "A1-2".
    raks = {"S1": "A1-10-1 /1", "S2": "A1-2-1 /1", "S3": "B1-1-1 /1", "S4": "A1-1-1 /2", "S5": "A1-1-1 /1",
            "S6": None, "S7": "A2-1-1 /1", "S8": "-"}
    baris = [(f"{s}-{i}", s, 1, "SPX Hemat", rak) for s, rak in raks.items() for i in range(3)]
    tabel = ss.hitung_sku_spesial(_df(baris))[0]
    assert list(tabel["SKU"]) == ["S5", "S4", "S2", "S1", "S7", "S3", "S6", "S8"], list(tabel["SKU"])
    # SKU yang punya beberapa rak sama sering: rak terkecil (alami) dipilih, bukan urutan huruf
    df = _df([("a", "X", 1, "SPX Hemat", "A1-10-1 /1"), ("b", "X", 1, "SPX Hemat", "A1-2-1 /1"),
              ("c", "X", 1, "SPX Hemat", "A1-2-1 /1"), ("d", "X", 1, "SPX Hemat", "A1-10-1 /1")])
    assert ss._rak_dominan(df["Rak"]) == "A1-2-1 /1"
    assert ss.kunci_urut_spesial(None) > ss.kunci_urut_spesial("D9-9-9 /9") and ss.kunci_urut_spesial("-") == (1, [])
    print("  urutan spesial: rak terkecil dulu (A1-1-1, A1-1-2, A1-2, A1-10, A2, B1), tanpa rak terakhir; seri rak -> terkecil")


def uji_sakelar_tingkat_pecah_satuan():
    assert ss.TINGKAT_PECAH_SATUAN == "lorong" and ss.tingkat_pecah_satuan() == "lorong", \
        "default produksi sejak tahap 6 (12-12-2026) = lorong"
    asli_t, asli_p = ss.TINGKAT_PECAH_SATUAN, ss.PECAH_SATUAN_PER_SUB_BLOK
    try:
        ss.TINGKAT_PECAH_SATUAN = "sub-blok"           # mundur satu tingkat lewat satu konstanta
        assert ss.tingkat_pecah_satuan() == "sub-blok"
        ss.PECAH_SATUAN_PER_SUB_BLOK = False          # sakelar lama tetap mengalahkan: kembali per blok
        assert ss.tingkat_pecah_satuan() == "blok"
    finally:
        ss.TINGKAT_PECAH_SATUAN, ss.PECAH_SATUAN_PER_SUB_BLOK = asli_t, asli_p
    print("  tingkat_pecah_satuan: default lorong; sub-blok lewat konstanta; sakelar lama False = blok")


def uji_blok_per_pesanan_satu_blok_atau_diabaikan():
    df = _df([
        ("A", "PTAA-47", 1, "SPX Hemat", "A1-4-2 /1"),
        ("A", "MX-1", 1, "SPX Hemat", "A2-5-2 /1"),      # beda baris rak, blok sama
        ("B", "MX-5054-7", 3, "J&T Express Hemat", "B2-1-2 /1"),
        ("C", "X", 1, "SPX Hemat", "A1-1-1 /1"),
        ("C", "Y", 1, "SPX Hemat", "B1-1-1 /1"),         # beda blok -> ambigu
        ("D", "Z", 1, "SPX Hemat", "4C-X-1"),            # bukan format blok
        ("E", "W", 1, "SPX Hemat", None),
    ])
    # A: A1 + A2 -> blok "A"; B: satu sub-blok -> "B2"
    assert ss.blok_per_pesanan(df) == {"A": "A", "B": "B2", "C": "AB", "D": "LAINNYA"}, ss.blok_per_pesanan(df)
    print("  blok_per_pesanan: 1 blok terdeteksi; campur blok -> gabungan; tak dikenal -> LAINNYA; rak kosong -> tanpa jawaban")


def uji_blok_per_pesanan_tingkat_lorong():
    df = _df([
        ("A", "X", 1, "SPX Hemat", "A1-4-2 /1"),                                   # satu lorong
        ("B", "X", 1, "SPX Hemat", "A1-4-2 /1"), ("B", "Y", 1, "SPX Hemat", "A1-9-1 /1"),   # dua lorong, satu sub-blok
        ("C", "X", 1, "SPX Hemat", "A1-4-2 /1"), ("C", "Y", 1, "SPX Hemat", "A2-1-1 /1"),   # dua sub-blok, satu blok
        ("D", "X", 1, "SPX Hemat", "A1-4-2 /1"), ("D", "Y", 1, "SPX Hemat", "B1-1-1 /1"),   # lintas blok
        ("E", "X", 1, "SPX Hemat", "A1-4-2 /1 - A1-9-1 /1"),                        # satu sel gabungan multi-rak
    ])
    assert ss.blok_per_pesanan(df, lorong=True) == {"A": "A1-4", "B": "A1", "C": "A", "D": "AB", "E": "A1"}, \
        ss.blok_per_pesanan(df, lorong=True)
    # tanpa lorong (default) perilaku lama: sub-blok
    assert ss.blok_per_pesanan(df) == {"A": "A1", "B": "A1", "C": "A", "D": "AB", "E": "A1"}
    print("  blok_per_pesanan lorong: A1-4; beberapa lorong -> A1; beberapa sub-blok -> A; default tetap sub-blok")


def uji_blok_per_pesanan_semua_barang_ikut_menentukan():
    # insiden 2026-12-09: barang di A/D + bundle (rak kosong) di C sempat masuk BLOK-C
    df = _df([
        ("1", "GL-FNE-7", 1, "SPX Hemat", "A2-4-4 /1"),
        ("1", "BUNDLE-C", 1, "SPX Hemat", None),
        ("2", "GL-FNE-7", 1, "SPX Hemat", "C2-4-4 /1"),
        ("2", "BUNDLE-C", 1, "SPX Hemat", None),            # satu blok -> BLOK-C
        ("3", "GL-FNE-7", 1, "SPX Hemat", "A2-4-4 /1"),
        ("3", "TAK-DIKETAHUI", 1, "SPX Hemat", None),       # satu barang tanpa rak -> jangan ditebak
        ("4", "BUNDLE-C", 1, "SPX Hemat", None),
        ("4", "BUNDLE-B", 1, "SPX Hemat", None),            # dua bundle beda blok
        ("5", "BUNDLE-AB", 1, "SPX Hemat", None),           # komponen bundle sendiri beda blok
        ("6", "BUNDLE-SEPARUH", 1, "SPX Hemat", None),      # satu komponen tanpa rak
    ])
    rak_bundle = {"BUNDLE-C": ["C1-1-1 /1"], "BUNDLE-B": ["B1-1-1 /1"],
                  "BUNDLE-AB": ["A1-1-1 /1", "B1-1-1 /1"], "BUNDLE-SEPARUH": ["A1-1-1 /1", None]}
    hasil = ss.blok_per_pesanan(df, rak_bundle)
    assert hasil == {"1": "AC", "2": "C", "4": "BC", "5": "AB"}, hasil
    assert ss.sku_tanpa_rak(df) == ["BUNDLE-AB", "BUNDLE-B", "BUNDLE-C", "BUNDLE-SEPARUH", "TAK-DIKETAHUI"]
    print("  blok_per_pesanan: barang biasa + bundle beda blok -> gabungan blok; satu barang tanpa rak -> tidak ditebak")


def uji_blok_per_pesanan_abaikan_komponen_tl():
    # TL diabaikan kalau ada komponen lain; kalau sendirian tetap dipakai
    df = _df([
        ("F", "TL001", 1, "SPX Hemat", "A1-5-2 /1"),
        ("F", "PTAA-22", 1, "SPX Hemat", "B2-6-3 /1"),
        ("G", "TL005", 1, "SPX Hemat", "C1-1-1 /1"),
    ])
    assert ss.blok_per_pesanan(df) == {"F": "B2", "G": "C1"}, ss.blok_per_pesanan(df)
    print("  blok_per_pesanan: komponen TL diabaikan kecuali sendirian")


def uji_blok_per_pesanan_fallback_sku_dasar_bundle_bd():
    df = _df([
        ("H", "BD-MX-5054-2", 1, "SPX Hemat", None),                # bundle sendiri blm py rak
        ("I", "MX-5054-2", 2, "J&T Express Hemat", "D2-1-2 /1"),    # SKU dasar di pesanan lain
    ])
    assert ss.blok_per_pesanan(df) == {"H": "D2", "I": "D2"}, ss.blok_per_pesanan(df)
    print("  blok_per_pesanan: bundle \"BD-\" tanpa rak -> blok rak dominan SKU dasarnya")


def uji_sku_dikecualikan_tidak_pernah_spesial():
    # C225-UB & semua variannya (C225-UB11-1, dst): kondisi khusus - tidak pernah dihitung
    # spesial walau resinya banyak
    df = (
        [(f"R{i}", "C225-UB", 1, "SPX Hemat") for i in range(5)]
        + [(f"T{i}", "C225-UB11-1", 1, "SPX Hemat") for i in range(5)]
        + [(f"U{i}", "C225-UB11-2", 1, "SPX Hemat") for i in range(5)]
        + [(f"V{i}", "C225-UB10-1", 1, "SPX Hemat") for i in range(5)]
        + [(f"S{i}", "X", 1, "SPX Hemat") for i in range(3)]
    )
    tabel, ringkasan = ss.hitung_sku_spesial(_df(df))
    assert list(tabel["SKU"]) == ["X"], tabel
    for sku in ("C225-UB", "C225-UB11-1", "C225-UB11-2", "C225-UB10-1"):
        assert sku not in ringkasan["resi_per_sku"], sku
    print("  AWALAN_SKU_DIKECUALIKAN_SPESIAL: C225-UB dan semua variannya "
          "(C225-UB11-1/C225-UB11-2/C225-UB10-1) tidak pernah masuk tabel spesial walau 5 resi "
          "masing-masing (SKU lain tetap dihitung normal)")


def uji_sku_bm_mk_dikecualikan_kecuali_bm_mkb():
    # BM-MK* (BM-MK01, BM-MK02, BM-MK02A, ...) tidak boleh spesial; BM-MKB* (BM-MKB02) boleh
    df = (
        [(f"A{i}", "BM-MK02", 1, "SPX Hemat") for i in range(5)]
        + [(f"B{i}", "BM-MK02A", 1, "J&T Express Hemat") for i in range(5)]
        + [(f"C{i}", "bm-mk11", 1, "SPX Hemat") for i in range(5)]
        + [(f"D{i}", "BM-MKB02", 1, "SPX Hemat") for i in range(3)]
        + [(f"E{i}", "BM-AKS28-5", 1, "SPX Hemat") for i in range(3)]
    )
    tabel, ringkasan = ss.hitung_sku_spesial(_df(df))
    assert sorted(tabel["SKU"]) == ["BM-AKS28-5", "BM-MKB02"], tabel
    for sku in ("BM-MK02", "BM-MK02A", "bm-mk11"):
        assert sku not in ringkasan["resi_per_sku"], sku
    assert ss.sku_dikecualikan_spesial("BM-MK01") and not ss.sku_dikecualikan_spesial("BM-MKB02")
    print("  BM-MK*: dikecualikan dari spesial, BM-MKB* (mis. BM-MKB02) tetap boleh")


def uji_min_resi_tepat_batas():
    df2 = _df([(f"R{i}", "X", 1, "SPX Hemat") for i in range(2)])
    df3 = _df([(f"R{i}", "X", 1, "SPX Hemat") for i in range(3)])
    tabel2, _ = ss.hitung_sku_spesial(df2)
    tabel3, _ = ss.hitung_sku_spesial(df3)
    assert tabel2.empty, "2 resi belum spesial"
    assert list(tabel3["SKU"]) == ["X"], "tepat 3 resi sudah spesial"
    print("  batas MIN_RESI: 2 resi belum spesial, tepat 3 resi sudah spesial")


# -------------------------------------------------- baca_excel: header & kolom
def _tulis_excel(path: Path, baris_sebelum_header: list[list], header: list[str], data: list[list]):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    for b in baris_sebelum_header:
        ws.append(b)
    ws.append(header)
    for d in data:
        ws.append(d)
    wb.save(path)


def uji_cari_baris_header_bukan_baris_pertama():
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "laporan.xlsx"
        _tulis_excel(f, [["Laporan Siap Proses"], ["Dicetak: 2026-09-26"]],
                     ["No pesanan", "SKU", "qty", "Kurir"],
                     [["A", "X", 1, "SPX Hemat"]])
        df = ss.baca_excel(f)
        assert list(df["No pesanan"]) == ["A"], df
        print("  baca_excel: header ditemukan walau bukan baris pertama (ada judul di atasnya)")


def uji_cari_baris_header_tidak_ditemukan():
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "laporan.xlsx"
        _tulis_excel(f, [], ["Kolom Lain", "Lainnya"], [["x", "y"]])
        try:
            ss.baca_excel(f)
        except ValueError as e:
            assert "No pesanan" in str(e) or "SKU" in str(e)
        else:
            raise AssertionError("seharusnya ValueError kalau header tidak ditemukan")
        print("  baca_excel: ValueError kalau header 'No pesanan'/'SKU' tidak ada di 30 baris pertama")


def uji_kolom_wajib_hilang():
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "laporan.xlsx"
        _tulis_excel(f, [], ["No pesanan", "SKU", "qty"],   # Kurir hilang
                     [["A", "X", 1]])
        try:
            ss.baca_excel(f)
        except ValueError as e:
            assert "Kurir" in str(e), e
        else:
            raise AssertionError("seharusnya ValueError kalau kolom wajib hilang")
        print("  baca_excel: ValueError menyebut nama kolom wajib yang hilang (mis. Kurir)")


def uji_baca_excel_buang_baris_no_pesanan_kosong_dan_trim_spasi():
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "laporan.xlsx"
        _tulis_excel(f, [], ["No pesanan", "SKU", "qty", "Kurir"],
                     [[" A ", " X ", 1, " SPX Hemat "], [None, "Y", 1, "SPX Hemat"]])
        df = ss.baca_excel(f)
        assert list(df["No pesanan"]) == ["A"], df
        assert df["SKU"].iat[0] == "X" and df["Kurir"].iat[0] == "SPX Hemat"
        print("  baca_excel: baris No pesanan kosong dibuang, spasi di awal/akhir di-trim")


def uji_validasi_resi_multibaris_tidak_lolos_ke_tabel_spesial():
    # Pengaman internal: pastikan tidak pernah raise untuk kasus normal (regresi guard)
    df = _df([(f"R{i}", "X", 1, "SPX Hemat") for i in range(5)])
    tabel, ringkasan = ss.hitung_sku_spesial(df)
    resi_spesial = ringkasan["resi_per_sku"]["X"]
    assert len(resi_spesial) == len(set(resi_spesial)) == 5
    print("  validasi internal: resi spesial tetap unik & 1-baris (guard RuntimeError tidak terpicu)")



# -------------------------------------------------- mode event: hitung spesial PER KURIR
def _resi(awalan, kurir, jumlah, sku="X"):
    return [(f"{awalan}{i}", sku, 1, kurir) for i in range(jumlah)]


def uji_event_default_tetap_menggabung_semua_kurir():
    # 2 J&T + 2 SPX Hemat + 2 SPX Standard untuk SKU yang sama: digabung (fungsi tanpa kurir_hitung) = 6 resi
    df = _df(_resi("J", "J&T Express Standard", 2) + _resi("H", "SPX Hemat", 2)
             + _resi("S", "SPX Standard", 2))
    tabel, ringkasan = ss.hitung_sku_spesial(df)
    assert int(tabel["Jumlah Resi"].iat[0]) == 6, tabel
    assert ringkasan["kurir_hitung"] is None
    assert ss.resi_kandidat(df) == ss.resi_kandidat(df, None) == set(df["No pesanan"])
    print("  tanpa kurir_hitung: J&T + SPX Hemat + SPX Standard tetap digabung (main.py selalu memberi kurir)")


def uji_event_jnt_dan_spx_hemat_dihitung_terpisah_masing_masing_min_resi():
    df = _df(_resi("J", "J&T Express Standard", 2) + _resi("H", "SPX Hemat", 2))
    # digabung 4 resi -> spesial; dipisah, masing-masing cuma 2 (< MIN_RESI 3) -> tidak spesial
    assert len(ss.hitung_sku_spesial(df)[0]) == 1
    for kurir in ("jnt", "spx-hemat"):
        tabel, _ = ss.hitung_sku_spesial(df, kurir_hitung=kurir)
        assert tabel.empty, (kurir, tabel)
    print("  event: 2 J&T + 2 SPX Hemat -> tidak ada yang spesial (ambang dihitung per kurir, "
          "bukan digabung 4)")


def uji_event_resi_spesial_hanya_dari_kurir_yang_dihitung():
    df = _df(_resi("J", "J&T Express Standard", 3) + _resi("H", "SPX Hemat", 3)
             + _resi("S", "SPX Standard", 5))
    tabel_j, r_j = ss.hitung_sku_spesial(df, kurir_hitung="jnt")
    tabel_h, r_h = ss.hitung_sku_spesial(df, kurir_hitung="spx-hemat")
    assert r_j["resi_per_sku"] == {"X": ["J0", "J1", "J2"]}, r_j["resi_per_sku"]
    assert r_h["resi_per_sku"] == {"X": ["H0", "H1", "H2"]}, r_h["resi_per_sku"]
    assert int(tabel_j["Jumlah Resi"].iat[0]) == int(tabel_h["Jumlah Resi"].iat[0]) == 3
    # SPX Standard 5 resi TIDAK pernah ikut menaikkan hitungan Hemat (dan tidak ikut spesial)
    assert not any(no.startswith("S") for r in (r_j, r_h)
                   for daftar in r["resi_per_sku"].values() for no in daftar)
    assert ss.resi_kandidat(df, "jnt") == {"J0", "J1", "J2"}
    assert ss.resi_kandidat(df, "spx-hemat") == {"H0", "H1", "H2"}
    print("  event: daftar resi spesial J&T dan SPX Hemat terpisah; SPX Standard (5 resi) "
          "tidak ikut spesial maupun menaikkan hitungan Hemat")


def uji_event_spx_hemat_tidak_menangkap_jnt_hemat_atau_spx_standard():
    df = _df(_resi("A", "SPX Hemat", 1) + _resi("B", "J&T Express Hemat", 3)
             + _resi("C", "spx standard", 3) + _resi("D", "spx hemat", 1) + _resi("E", " SPX Hemat ", 1))
    # kolom Kurir di-strip baca_excel(); _df() di sini tidak -> strip manual seperti baca_excel
    df["Kurir"] = df["Kurir"].astype("string").str.strip()
    _, r = ss.hitung_sku_spesial(df, kurir_hitung="spx-hemat")
    assert r["resi_per_sku"] == {"X": ["A0", "D0", "E0"]}, r["resi_per_sku"]
    print("  event: 'spx-hemat' cocok 'SPX Hemat'/'spx hemat' (huruf kecil), bukan J&T Hemat "
          "atau SPX Standard")


def uji_event_kurir_hitung_tidak_dikenal_ditolak():
    df = _df(_resi("A", "SPX Hemat", 3))
    for fungsi in (lambda: ss.hitung_sku_spesial(df, kurir_hitung="hemat"),
                   lambda: ss.resi_kandidat(df, "gtl")):
        try:
            fungsi()
        except ValueError as e:
            assert "tidak dikenal" in str(e)
        else:
            raise AssertionError("kurir_hitung salah harus ValueError, bukan diam-diam kosong")
    print("  kurir_hitung salah ketik -> ValueError (tidak diam-diam menghasilkan nol SKU spesial)")


def uji_event_kunci_kurir_hitung_sama_dengan_kurir_pilihan_proses_label():
    import proses_label as pl
    assert set(ss.KURIR_AWALAN_HITUNG) == set(pl.KURIR_PILIHAN), \
        "kunci --kurir harus sama di sku_spesial dan proses_label"
    print("  kunci KURIR_AWALAN_HITUNG sama dengan proses_label.KURIR_PILIHAN")


def uji_event_jnt_ndd_dipisah_dari_jnt_standard_dan_hemat():
    df = _df(_resi("N", "J&T Express NEXT-DAY DELIVERY", 3) + _resi("S", "J&T Express Standard", 2)
             + _resi("H", "J&T Express Hemat", 2))
    df["Kurir"] = df["Kurir"].astype("string").str.strip()
    # jnt-ndd: hanya NDD (3 resi -> spesial)
    _, r = ss.hitung_sku_spesial(df, kurir_hitung="jnt-ndd")
    assert r["resi_per_sku"] == {"X": ["N0", "N1", "N2"]}, r["resi_per_sku"]
    assert ss.resi_kandidat(df, "jnt-ndd") == {"N0", "N1", "N2"}
    # jnt-event: Standard + Hemat saja (4 resi -> spesial), NDD tidak ikut
    _, r = ss.hitung_sku_spesial(df, kurir_hitung="jnt-event")
    assert r["resi_per_sku"] == {"X": ["H0", "H1", "S0", "S1"]}, r["resi_per_sku"]
    assert ss.resi_kandidat(df, "jnt-event") == {"S0", "S1", "H0", "H1"}
    # jnt polos (harian/TIPE 2-3) tetap menyertakan NDD
    assert ss.resi_kandidat(df, "jnt") == set(df["No pesanan"])
    print("  event: jnt-ndd hanya NEXT-DAY DELIVERY; jnt-event = J&T Standard+Hemat tanpa NDD; jnt polos tetap semua")


def uji_spx_instant_tidak_pernah_dihitung_spesial():
    """SPX Instant punya langkah sendiri: tidak menambah jumlah resi SKU dan tidak masuk daftar resi spesial."""
    df = _df([("I1", "X", 1, "SPX Instant"), ("I2", "X", 1, "SPX Instant Prioritas"), ("I3", "X", 1, "SPX Instant"),
              ("H1", "X", 1, "SPX Hemat"), ("H2", "X", 1, "SPX Standard")])
    for kurir in ("spx", None):
        tabel, _ = ss.hitung_sku_spesial(df, kurir_hitung=kurir)
        assert tabel.empty, (kurir, tabel)
        assert ss.resi_kandidat(df, kurir) == {"H1", "H2"}, kurir
    df = pd.concat([df, _df([("H3", "X", 1, "SPX Hemat")])], ignore_index=True)
    _, ringkasan = ss.hitung_sku_spesial(df, kurir_hitung="spx")
    assert ringkasan["resi_per_sku"] == {"X": ["H1", "H2", "H3"]}, ringkasan["resi_per_sku"]
    print("  SPX Instant tidak pernah dihitung/masuk spesial")


if __name__ == "__main__":
    for nama, f in list(globals().items()):
        if nama.startswith("uji_"):
            print(nama)
            f()
    print("SEMUA UJI LULUS")
