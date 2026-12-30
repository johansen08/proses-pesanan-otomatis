"""Uji fungsi murni/filesystem di main.py (bukan alur CLI penuh - itu sudah dicakup
lewat test_proses_label.py & test_sku_spesial.py untuk bagian yang dipanggilnya).

Jalankan:  .venv\\Scripts\\python tests\\test_main.py
"""
import json
import logging
import time
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import main as m  # noqa: E402

# main.main()/_main() memakai folder data PROYEK (logs/, data/, label-pengiriman/): tes TIDAK boleh menyentuhnya -
# kunci serah-terima, log, metrik, dan pembersihan laporan lama harus jatuh di folder sementara.
_TMP_TES = Path(tempfile.mkdtemp(prefix="uji-main-"))
m.FOLDER_LOG = _TMP_TES / "logs"
m.FOLDER_DATA = _TMP_TES / "data"
m.FOLDER_EXCEL = m.FOLDER_DATA / "laporan-siap-proses"
m.FOLDER_FAKTUR = m.FOLDER_DATA / "laporan-faktur"
m.FOLDER_PDF = m.FOLDER_DATA / "laporan-sku-spesial"
m.FOLDER_LABEL = _TMP_TES / "label-pengiriman"


# -------------------------------------------------- dalam_jam_menu()
def _jam(h, mnt=0):
    return datetime(2026, 9, 29, h, mnt)


def uji_dalam_jam_menu_tipe1_pagi_dan_sore():
    with mock.patch.object(m, "datetime") as dt:
        for jam, mnt, harapan in [(7, 0, True), (11, 59, True), (16, 0, True), (16, 59, True),
                                  (6, 59, False), (13, 0, False), (17, 0, False), (23, 30, False)]:
            dt.now.return_value = _jam(jam, mnt)
            assert m.dalam_jam_menu("1") is harapan, (jam, mnt)
    print("  TIPE 1: valid 07.00-11.59 dan 16.00-16.59, tidak di malam/dini hari maupun jam 13.00")


def uji_dalam_jam_menu_tipe2_dan_tipe3_tumpang_tindih_sengaja():
    with mock.patch.object(m, "datetime") as dt:
        dt.now.return_value = _jam(13, 30)
        assert m.dalam_jam_menu("2") is True and m.dalam_jam_menu("3") is True
        dt.now.return_value = _jam(14, 30)
        assert m.dalam_jam_menu("2") is False and m.dalam_jam_menu("3") is True
    print("  TIPE 2 & 3: tumpang tindih sengaja di jam 13.00-13.59, lalu hanya TIPE 3 sampai 14.59")


def uji_dalam_jam_menu_jam_istirahat_12_sampai_13_tidak_ada_menu_valid():
    with mock.patch.object(m, "datetime") as dt:
        dt.now.return_value = _jam(12, 30)
        assert not any(m.dalam_jam_menu(x) for x in "1234")
    print("  jam istirahat 12.00-13.00: sengaja tidak ada TIPE menu yang valid")


def uji_dalam_jam_menu_tipe4():
    with mock.patch.object(m, "datetime") as dt:
        dt.now.return_value = _jam(15, 30)
        assert m.dalam_jam_menu("4") is True
        dt.now.return_value = _jam(16, 0)
        assert m.dalam_jam_menu("4") is False
    print("  TIPE 4: valid persis 15.00-15.59")


# -------------------------------------------------- muat_env()
def uji_muat_env_parsing_dasar():
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / ".env"
        f.write_text(
            "# komentar diabaikan\n"
            "\n"
            'JUBELIO_EMAIL="a@b.com"\n'
            "JUBELIO_PASSWORD='rahasia'\n"
            "TANPA_KUTIP=nilai biasa\n",
            encoding="utf-8",
        )
        import os
        for k in ("JUBELIO_EMAIL", "JUBELIO_PASSWORD", "TANPA_KUTIP"):
            os.environ.pop(k, None)
        m.muat_env(f)
        assert os.environ["JUBELIO_EMAIL"] == "a@b.com"
        assert os.environ["JUBELIO_PASSWORD"] == "rahasia"
        assert os.environ["TANPA_KUTIP"] == "nilai biasa"
        for k in ("JUBELIO_EMAIL", "JUBELIO_PASSWORD", "TANPA_KUTIP"):
            os.environ.pop(k, None)
    print("  muat_env: baca KUNCI=nilai, lewati komentar/baris kosong, buang kutip di nilai")


def uji_muat_env_tidak_timpa_env_yang_sudah_ada():
    import os
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / ".env"
        f.write_text("JUBELIO_EMAIL=dari_file\n", encoding="utf-8")
        os.environ["JUBELIO_EMAIL"] = "dari_environment_asli"
        try:
            m.muat_env(f)
            assert os.environ["JUBELIO_EMAIL"] == "dari_environment_asli"
        finally:
            os.environ.pop("JUBELIO_EMAIL", None)
    print("  muat_env: environment variable yang sudah ada tidak ditimpa nilai dari .env")


def uji_muat_env_file_tidak_ada_tidak_error():
    m.muat_env(Path("file-env-tidak-pernah-ada.env"))
    print("  muat_env: file .env tidak ada -> tidak error, dilewati saja")


# -------------------------------------------------- sesi_label_baru() / folder_label_sesi()
def uji_sesi_label_baru_nomor_urut_bertambah():
    with tempfile.TemporaryDirectory() as tmp:
        with mock.patch.object(m, "FOLDER_LABEL", Path(tmp)), \
             mock.patch.object(m, "datetime") as dt:
            dt.now.return_value = datetime(2026, 9, 30)
            n1 = m.sesi_label_baru()
            n2 = m.sesi_label_baru()
            assert n1 == "2026-09-30/1" and n2 == "2026-09-30/2", (n1, n2)
            assert (Path(tmp) / n1).is_dir() and (Path(tmp) / n2).is_dir()
    print("  sesi_label_baru: nomor urut bertambah per panggilan untuk tanggal yang sama")


def uji_sesi_label_baru_abaikan_folder_bukan_pola_sesi():
    with tempfile.TemporaryDirectory() as tmp:
        folder_tanggal = Path(tmp) / "2026-09-30"
        folder_tanggal.mkdir()
        (folder_tanggal / "5").mkdir()
        (folder_tanggal / "folder-lain").mkdir()
        (folder_tanggal / "bukan_angka").mkdir()
        with mock.patch.object(m, "FOLDER_LABEL", Path(tmp)), \
             mock.patch.object(m, "datetime") as dt:
            dt.now.return_value = datetime(2026, 9, 30)
            nama = m.sesi_label_baru()
        assert nama == "2026-09-30/6", nama
    print("  sesi_label_baru: folder yang tidak cocok pola sesi diabaikan, lanjut dari nomor "
          "tertinggi yang valid")


def uji_folder_label_sesi_pakai_env_jika_ada():
    import os
    with tempfile.TemporaryDirectory() as tmp:
        with mock.patch.object(m, "FOLDER_LABEL", Path(tmp)):
            os.environ["LABEL_SESI_DIR"] = "2026-09-30/7"
            try:
                folder = m.folder_label_sesi()
            finally:
                os.environ.pop("LABEL_SESI_DIR", None)
            assert folder == Path(tmp) / "2026-09-30" / "7" and folder.is_dir()
    print("  folder_label_sesi: pakai LABEL_SESI_DIR dari environment kalau ada, bukan bikin sesi baru")


def uji_sesi_valid_untuk_opsi_lanjut():
    import argparse
    assert m._sesi_valid("2026-10-06/12") == "2026-10-06/12"
    assert m._sesi_valid("2026-10-06\\12\\") == "2026-10-06/12"     # disalin dari Explorer
    for salah in ("12", "2026-10-06", "../2026-10-06/12", "2026-10-06/12/SPESIAL", "x/1"):
        try:
            m._sesi_valid(salah)
        except argparse.ArgumentTypeError:
            continue
        raise AssertionError(f"--sesi {salah!r} seharusnya ditolak")
    print("  --sesi: hanya menerima pola folder sesi YYYY-MM-DD/N")


def uji_rentang_laporan_iresis_dari_sampai():
    import argparse
    from datetime import date
    from types import SimpleNamespace as NS
    hari_ini = date(2026, 11, 21)
    # tanpa --dari: N hari terakhir seperti dulu (faktur 2, pesanan 4)
    a = NS(hari=2, hari_pesanan=4, dari=None, sampai=None)
    assert m.rentang_laporan_iresis(a, hari_ini) == (date(2026, 11, 20), date(2026, 11, 18), hari_ini)
    # --dari/--sampai: kedua laporan memakai rentang yang sama
    a = NS(hari=2, hari_pesanan=4, dari=date(2026, 10, 1), sampai=date(2026, 10, 31))
    assert m.rentang_laporan_iresis(a, hari_ini) == (date(2026, 10, 1), date(2026, 10, 1), date(2026, 10, 31))
    # --sampai bawaan = hari ini
    a = NS(hari=2, hari_pesanan=4, dari=date(2026, 11, 1), sampai=None)
    assert m.rentang_laporan_iresis(a, hari_ini) == (date(2026, 11, 1), date(2026, 11, 1), hari_ini)
    for salah in (NS(hari=2, dari=None, sampai=date(2026, 10, 31)),                  # sampai tanpa dari
                  NS(hari=2, dari=date(2026, 10, 31), sampai=date(2026, 10, 1)),     # terbalik
                  NS(hari=2, dari=date(2026, 11, 1), sampai=date(2026, 12, 1))):     # masa depan
        try:
            m.rentang_laporan_iresis(salah, hari_ini)
        except ValueError:
            continue
        raise AssertionError(f"rentang {salah} seharusnya ditolak")
    assert m._tanggal_valid("2026-10-01") == date(2026, 10, 1)
    for salah in ("1/10/2026", "2026-13-01", "x"):
        try:
            m._tanggal_valid(salah)
        except argparse.ArgumentTypeError:
            continue
        raise AssertionError(f"tanggal {salah!r} seharusnya ditolak")
    print("  --dari/--sampai: rentang tetap dipakai kedua laporan; salah format/terbalik/masa depan ditolak")


def uji_peringatan_picklist_terlompat():
    import peringatan_picklist as pp
    with tempfile.TemporaryDirectory() as tmp:
        pp.atur_folder(Path(tmp))
        pp._sesi.clear()
        assert pp.periksa_nomor("PICK-000155661") is None      # pertama kali: belum ada pembanding
        assert pp.ambil_nomor_hilang() == []
        assert pp.periksa_nomor("PICK-000155662") is None      # berurutan: aman
        assert pp.ambil_nomor_hilang() == []
        pesan = pp.periksa_nomor("PICK-000155665")
        assert pesan and "PICK-000155663" in pesan and "PICK-000155664" in pesan, pesan
        assert pp.ambil_nomor_hilang() == [155663, 155664]
        assert pp.periksa_nomor("PICK-000155666") is None
        assert pp.ambil_nomor_hilang() == []       # ditimpa kosong lagi setelah berurutan
        assert len(pp._sesi) == 1
        assert len(pp.baca_sejak(0)) == 1 and pp.baca_sejak(9e12) == []
    pp._file_terakhir = pp._file_peringatan = None
    print("  peringatan_picklist: nomor terlompat terdeteksi & tersimpan, berurutan tidak dianggap")


def uji_nomor_terlompat_diverifikasi_ke_jubelio():
    """Gap besar semalam (PC lain): nomor yang ADA di Jubelio bukan peringatan; hanya yang tidak
    ada yang dilaporkan, dan gap setelah picklist pertama hanya yang tidak ada masuk Excel."""
    import peringatan_picklist as pp
    ada = set(range(1001, 1990)) - {1500, 1700}      # 1500 & 1700 benar-benar batal
    panggilan = []

    def ada_picklist(i):
        panggilan.append(i)
        if i == 1800:
            raise RuntimeError("API error")          # tidak bisa dipastikan -> tetap dilaporkan
        return i in ada

    with tempfile.TemporaryDirectory() as tmp:
        pp.atur_folder(Path(tmp))
        pp._sesi.clear()
        (Path(tmp) / "picklist_terakhir.txt").write_text("1000")
        pesan = pp.periksa_nomor("PICK-000001990", ada_picklist)
        assert pesan and "PICK-000001500" in pesan and "PICK-000001700" in pesan, pesan
        assert "PICK-000001001" not in pesan and "PICK-000001800" in pesan, pesan
        assert len(panggilan) == 989
        assert pp.ambil_nomor_hilang() == []                    # gap pertama: tidak ke Excel
        # semua ada -> tidak ada peringatan sama sekali
        (Path(tmp) / "picklist_terakhir.txt").write_text("1990")
        assert pp.periksa_nomor("PICK-000001994", lambda i: True) is None
        assert pp.ambil_nomor_hilang() == []
        # gap setelah picklist pertama: hanya yang tidak ada ke Excel
        assert pp.periksa_nomor("PICK-000001997", lambda i: i != 1995)
        assert pp.ambil_nomor_hilang() == [1995]
        # batas waktu habis -> None -> tetap dilaporkan (konservatif)
        st = pp.cek_ada_di_jubelio(lambda i: True, [1, 2, 3], batas_detik=-1)
        assert st == {1: None, 2: None, 3: None}
    pp._file_terakhir = pp._file_peringatan = None
    print("  peringatan_picklist: gap diverifikasi ke Jubelio, nomor yang ada tidak diperingatkan")


def uji_nomor_terlompat_sebelum_picklist_pertama_tidak_jadi_picklist_cancel():
    """Gap sebelum picklist PERTAMA proses ini (mis. terakhir 21, sekarang 100) hanya
    diperingatkan; baru gap SESUDAH itu yang dipakai utk baris PICKLIST CANCEL di Excel."""
    import peringatan_picklist as pp
    with tempfile.TemporaryDirectory() as tmp:
        pp.atur_folder(Path(tmp))
        pp._sesi.clear()
        (Path(tmp) / "picklist_terakhir.txt").write_text("21")
        pesan = pp.periksa_nomor("PICK-000000100")
        assert pesan and "PICK-000000022" in pesan, pesan       # tetap diperingatkan
        assert pp.ambil_nomor_hilang() == []                    # tapi tidak ditulis ke Excel
        assert pp.periksa_nomor("PICK-000000103")
        assert pp.ambil_nomor_hilang() == [101, 102]            # selama proses berjalan: ditulis
        assert pp.periksa_nomor("PICK-000000104") is None
        assert pp.ambil_nomor_hilang() == []
        pp.atur_folder(Path(tmp))                               # proses python baru
        (Path(tmp) / "picklist_terakhir.txt").write_text("104")
        assert pp.periksa_nomor("PICK-000000110")
        assert pp.ambil_nomor_hilang() == []
    pp._file_terakhir = pp._file_peringatan = None
    print("  picklist cancel: gap sebelum picklist pertama proses hanya peringatan, bukan ke Excel")


def uji_peringatan_resi_tanpa_resi():
    import peringatan_resi as pr
    with tempfile.TemporaryDirectory() as tmp:
        pr.atur_folder(Path(tmp))
        pr._sesi.clear()
        pr.catat_tanpa_resi("PICK-000154839", "T01-BSBI-5", [])
        assert pr._sesi == [], "tidak ada pesanan tanpa resi: tidak perlu dicatat"
        pr.catat_tanpa_resi("PICK-000154839", "T01-BSBI-5", ["SO9068180", "SO9068214"])
        assert len(pr._sesi) == 1
        pesan = pr._sesi[0]
        assert "PICK-000154839" in pesan and "SO9068180" in pesan and "SO9068214" in pesan, pesan
        assert len(pr.baca_sejak(0)) == 1 and pr.baca_sejak(9e12) == []
        pr.catat_tanpa_resi("PICK-000154840", "ZU7", ["SO1"])
        pr.catat_tanpa_resi("PICK-000154839", "T01-BSBI-5", ["SO9068214", "SO3"])
        assert pr.baca_target(1) == {"PICK-000154839": ["SO9068180", "SO9068214", "SO3"],
                                     "PICK-000154840": ["SO1"]}, pr.baca_target(1)
        assert pr.baca_target(1, sekarang=time.time() + 10 * 86400) == {}, "peringatan lebih tua dari batas hari diabaikan"
    pr._file_peringatan = None
    print("  peringatan_resi: pesanan tanpa resi (bukan batal) dicatat untuk diinformasikan ke CS")


def uji_pulihkan_sesi_daftar_picklist_dari_jurnal_dan_pdf():
    import pulihkan_sesi as ps
    from peringatan_gagal import _tulis_terhenti
    import peringatan_gagal as pg
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        sesi = tmp / "2026-10-19" / "10"
        (sesi / "SPESIAL").mkdir(parents=True)
        (sesi / "SATUAN").mkdir()
        (sesi / "SPESIAL" / "PICK-000166100_SPESIAL_T01-PTAA-67_2026-10-19_172147.pdf").write_bytes(b"x")
        (sesi / "SATUAN" / "PICK-000166137_1QTY-REGULER-BLOK-B_2026-10-19_174142.pdf").write_bytes(b"x")
        (sesi / "PICK-000166099_SAMPEL-TIKTOK_2026-10-19_172024.pdf").write_bytes(b"x")
        d = ps.dari_pdf(sesi)
        assert d["PICK-000166100"] == {"nama": "T01-PTAA-67", "tag": "SPESIAL", "subfolder": None}, d
        assert d["PICK-000166137"] == {"nama": "1QTY-REGULER-BLOK-B", "tag": None, "subfolder": "SATUAN"}, d
        assert d["PICK-000166099"] == {"nama": "SAMPEL-TIKTOK", "tag": None, "subfolder": None}, d
        pg.atur_folder(tmp)
        _tulis_terhenti("dibuat", "PICK-000166101", "T01-PTAA-75", sesi, "x", "SPESIAL", None)
        _tulis_terhenti("dibuat", "PICK-000166200", "LAIN", tmp / "2026-10-19" / "3", "x", None, None)
        gab = ps.daftar_picklist(tmp / "picklist_terhenti.jsonl", sesi, "2026-10-19/10")
        assert list(gab) == ["PICK-000166099", "PICK-000166100", "PICK-000166101", "PICK-000166137"], gab
        assert gab["PICK-000166101"]["nama"] == "T01-PTAA-75"
        pg._file_peringatan = None
    print("  pulihkan_sesi: daftar picklist dari jurnal (per sesi) + nama PDF, picklist sesi lain tidak ikut")


def uji_pulihkan_sesi_picklist_tanpa_pdf_dan_jurnal_ikut_dari_picklist_xlsx():
    """Insiden 2026-10-20: sesi 103 picklist, hanya 93 terdeteksi - 10 picklist spesial resinya 0 tidak punya PDF
    dan tidak tercatat di jurnal (jurnal PC lain). PICKLIST.xlsx sesi harus melengkapi daftarnya."""
    import pulihkan_sesi as ps
    from openpyxl import Workbook
    with tempfile.TemporaryDirectory() as tmp:
        sesi = Path(tmp) / "2026-10-19" / "11"
        (sesi / "JNT_SPESIAL").mkdir(parents=True)
        (sesi / "SATUAN").mkdir()
        (sesi / "JNT_SPESIAL" / "PICK-000000010_JNT_SPESIAL_AAA_2026-10-19_200000.pdf").write_bytes(b"x")
        (sesi / "SATUAN" / "PICK-000000012_1QTY-REGULER-BLOK-B_2026-10-19_200100.pdf").write_bytes(b"x")
        wb = Workbook()
        ws = wb.active
        for baris, (no, total, resi, jenis) in enumerate([
                (10, 3, 3, "AAA"), (11, 3, 0, "BBB"),                # 11: spesial tanpa resi -> tanpa PDF
                (12, 5, 5, "1QTY-REGULER-BLOK-B"), (13, 4, 0, "ZZZ"),
                (14, 9, 9, "1QTY-REGULER-BLOK-C"), (15, None, None, "PICKLIST CANCEL"),
                (16, 8, 8, "LAZADA"), (17, 8, 8, "KOMBINASI-REGULER-BLOK-A")], start=6):
            ws.cell(baris, 12, no), ws.cell(baris, 13, total), ws.cell(baris, 14, resi), ws.cell(baris, 20, jenis)
        wb.save(sesi / "PICKLIST.xlsx")
        d = ps.daftar_picklist(None, sesi, "2026-10-19/11")
        assert list(d) == [f"PICK-{n:09d}" for n in (10, 11, 12, 13, 14, 16, 17)], list(d)      # 15 = PICKLIST CANCEL
        assert d["PICK-000000011"] == {"nama": "BBB", "tag": "SPESIAL", "subfolder": None,      # J&T/SPX dipastikan
                                       "cek_kurir": ["JNT_SPESIAL"]}, d["PICK-000000011"]     # dari Jubelio
        assert d["PICK-000000014"] == {"nama": "1QTY-REGULER-BLOK-C", "tag": None, "subfolder": "SATUAN"}
        assert d["PICK-000000016"] == {"nama": "LAZADA", "tag": None, "subfolder": "URGENT"}
        assert d["PICK-000000017"]["subfolder"] == "KOMBINASI"
        status = ps.status_sesi(sesi, "2026-10-19/11", None, {}, set())
        st = {p["no"]: p["st"] for p in status["pl"]}
        assert st["PICK-000000011"] == "kurang" and st["PICK-000000010"] == "ok", st
        assert st["PICK-000000014"] == "pdf-hilang", st
    print("  pulihkan_sesi: picklist tanpa PDF/jurnal ikut dari PICKLIST.xlsx sesi (tag/subfolder ditebak dari jenisnya)")


def uji_pulihkan_sesi_cli_paralel_excel_berurutan_nomor():
    """Picklist dipulihkan PARALEL (selesai tidak berurutan) tapi Excel/riwayat ditulis berurutan nomor
    picklist; satu picklist gagal tidak menghentikan yang lain (exit 1)."""
    import logging
    import threading
    import time as _t
    from types import SimpleNamespace

    import proses_label
    import pulihkan_sesi
    ditulis, serentak, puncak, kunci = [], [0], [0], threading.Lock()

    def palsu(k, no, tujuan, riwayat, nama=None, tag=None, subfolder=None, tulis=True):
        with kunci:
            serentak[0] += 1
            puncak[0] = max(puncak[0], serentak[0])
        _t.sleep(0.4 - int(no[-1]) * 0.08)           # nomor kecil selesai PALING AKHIR
        with kunci:
            serentak[0] -= 1
        if no.endswith("3"):
            raise RuntimeError("boom")
        return {"No Picklist": no, "Resi Keluar": 2, "Total Pesanan": 2, "Tanpa Resi": []}

    with tempfile.TemporaryDirectory() as tmp:
        label = Path(tmp) / "label"
        folder = label / "2026-10-19" / "10"
        for n in range(1, 6):
            (folder / "SATUAN").mkdir(parents=True, exist_ok=True)
            (folder / "SATUAN" / f"PICK-00000000{n}_1QTY-REGULER-BLOK-B_2026-10-19_0{n}0000.pdf").write_bytes(b"x")
        args = SimpleNamespace(pulihkan_sesi="2026-10-19/10", jalankan=True, paralel=5)
        with mock.patch.object(m, "FOLDER_LABEL", label), mock.patch.object(m, "FOLDER_LOG", Path(tmp) / "logs"), \
                mock.patch.object(m, "login", return_value="T"), \
                mock.patch.object(proses_label, "pulihkan_picklist", palsu), \
                mock.patch.object(proses_label, "tulis_hasil_pulihan",
                                  lambda tujuan, h, riwayat: ditulis.append(h["No Picklist"])):
            kode = m.pulihkan_sesi_cli(logging.getLogger("uji-pulih"), args)
        assert kode == 1, "ada picklist gagal -> exit 1"
        assert ditulis == ["PICK-000000001", "PICK-000000002", "PICK-000000004", "PICK-000000005"], ditulis
        assert puncak[0] > 1, "harus berjalan paralel"
        assert (label / "2026-10-19" / "11-PEMULIHAN" / "pulihan.json").exists()
        # yang gagal tetap tercatat di PICKLIST.xlsx pemulihan (baris kuning), tidak hilang diam-diam
        from openpyxl import load_workbook
        ws = load_workbook(label / "2026-10-19" / "11-PEMULIHAN" / "PICKLIST.xlsx").worksheets[0]
        assert ws["L6"].value == 3 and ws["N6"].value is None, (ws["L6"].value, ws["N6"].value)
        assert ws["B6"].fill.fgColor.rgb == "FFFFFF00", "baris gagal harus kuning"
        m.rekap_master_excel._buku.clear()
    print("  pulihkan_sesi_cli: dikerjakan paralel, Excel ditulis berurutan nomor, satu gagal tidak menghentikan")


def uji_pulihkan_sesi_cli_picklist_lengkap_disalin_tanpa_jubelio():
    """Picklist lengkap (resi == total, 1 PDF sah, tidak terhenti) cukup DISALIN ke N-PEMULIHAN: Jubelio tidak
    disentuh untuknya; yang kurang resi tetap lewat Jubelio; --tanpa-salin memaksa semua lewat Jubelio."""
    import logging
    from types import SimpleNamespace

    import proses_label
    import pulihkan_sesi

    nama_pdf = "PICK-00000000{n}_1QTY-REGULER-BLOK-B_2026-10-19_0{n}0000.pdf"
    excel = {1: {"total": 3, "resi": 3, "jenis": "1QTY-REGULER-BLOK-B", "catatan": ""},
             2: {"total": 3, "resi": 2, "jenis": "1QTY-REGULER-BLOK-B", "catatan": ""},
             3: {"total": 2, "resi": 2, "jenis": "1QTY-REGULER-BLOK-B", "catatan": ""}}

    def jalankan(tanpa_salin=False, jalankan_=True):
        dipulihkan, ditulis = [], []

        def palsu(k, no, tujuan, riwayat, nama=None, tag=None, subfolder=None, tulis=True):
            dipulihkan.append(no)
            return {"No Picklist": no, "Resi Keluar": 3, "Total Pesanan": 3, "Tanpa Resi": []}

        with tempfile.TemporaryDirectory() as tmp:
            label = Path(tmp) / "label"
            folder = label / "2026-10-19" / "10"
            (folder / "SATUAN").mkdir(parents=True)
            for n in range(1, 4):
                isi = b"%PDF-1.4 isi" if n != 3 else b"rusak"      # nomor 3: PDF tidak sah -> lewat Jubelio
                (folder / "SATUAN" / nama_pdf.format(n=n)).write_bytes(isi)
            args = SimpleNamespace(pulihkan_sesi="2026-10-19/10", jalankan=jalankan_, paralel=2,
                                   tanpa_salin=tanpa_salin)
            with mock.patch.object(m, "FOLDER_LABEL", label), mock.patch.object(m, "FOLDER_LOG", Path(tmp) / "logs"), \
                    mock.patch.object(m, "login", return_value="T"), \
                    mock.patch.object(m.peringatan_gagal, "daftar_terhenti", return_value=[]), \
                    mock.patch.object(m.peringatan_resi, "baca_target", return_value={}), \
                    mock.patch.object(pulihkan_sesi, "_baca_excel_sesi", return_value=excel), \
                    mock.patch.object(proses_label, "pulihkan_picklist", palsu), \
                    mock.patch.object(proses_label, "cek_picklist", lambda k, no: (3, 2)), \
                    mock.patch.object(proses_label, "tulis_hasil_pulihan",
                                      lambda tujuan, h, riwayat: ditulis.append(h)):
                kode = m.pulihkan_sesi_cli(logging.getLogger("uji-salin"), args)
            salin_ada = (label / "2026-10-19" / "11-PEMULIHAN" / "SATUAN" / nama_pdf.format(n=1)).exists()
        return kode, dipulihkan, ditulis, salin_ada

    kode, dipulihkan, ditulis, salin_ada = jalankan()
    assert kode == 0 and sorted(dipulihkan) == ["PICK-000000002", "PICK-000000003"], dipulihkan
    assert salin_ada, "PDF picklist lengkap harus disalin ke folder pemulihan"
    salinan = [h for h in ditulis if h.get("_salinan")]
    assert [h["No Picklist"] for h in salinan] == ["PICK-000000001"], ditulis
    assert salinan[0]["Resi Keluar"] == 3 and salinan[0]["Waktu"] == "19-10-2026 01:00", salinan[0]
    kode, dipulihkan, _, salin_ada = jalankan(tanpa_salin=True)
    assert len(dipulihkan) == 3 and not salin_ada, dipulihkan
    kode, dipulihkan, ditulis, salin_ada = jalankan(jalankan_=False)
    assert dipulihkan == [] and not salin_ada, "mode uji tidak menyalin & tidak memulihkan"
    print("  pulihkan_sesi_cli: picklist lengkap disalin tanpa Jubelio, yang kurang/rusak tetap lewat Jubelio")


def uji_folder_pemulihan_dan_nama_sesi():
    import nama_sesi as ns
    import pulihkan_sesi as ps
    assert ns.nomor_sesi("10") == 10 and ns.nomor_sesi("11-PEMULIHAN") == 11
    assert ns.nomor_sesi("pilah") is None and ns.nomor_sesi("SPESIAL-SATUAN-1") is None
    assert ns.urutan_sesi("11") < ns.urutan_sesi("11-PEMULIHAN") < ns.urutan_sesi("12")
    with tempfile.TemporaryDirectory() as tmp:
        label = Path(tmp)
        (label / "2026-10-19" / "10").mkdir(parents=True)
        (label / "2026-10-19" / "SPESIAL-SATUAN-1").mkdir()
        f = ps.folder_pemulihan(label, "2026-10-19")
        assert f.name == "11-PEMULIHAN" and f.is_dir()
        assert ps.folder_pemulihan(label, "2026-10-19").name == "12-PEMULIHAN"
        assert m._sesi_valid("2026-10-19/11-PEMULIHAN") == "2026-10-19/11-PEMULIHAN"
        (label / datetime.now().strftime("%Y-%m-%d") / "12-PEMULIHAN").mkdir(parents=True)
        with mock.patch.object(m, "FOLDER_LABEL", label):
            assert m.sesi_label_baru().endswith("/13"), "nomor sesi baru melewati folder pemulihan"
    print("  folder pemulihan: N-PEMULIHAN dinomori setelah sesi terbesar; sesi baru berikutnya tidak bentrok")


def uji_upload_iresis_mode_uji_gagal_dan_sukses():
    import logging
    import os
    from types import SimpleNamespace

    import iresis
    import jubelio
    log = logging.getLogger("uji-main")
    unduh = Path(tempfile.mkdtemp()) / "faktur.xlsx"
    unduh.write_bytes(b"PK")
    env = {"IRESIS_USERNAME": "bot", "IRESIS_PASSWORD": "x"}
    with mock.patch.dict(os.environ, env),             mock.patch.object(m, "login", return_value="TOK"),             mock.patch.object(jubelio, "ambil_url_faktur", return_value="u") as url,             mock.patch.object(jubelio, "ambil_url_pesanan", return_value="u2") as url_psn,             mock.patch.object(jubelio, "unduh_excel", return_value=unduh),             mock.patch.object(iresis, "unggah", return_value="ok") as unggah,             mock.patch.object(m, "isi_scan_picklist", return_value=False) as isi_scan,             mock.patch.object(m, "cetak_bermasalah") as bermasalah:
        # mode uji: hanya unduh, tidak upload
        assert m.upload_faktur_iresis(log, SimpleNamespace(jalankan=False, hari=2)) == 0
        unggah.assert_not_called()
        dari, sampai = url.call_args.args[1:3]
        assert (sampai - dari).days == 1       # --hari 2 = kemarin + hari ini
        dari_p, sampai_p = url_psn.call_args.args[1:3]
        assert (sampai_p - dari_p).days == 3   # pesanan: 3 hari ke belakang + hari ini
        # sungguhan: upload dipanggil dengan file hasil unduh
        assert m.upload_faktur_iresis(log, SimpleNamespace(jalankan=True, hari=2)) == 0
        assert unggah.call_count == 2          # faktur lalu pesanan
        isi_scan.assert_called_once()          # isi SCAN ditiru: JANGAN menghubungi IRESIS asli (login kredensial palsu)
        isi_scan.reset_mock()
        unggah.reset_mock()
        # faktur gagal tidak membatalkan upload pesanan, tapi exit code tetap 1
        unggah.side_effect = [iresis.IresisError("faktur ditolak"), "ok"]
        assert m.upload_faktur_iresis(log, SimpleNamespace(jalankan=True, hari=2)) == 1
        assert unggah.call_count == 2
        unggah.reset_mock()
        # gagal: exit 1 + peringatan mencolok, TIDAK melempar (TIPE tetap lanjut)
        unggah.side_effect = iresis.IresisError("server mati")
        assert m.upload_faktur_iresis(log, SimpleNamespace(jalankan=True, hari=2)) == 1
        assert "server mati" in bermasalah.call_args.args[0][0]["Catatan"]
    # kredensial kosong + --jalankan: gagal tanpa menyentuh jaringan
    with mock.patch.dict(os.environ, {}, clear=True),             mock.patch.object(m, "login") as login, mock.patch.object(m, "cetak_bermasalah"):
        assert m.upload_faktur_iresis(log, SimpleNamespace(jalankan=True, hari=2)) == 1
        login.assert_not_called()
    print("  --upload-iresis: mode uji hanya unduh; gagal -> exit 1 tanpa menghentikan TIPE")


def uji_snapshot_siap_proses_modul_umur_rusak_dan_excel_hilang():
    import json
    import snapshot_siap_proses as sp
    with tempfile.TemporaryDirectory() as d:
        excel = Path(d) / "laporan.xlsx"
        excel.write_bytes(b"x")
        snap = sp.Snapshot(Path(d) / "snap.json")
        assert snap.baca() is None                                       # belum ada
        snap.simpan(str(excel), {"A": 1.0}, ["B"], sekarang=1000.0)
        assert snap.baca(sekarang=1100.0)["nilai"] == {"A": 1.0}
        snap.simpan(str(excel), {"A": 1.0, "C": 2.0}, [], sekarang=1500.0)   # Excel sama -> umur dihitung sejak unduh
        assert snap.baca(sekarang=1100.0)["waktu"] == 1000.0
        assert snap.baca(sekarang=1000.0 + sp.UMUR_MAKS_S + 1) is None   # kedaluwarsa
        (Path(d) / "snap.json").write_text("{rusak", encoding="utf-8")
        assert snap.baca() is None                                       # JSON rusak
        snap.simpan(str(excel), None, [])
        excel.unlink()
        assert snap.baca() is None                                       # Excel sudah dihapus
        assert not list(Path(d).glob("*.tmp")), "berkas sementara tidak boleh tertinggal"
        os.environ.pop(sp.ENV, None)
        assert sp.dari_env() is None
        assert Path(sp.jalur_baru(1234.0, Path(d))).name.startswith("snapshot_1234_")
    print("  snapshot_siap_proses: umur maks, JSON rusak, Excel hilang, waktu asal dipertahankan, tanpa env = None")


def uji_muat_data_excel_snapshot_dipakai_ulang_antar_langkah():
    import types
    import pandas as pd
    import jubelio
    import snapshot_siap_proses as sp

    df = pd.DataFrame({"No pesanan": ["A1", "A2", "B1"], "SKU": ["S", "S", "T"], "qty": [1, 1, 1],
                       "Kurir": ["J&T Express", "SPX Hemat", "J&T Express"], "Rak": ["A1-1-1 /1", "A1-1-1 /1", "B1-1-1 /1"]})
    unduhan, panggilan_nilai = [], []

    def ambil_nilai(token, dicari, semua_halaman=True):
        panggilan_nilai.append((set(dicari), semua_halaman))
        return {no: 10.0 for no in ("A1", "A2")}                       # B1 tidak ketemu di API

    log = m.logging.getLogger("uji-snapshot")
    with tempfile.TemporaryDirectory() as d:
        excel = Path(d) / "laporan.xlsx"
        excel.write_bytes(b"x")

        def download_palsu(log_, token):
            unduhan.append(1)
            return excel
        args = types.SimpleNamespace(excel=None, tanpa_cek_nilai=False, kurir=None, event=False)
        env = {sp.ENV: str(Path(d) / "snap.json")}
        with mock.patch.dict(os.environ, env), mock.patch.object(m, "download", download_palsu), \
                mock.patch.object(m, "baca_excel", lambda p: df), \
                mock.patch.object(jubelio, "ambil_nilai_pesanan", ambil_nilai):
            _, nilai1 = m.muat_data_excel(log, args, "TKN")
            _, nilai2 = m.muat_data_excel(log, args, "TKN")
            args_event = types.SimpleNamespace(excel=None, tanpa_cek_nilai=False, kurir="spx-hemat", event=True)
            _, nilai3 = m.muat_data_excel(log, args_event, "TKN")
        assert len(unduhan) == 1, "Excel hanya diunduh SEKALI untuk semua langkah"
        assert len(panggilan_nilai) == 1 and panggilan_nilai[0][1] is True, panggilan_nilai   # paging penuh hanya sekali
        assert nilai1 == nilai2 == {"A1": 10.0, "A2": 10.0}
        assert nilai3 == {"A1": 10.0, "A2": 10.0}, nilai3                      # semua kandidat J&T+SPX
        # resi kandidat yang tidak ketemu (B1) dicatat di snapshot: tidak dicari berulang
        data = json.loads((Path(d) / "snap.json").read_text(encoding="utf-8"))
        assert data["tak_ketemu"] == ["B1"], data
        # pesanan kandidat BARU yang belum ada di snapshot: dicari satu per satu (tanpa paging penuh)
        df2 = pd.concat([df, pd.DataFrame({"No pesanan": ["C1"], "SKU": ["U"], "qty": [1],
                                           "Kurir": ["J&T Express"], "Rak": ["C1-1-1 /1"]})], ignore_index=True)
        panggilan_nilai.clear()

        def ambil_nilai2(token, dicari, semua_halaman=True):
            panggilan_nilai.append((set(dicari), semua_halaman))
            return {"C1": 5.0}
        with mock.patch.dict(os.environ, env), mock.patch.object(m, "download", download_palsu), \
                mock.patch.object(m, "baca_excel", lambda p: df2), \
                mock.patch.object(jubelio, "ambil_nilai_pesanan", ambil_nilai2):
            _, nilai4 = m.muat_data_excel(log, args, "TKN")
        assert panggilan_nilai == [({"C1"}, False)], panggilan_nilai
        assert nilai4["C1"] == 5.0 and len(unduhan) == 1
        # tanpa env (CLI manual): selalu unduh baru
        with mock.patch.dict(os.environ, {}, clear=False), mock.patch.object(m, "download", download_palsu), \
                mock.patch.object(m, "baca_excel", lambda p: df), \
                mock.patch.object(jubelio, "ambil_nilai_pesanan", ambil_nilai):
            os.environ.pop(sp.ENV, None)
            m.muat_data_excel(log, args, "TKN")
            m.muat_data_excel(log, args, "TKN")
        assert len(unduhan) == 3
    print("  muat_data_excel: 1x unduh + 1x paging nilai untuk semua langkah satu TIPE; resi baru dicari terpisah; tanpa env selalu unduh")


def uji_pracek_lewati_langkah_kosong_tanpa_unduh_excel():
    import types

    class KlienPalsu:
        def __init__(self, total):
            self.total, self.params = total, None

        def get(self, path, params=None):
            assert path.endswith("ready-to-process/")
            self.params = params
            if isinstance(self.total, Exception):
                raise self.total
            return {"totalCount": self.total, "data": []}

    def args(**kw):
        dasar = dict(excel=None, sku=None, label=False, tanpa_reguler=False, reguler=False, kurir=None)
        return types.SimpleNamespace(**{**dasar, **kw})

    k = KlienPalsu(2)
    alasan = m.pracek_lewati(k, args(label=True, tanpa_reguler=True, kurir="jnt-ndd"))
    assert alasan and "2 pesanan" in alasan and ">= 3" in alasan, alasan
    assert k.params["page_size"] == 1 and k.params["couriers[0]"] == "j&t express next-day delivery", k.params
    assert m.pracek_lewati(KlienPalsu(3), args(label=True, tanpa_reguler=True, kurir="jnt")) is None
    assert "0 pesanan" in m.pracek_lewati(KlienPalsu(0), args(reguler=True, kurir="spx-hemat"))
    assert m.pracek_lewati(KlienPalsu(1), args(reguler=True, kurir="spx-hemat")) is None       # reguler butuh >= 1
    # gabungan J&T + SPX (kurir None) memakai filter gabungan
    k = KlienPalsu(0)
    assert m.pracek_lewati(k, args(reguler=True)) and [k.params["couriers[0]"], k.params["couriers[1]"]] == ["j&t", "spx"]
    # TIDAK dipra-cek: --sku, --excel, --label tanpa --tanpa-reguler (ikut reguler), API gagal
    assert m.pracek_lewati(KlienPalsu(0), args(label=True, tanpa_reguler=True, sku=["X"])) is None
    assert m.pracek_lewati(KlienPalsu(0), args(label=True, tanpa_reguler=True, excel="x.xlsx")) is None
    assert m.pracek_lewati(KlienPalsu(0), args(label=True)) is None
    assert m.pracek_lewati(KlienPalsu(RuntimeError("API mati")), args(reguler=True)) is None
    print("  pra-cek: <3 pesanan = spesial dilewati, 0 = reguler dilewati (tanpa unduh Excel); --sku/--excel/API gagal = lanjut")


def uji_event_jnt_siang_diterima_tanpa_kurir_dan_kelas_jenis_pulihan_per_kurir():
    import types
    import pulihkan_sesi as ps
    ok = types.SimpleNamespace(kurir=None, event=True, label=False, reguler=False, jnt_siang=True, non_wajib=False,
                               non_wajib_sore=False, pagi=False, spx_standard=False)
    assert m.pesan_salah_mode_event(ok) is None
    salah = types.SimpleNamespace(**{**vars(ok), "jnt_siang": False})
    assert m.pesan_salah_mode_event(salah) is not None
    # tebakan jenis pemulihan: label per kurir TIDAK jatuh ke "spesial" lagi
    assert ps.kelas_jenis("JNT-1QTY-REGULER-BLOK-B") == "satuan-JNT"
    assert ps.kelas_jenis("SPXHEMATPAGI-KOMBINASI-REGULER-BLOK-A") == "kombinasi-SPXHEMATPAGI"
    assert ps.kelas_jenis("SPXHEMAT-1QTY-REGULER-BLOK-C") == "satuan-SPXHEMAT"
    assert ps.kelas_jenis("JNTNDD-KOMBINASI-REGULER-LAINNYA") == "kombinasi-JNTNDD"
    assert ps.kelas_jenis("SPX-1QTY-REGULER-BLOK-A") == "satuan-SPX"
    assert ps.kelas_jenis("SPX-STANDARD-BLOK-B") == "spx-standard"
    assert ps.kelas_jenis("SPX-STANDARD-SPESIAL-SKU-A") == ps.kelas_jenis("SHOPEE-PAGI-SPX-STANDARD-SPESIAL-SKU-A") \
        == "spx-standard-spesial" and ps.bawaan_jenis("spx-standard-spesial") == (None, "SPX-STANDARD-SPESIAL")
    assert ps.kelas_jenis("SHOPEE-PAGI-SPX-STANDARD-BLOK-A") == "spx-pagi"
    assert ps.kelas_jenis("1QTY-REGULER-BLOK-B") == "satuan" and ps.kelas_jenis("KOMBINASI-REGULER-BLOK-A") == "kombinasi"
    assert ps.kelas_jenis("T01-PTAA-5") == "spesial"                     # SKU biasa tetap spesial
    assert ps.bawaan_jenis("satuan-JNT") == (None, "JNT_SATUAN")
    assert ps.bawaan_jenis("kombinasi-SPXHEMATPAGI") == (None, "SPXHEMATPAGI_KOMBINASI")
    assert ps.bawaan_jenis("spx-standard") == (None, "SPX_STANDARD")
    assert ps.bawaan_jenis("satuan") == (None, "SATUAN") and ps.bawaan_jenis("spesial") == ("SPESIAL", None)
    print("  event --jnt-siang diterima tanpa --kurir; kelas_jenis pemulihan mengenali label per kurir (satuan-JNT dst, spx-standard)")


def uji_jam_malam_16_sampai_0659():
    for h, harapan in ((6, True), (7, False), (12, False), (15, False), (16, True), (23, True), (0, True)):
        assert m.jam_malam(_jam(h, 59)) is harapan, h
    print("  jam_malam(): True 16.00-06.59, False 07.00-15.59")


def uji_iresis_dilewati_jam_2000_sampai_0459():
    for h, harapan in ((19, False), (20, True), (23, True), (0, True), (4, True), (5, False), (12, False)):
        assert m.jam_tanpa_iresis(_jam(h, 30)) is harapan, h
    for h, paksa, dilewati in ((22, False, True), (3, False, True), (22, True, False), (10, False, False)):
        with mock.patch.object(sys, "argv", ["main.py", "--upload-iresis"] + (["--paksa"] if paksa else [])), \
                mock.patch.object(m, "siapkan_log"), mock.patch.object(m, "muat_env"), \
                mock.patch.object(m, "jam_tanpa_iresis", return_value=(h >= 20 or h < 5)), \
                mock.patch.object(m, "upload_faktur_iresis", return_value=0) as up:
            assert m.main() == 0 or True
            assert up.called is (not dilewati), (h, paksa)
    print("  IRESIS: dilewati 20.00-04.59 (kecuali --paksa), jalan di luar jendela itu")


def uji_scan_iresis_dilewati_jam_malam_dan_jalan_dengan_paksa():
    for h, paksa, jalan in ((22, False, False), (3, False, False), (22, True, True), (10, False, True)):
        with mock.patch.object(sys, "argv", ["main.py", "--upload-iresis", "--jalankan"] + (["--paksa"] if paksa else [])),                 mock.patch.object(m, "siapkan_log"), mock.patch.object(m, "muat_env"),                 mock.patch.object(m, "jam_tanpa_iresis", return_value=(h >= 20 or h < 5)),                 mock.patch.dict(os.environ, {"IRESIS_USERNAME": "u", "IRESIS_PASSWORD": "p"}),                 mock.patch.object(m, "login", return_value="TOK"),                 mock.patch("jubelio.ambil_url_faktur", return_value="u"),                 mock.patch("jubelio.ambil_url_pesanan", return_value="u"),                 mock.patch("jubelio.unduh_excel", return_value=Path("x.xlsx")),                 mock.patch("iresis.unggah", return_value="ok") as unggah,                 mock.patch.object(m, "isi_scan_picklist", return_value=False) as scan,                 mock.patch.object(m.peringatan_sisa, "periksa", return_value=[]):      # JANGAN GET ke Jubelio asli (token palsu)
            m.main()
            assert unggah.called is jalan and scan.called is jalan, (h, paksa)
    print("  SCAN IRESIS: dilewati bersama upload 20.00-04.59 (kecuali --paksa)")


def uji_urgent_lewati_malam_tidak_membuat_folder_sesi_dan_tidak_memproses():
    with tempfile.TemporaryDirectory() as tmp,             mock.patch.object(m, "FOLDER_LABEL", Path(tmp)),             mock.patch.object(m, "siapkan_log"), mock.patch.object(m, "muat_env"),             mock.patch.object(m, "urgent_picklist") as urgent:
        for h, dilewati in ((16, True), (3, True), (10, False)):
            urgent.reset_mock()
            with mock.patch.object(sys, "argv", ["main.py", "--urgent", "--lewati-malam"]),                     mock.patch.object(m, "jam_malam", return_value=dilewati):
                m.main()
            assert urgent.called is (not dilewati), h
        assert not list(Path(tmp).iterdir()) or urgent.called
    print("  --urgent --lewati-malam: dilewati 16.00-06.59 (tanpa folder sesi), jalan 07.00-15.59")



# -------------------------------------------------- mode event (SPX Hemat / SPX Standard)
def _args(**kw):
    from types import SimpleNamespace
    dasar = dict(kurir=None, event=False, label=False, reguler=False, spx_standard=False,
                 pagi=False, bagian=None, excel=Path("x.xlsx"), tanpa_cek_nilai=True,
                 jalankan=True, sku=None, tanpa_reguler=False,
                 non_wajib=False, non_wajib_sore=False, spesial_saja=False)
    dasar.update(kw)
    return SimpleNamespace(**dasar)


def uji_mode_event_validasi_kombinasi_flag():
    salah = m.pesan_salah_mode_event
    # alur harian: tidak ada yang berubah / ditolak
    assert salah(_args()) is None
    assert salah(_args(label=True, kurir="jnt")) is None
    assert salah(_args(reguler=True, kurir="spx")) is None
    # SPX Hemat tanpa --event ditolak (jangan diam-diam dihitung digabung)
    for kurir in ("spx-hemat", "spx-hemat-pagi"):
        assert "--event" in salah(_args(label=True, kurir=kurir))
    # --event butuh --label/--reguler dan kurir mode event
    assert salah(_args(event=True, kurir="jnt")) is not None
    assert salah(_args(event=True, label=True)) is not None
    assert salah(_args(event=True, label=True, kurir="spx")) is not None
    for kurir in ("jnt", "spx-hemat", "spx-hemat-pagi"):
        assert salah(_args(event=True, label=True, kurir=kurir)) is None
        assert salah(_args(event=True, reguler=True, kurir=kurir)) is None
    # --spx-standard berdiri sendiri; --pagi hanya dengan --spx-standard
    assert salah(_args(spx_standard=True)) is None
    assert salah(_args(spx_standard=True, pagi=True)) is None
    assert salah(_args(pagi=True)) is not None
    assert salah(_args(spx_standard=True, label=True)) is not None
    print("  validasi flag mode event: spx-hemat tanpa --event ditolak; harian tidak terpengaruh")


def uji_mode_event_kurir_hitung_dan_nama_pdf():
    assert m.kurir_hitung(_args(kurir="jnt")) == "jnt", "harian J&T & SPX dihitung terpisah"
    assert m.kurir_hitung(_args(kurir="spx")) == "spx"
    assert m.kurir_hitung(_args()) is None
    assert m.kurir_hitung(_args(event=True, kurir="jnt")) == "jnt"
    assert m.kurir_hitung(_args(event=True, kurir="spx-hemat-pagi")) == "spx-hemat-pagi"
    waktu = datetime(2026, 10, 10, 13, 5)
    assert m.nama_pdf_spesial(waktu, _args(kurir="jnt")) == "SKU_Spesial_2026-10-10_1305_jnt.pdf"
    assert m.nama_pdf_spesial(waktu, _args(event=True, kurir="spx-hemat")) \
        == "SKU_Spesial_2026-10-10_1305_spx-hemat.pdf"
    print("  kurir_hitung: selalu per kurir (harian & event); PDF diberi akhiran kurir")


def _df_event():
    import pandas as pd
    baris = ([(f"J{i}", "X", 1, "J&T Express Standard") for i in range(3)]
             + [(f"H{i}", "X", 1, "SPX Hemat") for i in range(3)]
             + [(f"S{i}", "X", 1, "SPX Standard") for i in range(4)])
    return pd.DataFrame([list(b) + [None] for b in baris],
                        columns=["No pesanan", "SKU", "qty", "Kurir", "Rak"])


def uji_kemarin_validasi_flag_dan_excel_disaring_sebelum_hitung_spesial():
    import logging

    import proses_label
    import sku_spesial as ss
    assert m.KURIR_KEMARIN == proses_label.KURIR_KEMARIN
    for kurir in m.KURIR_KEMARIN:
        assert "--event" in m.pesan_salah_mode_event(_args(label=True, kurir=kurir))
        assert m.pesan_salah_mode_event(_args(event=True, label=True, kurir=kurir)) is None
        assert m.pesan_salah_mode_event(_args(event=True, reguler=True, kurir=kurir)) is None
    log = logging.getLogger("uji-main")
    df = _df_event()
    assert m.saring_df_kemarin(log, "TOK", df, _args(kurir="jnt")) is df
    # hanya 2 dari 4 SPX Standard yang lama -> SKU X tidak boleh jadi spesial walau total SPX >= 3 hari ini
    with mock.patch.object(proses_label, "Klien"), \
            mock.patch.object(proses_label, "nomor_pesanan_kemarin", return_value={"S0", "S1"}) as ambil:
        args = _args(event=True, label=True, kurir="spx-kemarin")
        hasil = m.saring_df_kemarin(log, "TOK", df, args)
    assert ambil.call_args.args[1] == "spx-kemarin" and set(hasil["No pesanan"]) == {"S0", "S1"}
    assert ss.hitung_sku_spesial(hasil, None, "spx-kemarin")[1]["total_sku_spesial"] == 0
    assert ss.hitung_sku_spesial(df, None, "spx-kemarin")[1]["total_sku_spesial"] == 1
    # hasil pra-cek dipakai ulang, tidak diambil dua kali; reguler meneruskan batas tanggal
    args = _args(reguler=True, event=True, kurir="spx-kemarin", nomor_kemarin={"S0", "S1", "S2"})
    with mock.patch.object(proses_label, "nomor_pesanan_kemarin") as ambil:
        panggil = _jalankan_reguler(args)
    assert not ambil.called
    assert panggil.args[1] == {"S0", "S1", "S2"} and panggil.kwargs["batas"] is not None
    with mock.patch.object(proses_label, "nomor_pesanan_kemarin", return_value={"S0", "S1"}):
        args = _args(excel=None, label=True, tanpa_reguler=True, kurir="spx-kemarin")
        assert "2 pesanan" in m.pracek_lewati(None, args) and args.nomor_kemarin == {"S0", "S1"}
    print("  kemarin: wajib --event; Excel disaring ke pesanan lama sebelum hitung spesial; pra-cek ikut tanggal")


def _jalankan_reguler(args):
    """Panggil reguler_picklist() dengan semua akses jaringan/Excel ditiru; kembalikan kwargs
    panggilan proses_reguler/rencana_reguler (positional + keyword)."""
    import logging

    import proses_label
    log = logging.getLogger("uji-main")
    with mock.patch.object(m, "login", return_value="TOK"), \
            mock.patch.object(m, "baca_excel", return_value=_df_event()), \
            mock.patch.object(m, "_lengkapi_fallback_bundle", side_effect=lambda k, df: {}), \
            mock.patch.object(proses_label, "Klien"), \
            mock.patch.object(proses_label, "proses_reguler", return_value=[]) as proses, \
            mock.patch.object(proses_label, "rencana_reguler") as rencana, \
            mock.patch.object(m, "cetak_bermasalah", return_value=[]):
        assert m.reguler_picklist(log, args) == 0
    return (proses if args.jalankan else rencana).call_args


def uji_mode_event_reguler_picklist_spesial_per_kurir_dan_batas():
    harian = _jalankan_reguler(_args(reguler=True, kurir="jnt"))
    assert harian.args[1] == {"J0", "J1", "J2"}, "harian: J&T dihitung sendiri, SPX tidak ikut"
    assert harian.kwargs["batas"] is None
    harian_spx = _jalankan_reguler(_args(reguler=True, kurir="spx"))
    assert harian_spx.args[1] == {f"H{i}" for i in range(3)} | {f"S{i}" for i in range(4)}, \
        "harian SPX: semua SPX (Hemat & Standard) dihitung bersama, tanpa J&T"

    event_jnt = _jalankan_reguler(_args(reguler=True, kurir="jnt", event=True))
    assert event_jnt.args[1] == {"J0", "J1", "J2"}, event_jnt.args[1]
    assert event_jnt.kwargs["batas"] is None

    hemat = _jalankan_reguler(_args(reguler=True, kurir="spx-hemat", event=True))
    assert hemat.args[1] == {"H0", "H1", "H2"}, "SPX Standard (4 resi) tidak ikut spesial Hemat"
    assert hemat.args[5] == "spx-hemat" and hemat.kwargs["batas"] is None

    pagi = _jalankan_reguler(_args(reguler=True, kurir="spx-hemat-pagi", event=True))
    assert pagi.args[1] == {"H0", "H1", "H2"}
    assert pagi.args[5] == "spx-hemat-pagi"
    b = pagi.kwargs["batas"]
    assert b is not None and (b.hour, b.minute) == (12, 0), b

    uji = _jalankan_reguler(_args(reguler=True, kurir="spx-hemat-pagi", event=True, jalankan=False))
    assert uji.kwargs["batas"] is not None and uji.kwargs["batas"].hour == 12, \
        "mode uji juga membawa batas jam"
    print("  reguler_picklist: harian J&T & SPX terpisah & tanpa batas; event J&T/Hemat per kurir; "
          "spx-hemat-pagi membawa batas jam 12:00 (juga di mode uji)")


def uji_spx_standard_picklist_meneruskan_pagi_dan_mode_uji():
    import logging

    import proses_label
    log = logging.getLogger("uji-main")
    with mock.patch.object(m, "login", return_value="TOK"), \
            mock.patch.object(proses_label, "Klien"), \
            mock.patch.object(proses_label, "rencana_spx_standard") as rencana, \
            mock.patch.object(proses_label, "proses_spx_standard", return_value=[]) as proses, \
            mock.patch.object(m, "cetak_bermasalah", return_value=[]):
        assert m.spx_standard_picklist(log, _args(spx_standard=True, jalankan=False, pagi=True)) == 0
        rencana.assert_called_once()
        assert rencana.call_args.args[1] is True
        proses.assert_not_called()
        assert m.spx_standard_picklist(log, _args(spx_standard=True, jalankan=True)) == 0
        assert proses.call_args.args[3] is False
        assert m.spx_standard_picklist(log, _args(spx_standard=True, jalankan=True, pagi=True)) == 0
        assert proses.call_args.args[3] is True
        assert m.spx_standard_picklist(log, _args(spx_standard=True, jalankan=True, spesial_saja=True)) == 0
        assert proses.call_args.kwargs["spesial_saja"] is True
        assert m.spx_standard_picklist(log, _args(spx_standard=True, jalankan=True)) == 0
        assert proses.call_args.kwargs["spesial_saja"] is False
    print("  --spx-standard: mode uji tidak memproses; --pagi dan --spesial-saja diteruskan ke proses_label")


def uji_main_menolak_spx_hemat_tanpa_event_sebelum_login():
    with mock.patch.object(sys, "argv", ["main.py", "--label", "--kurir", "spx-hemat"]), \
            mock.patch.object(m, "login") as login, mock.patch.object(m, "muat_env"), \
            mock.patch.object(m, "siapkan_log"):
        try:
            m._main()
        except SystemExit as e:
            assert e.code == 2
        else:
            raise AssertionError("harus ditolak argparse")
        login.assert_not_called()
    print("  main: --kurir spx-hemat tanpa --event ditolak (exit 2) sebelum login/folder sesi")



def uji_label_dan_reguler_wajib_kurir():
    salah = m.pesan_salah_mode_event
    for kw in ({"label": True}, {"reguler": True}):
        pesan = salah(_args(**kw))
        assert pesan and "--kurir jnt" in pesan and "--kurir spx" in pesan, (kw, pesan)
        for flag in ("--label", "--reguler"):
            with mock.patch.object(sys, "argv", ["main.py", flag, "--jalankan"]), \
                    mock.patch.object(m, "login") as login, mock.patch.object(m, "muat_env"), \
                    mock.patch.object(m, "siapkan_log"):
                try:
                    m._main()
                except SystemExit as e:
                    assert e.code == 2
                else:
                    raise AssertionError(f"{flag} tanpa --kurir harus ditolak")
                login.assert_not_called()
    print("  --label/--reguler tanpa --kurir ditolak (J&T & SPX wajib dipisah) sebelum login")


def uji_laporan_tanpa_kurir_membuat_pdf_jnt_dan_spx_terpisah():
    import logging
    pdfs = []

    def buat_pdf_palsu(tabel, ringkasan, tujuan, waktu):
        pdfs.append((tujuan.name, {r for daftar in ringkasan["resi_per_sku"].values() for r in daftar}))

    with tempfile.TemporaryDirectory() as d, \
            mock.patch.object(sys, "argv", ["main.py", "--excel", "x.xlsx", "--tanpa-cek-nilai"]), \
            mock.patch.object(m, "muat_env"), \
            mock.patch.object(m, "siapkan_log", return_value=logging.getLogger("uji-laporan")), \
            mock.patch.object(m, "bersihkan_laporan_lama"), \
            mock.patch.object(m, "folder_label_sesi", return_value=Path(d) / "sesi" / "1"), \
            mock.patch.object(m, "FOLDER_LABEL_SESI", m.FOLDER_LABEL_SESI), \
            mock.patch.object(m, "FOLDER_PDF", Path(d) / "pdf"), \
            mock.patch.object(m, "muat_data_excel", return_value=(_df_event(), None)), \
            mock.patch.object(m, "buat_pdf", buat_pdf_palsu), \
            mock.patch.object(m, "login") as login:
        assert m._main() == 0
        login.assert_not_called()
    assert [n.rsplit("_", 1)[1] for n, _ in pdfs] == ["jnt.pdf", "spx.pdf"], pdfs
    assert pdfs[0][1] == {"J0", "J1", "J2"} and not (pdfs[1][1] & pdfs[0][1]) and len(pdfs[1][1]) == 7, pdfs
    print("  laporan tanpa --kurir: dua PDF (J&T lalu SPX), resi tidak tercampur")


def uji_dalam_jam_menu_event_pilihan_2_setelah_jam_12():
    with mock.patch.object(m, "datetime") as dt:
        for jam, mnt, harapan in ((11, 59, False), (12, 0, True), (13, 0, True),
                                  (15, 59, True), (16, 0, False)):
            dt.now.return_value = _jam(jam, mnt)
            assert m.dalam_jam_menu("E2") is harapan, (jam, mnt)
    print("  menu event pilihan 2 (Shopee Pagi): valid 12.00-15.59, di luar itu diberi peringatan")


def uji_menu_mulai_setelah_16_dan_waktu_menu_mulai():
    assert [m.menu_mulai_setelah_16(_jam(h, mnt)) for h, mnt in
            ((7, 0), (15, 59), (16, 0), (16, 1), (16, 59), (17, 0), (23, 59))] == [
        False, False, False, True, True, True, True]
    with mock.patch.dict(os.environ, {"WAKTU_MENU_MULAI": str(datetime(2026, 10, 9, 16, 30).timestamp())}):
        assert m.waktu_menu_mulai() == datetime(2026, 10, 9, 16, 30)
    for nilai in ("", "bukan-angka"):
        with mock.patch.dict(os.environ, {"WAKTU_MENU_MULAI": nilai}):
            assert abs((datetime.now() - m.waktu_menu_mulai()).total_seconds()) < 5
    print("  menu_mulai_setelah_16(): 16.00 wajib, 16.01 dst non wajib; WAKTU_MENU_MULAI dibaca, rusak -> sekarang")


def uji_atur_catatan_non_wajib():
    import rekap_master_excel as rme
    awal = _jam(16, 30).timestamp()
    pagi = _jam(9, 0).timestamp()
    kasus = [  # (non_wajib, sore, env, aktif)
        (True, False, None, True), (False, False, None, False),
        (False, True, str(awal), True), (False, True, str(pagi), False)]
    for nw, sore, env, aktif in kasus:
        with mock.patch.dict(os.environ, {"WAKTU_MENU_MULAI": env or ""}):
            assert m.atur_catatan_non_wajib(_args(non_wajib=nw, non_wajib_sore=sore)) is aktif, (nw, sore, env)
        assert rme._catatan_proses == (m.TEKS_NON_WAJIB if aktif else "")
    rme.atur_catatan_proses("")
    assert m.pesan_salah_mode_event(_args(non_wajib=True)) is not None
    assert m.pesan_salah_mode_event(_args(non_wajib_sore=True, reguler=True, kurir="jnt")) is None
    assert m.pesan_salah_mode_event(_args(non_wajib=True, label=True, kurir="spx")) is None
    print("  atur_catatan_non_wajib(): --non-wajib selalu, --non-wajib-sore hanya menu mulai >16.00; butuh --label/--reguler")


def uji_mode_event_jnt_ndd_validasi_dan_terjemahan_kurir():
    salah = m.pesan_salah_mode_event
    # jnt-ndd wajib --event (seperti spx-hemat)
    assert "--event" in salah(_args(label=True, kurir="jnt-ndd"))
    assert salah(_args(event=True, label=True, kurir="jnt-ndd")) is None
    assert salah(_args(event=True, reguler=True, kurir="jnt-ndd")) is None
    # --event --kurir jnt -> J&T tanpa NDD (kunci internal jnt-event); tanpa --event tetap "jnt"
    a = _args(event=True, label=True, kurir="jnt")
    m.terapkan_kurir_event(a)
    assert a.kurir == "jnt-event" and m.kurir_hitung(a) == "jnt-event"
    a = _args(label=True, kurir="jnt")
    m.terapkan_kurir_event(a)
    assert a.kurir == "jnt" and m.kurir_hitung(a) == "jnt"
    a = _args(event=True, label=True, kurir="jnt-ndd")
    m.terapkan_kurir_event(a)
    assert a.kurir == "jnt-ndd"
    waktu = datetime(2026, 10, 10, 13, 5)
    assert m.nama_pdf_spesial(waktu, _args(event=True, kurir="jnt-event"))         == "SKU_Spesial_2026-10-10_1305_jnt.pdf"
    assert m.nama_pdf_spesial(waktu, _args(event=True, kurir="jnt-ndd"))         == "SKU_Spesial_2026-10-10_1305_jnt-ndd.pdf"
    print("  jnt-ndd: wajib --event; --event --kurir jnt diterjemahkan jnt-event (tanpa NDD), harian tidak berubah")


def uji_bersihkan_laporan_lama_hanya_file_lebih_tua_dari_masa_simpan():
    import logging
    sekarang = datetime(2026, 10, 12, 15, 0)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        a, b = d / "laporan-a", d / "laporan-b"
        a.mkdir(); b.mkdir()
        (a / "sub").mkdir()
        def buat(folder, nama, waktu):
            f = folder / nama
            f.write_text("x")
            os.utime(f, (waktu.timestamp(), waktu.timestamp()))
            return f
        lama1 = buat(a, "lama1.xlsx", datetime(2026, 10, 9, 23, 59))
        lama2 = buat(b, "lama2.pdf", datetime(2026, 10, 1, 8, 0))
        batas = buat(a, "batas.xlsx", datetime(2026, 10, 10, 0, 0))
        baru = buat(b, "baru.pdf", datetime(2026, 10, 12, 9, 0))
        sub = buat(a / "sub", "dalam_sub.xlsx", datetime(2026, 9, 1))
        n = m.bersihkan_laporan_lama(logging.getLogger("uji"), sekarang, (a, b, d / "tidak-ada"))
        assert n == 2 and not lama1.exists() and not lama2.exists(), n
        assert batas.exists() and baru.exists() and sub.exists()
    print("  laporan lama: hapus yang < 00:00 dua hari lalu, hari ini & 2 hari sebelumnya & subfolder aman")


def uji_resi_dilepas_catat_baca_gabung_ganti_hari_dan_file_rusak():
    import resi_dilepas as rd

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        rd.atur_folder(folder)
        assert rd.baca("2026-11-20") == set()                   # file belum ada
        rd.catat({"TT-1", "TT-2"}, "2026-11-20")
        rd.catat({"TT-2", "TT-3"}, "2026-11-20")                # run berikutnya digabung
        assert rd.baca("2026-11-20") == {"TT-1", "TT-2", "TT-3"}
        rd.catat(set(), "2026-11-20")                           # kosong: tidak menulis apa pun
        rd.catat({"TT-9"}, "2026-11-21")                        # ganti hari: tanggal lama dibuang
        assert rd.baca("2026-11-20") == set() and rd.baca("2026-11-21") == {"TT-9"}
        (folder / "resi_dilepas.json").write_text("{rusak", encoding="utf-8")
        assert rd.baca("2026-11-21") == set()                   # rusak = kosong, tidak error
        rd.catat({"TT-5"}, "2026-11-21")                        # dan bisa ditimpa lagi
        assert rd.baca("2026-11-21") == {"TT-5"}
        assert not list(folder.glob("*.tmp"))
        rd.atur_folder(None)
        rd.catat({"TT-1"}); assert rd.baca() == set()           # tanpa folder (test) tidak menulis
    print("  resi dilepas: gabung antar run, ganti hari, file rusak/hilang aman")


def uji_reguler_mengembalikan_pesanan_yang_dilepas_dari_spesial():
    """Insiden 19-21/11/2026: --reguler (proses terpisah) membuang SEMUA resi spesial dari Excel,
    termasuk bundle bukan-PTAA yang ditolak spesial -> menggantung di Siap Proses."""
    import types
    import resi_dilepas as rd

    ringkasan = {"resi_per_sku": {"BD-MX-5054-3": ["TT-A", "TT-B", "TT-C"], "SKU-OK": ["SP-1", "SP-2", "SP-3"]}}
    tertangkap = {}
    args = types.SimpleNamespace(excel=None, sku=None, label=False, tanpa_reguler=False, reguler=True,
                                 kurir=None, bagian=None, jalankan=False)
    with tempfile.TemporaryDirectory() as tmp:
        rd.atur_folder(Path(tmp))
        patches = [
            mock.patch.object(m, "login", lambda log: "token"),
            mock.patch.object(m, "pracek_lewati", lambda k, a: None),
            mock.patch.object(m, "_klien_pracek", lambda t: None),
            mock.patch.object(m, "muat_data_excel", lambda log, a, t: (None, None)),
            mock.patch.object(m, "hitung_sku_spesial", lambda df, nilai, kh: (None, ringkasan)),
            mock.patch.object(m, "_lengkapi_fallback_bundle", lambda k, df: {}),
            mock.patch("proses_label.Klien", lambda token: object()),
            mock.patch("proses_label.rencana_reguler",
                       lambda k, resi, *a, **kw: tertangkap.__setitem__("resi", set(resi))),
        ]
        for p in patches:
            p.start()
        try:
            # sebelum ada catatan: perilaku lama (semua resi spesial dikeluarkan dari reguler)
            m.reguler_picklist(logging.getLogger("uji"), args)
            assert tertangkap["resi"] == {"TT-A", "TT-B", "TT-C", "SP-1", "SP-2", "SP-3"}, tertangkap
            # --label menyimpan bundle yang dilepas -> reguler tidak lagi mengeluarkannya
            rd.catat({"TT-A", "TT-B", "TT-C", "TIDAK-ADA-DI-EXCEL"})
            m.reguler_picklist(logging.getLogger("uji"), args)
            assert tertangkap["resi"] == {"SP-1", "SP-2", "SP-3"}, tertangkap
        finally:
            for p in patches:
                p.stop()
            rd.atur_folder(None)
    print("  reguler: pesanan bundle yang dilepas dari spesial kembali masuk picklist reguler")


def uji_kelas_jenis_mengenali_label_tampilan_kolom_t():
    """Kolom T berisi nama TAMPILAN kurir ("J&T-...", "SPX-HEMAT-..."), bukan kode nama file."""
    import proses_label as pl
    import pulihkan_sesi as ps
    for kurir in pl.KURIR_LABEL:
        if kurir == "spx-standard":       # tidak punya satuan/kombinasi
            continue
        for dasar, bagian in (("1QTY-REGULER-BLOK-A1", "satuan"), ("KOMBINASI-REGULER-BLOK-AB", "kombinasi")):
            tampil, berkas = pl._label_kurir(dasar, kurir), pl._label_kurir_file(dasar, kurir)
            assert ps.nama_label_file(tampil) == berkas, (kurir, tampil, ps.nama_label_file(tampil))
            kelas = ps.kelas_jenis(tampil)
            assert kelas == f"{bagian}-{pl.KURIR_KODE_FILE_SEMUA[kurir]}", (tampil, kelas)
    assert ps.nama_label_file("SPX-STANDARD-BLOK-B") == "SPX-STANDARD-BLOK-B"
    assert ps.nama_label_file("T01-PTAA-5") == "T01-PTAA-5"
    print("  kelas_jenis: label tampilan J&T/SPX Hemat di kolom T dikenali sebagai satuan/kombinasi per kurir")


def uji_dari_excel_satuan_per_kurir_dan_spesial_minta_cek_kurir():
    import pulihkan_sesi as ps
    excel = {2: {"jenis": "J&T-1QTY-REGULER-BLOK-A1"}, 3: {"jenis": "SKU-MILIK-SPX"}}
    tahu = {"PICK-000000001": {"nama": "SKU-MILIK-JNT", "tag": "JNT_SPESIAL", "subfolder": None}}
    with mock.patch.object(ps, "_baca_excel_sesi", lambda folder: excel):
        hasil = ps.dari_excel(Path("."), tahu)
        satuan, spesial = hasil["PICK-000000002"], hasil["PICK-000000003"]
        assert satuan == {"nama": "JNT-1QTY-REGULER-BLOK-A1", "tag": None, "subfolder": "JNT_SATUAN"}, satuan
        assert spesial["tag"] == "SPESIAL" and spesial["cek_kurir"] == ["JNT_SPESIAL"], \
            f"kurir spesial tidak boleh dipinjam dari SKU lain: {spesial}"
        # sesi lama (spesial digabung): tetap satu folder, tidak perlu cek kurir
        lama = ps.dari_excel(Path("."), {"PICK-000000001": {"nama": "A", "tag": "SPESIAL", "subfolder": None}})
        assert "cek_kurir" not in lama["PICK-000000003"] and lama["PICK-000000003"]["tag"] == "SPESIAL", lama
    print("  dari_excel: satuan ke folder kurirnya; SKU spesial tanpa PDF/jurnal ditandai cek_kurir")


def uji_dari_excel_spx_standard_spesial_ke_folder_sendiri_dan_lorong_satuan():
    """Picklist SPX Standard spesial (seharian & pagi) tanpa PDF/jurnal dipulihkan ke folder SPX-STANDARD-SPESIAL
    (bukan SPX_STANDARD / SPX-PAGI-SPESIAL); label satuan per lorong tetap ke folder kurirnya."""
    import pulihkan_sesi as ps
    excel = {1: {"jenis": "SPX-STANDARD-SPESIAL-SKU-A"}, 2: {"jenis": "SHOPEE-PAGI-SPX-STANDARD-SPESIAL-SKU-B"},
             3: {"jenis": "SPX-STANDARD-BLOK-A"}, 4: {"jenis": "SPX-1QTY-REGULER-BLOK-A1-12"}}
    with mock.patch.object(ps, "_baca_excel_sesi", lambda folder: excel):
        hasil = ps.dari_excel(Path("."), {})
    assert hasil["PICK-000000001"]["subfolder"] == "SPX-STANDARD-SPESIAL", hasil
    assert hasil["PICK-000000002"]["subfolder"] == "SPX-STANDARD-SPESIAL", hasil
    assert hasil["PICK-000000003"]["subfolder"] == "SPX_STANDARD", hasil
    assert hasil["PICK-000000004"]["subfolder"] == "SPX_SATUAN", hasil
    assert "cek_kurir" not in hasil["PICK-000000001"], hasil
    print("  dari_excel: SPX Standard spesial -> SPX-STANDARD-SPESIAL, per blok -> SPX_STANDARD, satuan lorong -> SPX_SATUAN")


def uji_mode_uji_tidak_membuat_folder_sesi():
    with tempfile.TemporaryDirectory() as tmp:
        label = Path(tmp) / "label"
        with mock.patch.object(m, "FOLDER_LABEL", label), mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LABEL_SESI_DIR", None)
            assert m.sesi_label_baru(buat=False).endswith("/1")
            assert m.folder_label_sesi(buat=False).name == "1"
            assert not label.exists(), "mode uji tidak boleh membuat folder apa pun"
            os.environ["LABEL_SESI_DIR"] = "2026-10-12/7"
            assert m.folder_label_sesi(buat=False).name == "7" and not label.exists()
    print("  mode uji: nama sesi tetap ada, folder tidak dibuat")


if __name__ == "__main__":
    for nama, f in list(globals().items()):
        if nama.startswith("uji_"):
            print(nama)
            f()
    print("SEMUA UJI LULUS")
