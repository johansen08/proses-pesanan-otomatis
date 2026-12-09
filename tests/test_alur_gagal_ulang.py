"""Skenario ujung ke ujung: picklist GAGAL di picking / resi / unduh PDF -> baris Excel kuning -> diulang
(`lanjutkan`) -> baris YANG SAMA diperbarui (bukan ditambah), warna benar, metrik & log tercatat.

100% tiruan: Jubelio palsu (JubelioPalsu dari test_proses_label), folder sementara, tanpa jaringan sungguhan -
jadi tidak ada data Jubelio/IRESIS yang tersentuh. Jalankan:  .venv\\Scripts\\python tests\\test_alur_gagal_ulang.py
"""
import logging
import sys
import tempfile
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import metrik  # noqa: E402
import operator_aktif  # noqa: E402
import proses_label as pl  # noqa: E402
from test_proses_label import SKU, JubelioPalsu, _html_label  # noqa: E402

KUNING = "FFFFFF00"
RESI = sorted({"TT-A", "TT-B", "TT-C", "SP-D", "SP-KREATOR", "TT-SUDAH-DIPAKAI"})
NO_PICKLIST = "PICK-000154839"
operator_aktif.FILE = Path(tempfile.gettempdir()) / "tidak-ada-operator.json"       # operator bawaan


class JubelioRequestCancel(JubelioPalsu):
    """Pesanan di `tanpa_resi_ids` tidak kunjung dapat resi (request cancel yang belum diproses)."""
    tanpa_resi_ids: set = set()

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        # nomor pesanan asli selalu memuat angka (SP-1A, TP-22, ...); POLA_NO_PESANAN di rekap_master_excel memakainya
        # untuk membedakan daftar pesanan dari catatan tim -> nama tiruan "TT-A" diberi angka (jadi "TT-A1")
        for o in self.orders:
            o["salesorder_no"] += "1"
        self.resi = [n + "1" for n in RESI]

    def post(self, url, json=None, headers=None, timeout=None, cookies=None):
        r = super().post(url, json=json, headers=headers, timeout=timeout, cookies=cookies)
        if urlsplit(url).path.endswith("shipments/orders/"):
            nomor = {o["salesorder_id"]: o["salesorder_no"] for o in self.orders}
            for baris in r._data:
                # di Jubelio asli nomor pesanan di semua endpoint SAMA (tiruan dasar memakai "SO<id>" di endpoint resi)
                baris["salesorder_no"] = nomor.get(baris["salesorder_id"], baris["salesorder_no"])
                if baris["salesorder_id"] in self.tanpa_resi_ids:
                    baris["tracking_no"] = ""
        return r


class Lingkungan:
    """Sesi sementara + metrik & log diarahkan ke folder sementara (dan dikembalikan saat keluar)."""

    def __enter__(self):
        self._tmp = tempfile.TemporaryDirectory()
        d = Path(self._tmp.name)
        self.sesi, self.riwayat, self.logs = d / "label", d / "riwayat.xlsx", d / "logs"
        self.sesi.mkdir()
        metrik.atur_folder(self.logs)
        self.pesan_log: list[str] = []
        outer = self

        class Tangkap(logging.Handler):
            def emit(self, rec):
                outer.pesan_log.append(f"{rec.levelname} {rec.getMessage()}")
        self._h = Tangkap(level=logging.INFO)
        pl.log.addHandler(self._h)
        self._level = pl.log.level
        pl.log.setLevel(logging.INFO)
        pl.rekap_master_excel._buku.clear()
        self._tunggu = pl.TUNGGU_RESI_S
        pl.TUNGGU_RESI_S = 0
        return self

    def __exit__(self, *a):
        pl.TUNGGU_RESI_S = self._tunggu
        pl.log.removeHandler(self._h)
        pl.log.setLevel(self._level)
        pl.tutup_riwayat()
        pl.rekap_master_excel._buku.clear()
        metrik.atur_folder(None)
        self._tmp.cleanup()

    def excel(self):
        from openpyxl import load_workbook
        ws = load_workbook(self.sesi / "PICKLIST.xlsx").worksheets[0]
        return ws, [ws.cell(r, 12).value for r in range(6, ws.max_row + 1) if ws.cell(r, 12).value is not None]

    def riwayat_baris(self):
        from openpyxl import load_workbook
        pl.tutup_riwayat()
        return list(load_workbook(self.riwayat).active.values)[1:]

    def metrik(self, jenis, nama=None):
        return [k for k in metrik.baca(jenis=jenis) if nama is None or k["nama"] == nama]


def _kuning_penuh(ws, r):
    return all(ws.cell(r, c).fill.fill_type == "solid" and ws.cell(r, c).fill.fgColor.rgb == KUNING
               for c in range(2, 22))


def _tanpa_kuning(ws, r):
    return not any(ws.cell(r, c).fill.fill_type == "solid" and ws.cell(r, c).fill.fgColor.rgb == KUNING
                   for c in range(1, 28))


def _gagal_sekali(nama_fungsi: str, pesan: str):
    """Patch `pl.<nama_fungsi>`: panggilan pertama melempar ProsesError, berikutnya memakai yang asli."""
    asli, n = getattr(pl, nama_fungsi), []

    def pembungkus(*a, **kw):
        n.append(1)
        if len(n) == 1:
            raise pl.ProsesError(pesan)
        return asli(*a, **kw)
    return mock.patch.object(pl, nama_fungsi, pembungkus)


def _proses_pertama(e: Lingkungan, j: JubelioPalsu) -> dict:
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    hasil = pl.proses(k, {SKU: getattr(j, "resi", RESI)}, e.sesi, e.riwayat, {SKU: "A1-2-2 /1"})
    assert len(hasil) == 1 and hasil[0]["No Picklist"] == NO_PICKLIST, hasil
    return hasil[0]


# ------------------------------------------------------------------ gagal di tiap fase lalu diulang
def _skenario(fase_gagal: str, fungsi: str, pesan: str, fase_ok_sebelum: list[str]):
    j = JubelioPalsu(_html_label())
    j.panggil_resi = 2             # resi keluar sejak panggilan pertama (TUNGGU_RESI_S dibuat 0 di tes)
    with Lingkungan() as e:
        with _gagal_sekali(fungsi, pesan):
            baris = _proses_pertama(e, j)
        assert baris["Catatan"].startswith("TERHENTI"), baris
        ws, nomor = e.excel()
        assert nomor == [154839] and _kuning_penuh(ws, 6), "gagal: 1 baris, kuning penuh"
        assert ws["N6"].value is None
        operator, jam, jenis = ws["F6"].value, ws["H6"].value, ws["T6"].value

        # --- metrik & log saat GAGAL
        fase = e.metrik("fase")
        assert [f["nama"] for f in fase] == fase_ok_sebelum + [fase_gagal], fase
        assert fase[-1]["ok"] is False and pesan in fase[-1]["galat"]["pesan"] and fase[-1]["galat"]["tipe"] == "ProsesError"
        assert all(f["ok"] for f in fase[:-1])
        total = e.metrik("picklist", "langkah_3_6")[0]
        assert total["ok"] is False and total["ctx"]["gagal_di"] == fase_gagal and total["ctx"]["picklist"] == NO_PICKLIST
        buat = e.metrik("picklist", "buat")      # percobaan 1 ditolak Jubelio (500, pesanan sudah dipakai), 2 berhasil
        assert [b["ok"] for b in buat] == [False, True] and buat[0]["ctx"]["status"] == 500, buat
        assert buat[-1]["ctx"]["pesanan"] == 4 and buat[-1]["durasi_s"] is not None
        assert any(m.startswith("ERROR") and "TERHENTI" in m and NO_PICKLIST in m for m in e.pesan_log), e.pesan_log
        assert any("Excel" in m and "tambah baris 6" in m and "penuh" in m for m in e.pesan_log), e.pesan_log

        # --- DIULANG (proses terpisah: workbook dibuka ulang dari disk)
        pl.rekap_master_excel._buku.clear()
        k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
        diulang = pl.lanjutkan(k, NO_PICKLIST, e.sesi, e.riwayat)
        assert diulang["Resi Keluar"] == 4 and diulang["File Label"], diulang
        ws, nomor = e.excel()
        assert nomor == [154839], f"update, BUKAN append: {nomor}"
        assert _tanpa_kuning(ws, 6), "berhasil & sesuai: kuning dihapus"
        assert (ws["M6"].value, ws["N6"].value) == (4, 4)
        assert (ws["F6"].value, ws["H6"].value, ws["T6"].value) == (operator, jam, jenis), "data awal dipertahankan"
        assert len(e.riwayat_baris()) == 1, "riwayat juga 1 baris"
        ok = [f for f in e.metrik("fase") if f["ok"]]
        assert [f["nama"] for f in ok][-3:] == ["picking", "resi", "pdf"], ok
        assert e.metrik("picklist", "langkah_3_6")[-1]["ok"] is True
        assert any("Excel" in m and "perbarui baris 6" in m and "penuh -> tidak" in m for m in e.pesan_log), e.pesan_log
        ex = e.metrik("excel")
        assert [x["nama"] for x in ex] == ["tambah", "perbarui"], ex


def uji_gagal_di_picking_lalu_ulang_berhasil():
    _skenario("picking", "selesaikan_picking", "Picking belum selesai setelah 90 detik", [])
    print("  gagal di PICKING: baris kuning, metrik fase picking gagal; diulang: baris sama, kuning hilang")


def uji_gagal_di_resi_lalu_ulang_berhasil():
    _skenario("resi", "minta_resi", "HTTP 504 saat minta resi", ["picking"])
    print("  gagal di AMBIL RESI: metrik picking ok + resi gagal; diulang: baris sama diperbarui, kuning hilang")


def uji_gagal_di_unduh_pdf_lalu_ulang_berhasil():
    _skenario("pdf", "unduh_label", "Dokumen label belum jadi setelah 45 detik (timeout unduh PDF)", ["picking", "resi"])
    print("  gagal di UNDUH PDF: metrik picking+resi ok, pdf gagal; diulang: baris sama diperbarui, kuning hilang")


# ------------------------------------------------------------------ request cancel
def uji_diulang_berhasil_tapi_request_cancel_tetap_kuning_lalu_hilang_saat_sesuai():
    j = JubelioRequestCancel(_html_label())
    j.panggil_resi = 2
    with Lingkungan() as e:
        with _gagal_sekali("unduh_label", "timeout unduh PDF"):
            _proses_pertama(e, j)
        ws, nomor = e.excel()
        assert _kuning_penuh(ws, 6) and nomor == [154839]

        # ulang #1: satu pesanan (9068214) masih request cancel -> belum dapat resi
        j.tanpa_resi_ids = {9068214}
        j.panggil_resi = 2
        pl.rekap_master_excel._buku.clear()
        k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
        satu = pl.lanjutkan(k, NO_PICKLIST, e.sesi, e.riwayat)
        assert satu["Resi Keluar"] == 3 and satu["Tanpa Resi"] == ["TT-A1"], satu
        ws, nomor = e.excel()
        assert nomor == [154839], "tetap satu baris"
        assert _kuning_penuh(ws, 6), "masih ada request cancel -> TETAP kuning"
        assert (ws["N6"].value, ws["U6"].value) == (3, "TT-A1"), (ws["N6"].value, ws["U6"].value)
        picklist_ctx = e.metrik("picklist", "langkah_3_6")[-1]["ctx"]
        assert picklist_ctx["tanpa_resi"] == 1 and picklist_ctx["resi_keluar"] == 3, picklist_ctx

        # ulang #2: request cancel sudah selesai (resi keluar)
        j.tanpa_resi_ids = set()
        j.panggil_resi = 2
        pl.rekap_master_excel._buku.clear()
        k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
        dua = pl.lanjutkan(k, NO_PICKLIST, e.sesi, e.riwayat)
        assert dua["Tanpa Resi"] == [], dua
        ws, nomor = e.excel()
        assert nomor == [154839] and _tanpa_kuning(ws, 6), "sesuai -> warna dihapus"
        assert ws["N6"].value == 4 and ws["U6"].value is None
        assert len(e.riwayat_baris()) == 1
    print("  request cancel: tetap kuning penuh sampai resi keluar, lalu warna hilang; selalu 1 baris")


def uji_gagal_berulang_di_fase_berbeda_selalu_satu_baris():
    j = JubelioPalsu(_html_label())
    j.panggil_resi = 2             # resi keluar sejak panggilan pertama (TUNGGU_RESI_S dibuat 0 di tes)
    with Lingkungan() as e:
        with _gagal_sekali("selesaikan_picking", "gagal picking"):
            _proses_pertama(e, j)
        for fungsi, pesan in (("minta_resi", "gagal resi"), ("unduh_label", "gagal pdf")):
            pl.rekap_master_excel._buku.clear()
            k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
            with _gagal_sekali(fungsi, pesan):
                try:
                    pl.lanjutkan(k, NO_PICKLIST, e.sesi, e.riwayat)
                except pl.ProsesError:
                    pass
                else:
                    raise AssertionError("harus gagal")
            ws, nomor = e.excel()
            assert nomor == [154839] and _kuning_penuh(ws, 6), (fungsi, nomor)
        pl.rekap_master_excel._buku.clear()
        k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
        pl.lanjutkan(k, NO_PICKLIST, e.sesi, e.riwayat)
        ws, nomor = e.excel()
        assert nomor == [154839] and _tanpa_kuning(ws, 6) and ws["N6"].value == 4
        gagal_di = [m["ctx"]["gagal_di"] for m in e.metrik("picklist", "langkah_3_6") if not m["ok"]]
        assert gagal_di == ["picking", "resi", "pdf"], gagal_di
    print("  gagal di picking, lalu resi, lalu PDF, baru berhasil: 1 baris sepanjang waktu, metrik mencatat tiap gagalnya")


# ------------------------------------------------------------------ resi susulan (main.resi_susulan) memperbarui Excel
def uji_resi_susulan_memperbarui_baris_excel_end_to_end():
    from datetime import datetime
    from types import SimpleNamespace

    import main as m
    import peringatan_resi

    j = JubelioRequestCancel(_html_label())
    j.panggil_resi = 2
    with Lingkungan() as e:
        akar = e.sesi.parent / "akar"
        e.sesi = akar / datetime.now().strftime("%Y-%m-%d") / "1"
        e.sesi.mkdir(parents=True)
        e.logs.mkdir(exist_ok=True)
        peringatan_resi.atur_folder(e.logs)
        peringatan_resi._sesi.clear()
        asli_klien = pl.Klien
        try:
            with _gagal_sekali("unduh_label", "timeout unduh PDF"):
                _proses_pertama(e, j)
            j.tanpa_resi_ids = {9068214}                                  # request cancel masih berjalan
            pl.rekap_master_excel._buku.clear()
            pl.lanjutkan(pl.Klien("TKN", sesi=j, tidur=lambda s: None), NO_PICKLIST, e.sesi, e.riwayat)
            ws, nomor = e.excel()
            assert nomor == [154839] and _kuning_penuh(ws, 6) and (ws["N6"].value, ws["U6"].value) == (3, "TT-A1")
            xlsx = (e.sesi / "PICKLIST.xlsx").read_bytes()

            patches = (mock.patch.object(m, "FOLDER_LABEL", akar), mock.patch.object(m, "FOLDER_LOG", e.logs),
                       mock.patch.object(m, "login", return_value="TKN"),
                       mock.patch.object(pl, "Klien", lambda tok: asli_klien(tok, sesi=j, tidur=lambda s: None)))
            for pt in patches:
                pt.start()
            try:
                # --- MODE UJI: tidak boleh mengubah Excel & tidak mencatat jurnal susulan
                pl.rekap_master_excel._buku.clear()
                assert m.resi_susulan(pl.log, SimpleNamespace(hari=2, jalankan=False)) == 0
                assert (e.sesi / "PICKLIST.xlsx").read_bytes() == xlsx, "mode uji TIDAK boleh menyentuh Excel"
                assert not (e.logs / "resi_susulan.jsonl").exists()

                # --- SUNGGUHAN, request cancel sudah selesai (resi keluar)
                j.tanpa_resi_ids = set()
                j.panggil_resi = 2
                pl.rekap_master_excel._buku.clear()
                assert m.resi_susulan(pl.log, SimpleNamespace(hari=2, jalankan=True)) == 0
                pl.rekap_master_excel.selesai()
                ws, nomor = e.excel()
                assert nomor == [154839], "tetap satu baris"
                assert _tanpa_kuning(ws, 6), ("sesuai -> kuning hilang", ws["N6"].value, ws["U6"].value, [x for x in e.pesan_log if "usulan" in x or "Excel" in x][-6:])
                assert (ws["M6"].value, ws["N6"].value, ws["U6"].value) == (4, 4, None)
                assert list((akar / datetime.now().strftime("%Y-%m-%d") / "SUSULAN").glob("PICK-000154839_SUSULAN_*.pdf"))
                ex = [x for x in e.metrik("excel") if x["nama"] == "resi_susulan"]
                assert len(ex) == 1 and ex[0]["ctx"]["resi_sebelum"] == 3 and ex[0]["ctx"]["resi_sesudah"] == 4, ex
                assert ex[0]["ctx"]["warna_sebelum"] == "penuh" and ex[0]["ctx"]["warna_sesudah"] == "tidak"
                assert any("Excel" in x and "resi susulan baris 6" in x for x in e.pesan_log), e.pesan_log

                # --- dijalankan lagi: pesanan sudah dicatat -> tidak ada yang berubah
                setelah = (e.sesi / "PICKLIST.xlsx").read_bytes()
                pl.rekap_master_excel._buku.clear()
                assert m.resi_susulan(pl.log, SimpleNamespace(hari=2, jalankan=True)) == 0
                assert (e.sesi / "PICKLIST.xlsx").read_bytes() == setelah, "susulan kedua tidak mengubah Excel"
            finally:
                for pt in patches:
                    pt.stop()
        finally:
            peringatan_resi._file_peringatan = None
            peringatan_resi._sesi.clear()
    print("  resi susulan end-to-end: mode uji tak menyentuh Excel; sungguhan memperbarui baris sama & kuning hilang; ulang = tetap")


def uji_semua_skenario_tidak_menyentuh_jubelio_selain_tiruan():
    """Pagar tambahan: seluruh skenario memakai klien tiruan - tidak ada socket yang dibuka."""
    import socket
    dibuka = []
    asli = socket.socket.connect

    def catat(self, alamat):
        dibuka.append(alamat)
        raise OSError("diblokir tes")
    with mock.patch.object(socket.socket, "connect", catat):
        uji_gagal_di_resi_lalu_ulang_berhasil()
        uji_diulang_berhasil_tapi_request_cancel_tetap_kuning_lalu_hilang_saat_sesuai()
    assert dibuka == [], dibuka
    assert socket.socket.connect is asli
    print("  skenario dijalankan dengan socket.connect diblokir: 0 percobaan koneksi")


if __name__ == "__main__":
    for nama, f in list(globals().items()):
        if nama.startswith("uji_"):
            print(nama)
            f()
    print("SEMUA UJI LULUS")
