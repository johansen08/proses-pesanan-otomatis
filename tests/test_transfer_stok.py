"""Tes jendela Transfer Stok (tanpa API). Jalankan: .venv\\Scripts\\python tests\\test_transfer_stok.py"""
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import transfer_stok as ts  # noqa: E402
import jalankan_harian as jh  # noqa: E402


def t(jam_menit: str) -> datetime:
    h, m = map(int, jam_menit.split(":"))
    return datetime(2026, 10, 12, h, m, 30)


def test_batas_jendela():
    aktif = ["07:50", "07:59", "09:00", "09:09", "11:00", "11:09", "13:00", "13:09",
             "15:00", "15:09", "16:00", "16:09"]
    luar = ["07:49", "08:00", "08:30", "09:10", "10:59", "11:10", "13:10", "15:10", "16:10", "20:00", "00:00"]
    for x in aktif:
        assert ts.jendela_aktif(t(x)), x
        assert "TRANSFER STOK" in ts.pesan(t(x))
    for x in luar:
        assert ts.jendela_aktif(t(x)) is None, x
        assert ts.pesan(t(x)) is None, x
    assert "09.10" in ts.pesan(t("09:05"))


def test_ui_menolak_saat_transfer_stok():
    asli = ts.pesan
    ts.pesan = lambda sekarang=None: asli(t("09:05"))
    try:
        for langkah, judul in (([n for n, _ in jh.KATALOG[:1]], "TIPE 1"),):
            try:
                jh.mulai(langkah, judul)
                raise AssertionError("harus ditolak")
            except jh.HarianError as e:
                assert "TRANSFER STOK" in str(e)
    finally:
        ts.pesan = asli


def test_tunggu_selesai_menunggu_jendela_lalu_lanjut():
    jam_palsu = [datetime(2026, 12, 15, 11, 7, 0)]
    tidur_log = []

    def tidur(d):
        tidur_log.append(d)
        jam_palsu[0] = datetime.fromtimestamp(jam_palsu[0].timestamp() + 60)   # 1 menit per tidur
    lama = ts.tunggu_selesai(sekarang=lambda: jam_palsu[0], tidur=tidur)
    assert tidur_log, "harus menunggu"
    assert ts.jendela_aktif(jam_palsu[0]) is None and jam_palsu[0].minute == 10
    assert len(tidur_log) == 3 and lama >= 0


def test_tunggu_selesai_di_luar_jendela_tidak_menunggu():
    def tidak_boleh(d):
        raise AssertionError("tidak boleh tidur")
    assert ts.tunggu_selesai(sekarang=lambda: datetime(2026, 12, 15, 10, 30), tidur=tidak_boleh) == 0.0


def test_mau_tunggu_bisa_dimatikan_lewat_env():
    import os
    os.environ.pop(ts.ENV_TANPA_TUNGGU, None)
    assert ts.mau_tunggu()
    os.environ[ts.ENV_TANPA_TUNGGU] = "0"
    try:
        assert not ts.mau_tunggu()
    finally:
        os.environ.pop(ts.ENV_TANPA_TUNGGU, None)


if __name__ == "__main__":
    test_tunggu_selesai_menunggu_jendela_lalu_lanjut()
    test_tunggu_selesai_di_luar_jendela_tidak_menunggu()
    test_mau_tunggu_bisa_dimatikan_lewat_env()
    test_batas_jendela()
    test_ui_menolak_saat_transfer_stok()
    print("OK")
