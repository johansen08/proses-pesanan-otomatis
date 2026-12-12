"""Uji sumber_daya.py (mode hemat RAM 8 GB, prioritas proses, gerbang RAM) & pemuatan pandas yang ditunda.

Jalankan:  .venv\\Scripts\\python tests\\test_sumber_daya.py
"""
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import sumber_daya as sd  # noqa: E402


def uji_mode_hemat_menurut_ram_dan_env():
    with mock.patch.dict(os.environ, {}, clear=False):
        os.environ.pop("MODE_HEMAT", None)
        with mock.patch.object(sd, "ram_mb", return_value=(8192, 3000)):
            assert sd.mode_hemat() and sd.paralel_pulih() == sd.PARALEL_PULIH_HEMAT == 3
        with mock.patch.object(sd, "ram_mb", return_value=(16384, 9000)):
            assert not sd.mode_hemat() and sd.paralel_pulih() == 5
        with mock.patch.object(sd, "ram_mb", return_value=None):
            assert not sd.mode_hemat(), "RAM tak terbaca = bukan mode hemat"
        with mock.patch.object(sd, "ram_mb", return_value=(16384, 9000)), mock.patch.dict(os.environ, {"MODE_HEMAT": "1"}):
            assert sd.mode_hemat() and sd.paralel_pulih() == 3
        with mock.patch.object(sd, "ram_mb", return_value=(4096, 500)), mock.patch.dict(os.environ, {"MODE_HEMAT": "0"}):
            assert not sd.mode_hemat()
    print("  sumber_daya: mode hemat menurut RAM (<= 8,5 GB), env MODE_HEMAT memaksa, RAM tak terbaca aman")


def uji_gerbang_ram_bebas():
    with mock.patch.object(sd, "ram_mb", return_value=(8192, 300)):
        try:
            sd.periksa_ram_cukup("pilah satuan")
            raise AssertionError("harus menolak")
        except RuntimeError as e:
            assert "300 MB" in str(e) and "pilah satuan" in str(e)
        with mock.patch.dict(os.environ, {"RAM_BEBAS_MIN_MB": "0"}):
            sd.periksa_ram_cukup("x")      # dinonaktifkan
        with mock.patch.dict(os.environ, {"RAM_BEBAS_MIN_MB": "abc"}):
            try:
                sd.periksa_ram_cukup("x")
                raise AssertionError("env rusak -> pakai bawaan 600 -> tolak")
            except RuntimeError:
                pass
    with mock.patch.object(sd, "ram_mb", return_value=(8192, 4000)):
        sd.periksa_ram_cukup("x")
    with mock.patch.object(sd, "ram_mb", return_value=None):
        sd.periksa_ram_cukup("x")
    print("  sumber_daya: gerbang RAM menolak di bawah batas, bisa dinonaktifkan, tak terbaca = lolos")


def uji_prioritas_proses_turun():
    if sys.platform != "win32":
        return
    kode = ("import sys; sys.path.insert(0, r'%s'); import sumber_daya as sd, ctypes;"
            "k=ctypes.windll.kernel32; k.GetCurrentProcess.restype=ctypes.c_void_p;"
            "print(sd.turunkan_prioritas(), hex(k.GetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()))))"
            % (ROOT / "src"))
    keluar = subprocess.run([sys.executable, "-c", kode], capture_output=True, text=True, timeout=60).stdout.split()
    assert keluar == ["True", hex(sd.BELOW_NORMAL_PRIORITY_CLASS)], keluar
    print("  sumber_daya: turunkan_prioritas() -> BELOW_NORMAL (diuji di proses anak)")


def uji_pandas_dan_reportlab_dimuat_saat_dibutuhkan():
    kode = ("import sys; sys.path.insert(0, r'%s'); import main, proses_label, pilah_satuan;"
            "print('pandas' in sys.modules, 'reportlab' in sys.modules)" % (ROOT / "src"))
    keluar = subprocess.run([sys.executable, "-c", kode], capture_output=True, text=True, timeout=120)
    assert keluar.stdout.split() == ["False", "False"], (keluar.stdout, keluar.stderr[-300:])
    kode2 = ("import sys; sys.path.insert(0, r'%s'); import sku_spesial as s;"
             "print(s.pd.isna(None), 'pandas' in sys.modules, type(s.pd).__name__)" % (ROOT / "src"))
    keluar = subprocess.run([sys.executable, "-c", kode2], capture_output=True, text=True, timeout=120)
    assert keluar.stdout.split() == ["True", "True", "module"], (keluar.stdout, keluar.stderr[-300:])
    print("  import main/proses_label/pilah_satuan TIDAK memuat pandas/reportlab; pd.* memuat & menggantikan proxy")


def uji_pulih_dan_pilah_ditolak_bila_ram_habis():
    import server_ui as su
    with mock.patch.object(sd, "ram_mb", return_value=(8192, 100)):
        for fungsi, data in ((su.mulai_pilah, {"tanggal": "2026-01-01", "sesi": ["1"]}),
                             (su.mulai_pulih, {"tanggal": "2026-01-01", "sesi": "1"})):
            try:
                fungsi(data, "cek" if fungsi is su.mulai_pulih else "analisis")
                raise AssertionError("harus ditolak")
            except RuntimeError as e:
                assert "RAM bebas" in str(e)
    print("  server_ui: pilah & pulih ditolak (RuntimeError -> 409) saat RAM bebas di bawah batas")


if __name__ == "__main__":
    for nama, f in list(globals().items()):
        if nama.startswith("uji_"):
            print(nama)
            f()
    print("SEMUA UJI LULUS")
