"""Uji penjaga_tes.py + bagian murni jalankan_semua.py (snapshot/bandingkan): pastikan penjaga BENAR-BENAR
memblokir jaringan & penulisan ke data asli, dan tidak mengganggu tulis di folder sementara / loopback.

Aman dijalankan: tidak ada koneksi nyata (yang dicoba justru harus diblokir) dan penjaga dilepas lagi di akhir.
Jalankan:  .venv\\Scripts\\python tests\\test_penjaga_tes.py
"""
import os
import socket
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import jalankan_semua as js  # noqa: E402
import penjaga_tes as pg  # noqa: E402


class Dipasang:
    def __init__(self, drive=None):
        self.drive = drive

    def __enter__(self):
        pg.pasang(drive=self.drive)
        return pg

    def __exit__(self, *a):
        pg.lepas()


def _harus_diblokir(f, *a):
    try:
        f(*a)
    except pg.PenjagaError:
        return
    raise AssertionError(f"seharusnya diblokir: {f.__name__}{a}")


def uji_jaringan_non_loopback_diblokir_dan_dicatat():
    with Dipasang() as g:
        for host in ("open.jubelio.com", "192.168.3.37", "8.8.8.8", "1.1.1.1"):
            _harus_diblokir(socket.getaddrinfo, host, 443)
            s = socket.socket()
            try:
                _harus_diblokir(s.connect, (host, 443))
            finally:
                s.close()
        _harus_diblokir(socket.create_connection, ("report-prod.jubelio.com", 443), 1)
        lap = g.laporan()
    assert len(lap["koneksi"]) >= 9 and any("open.jubelio.com" in x for x in lap["koneksi"]), lap
    print("  koneksi/DNS ke Jubelio, IRESIS (LAN), dan internet diblokir + dicatat")


def uji_loopback_tetap_boleh():
    with Dipasang() as g:
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        port = srv.getsockname()[1]
        diterima = []
        t = threading.Thread(target=lambda: diterima.append(srv.accept()[0].recv(4)))
        t.start()
        c = socket.create_connection(("127.0.0.1", port), 3)
        c.sendall(b"ping")
        c.close()
        t.join(3)
        srv.close()
        assert diterima == [b"ping"] and g.laporan()["koneksi"] == []
        socket.getaddrinfo("localhost", 80)
    print("  loopback (server_ui lokal) tetap berfungsi, tidak dihitung pelanggaran")


def uji_tulis_ke_data_asli_diblokir_semua_cara():
    with Dipasang() as g:
        targets = [ROOT / "logs" / "x.txt", ROOT / "data" / "x.xlsx", ROOT / "label-pengiriman" / "2000" / "x.pdf",
                   ROOT / ".env"]
        for t in targets:
            _harus_diblokir(open, t, "w")
            _harus_diblokir(open, t, "ab")
            _harus_diblokir(Path(t).write_text, "x")
            _harus_diblokir(Path(t).write_bytes, b"x")
            _harus_diblokir(os.replace, ROOT / "tmp-asal", t)
            _harus_diblokir(os.remove, t)
            _harus_diblokir(Path(t).unlink)
        _harus_diblokir(os.makedirs, ROOT / "label-pengiriman" / "2000-01-01" / "1")
        _harus_diblokir(Path(ROOT / "logs" / "baru").mkdir)
        _harus_diblokir(os.open, ROOT / "logs" / "y", os.O_CREAT | os.O_WRONLY)
        import shutil
        _harus_diblokir(shutil.rmtree, ROOT / "label-pengiriman")
        _harus_diblokir(shutil.copyfile, __file__, ROOT / "data" / "salinan")
        lap = g.laporan()
    assert len(lap["tulis"]) >= 25, len(lap["tulis"])
    assert not (ROOT / "logs" / "x.txt").exists() and not (ROOT / "data" / "x.xlsx").exists()
    print("  tulis/hapus/pindah/buat folder di logs, data, label-pengiriman, .env: diblokir lewat semua jalur")


def uji_folder_drive_dilindungi_dan_tulis_di_temp_tetap_boleh():
    with tempfile.TemporaryDirectory() as tmp:
        drive = Path(tmp) / "My Drive"
        (drive / "label-pengiriman").mkdir(parents=True)
        with Dipasang(drive):
            _harus_diblokir(open, drive / "label-pengiriman" / "z.zip", "wb")
            _harus_diblokir(os.makedirs, drive / "label-pengiriman" / "2000-01-01")
            bebas = Path(tmp) / "bebas" / "boleh.txt"           # di luar label-pengiriman Drive & di %TEMP%
            bebas.parent.mkdir(parents=True)
            bebas.write_text("ok", encoding="utf-8")
            os.replace(bebas, bebas.with_suffix(".bak"))
            assert bebas.with_suffix(".bak").read_text(encoding="utf-8") == "ok"
            with open(ROOT / "data" / "template" / "picklist-form-kosong.xlsx", "rb") as f:     # BACA tetap boleh
                assert f.read(2) == b"PK"
            assert open(ROOT / ".env", "r", encoding="utf-8")
    print("  folder label-pengiriman di Drive dilindungi; tulis di %TEMP% & baca data asli tetap boleh")


def uji_lepas_memulihkan_fungsi_asli():
    asli_open = open
    with Dipasang():
        assert open is not asli_open
    assert open is asli_open
    s = socket.socket()
    try:
        s.settimeout(0.5)
        try:
            s.connect(("127.0.0.1", 9))          # tidak diblokir lagi (ditolak OS, bukan penjaga)
        except OSError as e:
            assert not isinstance(e, pg.PenjagaError)
    finally:
        s.close()
    print("  lepas(): fungsi asli dipulihkan")


# ------------------------------------------------------------------ bagian murni runner
def uji_snapshot_dan_bandingkan_mendeteksi_tambah_hapus_ubah():
    with tempfile.TemporaryDirectory() as tmp:
        akar = Path(tmp) / "data"
        (akar / "sub").mkdir(parents=True)
        (akar / "a.txt").write_text("1", encoding="utf-8")
        (akar / "sub" / "b.txt").write_text("2", encoding="utf-8")
        s1 = js.snapshot([akar, Path(tmp) / "tidak-ada"])
        assert js.bandingkan(s1, js.snapshot([akar])) == {"ditambah": [], "dihapus": [], "berubah": []}
        (akar / "a.txt").write_text("1!", encoding="utf-8")
        (akar / "c.txt").write_text("3", encoding="utf-8")
        (akar / "sub" / "b.txt").unlink()
        d = js.bandingkan(s1, js.snapshot([akar]))
        assert [Path(x).name for x in d["berubah"]] == ["a.txt"]
        assert [Path(x).name for x in d["ditambah"]] == ["c.txt"]
        assert [Path(x).name for x in d["dihapus"]] == ["b.txt"]
    print("  snapshot SHA-256: perubahan isi, file baru, dan file hilang semuanya terdeteksi; tanpa perubahan = identik")


def uji_runner_menolak_tes_yang_menyentuh_data_asli():
    """Tes palsu yang mencoba menulis ke logs/ & membuka koneksi harus diblokir penjaga dan membuat runner gagal."""
    with tempfile.TemporaryDirectory() as tmp:
        palsu = Path(tmp) / "test_palsu.py"
        palsu.write_text(
            "import socket\n"
            "from pathlib import Path\n"
            f"ROOT = Path(r'{ROOT}')\n"
            "for f in (lambda: (ROOT / 'logs' / 'harus-diblokir.txt').write_text('x'),\n"
            "          lambda: socket.create_connection(('open.jubelio.com', 443), 1)):\n"
            "    try:\n        f()\n    except OSError:\n        pass\n"       # tes 'menelan' galat: tetap tercatat
            "print('selesai')\n", encoding="utf-8")
        h = js.jalankan_tes(palsu, None)
    assert h["kode"] == 0, h
    assert len(h["tulis_diblokir"]) == 1 and len(h["koneksi_diblokir"]) >= 1, h
    assert not (ROOT / "logs" / "harus-diblokir.txt").exists()
    print("  tes yang mencoba tulis ke logs/ & menghubungi Jubelio: diblokir dan tetap tercatat walau galat ditelan")


# ------------------------------------------------------------------ bukti_data_utuh.py (Jubelio/IRESIS read-only)
def uji_pagar_baca_saja_memblokir_semua_yang_mengubah_data_jubelio_dan_iresis():
    import requests

    import bukti_data_utuh as bu

    pagar = bu.Pagar()
    pagar.pasang()
    try:
        dilarang = [("POST", "https://open.jubelio.com/core-api/wms/sales/picklists/"),            # buat/selesaikan picklist
                    ("POST", "https://open.jubelio.com/core-api/wms/sales/shipments/orders/"),     # minta resi
                    ("POST", "https://open.jubelio.com/core-api/wms/sales/empty-stock"),
                    ("PUT", "https://open.jubelio.com/core-api/x"), ("PATCH", "https://x.test/a"),
                    ("DELETE", "https://open.jubelio.com/core-api/x"),
                    ("POST", "https://192.168.3.37/new-iresis/receipt/upload-receipt-action")]     # upload IRESIS
        for metode, url in dilarang:
            try:
                requests.Session().request(metode, url, timeout=1)
            except bu.BacaSajaError:
                continue
            raise AssertionError(f"LOLOS (seharusnya diblokir): {metode} {url}")
        assert len(pagar.diblokir) == len(dilarang) and pagar.hitung == {}, (pagar.diblokir, pagar.hitung)
    finally:
        pagar.lepas()
    assert requests.sessions.Session.request is pagar._asli, "pagar harus dilepas lagi"
    print("  pagar baca-saja: buat picklist, minta resi, stok kosong, PUT/PATCH/DELETE, upload IRESIS semuanya diblokir")


def uji_pagar_baca_saja_meloloskan_get_dan_hanya_tiga_post_baca():
    import requests

    import bukti_data_utuh as bu

    asli_nyata = requests.sessions.Session.request
    pagar = bu.Pagar()
    pagar._asli = lambda sesi, method, url, *a, **kw: (method, url)       # tanpa jaringan sungguhan
    pagar.pasang()
    try:
        s = requests.Session()
        for metode, url in (("GET", "https://open.jubelio.com/core-api/wms/sales/v2/orders/empty-stock/?page=1"),
                            ("POST", "https://open.jubelio.com/core-api/login"),
                            ("POST", "https://192.168.3.37/new-iresis/auth"),
                            ("POST", "https://192.168.3.37/new-iresis/report/get-receipt-report-data-tab1")):
            assert s.request(metode, url) == (metode, url)
    finally:
        requests.sessions.Session.request = asli_nyata
    assert pagar.hitung == {"GET": 1, "POST": 3} and pagar.diblokir == [], (pagar.hitung, pagar.diblokir)
    print("  pagar baca-saja: GET + login Jubelio + login IRESIS + laporan baca IRESIS lolos, dihitung")


def uji_bandingkan_snapshot_jubelio_iresis():
    import bukti_data_utuh as bu

    a = {"jubelio": {"Siap Proses": {"jumlah": 399, "sidik_200_pertama": "x"}},
         "iresis": {"picklist_hari_ini": 585, "total_resi": 6397}}
    assert bu.bandingkan(a, json_copy(a)) == []
    b = json_copy(a)
    b["jubelio"]["Siap Proses"]["jumlah"] = 400
    b["iresis"]["picklist_hari_ini"] = 586
    selisih = bu.bandingkan(a, b)
    assert len(selisih) == 2 and any("399  ->  400" in s for s in selisih), selisih
    assert bu.bandingkan({"jubelio": {"galat": "x"}, "iresis": {}}, {"jubelio": {"galat": "x"}, "iresis": {}}) == []
    assert any("tidak terbaca" in s for s in bu.bandingkan({"jubelio": {"galat": "x"}, "iresis": {}}, a))
    print("  bandingkan snapshot: identik = kosong; selisih angka dilaporkan per sumber; tak terbaca ditandai")


def json_copy(x):
    import json
    return json.loads(json.dumps(x))


if __name__ == "__main__":
    for nama, f in list(globals().items()):
        if nama.startswith("uji_"):
            print(nama)
            f()
    print("SEMUA UJI LULUS")
