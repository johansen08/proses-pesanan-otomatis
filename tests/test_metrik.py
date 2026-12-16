"""Uji metrik.py (log JSONL terstruktur) dan analisis_metrik.py (statistik, anomali, pembanding periode).

Semua berjalan di folder sementara; tidak menyentuh logs/ asli dan tidak memakai jaringan.
Jalankan:  .venv\\Scripts\\python tests\\test_metrik.py
"""
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import analisis_metrik as am  # noqa: E402
import metrik  # noqa: E402


class Folder:
    """Folder log sementara + metrik diarahkan ke sana, dan dimatikan lagi saat keluar."""

    def __enter__(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name)
        metrik.atur_folder(self.path)
        return self.path

    def __exit__(self, *a):
        metrik.atur_folder(None)
        self._tmp.cleanup()


def _isi(folder: Path, jenis: str, nama: str, durasi: list, epoch0: float = 1_800_000_000.0, ok=True, **ctx):
    """Tulis kejadian palsu dengan waktu terkendali ke file bulanan di `folder`."""
    f = folder / "metrik-2027-01.jsonl"
    with open(f, "a", encoding="utf-8") as h:
        for i, d in enumerate(durasi):
            akhir = epoch0 + i * 60
            h.write(json.dumps({"v": 1, "waktu": f"w{i}", "mulai": akhir - d, "epoch": akhir, "pid": 1,
                                "sesi": "2027-01-01/1", "jenis": jenis, "nama": nama, "durasi_s": d,
                                "ok": ok, "galat": None if ok else {"tipe": "X", "pesan": "gagal"},
                                "ctx": {"picklist": f"PICK-{i}", **ctx}}) + "\n")


# ------------------------------------------------------------------ metrik.py
def uji_tanpa_folder_tidak_menulis_apa_pun():
    metrik.atur_folder(None)
    assert metrik.catat("fase", "pdf", 1.0) is None
    with metrik.ukur("fase", "x"):
        pass
    assert metrik.baca() == []
    print("  tanpa atur_folder(): tidak menulis apa pun (aman untuk tes)")


def uji_catat_menulis_baris_lengkap_dan_konteks_aneh_jadi_teks():
    with Folder() as f:
        b = metrik.catat("fase", "pdf", 12.3456, picklist="PICK-1", sku="A", folder=Path("x/y"), nomor={3, 1})
        isi = [json.loads(x) for x in next(f.glob("metrik-*.jsonl")).read_text("utf-8").splitlines()]
    assert len(isi) == 1 and isi[0] == b, isi
    for kunci in ("v", "waktu", "mulai", "epoch", "pid", "perangkat", "sesi", "jenis", "nama", "durasi_s", "ok",
                  "galat", "ctx"):
        assert kunci in isi[0], kunci
    assert isi[0]["durasi_s"] == 12.346 and isi[0]["ok"] is True and isi[0]["galat"] is None
    assert isi[0]["ctx"]["folder"] in ("x\\y", "x/y") and sorted(isi[0]["ctx"]["nomor"]) == [1, 3]
    assert abs((isi[0]["epoch"] - isi[0]["mulai"]) - 12.346) < 0.01
    print("  catat(): semua kolom ada, durasi & mulai konsisten, konteks Path/set aman jadi JSON")


def uji_ukur_mencatat_sukses_dan_galat_dan_melempar_ulang():
    with Folder():
        with metrik.ukur("langkah", "OK", urutan=1) as k:
            k["jumlah"] = 5
        try:
            with metrik.ukur("langkah", "GAGAL", urutan=2):
                raise ValueError("kabel putus " + "x" * 900)
        except ValueError:
            pass
        else:
            raise AssertionError("galat harus dilempar ulang")
        a, b = metrik.baca()
    assert a["ok"] and a["ctx"] == {"urutan": 1, "jumlah": 5} and a["galat"] is None
    assert not b["ok"] and b["galat"]["tipe"] == "ValueError" and len(b["galat"]["pesan"]) <= metrik.MAKS_PESAN
    assert b["durasi_s"] is not None and b["ctx"]["urutan"] == 2
    print("  ukur(): durasi+konteks saat sukses; saat galat ok=False, tipe & pesan (dipotong), galat dilempar ulang")


def uji_banyak_thread_dan_proses_tidak_merusak_baris():
    with Folder() as f:
        def kerja(n):
            for i in range(50):
                metrik.catat("fase", "t", 0.1, thread=n, i=i)
        t = [threading.Thread(target=kerja, args=(n,)) for n in range(8)]
        [x.start() for x in t]
        [x.join() for x in t]
        baris = next(f.glob("metrik-*.jsonl")).read_text("utf-8").splitlines()
    assert len(baris) == 400 and all(json.loads(x)["jenis"] == "fase" for x in baris)
    print("  8 thread x 50 kejadian: 400 baris utuh, semua JSON valid")


def uji_baca_filter_rentang_jenis_dan_baris_rusak():
    with Folder() as f:
        _isi(f, "fase", "pdf", [1, 2, 3], epoch0=1_800_000_000)
        _isi(f, "excel", "tambah", [0.1], epoch0=1_800_000_500)
        with open(f / "metrik-2027-01.jsonl", "a", encoding="utf-8") as h:
            h.write("{rusak tanpa kurung\n\n")
        (f / "metrik-2027-02.jsonl").write_text(json.dumps({"epoch": 1_810_000_000, "jenis": "fase", "nama": "x",
                                                            "durasi_s": 9}) + "\n", encoding="utf-8")
        assert len(metrik.baca()) == 5, "baris rusak/kosong dilewati, dua file bulanan dibaca"
        assert len(metrik.baca(jenis="excel")) == 1
        assert len(metrik.baca(sejak=1_800_000_060, sampai=1_800_000_130)) == 2
        assert metrik.nama_file(1_800_000_000, f).name == "metrik-2027-01.jsonl"
    print("  baca(): baris rusak dilewati, dua file bulanan digabung, filter jenis & rentang waktu")


def uji_gagal_tulis_tidak_melempar_error():
    with Folder():
        with mock.patch("builtins.open", side_effect=OSError("disk penuh")):
            assert metrik.catat("fase", "pdf", 1.0) is None
    print("  disk penuh saat menulis metrik: ditelan, proses utama tidak terganggu")


# ------------------------------------------------------------------ analisis_metrik.py
def uji_statistik_persentil_dan_ringkasan():
    assert am.persentil([5], 95) == 5 and am.persentil([1, 2, 3, 4], 50) == 2.5
    s = am.statistik([1, 2, 3, 4, 100])
    assert (s["n"], s["median"], s["maks"], s["total"]) == (5, 3, 100, 110) and s["p95"] > 80
    with Folder() as f:
        _isi(f, "fase", "pdf", [10, 12, 11])
        _isi(f, "fase", "resi", [100, 120], ok=False)
        r = am.ringkasan(metrik.baca())
    assert [x["nama"] for x in r] == ["resi", "pdf"] and r[0]["gagal"] == 2 and r[1]["gagal"] == 0
    print("  statistik/persentil benar; ringkasan urut total waktu terbanyak, jumlah gagal dihitung")


def uji_anomali_terdeteksi_dengan_petunjuk_penyebab():
    with Folder() as f:
        durasi = [10, 11, 9, 10, 12, 10, 11, 9, 10, 10] * 2 + [95]          # satu kejadian 9x median
        _isi(f, "fase", "pdf", durasi)
        anomali_epoch = 1_800_000_000 + 20 * 60
        _isi(f, "http_lambat", "GET", [80], epoch0=anomali_epoch - 5, url="https://report.jubelio.com/x")
        with open(f / "gangguan_jaringan.jsonl", "w", encoding="utf-8") as h:
            h.write(json.dumps({"epoch": anomali_epoch - 10, "lama_s": 40, "nama": "Jubelio", "hasil": "pulih",
                                "percobaan": 4, "galat": "ConnectionError: x"}) + "\n")
        kejadian = metrik.baca()
        pembanding = am.baca_gangguan(f, None, None)
        hasil = am.deteksi_anomali(kejadian, pembanding=pembanding)
    ano = [a for a in hasil if a["jenis"] == "fase"]
    assert len(ano) == 1 and ano[0]["durasi_s"] == 95 and ano[0]["kali_median"] >= 9, ano
    petunjuk = " | ".join(ano[0]["petunjuk"])
    assert "http_lambat/GET" in petunjuk and "report.jubelio.com" in petunjuk, petunjuk
    assert "jaringan/pulih" in petunjuk, petunjuk
    assert ano[0]["ctx"]["picklist"] == "PICK-20"
    print("  anomali 95s di antara ~10s terdeteksi; petunjuk: request lambat + gangguan jaringan yang bertumpuk")


def uji_tanpa_anomali_kalau_wajar_atau_sampel_kurang():
    with Folder() as f:
        _isi(f, "fase", "pdf", [10, 11, 9, 10, 12, 10, 11, 9, 14, 10])      # variasi wajar
        _isi(f, "fase", "resi", [5, 500, 5])                                # hanya 3 sampel: tidak dinilai
        assert am.deteksi_anomali(metrik.baca()) == []
        _isi(f, "fase", "kecil", [0.1] * 9 + [1.0])                         # 10x median tapi selisih < 2 dtk
        assert [a for a in am.deteksi_anomali(metrik.baca()) if a["nama"] == "kecil"] == []
    print("  tidak ada anomali palsu: variasi wajar, sampel < 5, atau selisih mutlak kecil")


def uji_kegagalan_terdaftar_dan_petunjuk_tidak_menunjuk_diri_sendiri():
    with Folder() as f:
        _isi(f, "fase", "pdf", [10] * 6 + [200], ok=True)
        _isi(f, "fase", "pdf", [300], epoch0=1_800_001_000, ok=False)
        k = metrik.baca()
        g = am.daftar_gagal(k)
        hasil = am.deteksi_anomali(k, pembanding=metrik.baca())
    assert len(g) == 1 and g[0]["galat"]["pesan"] == "gagal"
    for a in hasil:
        assert not any("fase/pdf 300" in p and a["durasi_s"] == 300 for p in a["petunjuk"]), a
    print("  kegagalan terdaftar lengkap dengan galat; anomali tidak menunjuk dirinya sendiri sebagai penyebab")


def uji_bandingkan_dua_periode_membuktikan_optimasi():
    with Folder() as f:
        _isi(f, "fase", "pdf", [20, 22, 21, 19, 40], epoch0=1_800_000_000)          # periode A (lambat)
        _isi(f, "fase", "pdf", [10, 11, 10, 9, 12], epoch0=1_800_100_000)           # periode B (setelah optimasi)
        _isi(f, "fase", "resi", [5, 5, 5], epoch0=1_800_000_000)                    # hanya di A: tidak dibandingkan
        a = metrik.baca(1_799_999_000, 1_800_050_000)
        b = metrik.baca(1_800_099_000, 1_800_150_000)
        h = am.bandingkan(a, b)
    assert len(h) == 1 and h[0]["nama"] == "pdf"
    assert h[0]["median_a"] == 21 and h[0]["median_b"] == 10 and h[0]["median_ubah_persen"] < -50, h
    teks = am.teks_bandingkan(h, "A", "B")
    assert "fase/pdf" in teks and "-52.4%" in teks, teks
    print("  bandingkan(): median 21s -> 10s tampil sebagai -52.4% (lebih cepat), proses tak berpasangan dilewati")


def uji_cli_teks_dan_json_tanpa_menyentuh_data():
    with Folder() as f:
        _isi(f, "fase", "pdf", [10, 11, 9, 10, 12, 10, 11, 9, 10, 95])
        sebelum = {p.name: p.read_bytes() for p in f.iterdir()}
        keluar = []
        sekarang = 1_800_000_000 + 86400
        with mock.patch.object(am.time, "time", lambda: sekarang):
            assert am.main(["--hari", "3"], folder=f, cetak=keluar.append) == 0
            assert am.main(["--hari", "3", "--json"], folder=f, cetak=keluar.append) == 0
            assert am.main(["--hari", "3", "--jenis", "tidak-ada"], folder=f, cetak=keluar.append) == 0
        assert "ANOMALI (1)" in keluar[0] and "fase/pdf" in keluar[0], keluar[0]
        data = json.loads(keluar[1])
        assert data["anomali"][0]["durasi_s"] == 95 and data["ringkasan"][0]["n"] == 10
        assert "Tidak ada metrik" in keluar[2]
        assert {p.name: p.read_bytes() for p in f.iterdir()} == sebelum, "analisis harus READ-ONLY"
    print("  CLI: teks & --json benar, rentang kosong ditangani, file log tidak berubah (read-only)")



def uji_analisis_picklist_menyusut_dan_spesial_di_bawah_min_resi():
    k = [
        {"waktu": "t1", "jenis": "picklist", "nama": "buat", "sesi": "s", "ctx": {"picklist": None, "diminta": 3, "pesanan": 2}},
        {"waktu": "t2", "jenis": "picklist", "nama": "langkah_3_6", "sesi": "s",
         "ctx": {"picklist": "PICK-1", "sku": "SHOPEE-PAGI-SPESIAL-X", "pesanan": 2}},
        {"waktu": "t3", "jenis": "picklist", "nama": "langkah_3_6", "sesi": "s",
         "ctx": {"picklist": "PICK-2", "sku": "SHOPEE-PAGI-SPESIAL-Y", "pesanan": 3}},
        {"waktu": "t4", "jenis": "picklist", "nama": "buat", "sesi": "s", "ctx": {"diminta": 3, "pesanan": 3}},
        {"waktu": "t5", "jenis": "picklist", "nama": "langkah_3_6", "sesi": "s",
         "ctx": {"picklist": "PICK-3", "sku": "SHOPEE-PAGI-BLOK-A", "pesanan": 2}},
    ]
    hasil = am.daftar_menyusut(k)
    assert [h["waktu"] for h in hasil] == ["t1", "t2"], hasil
    assert "PICKLIST MENYUSUT" in am.teks_laporan([], [], [], "J", hasil)
    print("  analisis: picklist menyusut & spesial < MIN_RESI terdaftar, yang normal tidak")


def uji_laporan_petunjuk_kembar_diringkas_dan_nama_dengan_simbol_tercetak():
    def ano(waktu, petunjuk):
        return {"jenis": "fase", "nama": "SPX \u2264 12.00", "waktu": waktu, "sesi": "s", "durasi_s": 200.0,
                "median_s": 3.0, "batas_s": 9.0, "kali_median": 66.7, "ok": True, "galat": None, "ctx": {},
                "petunjuk": petunjuk}
    a = ["http_lambat/GET 7s [u]", "http_lambat/GET 7s [u]", "jaringan/pulih 3s"]
    teks = am.teks_laporan([], [ano("t1", a), ano("t2", a), ano("t3", ["lain"]), ano("t4", [])], [], "J")
    assert teks.count("http_lambat/GET 7s [u]") == 1, teks          # kembar dalam satu anomali dibuang
    assert teks.count("sama dengan anomali di atasnya") == 1, teks    # anomali ke-2 tidak mengulang
    assert "petunjuk: lain" in teks and "tidak ada kejadian lain" in teks
    teks.encode("utf-8")        # \u2264 harus aman di UTF-8 (konsol dipaksa UTF-8 di __main__)
    banyak = am.teks_laporan([], [ano(f"t{i}", [f"x{i}"]) for i in range(35)], [], "J")
    assert "dan 5 anomali lain" in banyak
    print("  laporan: petunjuk kembar diringkas, pemotongan 30 anomali diberi catatan")


if __name__ == "__main__":
    for nama, f in list(globals().items()):
        if nama.startswith("uji_"):
            print(nama)
            f()
    print("SEMUA UJI LULUS")
