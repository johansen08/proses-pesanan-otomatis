"""Uji jaringan.py (ketahanan koneksi putus sesaat) + pemakaiannya di Klien (pembuatan picklist).

Tidak menyentuh jaringan sungguhan: probe koneksi, waktu, dan tidur ditiru.
Jalankan:  .venv\\Scripts\\python tests\\test_jaringan.py
"""
import json
import socket
import sys
import tempfile
from pathlib import Path

import requests
import urllib3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import jaringan  # noqa: E402
import proses_label as pl  # noqa: E402

jaringan.probe_bawaan = lambda targets=None: True      # tes tidak boleh menyentuh jaringan sungguhan


class Jam:
    """Jam palsu: tidur() memajukan waktu, jadi batas 120 detik teruji tanpa menunggu sungguhan."""

    def __init__(self):
        self.t = 0.0
        self.tidur_log = []

    def __call__(self):
        return self.t

    def tidur(self, d):
        self.tidur_log.append(d)
        self.t += d


def _putus_setelah_terkirim():
    return requests.exceptions.ConnectionError(
        urllib3.exceptions.ProtocolError("Connection aborted.", ConnectionResetError(10054, "reset")))


def _gagal_menyambung():
    return requests.exceptions.ConnectionError(
        urllib3.exceptions.NewConnectionError(None, "Failed to establish a new connection"))


# ------------------------------------------------------------------ klasifikasi galat
def uji_belum_terkirim_membedakan_gagal_menyambung_dari_putus_di_tengah():
    assert jaringan.belum_terkirim(_gagal_menyambung())
    assert jaringan.belum_terkirim(requests.exceptions.ConnectTimeout("t"))
    assert jaringan.belum_terkirim(requests.exceptions.ConnectionError(socket.gaierror(11001, "dns")))
    assert not jaringan.belum_terkirim(requests.exceptions.ReadTimeout("t"))
    assert not jaringan.belum_terkirim(_putus_setelah_terkirim())
    assert not jaringan.belum_terkirim(requests.exceptions.ChunkedEncodingError("terpotong"))
    print("  belum_terkirim: gagal menyambung/DNS = pasti belum terkirim; read timeout/reset = tidak pasti")


# ------------------------------------------------------------------ retry GET (idempoten)
def uji_putus_sesaat_lalu_pulih_diulang_dan_dicatat():
    jam, hasil_panggil = Jam(), []

    def panggil():
        hasil_panggil.append(1)
        if len(hasil_panggil) <= 2:
            raise _putus_setelah_terkirim()
        return "ok"

    with tempfile.TemporaryDirectory() as d:
        jaringan.atur_folder(Path(d))
        assert jaringan.kirim_tahan_putus(panggil, nama="uji", tidur=jam.tidur, jam=jam) == "ok"
        assert len(hasil_panggil) == 3 and len(jam.tidur_log) == 2, jam.tidur_log
        # backoff bertahap: 2 lalu 4 detik (+ jitter maks 20%)
        assert 2 <= jam.tidur_log[0] <= 2.41 and 4 <= jam.tidur_log[1] <= 4.81, jam.tidur_log
        baris = [json.loads(x) for x in (Path(d) / "gangguan_jaringan.jsonl").read_text("utf-8").splitlines()]
        assert [b["hasil"] for b in baris] == ["pulih"] and baris[0]["percobaan"] == 3, baris
        assert jaringan.baca_sejak(0)[0]["nama"] == "uji"
        jaringan._file_catatan = None       # jangan menulis catatan ke folder sementara yang akan dihapus
    print("  putus sesaat 2x lalu pulih -> diulang dengan backoff bertahap, episode dicatat")


def uji_menyerah_setelah_maks_coba():
    jam, n = Jam(), []

    def panggil():
        n.append(1)
        raise requests.exceptions.ReadTimeout("lambat")

    try:
        jaringan.kirim_tahan_putus(panggil, tidur=jam.tidur, jam=jam, maks_coba=4, batas_s=10 ** 6)
    except requests.exceptions.ReadTimeout:
        assert len(n) == 4
    else:
        raise AssertionError("seharusnya melempar galat asli")
    print("  gangguan terus-menerus -> galat asli dilempar setelah maks_coba")


def uji_batas_tunggu_total_120_detik_dan_menunggu_koneksi_pulih():
    jam, n = Jam(), []
    mati_sampai = 70.0           # internet mati 70 detik

    def panggil():
        n.append(jam.t)
        if jam.t < mati_sampai:
            raise _gagal_menyambung()
        return "ok"

    hidup = lambda targets=None: jam.t >= mati_sampai       # noqa: E731
    assert jaringan.kirim_tahan_putus(panggil, tidur=jam.tidur, jam=jam, probe=hidup, maks_coba=3) == "ok"
    assert len(n) == 2 and n[-1] >= mati_sampai, n          # menunggu pulih TIDAK memakai jatah percobaan

    # mati selamanya: berhenti menunggu pada batas 120 detik (bukan menggantung)
    jam2 = Jam()

    def selalu_mati():
        raise _gagal_menyambung()

    try:
        jaringan.kirim_tahan_putus(selalu_mati, tidur=jam2.tidur, jam=jam2,
                                   probe=lambda targets=None: False)
    except requests.exceptions.ConnectionError:
        assert jaringan.BATAS_TUNGGU_S <= jam2.t <= jaringan.BATAS_TUNGGU_S + 20, jam2.t
    else:
        raise AssertionError
    print("  internet mati 70 dtk -> ditunggu lalu lanjut; mati terus -> menyerah di ~120 dtk")


# ------------------------------------------------------------------ request tulis
def uji_request_tulis_putus_setelah_terkirim_tidak_diulang_buta():
    n = []

    def panggil():
        n.append(1)
        raise _putus_setelah_terkirim()

    try:
        jaringan.kirim_tahan_putus(panggil, idempoten=False, tidur=lambda s: None)
    except jaringan.HasilTidakPasti:
        assert len(n) == 1, n
    else:
        raise AssertionError
    print("  tulis + putus setelah terkirim -> HasilTidakPasti, hanya 1x dikirim")


def uji_request_tulis_gagal_menyambung_aman_diulang():
    n = []

    def panggil():
        n.append(1)
        if len(n) < 3:
            raise _gagal_menyambung()
        return "ok"

    assert jaringan.kirim_tahan_putus(panggil, idempoten=False, tidur=lambda s: None) == "ok"
    assert len(n) == 3
    print("  tulis + gagal menyambung (pasti belum terkirim) -> aman diulang")


# ------------------------------------------------------------------ Klien: buat picklist
class SesiPicklist:
    """post picklist: urutan hasil per panggilan (galat = dilempar, Resp = dikembalikan)."""

    def __init__(self, urutan):
        self.urutan = list(urutan)
        self.jumlah_post = 0

    def post(self, url, **kw):
        self.jumlah_post += 1
        x = self.urutan.pop(0)
        if isinstance(x, BaseException):
            raise x
        return x

    def get(self, url, **kw):
        return Resp(404, {})


class Resp:
    def __init__(self, status=200, data=None, teks=None):
        self.status_code, self._data = status, data
        self.text = teks if teks is not None else json.dumps(data)
        self.content = self.text.encode()
        self.headers = {}

    def json(self):
        return self._data


ITEMS = [{"salesorder_detail_id": 1, "item_id": 1, "location_id": 1, "qty_ordered": "1.0000",
          "salesorder_id": 11, "bundle_item_id": 0}]
BERHASIL = {"data": {"picks": [{"picklist_id": 5, "picklist_no": "PICK-0005"}], "invalidSO": []}}


def _kirim(urutan, koneksi_pulih=True):
    sesi = SesiPicklist(urutan)
    k = pl.Klien("TKN", sesi=sesi, tidur=lambda s: None)
    asli = (pl.peringatan_picklist.periksa_nomor, jaringan.probe_bawaan)
    pl.peringatan_picklist.periksa_nomor = lambda *a, **kw: None
    jaringan.probe_bawaan = lambda targets=None: koneksi_pulih
    k.tunggu_koneksi = lambda batas_s=None: koneksi_pulih       # jangan menunggu 120 dtk sungguhan
    try:
        return sesi, pl._kirim_picklist(k, ITEMS, [11], 1, "ulangi")
    finally:
        pl.peringatan_picklist.periksa_nomor, jaringan.probe_bawaan = asli


def uji_picklist_putus_belum_terbentuk_diulang_sekali_dan_berhasil():
    sesi, hasil = _kirim([_putus_setelah_terkirim(), Resp(200, BERHASIL)])
    assert hasil == (5, "PICK-0005", [11]) and sesi.jumlah_post == 2, (hasil, sesi.jumlah_post)
    print("  buat picklist: putus, ternyata belum terbentuk -> cek status (kirim ulang) berhasil")


def uji_picklist_putus_padahal_sudah_terbentuk_tidak_ganda():
    tolak = Resp(400, None, teks=f"Pesanan {pl.PESAN_SUDAH_DIPAKAI}")
    try:
        _kirim([_putus_setelah_terkirim(), tolak])
    except pl.ProsesError as e:
        assert "SUDAH terbentuk" in str(e), e
    else:
        raise AssertionError("seharusnya ProsesError (picklist mungkin sudah terbentuk)")
    print("  buat picklist: putus, pesanan kini sudah dipakai -> ProsesError jelas, tidak membuat ganda")


def uji_picklist_koneksi_tak_pulih_tidak_mengirim_ulang():
    sesi = None
    try:
        sesi, _ = _kirim([_putus_setelah_terkirim(), Resp(200, BERHASIL)], koneksi_pulih=False)
    except pl.ProsesError as e:
        assert "MUNGKIN sudah terbentuk" in str(e), e
    else:
        raise AssertionError
    print("  buat picklist: koneksi tak pulih -> berhenti dengan peringatan, tidak kirim ulang")


def uji_gagal_menyambung_saat_buat_picklist_diulang_langsung():
    sesi, hasil = _kirim([_gagal_menyambung(), Resp(200, BERHASIL)])
    assert hasil[0] == 5 and sesi.jumlah_post == 2
    print("  buat picklist: gagal menyambung -> diulang langsung (pasti belum terkirim)")


if __name__ == "__main__":
    for nama, f in list(globals().items()):
        if nama.startswith("uji_"):
            print(nama)
            f()
    print("SEMUA UJI LULUS")
