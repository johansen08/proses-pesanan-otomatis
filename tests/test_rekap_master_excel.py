"""Uji rekap_master_excel.py: PICKLIST.xlsx per sesi dari data/template/picklist-form-kosong.xlsx.
Tidak menyentuh file master tim sama sekali (modulnya memang tidak pernah membukanya).

Jalankan:  .venv\\Scripts\\python tests\\test_rekap_master_excel.py
"""
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import operator_aktif  # noqa: E402
import rekap_master_excel as rme  # noqa: E402
import peringatan_gagal  # noqa: E402

KUNING = "FFFFFF00"


def _reset():
    rme._buku.clear()
    rme._simpan_pernah_gagal = False
    peringatan_gagal._file = None
    operator_aktif.FILE = Path(tempfile.gettempdir()) / "tidak-ada-operator.json"   # -> bawaan PUTRI


def _baris(no: int, waktu: str = "06-10-2026 13:45", **lain) -> dict:
    return {"Waktu": waktu, "SKU": f"SKU{no}", "No Picklist": f"PICK-000{no}",
            "Total Pesanan": 3, "Resi Keluar": 3, **lain}


def _muat(folder: Path):
    from openpyxl import load_workbook

    wb = load_workbook(folder / rme.NAMA_FILE)
    return wb, wb.worksheets[0]


def _kuning(sel) -> bool:
    return sel.fill.fill_type == "solid" and sel.fill.fgColor.rgb == KUNING


def uji_template_sama_dengan_form_kosong_tim():
    from openpyxl import load_workbook

    wb = load_workbook(rme.TEMPLATE)
    assert wb.sheetnames == ["HARI IN - FORM KOSONG"], wb.sheetnames
    ws = wb.worksheets[0]
    assert ws["E2"].value == "PICK LIST - HARI INI" and ws["M2"].value == "=SUBTOTAL(9,M6:M40000)"
    assert [ws.cell(4, c).value for c in (5, 6, 7, 8, 12, 13, 14, 15, 16, 17)] == [
        "NO", "OPR", "TGL PROSES", "JAM", "NO PICK LIST", "LOLOS", "PRINT", "MINUS", "SCAN", "CTRL"]
    assert ws["O6"].value == '=IF(L6="","",IF(N6="","",M6-N6))'
    assert ws["E6"].value == '=IF(L6="","",IF(G6=G5,E5+1,1))'
    assert ws["Q6"].value == '=IF(P6="","",M6-P6)'
    assert ws["B6"].value == '=IF(L6="","",I6&"-"&J6)' and ws["W6"].value == '=IF(L6="","",G6)'
    assert ws.column_dimensions["B"].hidden and ws.freeze_panes == "A6"
    print("  template: sheet, header, rumus B/E/O/Q/W & subtotal sama dengan form kosong tim")


def uji_catat_buat_file_sesi_dari_template_rumus_dan_format_ikut():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        rme.catat(folder, _baris(157401))
        rme.catat(folder, _baris(157402, **{"Resi Keluar": 3, "Tanpa Resi": ["SO1", "SO2"]}))
        rme.catat(folder, _baris(157403, "06-10-2026 18:53"))
        assert not (folder / rme.NAMA_SEMENTARA).exists()
        wb, ws = _muat(folder)
        assert wb.sheetnames == ["HARI IN - FORM KOSONG"]
        assert [ws.cell(r, 12).value for r in (6, 7, 8, 9)] == [157401, 157402, 157403, None]
        assert ws.cell(6, 6).value == "PUTRI" and ws.cell(6, 7).value == datetime(2026, 10, 6)
        assert ws.cell(6, 8).value == 13.45 and ws.cell(8, 8).value == 18.53
        assert (ws.cell(6, 13).value, ws.cell(6, 14).value, ws.cell(6, 20).value) == (3, 3, "SKU157401")
        assert ws.cell(7, 21).value == "SO1, SO2" and ws.cell(6, 21).value is None
        # rumus disalin ke baris baru (relatif) & tidak ada nilai di kolom rumus
        assert ws["O8"].value == '=IF(L8="","",IF(N8="","",M8-N8))'
        assert ws["E8"].value == '=IF(L8="","",IF(G8=G7,E7+1,1))'
        assert ws["Q7"].value == '=IF(P7="","",M7-P7)' and ws["W8"].value == '=IF(L8="","",G8)'
        assert ws["B7"].value == '=IF(L7="","",I7&"-"&J7)'
        # format: font, number format, tinggi baris sama dengan baris contoh
        assert ws["M8"].number_format == "#,##0" and ws["G8"].number_format == ws["G6"].number_format
        assert ws["L8"].font.name == "Cambria" and ws["L8"].font.b and ws["L8"].border.left.style == "thin"
        assert ws.row_dimensions[8].height == ws.row_dimensions[6].height
        assert not any(_kuning(ws.cell(r, c)) for r in (6, 7, 8) for c in range(2, 22))
    print("  catat(): file sesi dari template, nilai F/G/H/L/M/N/T/U terisi, rumus & format disalin")


def uji_catatan_non_wajib_keluar_kolom_u():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        rme.atur_catatan_proses("NON WAJIB KELUAR")
        try:
            rme.catat(folder, _baris(157601))
            rme.catat(folder, _baris(157602, **{"Tanpa Resi": ["SO1", "SO2"]}), [157603])
        finally:
            rme.atur_catatan_proses("")
        rme.catat(folder, _baris(157604, **{"Tanpa Resi": ["SO9"]}))
        _, ws = _muat(folder)
        assert ws.cell(6, 21).value == "NON WAJIB KELUAR"
        assert ws.cell(7, 12).value == 157603 and ws.cell(7, 21).value is None     # PICKLIST CANCEL tanpa catatan
        assert ws.cell(8, 21).value == "NON WAJIB KELUAR | SO1, SO2"
        assert ws.cell(9, 21).value == "SO9"                                       # setelah dimatikan
    print("  kolom U: NON WAJIB KELUAR (digabung ' | ' dgn tanpa resi), tanpa awalan setelah dimatikan")


def uji_minus_lebih_dari_nol_sel_o_kuning():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        rme.catat(folder, _baris(157501, **{"Total Pesanan": 10, "Resi Keluar": 8}))     # minus 2
        rme.catat(folder, _baris(157502))                                              # minus 0
        _, ws = _muat(folder)
        assert _kuning(ws["O6"]) and not _kuning(ws["O7"])
        assert not any(_kuning(ws.cell(6, c)) for c in range(2, 22) if c != 15)       # hanya sel O
    print("  MINUS > 0: hanya sel O baris itu yang kuning")


def uji_picklist_cancel_hanya_nomor_terlompat_yang_diberikan():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        rme.catat(folder, _baris(157601))
        rme.catat(folder, _baris(157604), [157602, 157603])
        _, ws = _muat(folder)
        assert [ws.cell(r, 12).value for r in (6, 7, 8, 9)] == [157601, 157602, 157603, 157604]
        for r in (7, 8):
            assert ws.cell(r, 20).value == "PICKLIST CANCEL"
            assert ws.cell(r, 6).value == "PUTRI" and ws.cell(r, 7).value == datetime(2026, 10, 6)
            assert all(_kuning(ws.cell(r, c)) for c in range(2, 22)), r
            assert not _kuning(ws.cell(r, 1))
        assert not any(_kuning(ws.cell(9, c)) for c in range(2, 22))
        assert ws["E9"].value == '=IF(L9="","",IF(G9=G8,E8+1,1))'
    print("  nomor_terlompat: baris kuning PICKLIST CANCEL sebelum baris picklist, rumus tetap")


def uji_catatan_gagal_atau_terhenti_baris_kuning():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        rme.catat(folder, {"Waktu": "06-10-2026 14:00", "SKU": "X", "No Picklist": "PICK-000157701",
                           "Total Pesanan": 5, "Catatan": "TERHENTI: timeout. Lanjutkan: ..."})
        _, ws = _muat(folder)
        assert all(_kuning(ws.cell(6, c)) for c in range(2, 22))
        assert ws.cell(6, 14).value is None
    print("  Catatan GAGAL/TERHENTI: seluruh baris picklist kuning")


def uji_tanpa_no_picklist_dilewati_dan_tanpa_file():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        rme.catat(folder, {"Waktu": "06-10-2026 14:00", "SKU": "X", "Catatan": "Dilewati: tidak ada"})
        assert not (folder / rme.NAMA_FILE).exists()
    print("  catat(): baris tanpa No Picklist (gagal sebelum picklist dibuat) dilewati")


def uji_sesi_berbeda_file_berbeda_dan_lanjut_di_file_yang_sudah_ada():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        a, b = Path(tmp) / "1", Path(tmp) / "2"
        a.mkdir(), b.mkdir()
        rme.catat(a, _baris(157801))
        rme.catat(b, _baris(157802))
        rme.catat(a, _baris(157803))
        assert [_muat(a)[1].cell(r, 12).value for r in (6, 7)] == [157801, 157803]
        assert _muat(b)[1].cell(6, 12).value == 157802
        # proses python baru (langkah .bat berikutnya) membuka file sesi yang sama dan melanjutkan
        _reset()
        rme.catat(a, _baris(157804), [])
        assert [_muat(a)[1].cell(r, 12).value for r in (6, 7, 8)] == [157801, 157803, 157804]
        assert _muat(a)[1]["E8"].value == '=IF(L8="","",IF(G8=G7,E7+1,1))'
    print("  1 file per sesi; proses berikutnya melanjutkan di baris setelah data terakhir")


def uji_template_hilang_tidak_menggagalkan_proses():
    _reset()
    asli = rme.TEMPLATE
    try:
        rme.TEMPLATE = Path("tidak/ada/template.xlsx")
        with tempfile.TemporaryDirectory() as tmp:
            rme.catat(Path(tmp), _baris(157901))
            assert not (Path(tmp) / rme.NAMA_FILE).exists()
    finally:
        rme.TEMPLATE = asli
        rme._sudah_peringatan_template = False
    print("  template tidak ada: catat() tidak error, tidak ada file")


def uji_simpan_gagal_file_lama_utuh_dan_tersimpan_di_catat_berikutnya():
    """PICKLIST.xlsx dibuka di Excel => os.replace gagal: file lama utuh, sementara dibuang,
    isi tetap di memori & ikut tersimpan begitu bisa menulis lagi."""
    _reset()
    asli = rme._ganti_file
    peringatan = []
    asli_catat = peringatan_gagal.catat
    peringatan_gagal.catat = peringatan.append
    try:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            rme.catat(folder, _baris(158001))

            def terkunci(asal, tujuan, coba_maks):
                raise PermissionError("dibuka di Excel")
            rme._ganti_file = terkunci
            rme.catat(folder, _baris(158002))
            assert not (folder / rme.NAMA_SEMENTARA).exists()
            assert [_muat(folder)[1].cell(r, 12).value for r in (6, 7)] == [158001, None]   # lama utuh
            rme.selesai()                                   # masih terkunci -> peringatan
            assert len(peringatan) == 1 and "belum tersimpan" in peringatan[0], peringatan
            rme._ganti_file = asli                          # Excel ditutup
            rme.catat(folder, _baris(158003))
            assert [_muat(folder)[1].cell(r, 12).value for r in (6, 7, 8)] == [158001, 158002, 158003]
            rme.selesai()
            assert len(peringatan) == 1
    finally:
        rme._ganti_file = asli
        peringatan_gagal.catat = asli_catat
    print("  simpan gagal: file lama utuh, isi ikut tersimpan lagi di catat() berikutnya, "
          "peringatan kalau tetap gagal di akhir proses")


def uji_file_rusak_dipindah_lalu_dibuat_baru():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / rme.NAMA_FILE).write_bytes(b"bukan zip")
        rme.catat(folder, _baris(158101))
        assert _muat(folder)[1].cell(6, 12).value == 158101
        assert list(folder.glob("PICKLIST_rusak_*.xlsx"))
    print("  PICKLIST.xlsx rusak: dipindah ke PICKLIST_rusak_*, dibuat baru dari template")


def uji_cepat_puluhan_picklist():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        mulai = time.monotonic()
        for i in range(60):
            rme.catat(folder, _baris(160000 + i))
        detik = time.monotonic() - mulai
        assert _muat(folder)[1].cell(65, 12).value == 160059
    assert detik < 30, detik
    print(f"  60 picklist ditulis langsung (simpan tiap picklist) dalam {detik:.1f} detik")


def uji_isi_scan_dari_iresis():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        assert rme.isi_scan(folder, {157401: 5}) == 0 and not (folder / rme.NAMA_FILE).exists()
        rme.catat(folder, _baris(157401))
        rme.catat(folder, _baris(157403), [157402])
        assert rme.isi_scan(folder, {157401: 5, 157403: 7, 999: 1}) == 2
        ws = _muat(folder)[1]
        assert [ws.cell(r, 16).value for r in (6, 7, 8)] == [5, None, 7]     # P=SCAN; cancel kosong
        assert ws["Q6"].value == '=IF(P6="","",M6-P6)'
        assert rme.isi_scan(folder, {157401: 5, 157403: 7}) == 0              # tak berubah
        assert rme.isi_scan(folder, {157401: 6}) == 1 and _muat(folder)[1]["P6"].value == 6
    print("  isi_scan(): kolom P diisi dari total resi IRESIS per nomor picklist, idempoten")


def _terhenti(no: int, **lain) -> dict:
    return {"Waktu": "06-10-2026 13:45", "SKU": f"SKU{no}", "No Picklist": f"PICK-000{no}",
            "Total Pesanan": 10, "Catatan": "TERHENTI: timeout unduh PDF", **lain}


def _kuning_baris(ws, r) -> list[int]:
    return [c for c in range(1, 28) if _kuning(ws.cell(r, c))]


def uji_download_ulang_memperbarui_baris_bukan_menambah():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        rme.atur_catatan_proses("NON WAJIB KELUAR")
        try:
            rme.catat(folder, _terhenti(158201))                      # gagal di baris contoh (6)
        finally:
            rme.atur_catatan_proses("")
        _reset()                                                      # langkah berikutnya
        rme.catat(folder, _baris(158202))
        rme.catat(folder, _terhenti(158203))
        rme.isi_scan(folder, {158201: 4})
        ws = _muat(folder)[1]
        assert _kuning_baris(ws, 6) and not _kuning_baris(ws, 7), "kuning baris 6 tidak boleh menular"
        _reset()                                                      # proses --lanjut
        operator_lama = ws["F6"].value
        rme.catat(folder, _baris(158201, "06-10-2026 17:30", SKU="LAIN", **{
            "Total Pesanan": 10, "Resi Keluar": 10}), perbarui=True)
        rme.catat(folder, _baris(158203, "06-10-2026 17:31", **{
            "Total Pesanan": 10, "Resi Keluar": 8, "Tanpa Resi": ["SP-1A", "TP-22"]}), perbarui=True)
        ws = _muat(folder)[1]
        assert [ws.cell(r, 12).value for r in (6, 7, 8, 9)] == [158201, 158202, 158203, None]
        assert (ws["M6"].value, ws["N6"].value, ws["P6"].value) == (10, 10, 4)
        assert (ws["H6"].value, ws["T6"].value, ws["F6"].value) == (13.45, "SKU158201", operator_lama)
        assert ws["U6"].value == "NON WAJIB KELUAR" and ws["U8"].value == "SP-1A, TP-22"
        assert _kuning_baris(ws, 6) == [] and len(_kuning_baris(ws, 8)) == 20     # request cancel: tetap kuning penuh
        for sel in ("E6", "O8", "Q8", "B7"):
            assert str(ws[sel].value).startswith("="), sel
        assert ws.cell(6, 2).fill.fill_type == _muat_template().cell(6, 2).fill.fill_type
    print("  download ulang: baris diperbarui; sesuai = kuning hilang, masih request cancel = tetap kuning; catatan & jam awal tetap")


def _muat_template():
    from openpyxl import load_workbook

    return load_workbook(rme.TEMPLATE).worksheets[0]


def uji_download_ulang_gagal_lagi_dan_diulang_lagi():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        rme.catat(folder, _terhenti(158301))
        _reset()
        rme.catat(folder, _terhenti(158301, Catatan="TERHENTI lagi: x"), perbarui=True)
        ws = _muat(folder)[1]
        assert ws["L7"].value is None and ws["N6"].value is None and len(_kuning_baris(ws, 6)) == 20
        for resi, tanpa, harapan_n, harapan_u in ((8, ["SO1", "SO2"], 8, "SO1, SO2"),
                                                  (2, [], 10, None),       # sisanya menyusul
                                                  (10, [], 10, None)):     # terunduh lagi
            _reset()
            rme.catat(folder, _baris(158301, **{"Total Pesanan": 10, "Resi Keluar": resi,
                                                "Tanpa Resi": tanpa}), perbarui=True)
            ws = _muat(folder)[1]
            assert (ws["N6"].value, ws["U6"].value, ws["L7"].value) == (harapan_n, harapan_u, None), \
                (resi, ws["N6"].value, ws["U6"].value)
        _reset()
        ws.parent["HARI IN - FORM KOSONG"]["U6"] = "dicek ADMIN | SO7"
        ws.parent.save(folder / rme.NAMA_FILE)
        rme.catat(folder, _baris(158301, **{"Total Pesanan": 10, "Resi Keluar": 10}), perbarui=True)
        assert _muat(folder)[1]["U6"].value == "dicek ADMIN"
    print("  gagal lagi tetap 1 baris kuning; diulang lagi: resi digabung, catatan tim tetap")


def uji_download_ulang_baris_cancel_teks_angka_dan_belum_ada():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        rme.catat(folder, _baris(158403), [158402])                   # 158402 = PICKLIST CANCEL
        _reset()
        rme.catat(folder, _baris(158402, "06-10-2026 15:10"), perbarui=True)
        wb, ws = _muat(folder)
        assert (ws["L6"].value, ws["T6"].value, ws["N6"].value, ws["H6"].value) == (
            158402, "SKU158402", 3, 15.1)
        assert _kuning_baris(ws, 6) == [] and ws["L8"].value is None
        ws["L7"] = "158403"                                           # diketik ulang tim sebagai teks
        wb.save(folder / rme.NAMA_FILE)
        _reset()
        rme.catat(folder, _baris(158403, **{"Resi Keluar": 3}), perbarui=True)
        assert _muat(folder)[1]["L8"].value is None
        rme.catat(folder, _baris(158499), perbarui=True)             # belum ada -> ditambah
        rme.catat(folder, _baris(158499), perbarui=True)             # proses yang sama -> tetap 1
        ws = _muat(folder)[1]
        assert ws["L8"].value == 158499 and ws["L9"].value is None
        assert ws["E8"].value == '=IF(L8="","",IF(G8=G7,E7+1,1))'
    print("  baris CANCEL / L berupa teks diperbarui; nomor yang belum ada ditambahkan sekali")


# ====================================================== matriks skenario: gagal -> ulang -> 1 baris, warna benar
def _nomor_di_kolom_l(ws) -> list:
    return [ws.cell(r, 12).value for r in range(6, ws.max_row + 1) if ws.cell(r, 12).value is not None]


def _tanpa_ganda(folder: Path) -> list:
    nomor = _nomor_di_kolom_l(_muat(folder)[1])
    assert len(nomor) == len(set(nomor)), f"nomor picklist ganda: {nomor}"
    return nomor


def _sukses(no: int, waktu: str = "06-10-2026 17:30", **lain) -> dict:
    return _baris(no, waktu, **{"Total Pesanan": 10, "Resi Keluar": 10, **lain})


def uji_picking_resi_pdf_gagal_baris_kuning_penuh():
    penyebab = ["TERHENTI: Tidak ada pesanan PICK-0001 di Picking > Selesai (mungkin label sudah dicetak)",
                "TERHENTI: Picking belum selesai setelah 90 detik (status ['PICKING'])",
                "TERHENTI: Dokumen label belum jadi setelah 45 detik (timeout unduh PDF)",
                "GAGAL: HTTP 504 saat minta resi"]
    for i, catatan in enumerate(penyebab):
        _reset()
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            rme.catat(folder, _terhenti(158500 + i, Catatan=catatan))
            ws = _muat(folder)[1]
            assert len(_kuning_baris(ws, 6)) == 20, catatan
            assert _tanpa_ganda(folder) == [158500 + i]
    print("  gagal di picking / resi / unduh PDF: seluruh baris kuning, tetap 1 baris")


def uji_gagal_lalu_berhasil_sesuai_baris_sama_warna_hilang():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        rme.catat(folder, _baris(158601))                              # picklist lain di baris 6
        rme.catat(folder, _terhenti(158602))                           # gagal di baris 7
        ws = _muat(folder)[1]
        operator, tanggal, jam, jenis = ws["F7"].value, ws["G7"].value, ws["H7"].value, ws["T7"].value
        assert len(_kuning_baris(ws, 7)) == 20 and ws["N7"].value is None
        _reset()                                                       # proses --lanjut terpisah
        rme.catat(folder, _sukses(158602, SKU="LAIN"), perbarui=True)
        ws = _muat(folder)[1]
        assert _tanpa_ganda(folder) == [158601, 158602], "tidak boleh ada baris baru (update, bukan append)"
        assert _kuning_baris(ws, 7) == [] and _kuning_baris(ws, 6) == []
        assert (ws["M7"].value, ws["N7"].value) == (10, 10)
        assert (ws["F7"].value, ws["G7"].value, ws["H7"].value, ws["T7"].value) == (operator, tanggal, jam, jenis)
        assert ws["U7"].value is None
    print("  gagal lalu berhasil & sesuai: baris yang SAMA diperbarui, kuning hilang, tanpa baris baru")


def uji_berhasil_tapi_request_cancel_tetap_kuning_sampai_sesuai():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        rme.catat(folder, _terhenti(158701))
        _reset()
        rme.catat(folder, _sukses(158701, **{"Resi Keluar": 8, "Tanpa Resi": ["SO-1", "SO-2"]}), perbarui=True)
        ws = _muat(folder)[1]
        assert len(_kuning_baris(ws, 6)) == 20, "masih ada request cancel -> tetap kuning penuh"
        assert (ws["N6"].value, ws["U6"].value) == (8, "SO-1, SO-2")
        _reset()                                                       # request cancel ditolak: resi keluar susulan
        rme.catat(folder, _sukses(158701, **{"Resi Keluar": 2}), perbarui=True)
        ws = _muat(folder)[1]
        assert _kuning_baris(ws, 6) == [], "sudah sesuai -> warna dihapus"
        assert (ws["N6"].value, ws["U6"].value) == (10, None)
        assert _tanpa_ganda(folder) == [158701]
    print("  masih ada request cancel = tetap kuning; setelah sesuai = warna dihapus; satu baris")


def uji_berhasil_dengan_pesanan_batal_bukan_request_cancel():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        rme.catat(folder, _terhenti(158751))
        _reset()
        # 2 pesanan dibatalkan customer: resi 8 dari 10, TIDAK ada pesanan yang menunggu resi
        rme.catat(folder, _sukses(158751, **{"Resi Keluar": 8, "Catatan": "batal, tidak dicetak: A, B"}),
                  perbarui=True)
        ws = _muat(folder)[1]
        assert _kuning_baris(ws, 6) == [15], "kuning penuh hilang; sel O (MINUS 2) tetap menandai selisih"
    print("  pesanan batal (bukan request cancel): kuning penuh hilang, hanya sel MINUS yang kuning")


def uji_gagal_berkali_kali_lalu_berhasil_selalu_satu_baris():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        rme.catat(folder, _terhenti(158801))
        for ke in range(3):
            _reset()
            rme.catat(folder, _terhenti(158801, Catatan=f"TERHENTI lagi ({ke}): x"))      # TANPA perbarui=True
            ws = _muat(folder)[1]
            assert _tanpa_ganda(folder) == [158801] and len(_kuning_baris(ws, 6)) == 20
        _reset()
        rme.catat(folder, _sukses(158801))                                                # TANPA perbarui=True
        ws = _muat(folder)[1]
        assert _tanpa_ganda(folder) == [158801] and _kuning_baris(ws, 6) == [] and ws["N6"].value == 10
    print("  gagal 4x lalu berhasil, pemanggil lupa perbarui=True: tetap 1 baris (dijaga di catat())")


def uji_baris_cancel_tidak_digandakan_dan_jadi_biasa_saat_picklist_ada():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        rme.catat(folder, _baris(158903), [158901, 158902])
        rme.catat(folder, _baris(158904), [158901, 158902])       # nomor terlompat yang sama dilaporkan lagi
        _tanpa_ganda(folder)
        ws = _muat(folder)[1]
        assert _nomor_di_kolom_l(ws) == [158901, 158902, 158903, 158904]
        assert ws["T6"].value == rme.TEKS_TERLOMPAT and len(_kuning_baris(ws, 6)) == 20
        rme.catat(folder, _sukses(158901))                        # ternyata picklist-nya ada
        ws = _muat(folder)[1]
        assert _tanpa_ganda(folder) == [158901, 158902, 158903, 158904]
        assert ws["T6"].value == "SKU158901" and _kuning_baris(ws, 6) == []
        assert ws["T7"].value == rme.TEKS_TERLOMPAT
    print("  baris PICKLIST CANCEL tidak dobel; jadi baris biasa begitu picklist-nya ada")


def uji_paralel_banyak_thread_tanpa_nomor_ganda():
    import threading

    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        nomor = list(range(159000, 159040))

        def kerja(bagian):
            for n in bagian:
                rme.catat(folder, _terhenti(n))
            for n in bagian[::2]:
                rme.catat(folder, _sukses(n), perbarui=True)
            for n in bagian[::3]:                                  # diulang tanpa penanda perbarui
                rme.catat(folder, _terhenti(n, Catatan="TERHENTI lagi: x"))

        pekerja = [threading.Thread(target=kerja, args=(nomor[i::4],)) for i in range(4)]
        [x.start() for x in pekerja]
        [x.join() for x in pekerja]
        assert sorted(_tanpa_ganda(folder)) == nomor
    print("  4 thread mencatat/mengulang 40 picklist bersamaan: 40 baris, tanpa nomor ganda")


def uji_nomor_ganda_buatan_tim_terdeteksi_di_log():
    import logging

    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        rme.catat(folder, _baris(159101))
        wb, ws = _muat(folder)
        ws["L7"] = 159101                                          # tim menyalin baris -> ganda
        wb.save(folder / rme.NAMA_FILE)
        _reset()
        rme.catat(folder, _baris(159102))
        buku = rme._buka(folder)
        assert rme.nomor_ganda(buku) == {159101: 2}
        pesan = []

        class Tangkap(logging.Handler):
            def emit(self, rec):
                pesan.append(rec.getMessage())
        h = Tangkap()
        rme.log.addHandler(h)
        try:
            rme.selesai()
        finally:
            rme.log.removeHandler(h)
        assert any("nomor picklist ganda" in m and "PICK-159101" in m for m in pesan), pesan
    print("  nomor ganda hasil edit manual tim: terdeteksi & diperingatkan di log (tidak dihapus diam-diam)")


def uji_file_dibuka_di_excel_saat_ulang_tetap_benar_setelah_tersimpan():
    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        rme.catat(folder, _terhenti(159201))
        _reset()
        asli = rme._ganti_file
        panggilan = []

        def terkunci(asal, tujuan, coba_maks):
            panggilan.append(1)
            if len(panggilan) == 1:
                raise PermissionError("file dibuka di Excel")
            return asli(asal, tujuan, coba_maks)
        rme._ganti_file = terkunci
        try:
            rme.catat(folder, _sukses(159201), perbarui=True)          # simpan gagal (Excel terbuka)
            assert len(_kuning_baris(_muat(folder)[1], 6)) == 20, "file di disk belum berubah"
            rme.selesai()                                              # akhir proses: simpan ulang
        finally:
            rme._ganti_file = asli
        ws = _muat(folder)[1]
        assert _kuning_baris(ws, 6) == [] and ws["N6"].value == 10 and _tanpa_ganda(folder) == [159201]
    print("  PICKLIST.xlsx terbuka di Excel saat diulang: perubahan tertahan lalu tersimpan di akhir, 1 baris")


def uji_catat_ke_excel_menulis_metrik_dan_log_perubahan_warna():
    import metrik

    _reset()
    with tempfile.TemporaryDirectory() as tmp:
        metrik.atur_folder(Path(tmp) / "logs")
        try:
            folder = Path(tmp) / "sesi"
            folder.mkdir()
            rme.catat(folder, _terhenti(159301))
            _reset()
            rme.catat(folder, _sukses(159301), perbarui=True)
            kejadian = metrik.baca(jenis="excel")
        finally:
            metrik.atur_folder(None)
    assert [k["nama"] for k in kejadian] == ["tambah", "perbarui"], kejadian
    assert (kejadian[0]["ctx"]["warna_sebelum"], kejadian[0]["ctx"]["warna_sesudah"]) == (None, "penuh")
    assert (kejadian[1]["ctx"]["warna_sebelum"], kejadian[1]["ctx"]["warna_sesudah"]) == ("penuh", "tidak")
    assert kejadian[1]["ctx"]["picklist"] == "PICK-159301" and kejadian[1]["ctx"]["baris"] == 6
    assert all(k["ok"] and k["durasi_s"] is not None for k in kejadian)
    print("  metrik excel: aksi tambah/perbarui, warna sebelum->sesudah, baris, durasi tercatat")


# ====================================================== resi susulan: perbarui baris Excel sesi asal
def _akar_dengan_picklist(tmp: str, no: int, sesi: str = "1", hari_lalu: int = 0, **sukses) -> tuple[Path, Path]:
    """akar/<tanggal>/<sesi>/PICKLIST.xlsx berisi picklist `no` (gagal dulu, lalu berhasil dengan request cancel)."""
    from datetime import timedelta

    akar = Path(tmp) / "label-pengiriman"
    folder = akar / (datetime.now() - timedelta(days=hari_lalu)).strftime("%Y-%m-%d") / sesi
    folder.mkdir(parents=True)
    _reset()
    rme.catat(folder, _terhenti(no))
    _reset()
    rme.catat(folder, _sukses(no, **{"Resi Keluar": 8, "Tanpa Resi": ["SO-1", "SO-2"], **sukses}), perbarui=True)
    _reset()
    return akar, folder


def uji_resi_susulan_bertahap_kuning_tetap_lalu_hilang_satu_baris():
    with tempfile.TemporaryDirectory() as tmp:
        akar, folder = _akar_dengan_picklist(tmp, 159401)
        ws = _muat(folder)[1]
        assert len(_kuning_baris(ws, 6)) == 20 and (ws["N6"].value, ws["U6"].value) == (8, "SO-1, SO-2")
        # susulan #1: SO-1 sudah punya resi & labelnya terunduh, SO-2 masih request cancel
        r = rme.perbarui_resi_susulan(akar, "PICK-000159401", ["SO-1"], [], ["SO-2"])
        _reset()
        ws = _muat(folder)[1]
        assert r["status"] == "diperbarui" and (r["resi_sebelum"], r["resi_sesudah"]) == (8, 9), r
        assert (ws["N6"].value, ws["U6"].value) == (9, "SO-2")
        assert len(_kuning_baris(ws, 6)) == 20, "masih ada request cancel -> TETAP kuning penuh"
        # susulan #2: SO-2 juga sudah dapat resi -> sesuai
        rme.perbarui_resi_susulan(akar, "PICK-000159401", ["SO-2"], [], [])
        _reset()
        ws = _muat(folder)[1]
        assert (ws["M6"].value, ws["N6"].value, ws["U6"].value) == (10, 10, None)
        assert _kuning_baris(ws, 6) == [], "sudah sesuai -> warna dihapus"
        assert _nomor_di_kolom_l(ws) == [159401], "tidak menambah baris"
    print("  resi susulan bertahap: Resi Keluar bertambah, daftar tanpa resi dicoret, kuning tetap lalu hilang, 1 baris")


def uji_resi_susulan_pesanan_batal_dicoret_dan_catatan_tim_tetap():
    with tempfile.TemporaryDirectory() as tmp:
        akar, folder = _akar_dengan_picklist(tmp, 159501)
        wb, ws = _muat(folder)
        ws["U6"] = "dicek ADMIN | SO-1, SO-2"                      # tim menambah catatan sendiri
        wb.save(folder / rme.NAMA_FILE)
        _reset()
        rme.perbarui_resi_susulan(akar, "PICK-000159501", ["SO-1"], ["SO-2"], [])    # SO-2 ternyata dibatalkan
        _reset()
        ws = _muat(folder)[1]
        assert ws["U6"].value == "dicek ADMIN" and ws["N6"].value == 9
        assert _kuning_baris(ws, 6) == [15], "tidak ada yang tertunda: kuning penuh hilang; sel MINUS (10-9) tetap menandai"
    print("  resi susulan: pesanan batal dicoret dari daftar, catatan tim dipertahankan, hanya sel MINUS yang kuning")


def uji_resi_susulan_tidak_melebihi_total_dan_baris_gagal_dibiarkan():
    with tempfile.TemporaryDirectory() as tmp:
        akar, folder = _akar_dengan_picklist(tmp, 159601, **{"Resi Keluar": 9, "Tanpa Resi": ["SO-1"]})
        rme.perbarui_resi_susulan(akar, "PICK-000159601", ["SO-1", "SO-X", "SO-Y"], [], [])    # data berlebih
        _reset()
        assert _muat(folder)[1]["N6"].value == 10, "dibatasi sebesar Total Pesanan"
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "label-pengiriman" / datetime.now().strftime("%Y-%m-%d") / "1"
        folder.mkdir(parents=True)
        _reset()
        rme.catat(folder, _terhenti(159602))                       # gagal & belum pernah selesai (N kosong)
        _reset()
        sebelum = (folder / rme.NAMA_FILE).read_bytes()
        r = rme.perbarui_resi_susulan(folder.parent.parent, "PICK-000159602", ["SO-1"], [], [])
        assert r["status"] == "dilewati"
        _reset()
        ws = _muat(folder)[1]
        assert ws["N6"].value is None and len(_kuning_baris(ws, 6)) == 20, "baris gagal TIDAK diubah resi susulan"
    print("  resi susulan: Resi Keluar maks = Total Pesanan; baris GAGAL/TERHENTI dibiarkan (selesaikan lewat --lanjut)")


def uji_resi_susulan_mencari_sesi_dan_tanggal_dan_tidak_ketemu_aman():
    with tempfile.TemporaryDirectory() as tmp:
        akar, folder = _akar_dengan_picklist(tmp, 159701, sesi="3-PEMULIHAN", hari_lalu=1)
        sebelum = (folder / rme.NAMA_FILE).read_bytes()
        assert rme.perbarui_resi_susulan(akar, "PICK-000159999", ["X"], [], []) is None      # nomor tidak ada
        _reset()
        assert rme.perbarui_resi_susulan(akar, "PICK-000159701", ["SO-1"], [], ["SO-2"], hari=0)["sesi"] == "3-PEMULIHAN"
        _reset()
        assert _muat(folder)[1]["N6"].value == 9, "ditemukan di sesi pemulihan kemarin"
    with tempfile.TemporaryDirectory() as tmp:
        akar, folder = _akar_dengan_picklist(tmp, 159702, hari_lalu=5)
        sebelum = (folder / rme.NAMA_FILE).read_bytes()
        assert rme.perbarui_resi_susulan(akar, "PICK-000159702", ["SO-1"], [], [], hari=2) is None
        assert (folder / rme.NAMA_FILE).read_bytes() == sebelum, "tidak ketemu = file tidak disentuh"
        assert rme.perbarui_resi_susulan(akar, "bukan-nomor", [], [], []) is None
        assert rme.perbarui_resi_susulan(Path(tmp) / "tidak-ada", "PICK-000159702", [], [], []) is None
    print("  resi susulan: sesi pemulihan & kemarin ditemukan; picklist lama/tidak ada = None tanpa menyentuh file")


def uji_resi_susulan_menulis_log_dan_metrik():
    import logging

    import metrik

    pesan = []

    class Tangkap(logging.Handler):
        def emit(self, rec):
            pesan.append(rec.getMessage())
    h = Tangkap(level=logging.INFO)
    with tempfile.TemporaryDirectory() as tmp:
        akar, folder = _akar_dengan_picklist(tmp, 159801)
        metrik.atur_folder(Path(tmp) / "logs")
        rme.log.addHandler(h)
        lama = rme.log.level
        rme.log.setLevel(logging.INFO)
        try:
            rme.perbarui_resi_susulan(akar, "PICK-000159801", ["SO-1", "SO-2"], [], [])
            rme.perbarui_resi_susulan(akar, "PICK-000150000", ["X"], [], [])
            kejadian = metrik.baca(jenis="excel")
        finally:
            rme.log.removeHandler(h)
            rme.log.setLevel(lama)
            metrik.atur_folder(None)
    assert any("resi susulan baris 6" in m and "resi 8 -> 10" in m and "warna penuh -> tidak" in m for m in pesan), pesan
    assert any("tidak ditemukan" in m for m in pesan), pesan
    nama = [k["nama"] for k in kejadian if k["nama"].startswith("resi_susulan")]
    assert nama == ["resi_susulan", "resi_susulan_tidak_ketemu"], nama
    ok = [k for k in kejadian if k["nama"] == "resi_susulan"][0]
    assert ok["ok"] and ok["ctx"]["resi_sesudah"] == 10 and ok["ctx"]["warna_sebelum"] == "penuh"
    print("  resi susulan: log (resi & warna sebelum->sesudah) dan metrik (diperbarui / tidak ketemu) tercatat")


if __name__ == "__main__":
    for nama, f in list(globals().items()):
        if nama.startswith("uji_"):
            print(nama)
            f()
    print("SEMUA UJI LULUS")
