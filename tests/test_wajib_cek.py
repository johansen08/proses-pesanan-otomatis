"""Uji wajib_cek.py + wajib_cek_desktop.py (pop up "WAJIB CEK" di akhir tiap proses, desktop & UI
web) - TANPA internet & TANPA memunculkan pop up di layar: pengambilan pesanan dan peluncuran
proses ditiru, jendela tkinter disembunyikan (withdraw), file hasil ke folder sementara. Satu tes
menjalankan proses anak sungguhan (tidur, bukan jendela) untuk memastikan pop up tidak menahan
pipe stdout pemanggil; satu tes menjalankan server_ui di port acak.

Jalankan:  .venv\\Scripts\\python tests\\test_wajib_cek.py
"""
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

import jalankan_harian as jh  # noqa: E402
import main as m  # noqa: E402
import menu_konsol as mk  # noqa: E402
import rekap_waktu  # noqa: E402
import server_ui as su  # noqa: E402
import wajib_cek as w  # noqa: E402
import wajib_cek_desktop as wd  # noqa: E402

w.FILE_HASIL = Path(tempfile.mkdtemp()) / "wajib_cek.json"   # jangan sentuh logs/ sungguhan

WIB = w.WIB
SEKARANG = datetime(2026, 11, 26, 15, 30, tzinfo=WIB)


def _utc(wib: datetime) -> str:
    return wib.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _menit_ke(batas: datetime) -> int:
    return int((batas - SEKARANG).total_seconds() // 60)


def _o(no, pesan: datetime = SEKARANG, menit=2000, **kw) -> dict:
    return {"salesorder_id": no, "salesorder_no": f"SP-{no}", "transaction_date": _utc(pesan),
            "due_date_minute": menit, **kw}


def _jam(hari, jam, menit=0, bulan=11) -> datetime:
    return datetime(2026, bulan, hari, jam, menit, tzinfo=WIB)


def _bersihkan():
    for f in (w.FILE_HASIL, w._file_konfirmasi()):
        f.unlink(missing_ok=True)


def _hasil(sekarang=SEKARANG, **ubah) -> dict:
    h = w.hitung([], sekarang)
    h.update(ubah)
    return w.susun("TIPE 1", sekarang, h)


def _siap(daftar: list, **status_lain) -> dict:
    """Bentuk hasil ambil_semua(): Siap Proses + status lain (label=daftar)."""
    semua = {"Siap Proses": daftar, **status_lain}
    return {label: {"data": isi, "kurang": 0, "galat": ""} for label, isi in semua.items()}


def _kirim(**ubah) -> dict:
    return {"batas": 0, "tanpa_resi": 0, "nol": 0, "nol_baru": 0, **ubah}


# ---------- hitungan ----------

def uji_batas_kirim_hari_ini():
    kasus = [
        (_menit_ke(_jam(26, 16)), 1, "nanti sore"),
        (_menit_ke(_jam(26, 23, 59)), 1, "23.59 hari ini"),
        (_menit_ke(_jam(26, 23, 59)) + 1, 1, "pembulatan: terhitung 00.00 besok"),
        (_menit_ke(_jam(27, 0, 10)), 0, "00.10 besok"),
        (_menit_ke(_jam(27, 23, 59)), 0, "besok malam (kasus sniff 26/11)"),
        (1, 1, "sisa 1 menit"),
    ]
    for menit, harapan, ket in kasus:
        h = w.hitung([_o(1, menit=menit)], SEKARANG)
        assert (h["batas_hari_ini"], h["lewat_batas"], h["tanpa_batas"]) == (harapan, 0, 0), (ket, h)


def uji_batas_lewat_nol_dan_kosong():
    h = w.hitung([_o(1, menit=-30), _o(2, menit=0, channel_status="Ready To Ship"),
                  _o(3, menit=None), _o(4, menit=""), _o(5, menit="abc"),
                  _o(6, menit="60"), {"salesorder_id": 7}], SEKARANG)
    # negatif & 0 (bukan Pending) = (mungkin) sudah lewat -> ikut batas hari ini
    assert (h["lewat_batas"], h["batas_hari_ini"], h["tanpa_batas"], h["total"]) == (2, 3, 4, 7), h


def uji_nol_pada_pending_bukan_lewat_batas():
    """Lazada baru dipesan: Pending + 0 = belum ada batas. Status lain + 0 = mungkin lewat."""
    for status, lewat in (("Pending", 0), (" pending ", 0), ("PENDING", 0), ("Processing", 1),
                          ("Request Cancel", 1), ("", 1), (None, 1)):
        h = w.hitung([_o(1, menit=0, channel_status=status)], SEKARANG)
        assert (h["lewat_batas"], h["batas_hari_ini"], h["tanpa_batas"]) == \
            (lewat, lewat, 1 - lewat), (status, h)
    # Pending dengan sisa menit sungguhan tetap dihitung biasa
    assert w.hitung([_o(1, menit=60, channel_status="Pending")], SEKARANG)["batas_hari_ini"] == 1


def uji_contoh_nilai_dari_sniff():
    """Rekaman 26/11 15.28: sisa 1952 menit = batas 27/11 23.59 (bukan hari ini); besoknya = hari ini."""
    waktu = _jam(26, 15, 28)
    assert w.hitung([_o(1, menit=1952)], waktu)["batas_hari_ini"] == 0
    assert w.hitung([_o(1, menit=1952 - 24 * 60)], waktu)["batas_hari_ini"] == 1


def uji_tanggal_pesanan_kemarin_batas_wib():
    pesanan = [_o(1, _jam(25, 0, 0)), _o(2, _jam(25, 23, 59)),     # kemarin (WIB)
               _o(3, _jam(26, 0, 0)), _o(4, _jam(26, 15, 0)),      # hari ini
               _o(5, _jam(24, 23, 59)), _o(6, _jam(1, 8)),         # sebelum kemarin
               {"salesorder_id": 7, "due_date_minute": 5000}]      # tanpa tanggal
    h = w.hitung(pesanan, SEKARANG)
    assert (h["kemarin"], h["sebelum_kemarin"], h["total"]) == (2, 2, 7), h
    # 25/11 00.00 WIB = 24/11 17.00 UTC: dinilai dalam WIB, bukan tanggal UTC
    assert pesanan[0]["transaction_date"].startswith("2026-11-24T17:00")


def uji_ganti_bulan_dan_zona_waktu_pemanggil():
    sekarang_utc = datetime(2026, 11, 30, 18, 0, tzinfo=timezone.utc)     # = 1/12 01.00 WIB
    h = w.hitung([_o(1, _jam(30, 22)), _o(2, _jam(1, 0, 30, bulan=12))], sekarang_utc)
    assert h["kemarin"] == 1 and h["waktu"].day == 1, h
    assert "(30/11): 1" in w.teks_log(w.susun("", sekarang_utc, h))


def uji_pesanan_dobel_antar_halaman_dihitung_sekali():
    o = _o(1, _jam(25, 10), menit=60)
    h = w.hitung([o, dict(o), _o(2)], SEKARANG)
    assert (h["total"], h["kemarin"], h["batas_hari_ini"]) == (2, 1, 1), h


def uji_teks_log():
    h = w.hitung_semua(_siap([_o(1, _jam(25, 10), menit=60)]), SEKARANG)
    teks = w.teks_log(w.susun("TIPE 1", SEKARANG, h))
    assert "Proses TIPE 1 selesai." in teks and "jam 15.30 (2026-11-26)" in teks, teks
    assert "Total Pesanan BATAS KIRIM HARI INI (26/11): 1" in teks, teks
    assert "Total Pesanan TANGGAL PESANAN KEMARIN (25/11): 1" in teks, teks
    assert "- Siap Proses: 1" in teks and "belum diproses: 1" in teks, teks
    assert "LEWAT" not in teks and "SEBELUM kemarin" not in teks and "Tanpa info" not in teks
    # angka nol tetap ditampilkan
    teks = w.teks_log(w.susun("", SEKARANG, w.hitung([], SEKARANG)))
    assert "HARI INI (26/11): 0" in teks and "KEMARIN (25/11): 0" in teks, teks
    assert teks.startswith("Proses selesai."), teks
    dihentikan = w.susun("TIPE 1 (DIHENTIKAN)", SEKARANG, w.hitung([], SEKARANG))
    assert w.teks_log(dihentikan).startswith("Proses TIPE 1 (DIHENTIKAN).")
    assert "selesai" not in wd.keterangan_bawah(dihentikan)
    assert "/DIHENTIKAN/.test(d.judul)" in su.HTML_UI.read_text(encoding="utf-8")
    h = w.hitung([_o(1, _jam(20, 1), menit=-5), _o(2, menit=0, channel_status="Pending")], SEKARANG)
    teks = w.teks_log(w.susun("", SEKARANG, h))
    assert "1 SUDAH / MUNGKIN SUDAH LEWAT" in teks and "belum diproses: 1" in teks, teks
    assert "Tanpa info batas kirim (cek manual di Jubelio): 1" in teks, teks


# ---------- gabungan semua status ----------

def uji_hitung_semua_status_rincian_dan_dobel_lintas_status():
    hasil = _siap(
        [_o(1, _jam(25, 10), menit=60), _o(2, menit=5000)],
        **{"Stok Kosong": [_o(3, _jam(25, 11), menit=60), _o(2, menit=5000)],   # 2 pindah status
           "Request Cancel": [_o(4, menit=60)],
           "Picklist Belum Selesai": [_o(5, _jam(25, 9), menit=5000)],
           "Gagal Proses": [_o(6, menit=60)],
           "Sudah Diproses Belum Terkirim": [
               _o(1, menit=60),                                 # sudah dihitung: tidak dobel
               _o(10, menit=60, tracking_number="R1"), _o(11, menit=60, tracking_no="R2"),
               _o(12, menit=60), _o(13, menit=5000)]})
    h = w.hitung_semua(hasil, SEKARANG)
    assert (h["total"], h["batas_hari_ini"], h["kemarin"]) == (6, 4, 3), h
    assert h["rincian_batas"] == {"Siap Proses": 1, "Stok Kosong": 1, "Request Cancel": 1,
                                  "Gagal Proses": 1}, h
    assert h["rincian_kemarin"] == {"Siap Proses": 1, "Stok Kosong": 1,
                                    "Picklist Belum Selesai": 1}, h
    assert h["kirim"] == _kirim(batas=3, tanpa_resi=1), h["kirim"]
    d = w.susun("TIPE 1", SEKARANG, h)
    assert d["kartu"][0]["rincian"][0] == "Siap Proses: 1", d["kartu"][0]
    assert "Stok Kosong: 1" in d["kartu"][0]["rincian"] and "Request Cancel: 1" in d["kartu"][0]["rincian"]
    # pesanan belum terkirim TIDAK ikut angka utama
    assert d["kartu"][0]["angka"] == 4 and d["kirim"]["judul"].endswith("batas hari ini: 3")
    assert d["kirim"]["genting"] and "1 di antaranya BELUM PUNYA NOMOR RESI" in d["kirim"]["rincian"][0]


def uji_hitung_kirim_nilai_nol_data_lama_tidak_jadi_alarm_resi():
    baris = [_o(1, _jam(26, 8), menit=0), _o(2, _jam(25, 8), menit=0, tracking_number="R"),
             _o(3, _jam(1, 8), menit=0),                 # data lama tanpa resi: bukan alarm
             _o(4, menit=0, channel_status="Pending"),   # belum ada info
             _o(5, menit=None), _o(6, menit=60, tracking_number="R"),
             _o(6, menit=60, tracking_number="R")]       # dobel antar halaman
    assert w.hitung_kirim(baris, SEKARANG) == _kirim(batas=1, tanpa_resi=1, nol=3, nol_baru=2)
    assert w.hitung_kirim([], SEKARANG) == _kirim()


# ---------- data tampilan & persistensi ----------

def uji_tingkat_urgensi_dan_isi_data():
    kasus = [({}, "aman"), ({"tanpa_batas": 3}, "waspada"), ({"kemarin": 6}, "bahaya"),
             ({"sebelum_kemarin": 1}, "bahaya"), ({"batas_hari_ini": 2, "kemarin": 6}, "bahaya"),
             ({"kirim": _kirim()}, "aman"), ({"kirim": _kirim(batas=5000)}, "waspada"),
             ({"kirim": _kirim(batas=5000, tanpa_resi=1)}, "bahaya"),
             ({"kirim": _kirim(nol=90)}, "aman"),           # hanya data lama: tidak mengganggu
             ({"kirim": _kirim(nol=90, nol_baru=2)}, "waspada"),
             ({"kurang": {"Siap Proses": 1}}, "waspada"),
             ({"galat": {"Stok Kosong": "HTTP 500"}}, "gagal"),
             ({"galat": {"Stok Kosong": "x"}, "batas_hari_ini": 1}, "bahaya")]
    for ubah, level in kasus:
        assert _hasil(**ubah)["level"] == level, ubah
    d = _hasil(batas_hari_ini=2, lewat_batas=1, kemarin=6, tanpa_batas=3, sebelum_kemarin=4, total=15)
    assert d["pesan"].startswith("2 PESANAN BATAS HARI INI BELUM DIPROSES"), d["pesan"]
    assert [(k["label"], k["tanggal"], k["angka"]) for k in d["kartu"]] == [
        ("BATAS KIRIM HARI INI", "26/11", 2), ("TANGGAL PESANAN KEMARIN", "25/11", 6)], d["kartu"]
    assert d["kartu"][0]["keterangan"].startswith("1 SUDAH / MUNGKIN") and d["total"] == 15
    assert len(d["catatan"]) == 2 and (d["tanggal"], d["jam"]) == ("2026-11-26", "15.30")
    assert _hasil(kemarin=6)["pesan"].startswith("6 PESANAN KEMARIN")
    assert _hasil(sebelum_kemarin=4)["pesan"].startswith("4 PESANAN LAMA")
    assert _hasil(kirim=_kirim(batas=7))["pesan"] == "7 PESANAN BATAS HARI INI BELUM TERKIRIM"
    assert _hasil()["id"] != _hasil()["id"] and _hasil()["kirim"] is None
    # sebab panjang/berbaris-baris dipendekkan supaya pop up muat di layar
    sebab = w.susun("", SEKARANG, sebab="baris satu\n" + "x" * 900)["catatan"][1]
    assert len(sebab) <= w.MAKS_SEBAB_POPUP + len("Sebab: ") and "\n" not in sebab


def uji_sebagian_data_gagal_tidak_pernah_terlihat_aman():
    d = _hasil(galat={"Stok Kosong": "HTTP 500"})
    assert d["level"] == "gagal" and [k["angka"] for k in d["kartu"]] == [None, None]
    assert any("GAGAL mengambil Stok Kosong" in c for c in d["catatan"]), d["catatan"]
    d = _hasil(galat={"Stok Kosong": "HTTP 500"}, batas_hari_ini=4)    # angka sebagian tetap tampil
    assert [k["angka"] for k in d["kartu"]] == [4, None] and d["level"] == "bahaya"
    # gagal mengambil "belum terkirim" saja: angka utama utuh, tapi tetap diberi tahu
    h = w.hitung_semua({**_siap([]), "Sudah Diproses Belum Terkirim":
                        {"data": [], "kurang": 0, "galat": "timeout"}}, SEKARANG)
    d = w.susun("", SEKARANG, h)
    assert d["level"] == "gagal" and [k["angka"] for k in d["kartu"]] == [0, 0] and d["kirim"] is None


def uji_simpan_baca_dan_konfirmasi():
    _bersihkan()
    assert w.baca() is None and w.belum_dikonfirmasi(SEKARANG) is None
    assert w.konfirmasi("apa saja") is False
    lama = _hasil(kemarin=1)
    assert w.simpan(lama) and w.belum_dikonfirmasi(SEKARANG) == lama
    assert w.belum_dikonfirmasi(SEKARANG + timedelta(days=1)) is None       # angka kemarin sudah basi
    assert w.belum_dikonfirmasi(_jam(26, 23, 59))["id"] == lama["id"]
    baru = _hasil(kemarin=2)
    w.simpan(baru)
    assert w.konfirmasi(lama["id"]) is False             # pop up lama tidak menutup yang baru
    assert w.belum_dikonfirmasi(SEKARANG)["id"] == baru["id"]
    assert w.konfirmasi(baru["id"]) is True and w.belum_dikonfirmasi(SEKARANG) is None
    assert w.konfirmasi(lama["id"]) is False and w.sudah_dikonfirmasi(baru["id"])
    w.simpan(_hasil())                                   # hasil berikutnya tampil lagi
    assert w.belum_dikonfirmasi(SEKARANG) is not None
    assert not list(w.FILE_HASIL.parent.glob("*.tmp"))


def uji_file_hasil_rusak_dan_gagal_tulis():
    _bersihkan()
    for isi in (b"", b"{bukan json", b"[1,2]", b'{"id": "x"}', b"\xff\xfe\x00"):
        w.FILE_HASIL.write_bytes(isi)
        assert w.baca() is None and w.belum_dikonfirmasi(SEKARANG) is None, isi
    _bersihkan()
    data = _hasil()
    asli, panggilan = os.replace, []

    def sibuk_sebentar(a, b):
        panggilan.append(1)
        if len(panggilan) < 3:
            raise PermissionError("dipakai proses lain")
        asli(a, b)

    with mock.patch.object(w.os, "replace", sibuk_sebentar):
        assert w.simpan(data) and len(panggilan) == 3
    with mock.patch.object(w.os, "replace", side_effect=PermissionError("terkunci")):
        assert w.simpan(data) is False and w.konfirmasi(data["id"]) is False
    assert not list(w.FILE_HASIL.parent.glob("*.tmp"))


# ---------- alur jalankan ----------

def uji_jalankan_sukses_cetak_simpan_dan_pop_up():
    _bersihkan()
    cetak, popup = [], []

    def tampil(data):
        # hasil sudah tersimpan SEBELUM pop up diluncurkan (pop up memeriksa file itu)
        assert w.baca()["id"] == data["id"]
        popup.append(data)
        return True

    h = w.jalankan("TIPE 2", ambil=lambda: _siap([_o(1, _jam(25, 9), menit=10)]), tampil_popup=tampil,
                   cetak=cetak.append, sekarang=SEKARANG)
    assert h["kemarin"] == 1 and len(popup) == 1 and popup[0]["judul"] == "TIPE 2"
    assert w.baca()["popup_desktop"] is True
    assert any("WAJIB CEK" in b for b in cetak) and any("KEMARIN (25/11): 1" in b for b in cetak)


def uji_jalankan_gagal_tetap_pop_up_cek_manual():
    # SystemExit: main.login()/.env belum diisi tidak boleh mematikan rekap TIPE
    for galat in (RuntimeError("HTTP 500"), SystemExit("belum diisi"), TimeoutError()):
        def ambil():
            raise galat
        popup = []
        assert w.jalankan("TIPE 1", ambil=ambil, tampil_popup=popup.append, cetak=lambda *_: None) is None
        assert popup[0]["level"] == "gagal" and "CEK MANUAL" in popup[0]["pesan"]
        assert [k["angka"] for k in popup[0]["kartu"]] == [None, None]    # "?", bukan 0
        assert any((str(galat) or type(galat).__name__) in c for c in popup[0]["catatan"])
        assert w.baca()["level"] == "gagal"


def uji_jalankan_tahan_error_cetak_simpan_dan_pop_up():
    def meledak(*_):
        raise OSError("rusak")
    popup = []

    def tampil(data):
        popup.append(data)
        return True

    assert w.jalankan(ambil=lambda: _siap([]), tampil_popup=tampil, cetak=meledak, sekarang=SEKARANG)
    assert len(popup) == 1                       # gagal cetak tidak membatalkan pop up
    for rusak in (meledak, lambda data: False):  # pop up desktop tidak bisa -> web yang berbunyi
        _bersihkan()
        assert w.jalankan(ambil=lambda: _siap([]), tampil_popup=rusak, cetak=lambda *_: None,
                          sekarang=SEKARANG)
        assert w.baca()["popup_desktop"] is False
    assert w.jalankan(ambil=lambda: _siap([]), tampil_popup=tampil, cetak=lambda *_: None,
                      sekarang=SEKARANG, simpan_hasil=meledak)


def uji_ambil_pesanan_semua_status_tanpa_filter():
    diminta = []

    class KlienPalsu:
        def __init__(self, token):
            assert token == "tok"

        def get(self, path, params=None):
            diminta.append((path.split("/")[-2], dict(params)))
            return {"data": [_o(len(diminta))], "totalCount": 1}

    with mock.patch.dict(os.environ, {"JUBELIO_EMAIL": "a", "JUBELIO_PASSWORD": "b"}), \
            mock.patch.object(w.jubelio, "login", return_value="tok"), \
            mock.patch.object(w.proses_label, "Klien", KlienPalsu):
        hasil = w.ambil_pesanan()
    # urutan penting: stok kosong sebelum siap proses, "belum terkirim" paling akhir
    assert [t for t, _ in diminta] == ["empty-stock", "request-cancel", "ready-to-process",
                                       "ready-to-pick", "failed", "ready-to-ship"], diminta
    assert all(v["galat"] == "" and v["kurang"] == 0 and len(v["data"]) == 1 for v in hasil.values())
    for _, p in diminta:
        assert not any(k.startswith(("channel_ids", "couriers", "order_type")) for k in p), p
        assert p["sort_direction"] == "ASC" and p["page_size"] == 200


def uji_ambil_semua_kegagalan_per_status():
    def klien(rusak):
        class K:
            def get(self, path, params=None):
                if rusak in path:
                    raise RuntimeError("HTTP 500 " + rusak)
                return {"data": [], "totalCount": 0}
        return K()

    hasil = w.ambil_semua(klien("empty-stock"))
    assert "HTTP 500" in hasil["Stok Kosong"]["galat"] and not hasil["Siap Proses"]["galat"]
    assert len(hasil) == len(w.TAB_BELUM_DIPROSES) + 1
    try:
        w.ambil_semua(klien("ready-to-process"))     # tanpa Siap Proses angkanya tak berarti
    except RuntimeError:
        pass
    else:
        raise AssertionError("harus dilempar")
    popup = []
    assert w.jalankan(ambil=lambda: w.ambil_semua(klien("ready-to-process")),
                      tampil_popup=popup.append, cetak=lambda *_: None) is None
    assert popup[0]["level"] == "gagal" and popup[0]["kartu"][0]["angka"] is None


def uji_bentuk_data_tak_terduga_tetap_muncul_pop_up():
    popup = []
    assert w.jalankan(ambil=lambda: _siap([{"transaction_date": "bukan tanggal"}]),
                      tampil_popup=popup.append, cetak=lambda *_: None) is None
    assert popup[0]["level"] == "gagal"


class _Daftar:
    """Daftar Jubelio tiruan berhalaman yang bisa berubah di antara request."""

    def __init__(self, jumlah, ubah=None):
        self.isi = [{"salesorder_id": i} for i in range(jumlah)]
        self.ubah, self.halaman = ubah, []

    def get(self, path, params=None):
        p, n = params["page"], params["page_size"]
        self.halaman.append(p)
        urut = self.isi if params["sort_direction"] == "ASC" else self.isi[::-1]
        j = {"data": urut[(p - 1) * n:p * n], "totalCount": len(self.isi)}
        if self.ubah:
            self.ubah(self, len(self.halaman))
        return j


def _ids(daftar):
    return {o["salesorder_id"] for o in daftar}


def uji_ambil_daftar_dari_halaman_terakhir():
    for jumlah, urutan in ((0, [1]), (200, [1]), (201, [1, 2, 1]), (450, [1, 3, 2, 1])):
        k = _Daftar(jumlah)
        data, kurang = w.ambil_daftar(k, "ready-to-process")
        assert (len(data), kurang, k.halaman) == (jumlah, 0, urutan), (jumlah, k.halaman)


def uji_pesanan_keluar_saat_diambil_tidak_membuat_yang_lain_hilang():
    """Simulasi verifikasi 26/11: cara lama kehilangan 5 pesanan yang masih menunggu."""
    for saat in (1, 2, 3):
        def ubah(k, ke, saat=saat):
            if ke == saat:
                k.isi = k.isi[5:]
        k = _Daftar(450, ubah)
        data, kurang = w.ambil_daftar(k, "ready-to-process")
        assert _ids(k.isi) <= _ids(data), (saat, len(_ids(k.isi) - _ids(data)))
        assert kurang == 0, (saat, kurang)


def uji_pesanan_baru_masuk_saat_diambil_bukan_dianggap_kurang():
    def ubah(k, ke):
        k.isi.append({"salesorder_id": 1000 + ke})
    k = _Daftar(450, ubah)
    data, kurang = w.ambil_daftar(k, "ready-to-process")
    assert kurang == 0 and _ids(range_ids(450)) <= _ids(data) and len(k.halaman) == 4


def range_ids(n):
    return [{"salesorder_id": i} for i in range(n)]


def uji_urutan_seri_di_batas_halaman_terlihat_di_putaran_urutan_lain():
    """Nyata 27/11: jam pesan seri di batas halaman -> ASC SELALU menampilkan satu pesanan dua kali
    dan menyembunyikan yang lain; mengambil ulang dengan cara sama tidak akan pernah menemukannya."""
    class SeriTetap(_Daftar):
        arah = []

        def get(self, path, params=None):
            j = super().get(path, params)
            self.arah.append((params["sort_direction"], params["page_size"]))
            if (params["sort_direction"], params["page_size"], params["page"]) == ("ASC", 200, 2):
                j["data"] = [{"salesorder_id": 199}, *j["data"][1:]]     # id 200 tersembunyi
            return j

    k = SeriTetap(450)
    data, kurang = w.ambil_daftar(k, "ready-to-ship")
    assert kurang == 0 and _ids(data) == set(range(450))
    assert list(dict.fromkeys(k.arah)) == [("ASC", 200), ("DESC", 200)], k.arah
    putaran = w.jubelio.PUTARAN_HALAMAN
    assert len(set(putaran)) == len(putaran) >= 3          # tiap putaran harus berbeda


def uji_pesanan_baru_masuk_tidak_menutupi_pesanan_tersembunyi():
    """Celah salinan lama ambil_daftar() (27/11): 1 pesanan baru masuk sesudah request pertama
    membuat jumlah unik tampak lengkap padahal 1 pesanan tersembunyi, tanpa peringatan."""
    class SeriDanBaru(_Daftar):
        def get(self, path, params=None):
            j = super().get(path, params)
            if (params["sort_direction"], params["page_size"], params["page"]) == ("ASC", 200, 2):
                j["data"] = [{"salesorder_id": 199}, *j["data"][1:]]     # id 200 tersembunyi
            return j

    def ubah(k, ke):
        if ke == 1:
            k.isi.append({"salesorder_id": 999})

    data, kurang = w.ambil_daftar(SeriDanBaru(450, ubah), "ready-to-process")
    assert kurang == 0 and set(range(450)) | {999} == _ids(data), set(range(450)) - _ids(data)


def uji_daftar_kurang_hanya_di_pop_up_bukan_peringatan_proses():
    """Pengecekan tidak boleh menulis peringatan "tidak ikut diproses" ke rekap; alur pemrosesan
    (tanpa saat_kurang) tetap mencatatnya."""
    class Bolong(_Daftar):
        def get(self, path, params=None):
            j = super().get(path, params)
            j["data"] = [o for o in j["data"] if o["salesorder_id"] != 7]
            return j

    with mock.patch.object(w.jubelio.peringatan_gagal, "catat") as catat:
        assert w.ambil_daftar(Bolong(10), "empty-stock")[1] == 1
        assert not catat.called
        k = Bolong(10)
        w.jubelio.ambil_semua_halaman(
            lambda p, a, u: k.get("x", {"page": p, "page_size": u, "sort_direction": a}), "uji")
        assert catat.call_count == 1 and "mungkin KURANG 1" in catat.call_args.args[0]


def uji_daftar_tetap_kurang_dilaporkan():
    class Bolong(_Daftar):
        def get(self, path, params=None):
            j = super().get(path, params)
            j["data"] = [o for o in j["data"] if o["salesorder_id"] != 7]
            return j
    k = Bolong(450)
    data, kurang = w.ambil_daftar(k, "ready-to-process")
    assert (len(data), kurang, len(k.halaman)) == (449, 1, 4 + 4 + 4)    # 3 putaran, 3 halaman
    h = w.hitung_semua(w.ambil_semua(Bolong(10)), SEKARANG)
    assert h["kurang"]["Siap Proses"] == 1
    d = w.susun("", SEKARANG, h)
    assert d["level"] != "aman" and any("mungkin kurang 1" in c for c in d["catatan"])
    # melewati batas halaman pengaman: ditandai kurang, tidak diulang sia-sia
    with mock.patch.object(w.jubelio, "MAKS_BARIS_DAFTAR", 400):
        k = _Daftar(900)
        data, kurang = w.ambil_daftar(k, "ready-to-ship")
        assert (len(data), kurang, k.halaman) == (400, 500, [1, 2, 1])


def uji_ambil_pesanan_tanpa_kredensial():
    with mock.patch.dict(os.environ, {"JUBELIO_EMAIL": "", "JUBELIO_PASSWORD": ""}), \
            mock.patch.object(w.jubelio, "login") as login:
        popup = []
        assert w.jalankan(tampil_popup=popup.append, cetak=lambda *_: None) is None
    assert not login.called and any("JUBELIO_EMAIL" in c for c in popup[0]["catatan"])


# ---------- peluncuran pop up desktop ----------

def uji_popup_proses_terpisah_std_handle_dilepas():
    panggilan = []
    data = _hasil(kemarin=1)
    if os.name != "nt":
        assert w.popup(data, luncurkan=lambda *a, **k: panggilan.append(a)) is False
        return
    assert w.popup(data, luncurkan=lambda a, **k: panggilan.append((a, k))) is True
    argv, kw = panggilan[0]
    assert argv[1:3] == [str(SRC / "wajib_cek.py"), "--popup"] and json.loads(argv[3]) == data, argv
    assert kw["stdin"] == kw["stdout"] == kw["stderr"] == subprocess.DEVNULL and kw["close_fds"]

    def gagal(*a, **k):
        raise OSError("tidak ada")
    assert w.popup(data, luncurkan=gagal) is False


def uji_pop_up_terbuka_tidak_menahan_pemanggil():
    """Pop up yang belum ditutup tidak boleh membuat job UI (membaca stdout sampai habis) menunggu."""
    if os.name != "nt":
        return
    with tempfile.TemporaryDirectory() as d:
        skrip = Path(d) / "induk.py"
        skrip.write_text(textwrap.dedent(f"""
            import subprocess, sys
            sys.path.insert(0, {str(SRC)!r})
            import wajib_cek
            def luncurkan(argv, **kw):      # ganti jendela dengan proses yang diam 25 detik
                return subprocess.Popen([argv[0], "-c", "import time; time.sleep(25)"], **kw)
            assert wajib_cek.popup({{"id": "x"}}, luncurkan=luncurkan)
            print("induk selesai")
        """), encoding="utf-8")
        mulai = time.monotonic()
        r = subprocess.run([sys.executable, str(skrip)], capture_output=True, text=True, timeout=60)
        lama = time.monotonic() - mulai
        assert r.returncode == 0 and "induk selesai" in r.stdout, (r.stdout, r.stderr)
        # batas longgar (< lama tidur proses jendela): PC yang sedang sibuk bisa butuh >6 dtk cuma untuk
        # memulai Python; kalau pemanggil benar-benar menunggu jendela, lama >= 25 dtk.
        assert lama < 20, f"pemanggil tertahan {lama:.1f} detik"


def uji_main_popup_dan_tanpa_popup():
    with mock.patch.object(wd, "tampilkan") as tampil, mock.patch.object(w, "jalankan") as jalan:
        assert w.main(["--popup", '{"id": "halo"}']) == 0
        assert tampil.call_args.args == ({"id": "halo"},) and not jalan.called
    # --tanpa-popup: hanya cek angka, tidak memunculkan apa pun TERMASUK di UI web
    with mock.patch.object(w, "jalankan", return_value=None) as jalan:
        assert w.main(["--judul", "X", "--tanpa-popup"]) == 1
        kw = jalan.call_args.kwargs
        assert jalan.call_args.args == ("X",) and kw["tampil_popup"]({}) and kw["simpan_hasil"]({})
    with mock.patch.object(w, "jalankan", return_value={}) as jalan:
        assert w.main([]) == 0 and jalan.call_args.kwargs == {}


# ---------- jendela desktop (tkinter asli, disembunyikan) ----------

@contextmanager
def _tk_sembunyi():
    """Jendela dibuat sungguhan tapi disembunyikan sejak awal supaya tidak muncul di layar."""
    import tkinter as tk

    class TkSembunyi(tk.Tk):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.withdraw()

        def lift(self, *a):
            pass

    with mock.patch.object(tk, "Tk", TkSembunyi), \
            mock.patch.object(wd, "_kedip_taskbar", lambda root: None):
        yield


def _jendela(data, bunyi=lambda: None, **kw):
    with _tk_sembunyi():
        return wd.buat_jendela(data, bunyi=bunyi, **kw)


def _jalankan_tk(root, detik) -> bool:
    """Putar event loop selama `detik`; False kalau jendela menutup dirinya."""
    import tkinter as tk

    selesai = time.monotonic() + detik
    while time.monotonic() < selesai:
        try:
            root.update()
            root.winfo_exists()
        except tk.TclError:
            return False
        time.sleep(0.02)
    return True


def uji_jendela_desktop_jeda_baca_lalu_konfirmasi():
    if os.name != "nt":
        return
    _bersihkan()
    data = _hasil(batas_hari_ini=12)
    w.simpan(data)
    with mock.patch.object(wd, "TUNGGU_TOMBOL_S", 1):
        root = _jendela(data)
        assert str(root.tombol["state"]) == "disabled" and "Baca dulu" in root.tombol["text"]
        assert [a["text"] for a in root.angka] == ["12", "0"]
        assert root.attributes("-topmost") and not root.bind("<Return>")
        root.tombol.invoke()                                  # tombol mati: tidak berefek
        root.tk.call(root.protocol("WM_DELETE_WINDOW"))       # X selama jeda baca: diabaikan
        assert root.winfo_exists() and not w.sudah_dikonfirmasi(data["id"])
        assert _jalankan_tk(root, 1.6)
        assert str(root.tombol["state"]) == "normal" and root.tombol["text"] == wd.LABEL_TOMBOL
        root.tombol.invoke()
    assert w.sudah_dikonfirmasi(data["id"])


def uji_jendela_desktop_menutup_diri():
    if os.name != "nt":
        return
    for aksi in ("dikonfirmasi_di_web", "ada_hasil_baru"):
        _bersihkan()
        data = _hasil(kemarin=1)
        w.simpan(data)
        assert not wd.harus_ditutup(data)
        with mock.patch.object(wd, "JEDA_CEK_MS", 100):
            root = _jendela(data)
            assert _jalankan_tk(root, 0.4), aksi
            if aksi == "dikonfirmasi_di_web":
                w.konfirmasi(data["id"])
            else:
                baru = _hasil(kemarin=2)
                baru["epoch"] = data["epoch"] + 1
                w.simpan(baru)
            assert wd.harus_ditutup(data)
            assert _jalankan_tk(root, 2) is False, aksi
    _bersihkan()
    assert not wd.harus_ditutup(data)             # file hasil hilang: jangan tutup sendiri
    w.simpan(_hasil())
    data["epoch"] = time.time() + 100             # hasil lain yang LEBIH LAMA tidak menutup
    assert not wd.harus_ditutup(data)


def uji_jendela_desktop_semua_tingkat_dan_layar_pendek():
    if os.name != "nt":
        return
    h = w.hitung([], SEKARANG)
    rincian = {label: 1111 for _, label in w.TAB_BELUM_DIPROSES}     # semua status terisi
    h.update(batas_hari_ini=12345, lewat_batas=999, kemarin=4321, sebelum_kemarin=77,
             tanpa_batas=88, total=20000, rincian_batas=rincian, rincian_kemarin=rincian,
             kirim=_kirim(batas=55555, tanpa_resi=44, nol=333, nol_baru=22))
    kasus = [w.susun("EVENT - TIPE 2", SEKARANG, h), w.susun("", SEKARANG, sebab="x" * 900),
             _hasil(), _hasil(tanpa_batas=3)]
    for data in kasus:
        w.simpan(data)
        root = _jendela(data, maks_tinggi=5000)
        assert root.kepala["bg"] in wd.WARNA[data["level"]], data["level"]
        if data["level"] == "gagal":
            assert [a["text"] for a in root.angka] == ["?", "?"]
        root.update_idletasks()
        biasa = root.winfo_reqheight()
        root.destroy()
        # layar lebih pendek dari kebutuhan: huruf dikecilkan supaya tombol tetap muat
        root = _jendela(data, maks_tinggi=biasa + wd.RUANG_BINGKAI - 1)
        root.update_idletasks()
        assert root.winfo_reqheight() < biasa, (data["level"], root.winfo_reqheight(), biasa)
        root.destroy()


def uji_bunyi_hanya_diulang_untuk_bahaya_dan_gagal():
    if os.name != "nt":
        return
    for data, minimal, maksimal in ((_hasil(kemarin=1), 3, wd.MAKS_ALARM),
                                    (_hasil(tanpa_batas=1), 1, 1), (_hasil(), 0, 0)):
        w.simpan(data)
        bunyi = []
        with mock.patch.object(wd, "JEDA_ALARM_MS", 50):
            root = _jendela(data, bunyi=lambda: bunyi.append(1))
            _jalankan_tk(root, 1.2)
        assert minimal <= len(bunyi) <= maksimal, (data["level"], len(bunyi))
        root.destroy()


def uji_jendela_gagal_dibuat_pakai_messagebox():
    data = _hasil(kemarin=1)
    with mock.patch.object(wd, "buat_jendela", side_effect=RuntimeError("tanpa tk")), \
            mock.patch.object(wd, "_messagebox") as kotak:
        wd.tampilkan(data)
    assert kotak.call_args.args == (data,)
    with mock.patch("ctypes.windll", create=True) as windll:
        w.simpan(data)
        wd._messagebox(data)
    teks = windll.user32.MessageBoxW.call_args.args[1]
    assert "KEMARIN (25/11): 1" in teks and data["pesan"] in teks
    assert "(26/11): ?" in w.teks_log(w.susun("", SEKARANG, sebab="x"))


# ---------- UI web ----------

def uji_server_ui_endpoint_wajib_cek():
    _bersihkan()
    server = su.ThreadingHTTPServer(("127.0.0.1", 0), su.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    dasar = f"http://127.0.0.1:{server.server_address[1]}"

    def panggil(path, data=None, tipe="application/json", host=None):
        req = urllib.request.Request(dasar + path, method="GET" if data is None else "POST",
                                     data=None if data is None else json.dumps(data).encode())
        if data is not None:
            req.add_header("Content-Type", tipe)
        if host:
            req.add_header("Host", host)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    try:
        assert panggil("/api/wajib-cek") == (200, {"data": None})
        data = _hasil(datetime.now(WIB), kemarin=4)
        w.simpan(data)
        assert panggil("/api/wajib-cek") == (200, {"data": data})
        k = "/api/wajib-cek/konfirmasi"
        assert panggil("/api/wajib-cek", host="jahat.example")[0] == 403
        assert panggil(k, {"id": data["id"]}, host="jahat.example")[0] == 403
        assert panggil(k, {"id": data["id"]}, tipe="text/plain")[0] == 404
        for salah in ({"x": 1}, {"id": 5}, {"id": ""}, [1]):
            assert panggil(k, salah)[0] == 400, salah
        assert panggil(k, {"id": "bukan"}) == (200, {"ok": False})
        assert panggil("/api/wajib-cek")[1]["data"]["id"] == data["id"]
        assert panggil(k, {"id": data["id"]}) == (200, {"ok": True})
        assert panggil("/api/wajib-cek") == (200, {"data": None})
    finally:
        server.shutdown()
        server.server_close()


def uji_halaman_ui_punya_pop_up_wajib_cek():
    """Penjaga statis; perilaku di browser (tampil, tak bisa ditutup Esc/latar, sinkron) diuji manual."""
    html = su.HTML_UI.read_text(encoding="utf-8")
    for perlu in ('id="wc"', 'role="alertdialog"', "'/api/wajib-cek'", "'/api/wajib-cek/konfirmasi'",
                  "setInterval(cekWajib", "SUDAH SAYA CEK", "popup_desktop===false"):
        assert perlu in html, perlu
    for kunci in _hasil():           # kunci data dari susun() benar-benar dipakai JS
        if kunci not in ("epoch", "tanggal"):
            assert f"d.{kunci}" in html, kunci
    for kunci in _hasil()["kartu"][0]:
        assert f"k.{kunci}" in html, kunci
    for kunci in _hasil(kirim=_kirim(batas=1))["kirim"]:
        assert f"d.kirim.{kunci}" in html, kunci


def uji_rekap_waktu_memanggil_wajib_cek_paling_akhir():
    """Satu-satunya pemicu: rekap_waktu.py (dipanggil menu konsol & job UI di akhir tiap TIPE)."""
    urutan = []
    modul = (rekap_waktu.peringatan_picklist, rekap_waktu.peringatan_resi,
             rekap_waktu.peringatan_gagal, rekap_waktu.peringatan_sisa)
    patch = [mock.patch.object(m, "cetak", lambda *a, **k: urutan.append("peringatan")) for m in modul]
    patch += [mock.patch.object(m, "atur_folder", lambda *a: None) for m in modul]
    patch += [mock.patch.object(m, "baca_sejak", lambda *a: []) for m in modul if hasattr(m, "baca_sejak")]
    patch += [mock.patch.object(rekap_waktu.peringatan_gagal, "baca_belum_pulih", lambda *a: []),
              mock.patch.object(w, "jalankan", lambda judul: urutan.append(f"wajib:{judul}")),
              mock.patch.object(sys, "argv", ["rekap_waktu.py", "EVENT - MALAM", "A:1:2"]),
              mock.patch("builtins.print")]
    for p in patch:
        p.start()
    try:
        rekap_waktu.main()
    finally:
        mock.patch.stopall()
    assert urutan == ["peringatan"] * 4 + ["wajib:EVENT - MALAM"], urutan


def uji_rekap_error_wajib_cek_tetap_dipanggil():
    dipanggil = []
    with mock.patch.object(w, "jalankan", dipanggil.append), \
            mock.patch.object(rekap_waktu.peringatan_sisa, "cetak", side_effect=OSError("uji")), \
            mock.patch.object(sys, "argv", ["rekap_waktu.py", "TIPE 3", "A:1:2"]), \
            mock.patch("builtins.print"):
        try:
            rekap_waktu.main()
        except OSError:
            pass
    assert dipanggil == ["TIPE 3"]
    dipanggil.clear()
    with mock.patch.object(w, "jalankan", dipanggil.append), \
            mock.patch.object(sys, "argv", ["rekap_waktu.py", "TIPE 3", "argumen-rusak"]), \
            mock.patch("builtins.print"):
        try:
            rekap_waktu.main()
        except ValueError:
            pass
    assert dipanggil == ["TIPE 3"]


def uji_menu_konsol_ctrl_c_dan_coba_ulang_error():
    panggilan = []

    def jalankan(argumen, env):
        panggilan.append((argumen, env))
        if len(panggilan) == 2:
            raise KeyboardInterrupt
        return 0

    try:
        mk.jalankan_tipe("TIPE 3", False, "x/1", jalankan=jalankan, cetak=lambda *a: None)
    except KeyboardInterrupt:
        pass
    else:
        raise AssertionError("Ctrl+C harus diteruskan")
    assert len(panggilan) == 3 and panggilan[-1][0] == w.perintah("TIPE 3 (DIHENTIKAN)"), panggilan[-1]
    assert all(env[w.ENV_PEMANGGIL] == "1" for _, env in panggilan)
    panggilan.clear()
    with mock.patch.object(mk.coba_ulang, "jalankan", side_effect=RuntimeError("rusak")):
        mk.jalankan_tipe("TIPE 3", False, "x/1", cetak=lambda *a: None,
                         jalankan=lambda a, env: panggilan.append((a, env)) or 0)
    assert Path(panggilan[-1][0][1]).name == "rekap_waktu.py"


def _job_ui(luncur, hentikan_saat=None):
    """Jalankan job UI dengan proses tiruan; kembalikan keadaan akhir."""
    jh._job = jh._proses = None
    with mock.patch.object(jh, "_luncurkan", luncur), \
            mock.patch.object(jh, "_sesi_label", return_value="x/1"), \
            mock.patch.object(jh.transfer_stok, "pesan", return_value=None), \
            mock.patch.object(jh.coba_ulang, "jalankan", side_effect=RuntimeError("rusak")):
        jh.mulai(["Recheck stok", "Sampel TikTok (nilai 0)"], "TIPE 3")
        batas = time.monotonic() + 30
        dihentikan = False
        while jh.keadaan()["status"] == "jalan" and time.monotonic() < batas:
            if hentikan_saat and not dihentikan and hentikan_saat(jh.keadaan()):
                assert jh.hentikan() is True
                dihentikan = True
            time.sleep(0.05)
    return jh.keadaan()


def _proses_palsu(kode):
    return subprocess.Popen([sys.executable, "-c", kode], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8")


def uji_job_ui_dihentikan_tetap_wajib_cek_dan_klik_kedua_tidak_mematikannya():
    for titik in ("--recheck-stok", "rekap_waktu.py"):      # saat langkah, dan saat rekap
        panggilan = []

        def luncur(argumen, env, titik=titik):
            panggilan.append((argumen, env))
            if any(titik in a for a in argumen):
                return _proses_palsu("import time; print('mulai', flush=True); time.sleep(30)")
            if "--judul" in argumen:     # WAJIB CEK: klik Hentikan kedua tidak boleh mematikannya
                return _proses_palsu("import time; print('cek', flush=True); time.sleep(1.5); "
                                     "print('cek tuntas')")
            return _proses_palsu("print('ok')")

        def saat(k, tanda=[]):
            return "mulai" in k["lines"]

        jh._job = jh._proses = None
        with mock.patch.object(jh, "_luncurkan", luncur), \
                mock.patch.object(jh, "_sesi_label", return_value="x/1"), \
                mock.patch.object(jh.transfer_stok, "pesan", return_value=None), \
                mock.patch.object(jh.coba_ulang, "jalankan", return_value=(0, 0)):
            jh.mulai(["Recheck stok", "Sampel TikTok (nilai 0)"], "TIPE 3")
            batas = time.monotonic() + 40
            while "mulai" not in jh.keadaan()["lines"] and time.monotonic() < batas:
                time.sleep(0.05)
            assert jh.hentikan() is True
            while "cek" not in jh.keadaan()["lines"] and time.monotonic() < batas:
                time.sleep(0.05)
            assert jh.hentikan() is True                     # klik kedua selagi WAJIB CEK jalan
            while jh.keadaan()["status"] == "jalan" and time.monotonic() < batas:
                time.sleep(0.05)
        k = jh.keadaan()
        assert k["status"] == "dihentikan" and "cek tuntas" in k["lines"], (titik, k["lines"])
        assert panggilan[-1][0] == w.perintah("TIPE 3 (DIHENTIKAN)"), (titik, panggilan[-1])
        assert all(env[w.ENV_PEMANGGIL] == "1" for _, env in panggilan)


def uji_job_ui_coba_ulang_error_tetap_rekap():
    panggilan = []

    def luncur(argumen, env):
        panggilan.append(argumen)
        return _proses_palsu("print('ok')")

    k = _job_ui(luncur)
    assert k["status"] == "selesai" and Path(panggilan[-1][1]).name == "rekap_waktu.py", k
    assert not any("--judul" in a for a in panggilan)       # tidak dobel kalau tidak dihentikan


def uji_server_download_ulang_dan_pulih_memunculkan_wajib_cek():
    panggilan = []

    def luncur(argumen, env):
        panggilan.append((argumen, env))
        return _proses_palsu("print('keluaran')")

    item = {"picklist": "PICK-1", "nama": "x", "sesi": "2026-11-26/1"}
    with mock.patch.object(su.jh, "_luncurkan", luncur):
        job = {"status": "jalan", "lines": [], "total": 2, "maju": 0, "gagal": 0}
        su._kerjakan_lanjut(job, [item, {**item, "picklist": "PICK-2"}])
        assert job["status"] == "selesai" and len(panggilan) == 4
        assert "--upload-iresis" in panggilan[-2][0]
        assert panggilan[-1][0] == w.perintah("Download ulang")    # SEKALI, sesudah semua
        assert all(env[w.ENV_PEMANGGIL] == "1" for _, env in panggilan)
        for mode, jumlah in (("jalankan", 2), ("cek", 1)):          # mode uji: tanpa pop up
            panggilan.clear()
            job = {"mode": mode, "status": "jalan", "lines": [], "hasil": {}, "aktif": {},
                   "tahap": {}, "maju": 0, "folder": None, "kode": None}
            su._kerjakan_pulih(job, ["python", "main.py", "--pulihkan-sesi", "x/1"])
            assert job["status"] == "selesai" and len(panggilan) == jumlah, (mode, panggilan)
            if mode == "jalankan":
                assert panggilan[-1][0] == w.perintah("Pemulihan sesi")


def uji_server_download_ulang_upload_iresis_gagal_ditandai():
    def luncur(argumen, env):
        kode = 1 if "--upload-iresis" in argumen else 0
        return _proses_palsu(f"raise SystemExit({kode})")

    item = {"picklist": "PICK-1", "nama": "x", "sesi": "2026-11-26/1"}
    with mock.patch.object(su.jh, "_luncurkan", luncur):
        job = {"status": "jalan", "lines": [], "total": 1, "maju": 0, "gagal": 0}
        su._kerjakan_lanjut(job, [item])
    assert job["status"] == "gagal" and job["gagal"] == 0 and job["iresis_gagal"] is True, job


def uji_main_dijalankan_langsung():
    def args(**kw):
        dasar = dict(jalankan=False, lanjut=None, upload_iresis=False, pulihkan_sesi=None,
                     resi_susulan=False)
        return type("A", (), {**dasar, **kw})()

    assert m.judul_wajib_cek(args()) is None                              # mode uji
    assert m.judul_wajib_cek(args(jalankan=True, upload_iresis=True)) is None
    assert m.judul_wajib_cek(args(pulihkan_sesi="x/1")) is None
    assert m.judul_wajib_cek(args(jalankan=True)) == "main.py"
    assert m.judul_wajib_cek(args(lanjut="PICK-9")) == "download ulang PICK-9"
    assert m.judul_wajib_cek(args(jalankan=True, pulihkan_sesi="x/1")) == "pemulihan sesi"
    assert m.judul_wajib_cek(args(jalankan=True, resi_susulan=True)) == "resi susulan"

    for judul, di_menu, galat, harapan in (("main.py", False, None, ["main.py"]),
                                           ("main.py", True, None, []), (None, False, None, []),
                                           ("main.py", False, RuntimeError, ["main.py"]),
                                           ("main.py", False, KeyboardInterrupt, ["main.py"])):
        dipanggil = []

        def tiruan(galat=galat):
            if galat:
                raise galat()
            return 3

        env = {w.ENV_PEMANGGIL: "1" if di_menu else ""}
        with mock.patch.object(m, "main", tiruan), mock.patch.object(w, "jalankan", dipanggil.append), \
                mock.patch.object(m, "_judul_wajib_cek", judul), mock.patch.dict(os.environ, env):
            try:
                assert m.jalankan_cli() == 3
            except (RuntimeError, KeyboardInterrupt):
                assert galat
        assert dipanggil == harapan, (judul, di_menu, galat, dipanggil)
    sumber = (SRC / "main.py").read_text(encoding="utf-8")
    assert "sys.exit(jalankan_cli())" in sumber


def main() -> int:
    daftar = [v for k, v in globals().items() if k.startswith("uji_") and callable(v)]
    for uji in daftar:
        uji()
        print(f"  OK {uji.__name__}")
    print(f"SEMUA {len(daftar)} UJI WAJIB CEK LULUS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
