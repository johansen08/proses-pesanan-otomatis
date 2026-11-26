"""Uji wajib_cek.py (pop up "WAJIB CEK" di akhir tiap proses) - TANPA internet & TANPA memunculkan
pop up: pengambilan pesanan dan peluncuran proses ditiru. Satu tes menjalankan proses anak
sungguhan (tidur, bukan dialog) untuk memastikan pop up tidak menahan pipe stdout pemanggil.

Jalankan:  .venv\\Scripts\\python tests\\test_wajib_cek.py
"""
import os
import subprocess
import sys
import tempfile
import textwrap
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

import rekap_waktu  # noqa: E402
import wajib_cek as w  # noqa: E402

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
    h = w.hitung([_o(1, menit=-30), _o(2, menit=0), _o(3, menit=None), _o(4, menit=""),
                  _o(5, menit="abc"), _o(6, menit="60"), {"salesorder_id": 7}], SEKARANG)
    assert h["lewat_batas"] == 1, h
    assert h["batas_hari_ini"] == 2, h          # yang lewat + yang sisa 60 menit
    assert h["tanpa_batas"] == 5, h             # 0 / None / "" / bukan angka / tanpa kunci
    assert h["total"] == 7, h


def uji_contoh_nilai_dari_sniff():
    """Rekaman 26/11 15.28: sisa 1952 menit = batas 27/11 23.59 (bukan hari ini); besoknya = hari ini."""
    waktu = _jam(26, 15, 28)
    o = _o(1, menit=1952)
    assert w.hitung([o], waktu)["batas_hari_ini"] == 0
    o = _o(1, menit=1952 - 24 * 60)
    assert w.hitung([o], waktu)["batas_hari_ini"] == 1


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
    assert "(30/11): 1" in w.teks_hasil(h)


def uji_pesanan_dobel_antar_halaman_dihitung_sekali():
    o = _o(1, _jam(25, 10), menit=60)
    h = w.hitung([o, dict(o), _o(2)], SEKARANG)
    assert (h["total"], h["kemarin"], h["batas_hari_ini"]) == (2, 1, 1), h


def uji_teks_pop_up():
    teks = w.teks_hasil(w.hitung([_o(1, _jam(25, 10), menit=60)], SEKARANG), "TIPE 1")
    assert "Proses TIPE 1 selesai." in teks and "jam 15.30 (26/11/2026)" in teks, teks
    assert "Total Pesanan Batas Kirim HARI INI (26/11): 1" in teks, teks
    assert "Total Pesanan Tanggal Pesanan KEMARIN (25/11): 1" in teks, teks
    assert "SUDAH LEWAT" not in teks and "SEBELUM kemarin" not in teks and "Tanpa info" not in teks
    # angka nol tetap ditampilkan
    teks = w.teks_hasil(w.hitung([], SEKARANG))
    assert "HARI INI (26/11): 0" in teks and "KEMARIN (25/11): 0" in teks, teks
    assert teks.startswith("Proses selesai."), teks
    teks = w.teks_hasil(w.hitung([_o(1, _jam(20, 1), menit=-5), _o(2, menit=0)], SEKARANG))
    assert "SUDAH LEWAT batas kirim: 1" in teks and "masih Siap Proses: 1" in teks, teks
    assert "Tanpa info batas kirim (cek manual di Jubelio): 1" in teks, teks


def uji_jalankan_sukses_cetak_dan_pop_up():
    cetak, popup = [], []
    h = w.jalankan("TIPE 2", ambil=lambda: [_o(1, _jam(25, 9), menit=10)], tampil_popup=popup.append,
                   cetak=cetak.append, sekarang=SEKARANG)
    assert h["kemarin"] == 1 and len(popup) == 1 and "Proses TIPE 2 selesai." in popup[0]
    assert any("WAJIB CEK" in b for b in cetak) and any("KEMARIN (25/11): 1" in b for b in cetak)


def uji_jalankan_gagal_tetap_pop_up_cek_manual():
    # SystemExit: main.login()/.env belum diisi tidak boleh mematikan rekap TIPE
    for galat in (RuntimeError("HTTP 500"), SystemExit("belum diisi"), TimeoutError()):
        def ambil():
            raise galat
        popup = []
        assert w.jalankan("TIPE 1", ambil=ambil, tampil_popup=popup.append, cetak=lambda *_: None) is None
        assert len(popup) == 1 and "CEK MANUAL" in popup[0] and "GAGAL" in popup[0], popup
        assert "HARI INI" in popup[0] and "KEMARIN" in popup[0]
        assert (str(galat) or type(galat).__name__) in popup[0]


def uji_jalankan_tahan_error_cetak_dan_pop_up():
    def meledak(*_):
        raise OSError("rusak")
    popup = []
    assert w.jalankan(ambil=lambda: [], tampil_popup=popup.append, cetak=meledak, sekarang=SEKARANG)
    assert len(popup) == 1                       # gagal cetak tidak membatalkan pop up
    assert w.jalankan(ambil=lambda: [], tampil_popup=meledak, cetak=lambda *_: None,
                      sekarang=SEKARANG)


def uji_ambil_pesanan_tanpa_filter_channel_dan_semua_halaman():
    diminta = []

    class KlienPalsu:
        def __init__(self, token):
            assert token == "tok"

        def get(self, path, params=None):
            diminta.append((path, dict(params)))
            data = {1: [_o(1), _o(2)], 2: [_o(3)]}[params["page"]]
            return {"data": data, "totalCount": 3}

    with mock.patch.dict(os.environ, {"JUBELIO_EMAIL": "a", "JUBELIO_PASSWORD": "b"}), \
            mock.patch.object(w.jubelio, "login", return_value="tok"), \
            mock.patch.object(w.proses_label, "Klien", KlienPalsu):
        hasil = w.ambil_pesanan()
    assert [o["salesorder_id"] for o in hasil] == [1, 2, 3]
    assert [p["page"] for _, p in diminta] == [1, 2]
    for path, p in diminta:
        assert path.endswith("orders/ready-to-process/")
        assert not any(k.startswith(("channel_ids", "couriers", "order_type")) for k in p), p


def uji_ambil_pesanan_tanpa_kredensial():
    with mock.patch.dict(os.environ, {"JUBELIO_EMAIL": "", "JUBELIO_PASSWORD": ""}), \
            mock.patch.object(w.jubelio, "login") as login:
        popup = []
        assert w.jalankan(tampil_popup=popup.append, cetak=lambda *_: None) is None
    assert not login.called and "JUBELIO_EMAIL" in popup[0]


def uji_popup_proses_terpisah_std_handle_dilepas():
    panggilan = []
    if os.name != "nt":
        assert w.popup("x", luncurkan=lambda *a, **k: panggilan.append(a)) is False
        return
    assert w.popup("isi\nteks", luncurkan=lambda a, **k: panggilan.append((a, k))) is True
    argv, kw = panggilan[0]
    assert argv[1:] == [str(SRC / "wajib_cek.py"), "--popup", "isi\nteks"], argv
    assert kw["stdin"] == kw["stdout"] == kw["stderr"] == subprocess.DEVNULL and kw["close_fds"]

    def gagal(*a, **k):
        raise OSError("tidak ada")
    assert w.popup("x", luncurkan=gagal) is False


def uji_pop_up_terbuka_tidak_menahan_pemanggil():
    """Pop up yang belum di-OK tidak boleh membuat job UI (membaca stdout sampai habis) menunggu."""
    if os.name != "nt":
        return
    with tempfile.TemporaryDirectory() as d:
        skrip = Path(d) / "induk.py"
        skrip.write_text(textwrap.dedent(f"""
            import subprocess, sys
            sys.path.insert(0, {str(SRC)!r})
            import wajib_cek
            def luncurkan(argv, **kw):      # ganti dialog dengan proses yang diam 8 detik
                return subprocess.Popen([argv[0], "-c", "import time; time.sleep(8)"], **kw)
            assert wajib_cek.popup("x", luncurkan=luncurkan)
            print("induk selesai")
        """), encoding="utf-8")
        mulai = time.monotonic()
        r = subprocess.run([sys.executable, str(skrip)], capture_output=True, text=True, timeout=60)
        lama = time.monotonic() - mulai
        assert r.returncode == 0 and "induk selesai" in r.stdout, (r.stdout, r.stderr)
        assert lama < 6, f"pemanggil tertahan {lama:.1f} detik"


def uji_main_popup_dan_tanpa_popup():
    with mock.patch.object(w, "tampilkan_dialog") as dialog, mock.patch.object(w, "jalankan") as jalan:
        assert w.main(["--popup", "halo"]) == 0
        assert dialog.call_args.args == ("halo",) and not jalan.called
    with mock.patch.object(w, "jalankan", return_value=None) as jalan:
        assert w.main(["--judul", "X", "--tanpa-popup"]) == 1
        assert jalan.call_args.args == ("X",) and jalan.call_args.kwargs["tampil_popup"]("t") is False
    with mock.patch.object(w, "jalankan", return_value={}) as jalan:
        assert w.main([]) == 0 and jalan.call_args.kwargs["tampil_popup"] is w.popup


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


def main() -> int:
    daftar = [v for k, v in globals().items() if k.startswith("uji_") and callable(v)]
    for uji in daftar:
        uji()
        print(f"  OK {uji.__name__}")
    print(f"SEMUA {len(daftar)} UJI WAJIB CEK LULUS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
