"""Uji coba_ulang.py (percobaan ulang otomatis picklist gagal di akhir tiap TIPE) - TANPA
menyentuh Jubelio: `main.py --lanjut` ditiru, log ditulis ke folder sementara.

Jalankan:  .venv\\Scripts\\python tests\\test_coba_ulang.py
"""
import logging
import os
import shlex
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import coba_ulang  # noqa: E402
import jalankan_harian as jh  # noqa: E402
import laporan_sesi  # noqa: E402
import main as m  # noqa: E402
import wajib_cek  # noqa: E402
import menu_konsol as mk  # noqa: E402
import peringatan_gagal  # noqa: E402

SESI = Path("label-pengiriman/2026-10-13/4")


def _siapkan():
    folder = Path(tempfile.mkdtemp())
    coba_ulang.FOLDER_LOG = folder
    peringatan_gagal.atur_folder(folder)
    return folder


def uji_hanya_gagal_sejak_awal_yang_dicoba_sekali():
    _siapkan()
    peringatan_gagal.catat_terhenti("PICK-1", "SKU-A", SESI, "timeout unduh PDF", tag="SPESIAL")
    peringatan_gagal.catat_dibuat("PICK-2", "SKU-B", SESI)          # yatim: tidak dicoba
    peringatan_gagal.catat_terhenti("PICK-3", "SKU-C", SESI, "x", subfolder="SATUAN")
    peringatan_gagal.tandai_selesai("PICK-3")                       # sudah beres
    dipanggil = []

    def jalan(argumen):
        dipanggil.append(argumen)
        return 0

    assert coba_ulang.jalankan(0, True, jalan, lambda *_: None) == (0, 0) and not dipanggil   # uji
    assert coba_ulang.jalankan(9e12, False, jalan, lambda *_: None) == (0, 0)                 # terlalu baru
    assert coba_ulang.jalankan(0, False, jalan, lambda *_: None) == (1, 1)
    assert len(dipanggil) == 2 and "--upload-iresis" in dipanggil[1], dipanggil
    a = dipanggil[0]
    assert a[2:5] == ["--lanjut", "PICK-1", "--nama"] and "--tag" in a and "--jalankan" in a, a
    assert a[a.index("--sesi") + 1] == "2026-10-13/4", a
    print("  hanya picklist gagal sejak awal TIPE, bukan yatim/selesai, bukan mode uji")


def uji_pdf_sudah_ada_menutup_notifikasi():
    root = Path(tempfile.mkdtemp())
    (root / "logs").mkdir()
    peringatan_gagal.atur_folder(root / "logs")
    tanggal = root / "label-pengiriman" / "2026-10-13"

    def pdf(rel, isi=b"%PDF-1.4\nx\n%%EOF\n"):
        file = tanggal / rel
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(isi)

    for n in range(1, 7):
        peringatan_gagal.catat_terhenti(f"PICK-{n}", "A", SESI, "timeout unduh PDF")
    pdf("4/SATUAN/PICK-1_A.pdf")                          # sesi asal, di subfolder
    pdf("5-PEMULIHAN/PICK-2_A.pdf")                       # hasil Pulih
    pdf("4/PICK-3_A.pdf", b"%PDF-1.4 terpotong")          # tidak utuh
    pdf("4/PICK-4_A.pdf", b"")                            # kosong
    pdf("SUSULAN/PICK-5_SUSULAN_A.pdf")                   # hanya sebagian pesanan
    pdf("4/PICK-60_A.pdf")                                # nomor lain yang awalannya sama
    peringatan_gagal.catat("PICK-1: TERHENTI: timeout")   # ditulis main.py, bisa sesudah penutupan
    assert {d["picklist"] for d in peringatan_gagal.daftar_terhenti()} == {"PICK-3", "PICK-4", "PICK-5", "PICK-6"}
    assert peringatan_gagal.baca_belum_pulih(0) == []
    peringatan_gagal.catat("PICK-1: TERHENTI: timeout")
    assert peringatan_gagal.baca_belum_pulih(0) == []
    assert peringatan_gagal.ditutup_karena_pdf(0) == ["PICK-1", "PICK-2"]
    assert peringatan_gagal.ditutup_karena_pdf(9e12) == []
    butir = laporan_sesi.kumpulkan(0, ["Langkah X"], jaringan_gangguan=[])
    assert any("sempat gagal tapi PDF" in b and "PICK-2" in b for b in butir), butir
    assert peringatan_gagal.semua_pulih(0, 9e12)          # langkahnya tidak lagi dihitung gagal
    peringatan_gagal.tandai_selesai("PICK-6", sebab=peringatan_gagal.SEBAB_MANUAL)
    assert "PICK-6" not in {d["picklist"] for d in peringatan_gagal.daftar_terhenti()}
    print("  PDF utuh menutup notifikasi; rusak/kosong/susulan tidak; laporan mengingatkan Excel")


def uji_gagal_lagi_tidak_diulang_dan_dihitung():
    _siapkan()
    peringatan_gagal.catat_terhenti("PICK-1", "A", SESI, "x")
    peringatan_gagal.catat_terhenti("PICK-2", "B", SESI, "x")
    kode = iter([1, 0, 0])
    teks = []
    dicoba, pulih = coba_ulang.jalankan(0, False, lambda a: next(kode), lambda t="": teks.append(t))
    assert (dicoba, pulih) == (2, 1) and any("PICK-1 masih gagal" in t for t in teks), teks
    print("  gagal lagi hanya dicoba sekali & dilaporkan")


def uji_peringatan_yang_sudah_pulih_hilang_dari_rekap():
    _siapkan()
    peringatan_gagal.catat("PICK-1: TERHENTI: timeout")
    peringatan_gagal.catat("PICK-2: TERHENTI: timeout")
    peringatan_gagal.catat("SKU-X: GAGAL sebelum picklist dibuat: err")
    assert len(peringatan_gagal.baca_belum_pulih(0)) == 3
    peringatan_gagal.tandai_selesai("PICK-1")
    sisa = peringatan_gagal.baca_belum_pulih(0)
    assert len(sisa) == 2 and not any("PICK-1" in s for s in sisa), sisa
    print("  baca_belum_pulih membuang peringatan picklist yang sudah selesai")


def uji_menu_konsol_menjalankan_coba_ulang_sebelum_rekap():
    _siapkan()
    peringatan_gagal.catat_terhenti("PICK-9", "SKU-Z", SESI, "timeout")
    panggilan = []

    def jalankan(argumen, env):
        panggilan.append(list(argumen))
        return 0

    waktu = mk.jalankan_tipe("TIPE 3", False, "2026-10-13/4", jalankan=jalankan,
                             sekarang=iter(range(1000, 9999)).__next__, cetak=lambda *_: None)
    nama_skrip = [Path(a[1]).name for a in panggilan]
    assert nama_skrip[-1] == "rekap_waktu.py" and "--lanjut" in panggilan[-3], panggilan[-3:]
    assert "--tanpa-cek-sisa" in panggilan[-2], panggilan[-2]      # upload ulang sebelum rekap
    assert waktu[-1].startswith("COBA ULANG GAGAL:"), waktu[-1]
    assert "COBA ULANG GAGAL" in shlex.join(panggilan[-1])
    panggilan.clear()
    mk.jalankan_tipe("TIPE 3", True, "2026-10-13/4", jalankan=jalankan,       # uji: tanpa coba ulang
                     sekarang=iter(range(1000, 9999)).__next__, cetak=lambda *_: None)
    assert not any("--lanjut" in a for a in panggilan)
    print("  menu konsol: coba ulang jalan setelah semua langkah, sebelum rekap; mode uji tidak")


def uji_upload_ulang_iresis_hanya_hari_ini_sekali_sesudah_semua_retry():
    _siapkan()
    peringatan_gagal.catat_terhenti("PICK-1", "A", SESI, "x")
    peringatan_gagal.catat_terhenti("PICK-2", "B", SESI, "x")
    dipanggil = []
    assert coba_ulang.jalankan(0, False, lambda a: dipanggil.append(a) or 1,       # semua gagal
                               lambda *_: None) == (2, 0)
    assert ["--lanjut" in a for a in dipanggil] == [True, True, False], dipanggil
    hari_ini = date.today().isoformat()
    assert dipanggil[-1][2:] == ["--upload-iresis", "--tanpa-cek-sisa", "--dari", hari_ini,
                                 "--sampai", hari_ini, "--jalankan"], dipanggil[-1]
    assert "--paksa" not in dipanggil[-1]          # jendela malam tetap dihormati
    print("  upload ulang IRESIS sekali sesudah semua retry (juga kalau masih gagal), hari ini saja")


def uji_upload_ulang_dilewati_tanpa_retry_atau_menu_tanpa_iresis():
    _siapkan()
    dipanggil = []
    jalan = lambda a: dipanggil.append(a) or 0                                    # noqa: E731
    assert coba_ulang.jalankan(0, False, jalan, lambda *_: None) == (0, 0) and not dipanggil
    peringatan_gagal.catat_terhenti("PICK-1", "A", SESI, "x")
    assert coba_ulang.jalankan(0, True, jalan, lambda *_: None) == (0, 0) and not dipanggil
    coba_ulang.jalankan(0, False, jalan, lambda *_: None, iresis=False)
    assert len(dipanggil) == 1 and "--lanjut" in dipanggil[0], dipanggil
    for judul in ("MALAM", "EVENT - MALAM", "TIPE 4", "EVENT - TIPE 1"):
        panggilan = []
        mk.jalankan_tipe(judul, False, "2026-10-13/4",
                         jalankan=lambda a, env: panggilan.append(list(a)) or 0,
                         sekarang=iter(range(1000, 9999)).__next__, cetak=lambda *_: None)
        ulang = [a for a in panggilan if "--tanpa-cek-sisa" in a]
        assert len(ulang) == (0 if "MALAM" in judul else 1), (judul, ulang)
    print("  tanpa retry / mode uji / menu MALAM: tidak ada upload ulang")


def uji_upload_ulang_gagal_dilaporkan_dengan_perintah_manual():
    teks = []
    assert coba_ulang.upload_ulang_iresis(lambda a: 1, lambda t="": teks.append(t)) is False
    assert "jalankan manual" in teks[-1] and "--upload-iresis" in teks[-1], teks

    def rusak(a):
        raise OSError("python hilang")

    assert coba_ulang.upload_ulang_iresis(rusak, lambda t="": teks.append(t)) is False
    assert coba_ulang.upload_ulang_iresis(lambda a: 0, lambda t="": None) is True
    print("  upload ulang gagal: False + perintah manual dicetak")


def uji_perintah_upload_ulang_diterima_main_rentang_hari_ini_tanpa_cek_sisa():
    """Perintah sungguhan diurai argparse main.py; Jubelio/IRESIS tidak disentuh."""
    terima = {}

    def upload_palsu(log, args):
        terima["rentang"] = m.rentang_laporan_iresis(args, date.today())
        return 0

    argv = coba_ulang.perintah_upload_iresis()[1:]
    for tambah, harus_cek in (([], False), (None, True)):
        pakai = argv if tambah is not None else [a for a in argv if a != "--tanpa-cek-sisa"]
        with mock.patch.object(sys, "argv", pakai), \
                mock.patch.object(m, "siapkan_log", return_value=logging.getLogger("uji")), \
                mock.patch.object(m, "bersihkan_laporan_lama"), mock.patch.object(m, "muat_env"), \
                mock.patch.object(m, "ambil_kunci", return_value=None), \
                mock.patch.object(m, "jam_tanpa_iresis", return_value=False), \
                mock.patch.object(m, "cek_pesanan_tak_tersentuh") as cek, \
                mock.patch.object(m, "folder_label_sesi", side_effect=AssertionError("sesi baru")), \
                mock.patch.object(m, "upload_faktur_iresis", upload_palsu):
            assert m._main() == 0
        assert cek.called is harus_cek, (pakai, cek.called)
        hari_ini = date.today()
        assert terima["rentang"] == (hari_ini, hari_ini, hari_ini), terima
    print("  main.py: faktur & pesanan hari ini saja, cek sisa dilewati, tanpa folder sesi baru")


def uji_lanjut_manual_memicu_upload_ulang_sekali_dan_tidak_di_bawah_menu_ui():
    for nama, env_menu, flag, galat, harapan in (
            ("manual", False, True, None, 1), ("manual gagal", False, True, RuntimeError, 1),
            ("Ctrl+C", False, True, KeyboardInterrupt, 0), ("di menu/UI", True, True, None, 0),
            ("bukan --lanjut sungguhan", False, False, None, 0)):
        def main_palsu(flag=flag, galat=galat):
            m._upload_sesudah_lanjut = flag
            if galat:
                raise galat("x")
            return 0

        env = {wajib_cek.ENV_PEMANGGIL: "1"} if env_menu else {}
        m._upload_sesudah_lanjut, m._judul_wajib_cek = False, None
        with mock.patch.dict(os.environ, env), mock.patch.object(m, "main", main_palsu), \
                mock.patch.object(m.coba_ulang, "upload_ulang_iresis") as unggah:
            if not env_menu:
                os.environ.pop(wajib_cek.ENV_PEMANGGIL, None)
            try:
                m.jalankan_cli()
            except BaseException as e:      # noqa: BLE001
                assert galat and isinstance(e, galat), e
        assert unggah.call_count == harapan, (nama, unggah.call_count)
    m._upload_sesudah_lanjut = False
    print("  --lanjut manual: upload ulang sekali (juga saat gagal); tidak saat Ctrl+C / menu / UI")


def uji_job_ui_hentikan_saat_coba_ulang_tidak_meluncurkan_proses_lagi():
    folder = _siapkan()
    peringatan_gagal.catat_terhenti("PICK-1", "A", SESI, "x")
    peringatan_gagal.catat_terhenti("PICK-2", "B", SESI, "x")
    panggilan = []
    job = {"judul": "TIPE 3", "mulai": 0, "berhenti": False, "status": "jalan", "lines": [],
           "flag": {}, "langkah": [{"nama": "Recheck stok", "status": "antri", "kode": None}]}

    def luncur(argumen, env):
        panggilan.append(list(argumen))
        if "--lanjut" in argumen:
            job["berhenti"] = True          # operator menekan Hentikan selagi retry pertama
        return subprocess.Popen([sys.executable, "-c", "print('ok')"], stdout=subprocess.PIPE,
                                text=True)

    with mock.patch.object(jh, "_luncurkan", luncur):
        jh._kerjakan(job, "x/1")
    assert sum("--lanjut" in a for a in panggilan) == 1, panggilan
    assert not any("--upload-iresis" in a for a in panggilan), panggilan
    assert job["status"] == "dihentikan" and folder
    print("  UI Hentikan saat coba ulang: sisa retry & upload ulang tidak diluncurkan")


def uji_status_langkah_gagal_diperbarui_setelah_download_ulang_berhasil():
    _siapkan()
    job = {"judul": "TIPE 3", "mulai": 0, "berhenti": False, "status": "jalan", "lines": [],
           "flag": {}, "langkah": [{"nama": n, "status": "antri", "kode": None}
                                   for n in ("Recheck stok", "Urgent Lazada")]}
    langkah_ke = iter([1, 2])

    def luncur(argumen, env):
        kode = 0
        if "--lanjut" in argumen:                       # retry berhasil
            peringatan_gagal.tandai_selesai("PICK-1")
        elif "--upload-iresis" not in argumen and Path(argumen[1]).name == "main.py":
            if next(langkah_ke) == 1:                   # hanya gagal unduh PDF
                peringatan_gagal.catat_terhenti("PICK-1", "A", SESI, "timeout")
                peringatan_gagal.catat("PICK-1: TERHENTI: timeout")
                # peringatan biasa di langkah yang sama (bukan kegagalan) tidak boleh menahan tanda merah
                peringatan_gagal.catat("Daftar pesanan mungkin KURANG 1 pesanan")
                peringatan_gagal.catat("PICKLIST.xlsx sedang dibuka - disimpan belakangan")
            else:                                       # gagal sebab lain: tetap merah
                peringatan_gagal.catat("SKU-X: GAGAL buat picklist")
            kode = 1
        return subprocess.Popen([sys.executable, "-c", f"raise SystemExit({kode})"],
                                stdout=subprocess.PIPE, text=True)

    with mock.patch.object(jh, "_luncurkan", luncur), mock.patch.object(jh.metrik, "catat"):
        jh._kerjakan(job, "x/1")
    assert [x["status"] for x in job["langkah"]] == ["selesai", "gagal"], job["langkah"]
    assert job["status"] == "gagal"

    # tombol Download ulang UI: job terakhir ikut jadi selesai setelah semua picklist beres
    peringatan_gagal.catat_terhenti("PICK-2", "B", SESI, "x")
    peringatan_gagal.catat("PICK-2: TERHENTI: x")
    job["langkah"] = [{"nama": "A", "status": "gagal", "kode": 1, "mulai": 0, "akhir": 9e12},
                      {"nama": "B", "status": "gagal", "kode": 1, "mulai": 9e12, "akhir": 9e12}]
    with mock.patch.object(jh, "_job", job):
        peringatan_gagal.tandai_selesai("PICK-2")
        jh.perbarui_status_pulih()                      # "SKU-X" masih ada di rentang A
        assert job["langkah"][0]["status"] == "gagal" and job["status"] == "gagal"
        _siapkan()
        peringatan_gagal.catat("PICK-2: TERHENTI: x")
        peringatan_gagal.tandai_selesai("PICK-2")
        job["langkah"] = job["langkah"][:1]
        jh.perbarui_status_pulih()
        assert job["langkah"][0]["status"] == "selesai" and job["status"] == "selesai"
    print("  status langkah & job ikut diperbarui; gagal sebab lain tetap merah")


if __name__ == "__main__":
    for nama, f in list(globals().items()):
        if nama.startswith("uji_"):
            print(nama)
            f()
    print("SEMUA UJI LULUS")
