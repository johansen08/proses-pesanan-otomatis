"""Tes pemutus arus Jubelio (tanpa jaringan). Jalankan: .venv\\Scripts\\python tests\\test_pemutus_arus.py"""
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import requests  # noqa: E402

import pemutus_arus as pa  # noqa: E402
import proses_label as pl  # noqa: E402


class Resp:
    def __init__(self, status=200, teks=""):
        self.status_code, self.text = status, teks

    def json(self):
        return {}


class Jam:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def buat(**kw):
    jam, tidur_log = Jam(), []

    def tidur(d):
        tidur_log.append(d)
        jam.t += d
    return pa.PemutusArus(jam=jam, tidur=tidur, **kw), jam, tidur_log


def test_galat_server_tidak_termasuk_data_ganda():
    assert pa.galat_server(Resp(500, "Internal Server Error"))
    assert pa.galat_server(Resp(503, "no content"))
    assert not pa.galat_server(Resp(500, "An internal server error occurred | 23505 | Internal"))
    assert not pa.galat_server(Resp(404))
    assert not pa.galat_server(Resp(200))


def test_normal_tidak_menahan():
    p, jam, tidur = buat()
    for _ in range(50):
        p.jalankan(lambda: Resp(200))
    assert p.state == pa.TUTUP and tidur == []


def test_galat_sesekali_tidak_membuka():
    p, jam, tidur = buat()
    for i in range(60):
        p.jalankan(lambda i=i: Resp(500 if i % 10 == 0 else 200, "x"))     # 10% galat
    assert p.state == pa.TUTUP


def test_buka_tahan_lalu_pulih():
    p, jam, tidur = buat()
    for _ in range(pa.AMBANG):
        p.jalankan(lambda: Resp(500, "boom"))
    assert p.state == pa.BUKA and p.sakit
    # request berikut ditahan jeda_awal lalu jadi uji coba; sukses -> tutup
    p.jalankan(lambda: Resp(200))
    assert tidur == [pa.JEDA_AWAL_S], tidur
    assert p.state == pa.TUTUP and p.jumlah_buka == 0


def test_uji_coba_gagal_jeda_berlipat_dan_dibatasi():
    p, jam, tidur = buat()
    for _ in range(pa.AMBANG):
        p.jalankan(lambda: Resp(503))
    p.jalankan(lambda: Resp(503))           # uji coba gagal -> buka lagi, jeda 40
    p.jalankan(lambda: Resp(503))           # gagal -> 80
    p.jalankan(lambda: Resp(503))           # gagal -> 120 (maks)
    p.jalankan(lambda: Resp(503))           # tetap 120
    assert tidur == [20, 40, 80, 120], tidur
    p.jalankan(lambda: Resp(200))
    assert p.state == pa.TUTUP


def test_timeout_jaringan_dihitung_dan_dilempar_ulang():
    p, jam, tidur = buat()

    def putus():
        raise requests.exceptions.ReadTimeout("t")
    for _ in range(pa.AMBANG):
        try:
            p.jalankan(putus)
            raise AssertionError("harus melempar")
        except requests.exceptions.ReadTimeout:
            pass
    assert p.state == pa.BUKA


def test_jendela_geser_membuang_galat_lama():
    p, jam, tidur = buat()
    for _ in range(pa.AMBANG - 1):
        p.jalankan(lambda: Resp(500, "x"))
    jam.t += pa.JENDELA_S + 1
    p.jalankan(lambda: Resp(500, "x"))
    assert p.state == pa.TUTUP


def test_batas_bersamaan_saat_uji_coba():
    p, jam, tidur = buat(maks_saat_sakit=2)
    for _ in range(pa.AMBANG):
        p.jalankan(lambda: Resp(500, "x"))
    aktif, puncak, lock = [0], [0], threading.Lock()
    lepas = threading.Event()

    def lambat():
        with lock:
            aktif[0] += 1
            puncak[0] = max(puncak[0], aktif[0])
        lepas.wait(0.2)
        with lock:
            aktif[0] -= 1
        return Resp(503)        # uji coba gagal terus -> state tetap sakit
    ts = [threading.Thread(target=lambda: p.jalankan(lambat)) for _ in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert puncak[0] <= 2, puncak


def test_klien_timeout_pendek_saat_sakit_hanya_untuk_request_baca():
    class Sesi:
        def __init__(self):
            self.timeouts = []

        def get(self, url, **kw):
            self.timeouts.append(("get", kw["timeout"]))
            return Resp(200)

        def post(self, url, **kw):
            self.timeouts.append(("post", kw["timeout"]))
            return Resp(200)
    s = Sesi()
    k = pl.Klien("T", sesi=s, tidur=lambda d: None)
    k._kirim(s.get, "http://x", timeout=60)
    k._kirim(s.post, "http://x", timeout=120, idempoten=False)
    assert s.timeouts == [("get", 60), ("post", 120)]
    k.pemutus.state = pa.SETENGAH
    k._kirim(s.get, "http://x", timeout=60)
    k._kirim(s.post, "http://x", timeout=120, idempoten=False)
    assert s.timeouts[2:] == [("get", pa.TIMEOUT_SAAT_SAKIT_S), ("post", 120)], s.timeouts


def test_klien_5xx_beruntun_membuka_pemutus_tanpa_menunggu_sungguhan():
    class Sesi:
        def get(self, url, **kw):
            return Resp(500, "Internal Server Error")
    tidur = []
    k = pl.Klien("T", sesi=Sesi(), tidur=tidur.append)
    for _ in range(pa.AMBANG + 2):
        k._kirim(k.sesi.get, "http://x", timeout=60)
    assert k.pemutus.total_buka >= 1 and tidur, (k.pemutus.total_buka, tidur)


def test_buka_dan_pulih_dicatat_ke_metrik():
    import tempfile

    import metrik
    with tempfile.TemporaryDirectory() as tmp:
        metrik.atur_folder(Path(tmp))
        try:
            p, jam, tidur = buat()
            for _ in range(pa.AMBANG):
                p.jalankan(lambda: Resp(500, "boom"))
            p.jalankan(lambda: Resp(200))
            kej = [(k["jenis"], k["nama"], k["ok"]) for k in metrik.baca(folder=Path(tmp))]
        finally:
            metrik.atur_folder(None)
    assert ("pemutus", "buka", False) in kej and ("pemutus", "pulih", True) in kej, kej


if __name__ == "__main__":
    for nama, fn in sorted(globals().items()):
        if nama.startswith("test_") and callable(fn):
            fn()
    print("OK")
