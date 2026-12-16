"""Uji laporan_sesi.py (laporan-sesi-N.txt per TIPE) + sambungannya di menu_konsol & rekap_waktu.

Tanpa Jubelio/jaringan: sumber peringatan, WAJIB CEK, dan proses anak ditiru.
Jalankan:  .venv\\Scripts\\python tests\\test_laporan_sesi.py
"""
import os
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import jaringan  # noqa: E402
import laporan_sesi as ls  # noqa: E402
import menu_konsol as mk  # noqa: E402
import rekap_waktu  # noqa: E402

# Cek ulang tanpa resi membuka PROSES main.py (login Jubelio ASLI) - tes lain TIDAK boleh memicunya (insiden 2026-12-16:
# tes menjalankan --resi-susulan sungguhan). Hanya tes khususnya yang memakai fungsi aslinya.
_cek_ulang_asli = rekap_waktu._cek_ulang_tanpa_resi
rekap_waktu._cek_ulang_tanpa_resi = lambda judul: None
rekap_waktu._tulis_ringkasan_harian = lambda: None      # tes tidak menulis ke label-pengiriman/ asli

jaringan.probe_bawaan = lambda targets=None: True


def _sumber(gagal=(), terlompat=(), tanpa_resi=(), sisa=()):
    """Tiru semua sumber peringatan (kosong secara bawaan)."""
    s = ExitStack()
    s.enter_context(mock.patch.object(ls.peringatan_gagal, "baca_belum_pulih", lambda e: list(gagal)))
    s.enter_context(mock.patch.object(ls.peringatan_picklist, "baca_sejak", lambda e: list(terlompat)))
    s.enter_context(mock.patch.object(ls.peringatan_resi, "baca_sejak", lambda e: list(tanpa_resi)))
    s.enter_context(mock.patch.object(ls.peringatan_sisa, "baca_sejak", lambda e: list(sisa)))
    return s


def _tulis(tmp, **kw):
    sumber = kw.pop("sumber", None) or _sumber()
    with sumber:
        return ls.tulis("TIPE 1", 0.0, sesi=kw.pop("sesi", "2026-12-03/1"), folder_label=Path(tmp),
                        jaringan_gangguan=kw.pop("jaringan_gangguan", []), cetak=lambda *a: None, **kw)


# ------------------------------------------------------------------ isi laporan
def uji_proses_lancar_satu_kalimat_baku():
    with tempfile.TemporaryDirectory() as tmp:
        f = _tulis(tmp)
        assert f == Path(tmp) / "2026-12-03" / "1" / "laporan-sesi-1.txt", f
        baris = f.read_text("utf-8").splitlines()
        assert baris[0] == "PERLU TINDAKAN: Proses berjalan lancar.", baris
        assert "Proses: TIPE 1" in baris and "Sesi: 2026-12-03/1" in baris, baris
        assert not list(f.parent.glob("*.tmp"))
    print("  lancar -> baris pertama persis 'PERLU TINDAKAN: Proses berjalan lancar.', tanpa sisa file .tmp")


def uji_ada_masalah_daftar_bernomor_dengan_langkah_yang_harus_dilakukan():
    wajib = {"level": "bahaya", "pesan": "3 PESANAN BATAS HARI INI BELUM DIPROSES - PROSES SEKARANG!",
             "kartu": [{"label": "BATAS KIRIM HARI INI", "tanggal": "03/12", "angka": 3}]}
    gangguan = [{"nama": "Jubelio", "hasil": "menyerah", "lama_s": 120.0, "waktu": "2026-12-03T10:00:00"},
                {"nama": "Jubelio", "hasil": "tidak-pasti", "lama_s": 0, "waktu": "2026-12-03T10:05:00"},
                {"nama": "Jubelio", "hasil": "pulih", "lama_s": 4, "waktu": "2026-12-03T10:06:00"}]
    sumber = _sumber(gagal=["[03-12 09:00] PICK-0001: timeout unduh label"],
                     terlompat=["[03-12 09:01] PICK-0002 terlompat"],
                     tanpa_resi=["[03-12 09:02] 2 pesanan picklist PICK-0003 belum dapat resi: SO1, SO2"],
                     sisa=["[03-12 09:03] 1 pesanan TP-1 tidak tersentuh"])
    with tempfile.TemporaryDirectory() as tmp:
        f = _tulis(tmp, sumber=sumber, langkah_gagal=["URGENT LAZADA"], wajib=wajib,
                   jaringan_gangguan=gangguan)
        teks = f.read_text("utf-8")
    baris = teks.splitlines()
    assert baris[0] == "PERLU TINDAKAN:", baris[0]
    nomor = [b for b in baris if b[:2] in {f"{i}." for i in range(1, 10)}]
    assert len(nomor) == 8, (len(nomor), teks)          # gagal langkah, 4 peringatan, 2 jaringan, 1 WAJIB CEK
    assert "Proses berjalan lancar" not in teks
    for kata in ("URGENT LAZADA", "PICK-0001", "PICK-0002", "- SO1", "- SO2", "TP-1", "tidak pulih",
                 "tidak pasti", "WAJIB CEK", "Tindakan:"):
        assert kata in " ".join(teks.split()), kata
    assert "pulih dalam 4" not in teks      # gangguan yang pulih sendiri tidak perlu tindakan
    print("  ada masalah -> 'PERLU TINDAKAN:' + 8 butir bernomor, tiap butir ada 'Tindakan:'")


def uji_wajib_cek_aman_dan_gangguan_pulih_tidak_membuat_butir():
    aman = {"level": "aman", "pesan": "Tidak ada pesanan mendesak", "kartu": []}
    pulih = [{"nama": "Jubelio", "hasil": "pulih", "lama_s": 3, "waktu": "x"}]
    with tempfile.TemporaryDirectory() as tmp:
        f = _tulis(tmp, wajib=aman, jaringan_gangguan=pulih)
        assert f.read_text("utf-8").splitlines()[0] == ls.KALIMAT_LANCAR
    print("  WAJIB CEK aman + koneksi pulih sendiri -> tetap 'Proses berjalan lancar'")


def uji_butir_berlebih_dipotong():
    sumber = _sumber(tanpa_resi=[f"1 pesanan picklist PICK-{i} (SKU A) belum dapat resi: SO{i}. Kemungkinan cancel" for i in range(40)])
    with tempfile.TemporaryDirectory() as tmp:
        teks = _tulis(tmp, sumber=sumber).read_text("utf-8")
    rata = " ".join(teks.split())
    assert "40 pesanan belum dapat resi" in rata and "dan 30 lainnya" in rata and "- SO9" in rata and "- SO10" not in rata, teks
    print("  >15 butir sejenis -> diringkas '... dan N lainnya'")


def uji_langkah_gagal_digabung_satu_butir_dan_jujur_bila_ada_picklist_tertunda():
    langkah = ["A", "B", "C", "A"]
    with tempfile.TemporaryDirectory() as tmp:
        teks = " ".join(_tulis(tmp, langkah_gagal=langkah).read_text("utf-8").split())
        assert teks.count("berhenti karena error") == 1 and "3 langkah berhenti karena error:" in teks, teks
        assert "- A - B - C" in teks, teks
        satu = " ".join(_tulis(tmp, langkah_gagal=["A"], sesi="2026-12-03/2").read_text("utf-8").split())
        assert 'Langkah "A" berhenti karena error.' in satu, satu
    sumber = _sumber(gagal=["[03-12 09:00] PICK-0001: HTTP 503"])
    with tempfile.TemporaryDirectory() as tmp:
        teks = " ".join(_tulis(tmp, sumber=sumber, langkah_gagal=langkah).read_text("utf-8").split())
    assert "3 langkah tidak selesai penuh" in teks and "berhenti karena error" not in teks, teks
    assert "Jalankan ulang langkah hanya kalau masih ada pesanan" in teks, teks
    print("  langkah gagal: 1 butir; ada picklist tertunda -> 'tidak selesai penuh', bukan 'berhenti karena error'")


def uji_gangguan_jaringan_sejenis_digabung_dengan_rentang_jam():
    g = [{"nama": "Jubelio", "hasil": "menyerah", "lama_s": 122.0, "waktu": f"2026-12-15T10:{m}:00"}
         for m in ("26", "26", "26", "27", "30")]
    g += [{"nama": "Jubelio", "hasil": "tidak-pasti", "lama_s": 0, "waktu": "2026-12-15T11:41:00"},
          {"nama": "Jubelio", "hasil": "tidak-pasti", "lama_s": 0, "waktu": "2026-12-15T11:45:00"}]
    with tempfile.TemporaryDirectory() as tmp:
        teks = " ".join(_tulis(tmp, jaringan_gangguan=g).read_text("utf-8").split())
    assert teks.count("tidak pulih") == 1 and "5 kali, jam 10.26 sampai 10.30" in teks, teks
    assert "putus 2 kali saat mengirim data, jam 11.41 sampai 11.45" in teks, teks
    print("  gangguan jaringan sejenis: digabung 1 butir (jumlah + rentang jam)")


def uji_sesi_kustom_diberi_catatan_dan_wajib_cek_di_paling_atas():
    sisa = ["[15-12 12:05] 3 pesanan Siap Proses dipesan SEBELUM hari ini tapi belum masuk picklist - tidak ikut "
            "picklist (cek stok kosong): SP-1 (SPX, 13/12 15:14), SP-2 (SPX, 13/12 15:15), SP-3 (SPX, 13/12 15:16)"]
    wajib = {"level": "bahaya", "pesan": "5 PESANAN BATAS HARI INI BELUM DIPROSES", "kartu": []}
    with tempfile.TemporaryDirectory() as tmp, _sumber(sisa=sisa, terlompat=["setelah PICK-1 langsung PICK-3 PICK-2"]):
        butir_kustom = ls.kumpulkan(0.0, wajib=wajib, jaringan_gangguan=[], judul="KUSTOM")
        butir_tipe = ls.kumpulkan(0.0, wajib=wajib, jaringan_gangguan=[], judul="TIPE 1")
    assert butir_kustom[0].startswith("WAJIB CEK"), butir_kustom
    assert any("Sesi KUSTOM hanya menjalankan sebagian" in b for b in butir_kustom)
    assert not any("Sesi KUSTOM" in b for b in butir_tipe)
    print("  WAJIB CEK paling atas; sesi KUSTOM diberi catatan 'memang belum sempat diproses'")


def uji_tanpa_resi_dicek_ulang_yang_beres_dibuang_dan_resi_keluar_jadi_butir_sendiri():
    pesan = ["1 pesanan picklist PICK-1 (SKU A) belum dapat resi: SO1, SO2, SO3. Kemungkinan cancel",
             "2 pesanan picklist PICK-2 (SKU B) belum dapat resi: SO3, SO4. Kemungkinan cancel"]   # SO3 tercatat 2x
    # tanpa hasil cek: nomor dihitung UNIK (4, bukan 5)
    butir = ls._butir_tanpa_resi(pesan)
    assert len(butir) == 1 and "4 pesanan belum dapat resi" in butir[0], butir
    cek = {"SO1": "ada", "SO2": "batal", "SO3": "lanjut", "SO4": "kosong"}
    butir = ls._butir_tanpa_resi(pesan, cek)
    teks = " ".join("\n".join(butir).split())
    assert len(butir) == 2, butir
    assert "1 pesanan belum dapat resi" in teks and "- SO4" in teks, teks
    assert "1 pesanan kini SUDAH punya resi, tetapi labelnya belum diunduh" in teks and "- SO1" in teks, teks
    assert "1 batal" in teks and "sudah lanjut" in teks, teks
    semua_beres = ls._butir_tanpa_resi(pesan, {n: "batal" for n in ("SO1", "SO2", "SO3", "SO4")})
    assert semua_beres == [], semua_beres
    print("  tanpa resi: nomor unik, hasil cek ulang menyaring yang beres; resi sudah keluar = butir sendiri")


def uji_hasil_cek_ulang_disimpan_dan_kedaluwarsa_dibaca_bersih():
    import peringatan_resi as pr
    with tempfile.TemporaryDirectory() as tmp:
        lama = pr._file_cek
        pr.atur_folder(Path(tmp))
        try:
            assert pr.baca_hasil_cek(0) == {}
            pr.simpan_hasil_cek({"SO1": "ada"}, epoch=1000.0)
            assert pr.baca_hasil_cek(500.0) == {"SO1": "ada"}
            assert pr.baca_hasil_cek(1500.0) == {}, "hasil lebih tua dari awal TIPE tidak dipakai"
        finally:
            pr._file_cek = lama


def uji_rekap_waktu_cek_ulang_hanya_bila_ada_peringatan_dan_bukan_mode_uji():
    panggilan = []
    cek = _cek_ulang_asli
    with ExitStack() as s:
        s.enter_context(mock.patch.object(rekap_waktu.subprocess, "run", lambda *a, **kw: panggilan.append(a)))
        s.enter_context(mock.patch.dict(os.environ, {"PENJAGA_LAPORAN": ""}))
        s.enter_context(mock.patch.object(sys, "argv", ["rekap_waktu.py", "TIPE 1", "A:1000:2000"]))
        s.enter_context(mock.patch.dict(os.environ, {ls.ENV_UJI: ""}))
        s.enter_context(mock.patch.object(rekap_waktu.peringatan_resi, "baca_target", lambda h: {}))
        with mock.patch.object(rekap_waktu.peringatan_resi, "baca_sejak", lambda e: []):
            cek("TIPE 1")
        assert panggilan == [], "tanpa peringatan tanpa-resi tidak perlu cek"
        with mock.patch.object(rekap_waktu.peringatan_resi, "baca_target", lambda h: {"PICK-1": ["X"]}):
            cek("TIPE 1")
            assert len(panggilan) == 1, "ada pesanan tanpa resi dari TIPE sebelumnya -> tetap dicek"
            panggilan.clear()
        with mock.patch.object(rekap_waktu.peringatan_resi, "baca_sejak", lambda e: ["x"]):
            cek("TIPE 1")
            assert len(panggilan) == 1 and "--resi-susulan" in panggilan[0][0], panggilan
            assert "--jalankan" not in panggilan[0][0], "bawaan: unduh susulan ditunda (manual), hanya membaca"
            with mock.patch.dict(os.environ, {"RESI_SUSULAN_OTOMATIS": "1"}):
                cek("TIPE 1")
            assert "--jalankan" in panggilan[1][0], "RESI_SUSULAN_OTOMATIS=1 -> label yang sudah keluar diunduh"
            with mock.patch.dict(os.environ, {ls.ENV_UJI: "1"}):
                cek("TIPE 1")
            assert len(panggilan) == 2, "mode uji tidak mengecek"
    print("  rekap_waktu: cek ulang susulan hanya membaca (bawaan), unduh otomatis hanya bila RESI_SUSULAN_OTOMATIS=1, dilewati di mode uji")


# ------------------------------------------------------------------ penulisan
def uji_nama_file_sesi_pemulihan_dan_mode_uji_tidak_menulis():
    assert ls.nama_file("2026-12-03/3-PEMULIHAN") == "laporan-sesi-3-PEMULIHAN.txt"
    assert ls.nama_file("2026-12-03\\2") == "laporan-sesi-2.txt"
    with tempfile.TemporaryDirectory() as tmp:
        assert _tulis(tmp, uji=True) is None and not list(Path(tmp).rglob("*.txt"))
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LABEL_SESI_DIR", None)
            with _sumber():
                assert ls.tulis("TIPE 1", 0.0, folder_label=Path(tmp), cetak=lambda *a: None) is None
    print("  nama file sesi biasa/pemulihan benar; mode uji & sesi tak dikenal tidak menulis")


def uji_gagal_menulis_tidak_melempar_error():
    pesan = []
    with tempfile.TemporaryDirectory() as tmp, _sumber():
        with mock.patch.object(ls, "tulis_atomik", side_effect=OSError("disk penuh")):
            hasil = ls.tulis("TIPE 1", 0.0, sesi="2026-12-03/1", folder_label=Path(tmp),
                             jaringan_gangguan=[], cetak=pesan.append)
    assert hasil is None and any("disk penuh" in p for p in pesan), pesan
    print("  gagal menulis -> None + pesan, tidak melempar error")


# ------------------------------------------------------------------ sambungan
def uji_menu_konsol_meneruskan_langkah_gagal_dan_mode_uji_ke_rekap():
    panggilan = []

    def jalankan(argumen, env=None):
        panggilan.append((argumen, env))
        return 1 if "main.py" in Path(argumen[1]).name and len([p for p in panggilan
                                                                if Path(p[0][1]).name == "main.py"]) == 2 else 0

    for uji in (False, True):
        panggilan.clear()
        mk.jalankan_tipe("TIPE 3", uji, "2026-12-03/1", jalankan=jalankan, cetak=lambda *a: None)
        rekap = [e for a, e in panggilan if Path(a[1]).name == "rekap_waktu.py"]
        assert len(rekap) == 1, panggilan
        gagal = rekap[0][ls.ENV_GAGAL].split("|")
        assert len(gagal) == 1 and gagal[0], rekap[0][ls.ENV_GAGAL]       # tepat langkah ke-2 yang error
        assert rekap[0][ls.ENV_UJI] == ("1" if uji else ""), rekap[0][ls.ENV_UJI]
        assert rekap[0]["LABEL_SESI_DIR"] == "2026-12-03/1"
    print("  menu_konsol: nama langkah error + mode uji diteruskan ke rekap_waktu lewat env")


def uji_rekap_waktu_menulis_laporan_sekali_setelah_wajib_cek():
    urutan = []
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as s:
        s.enter_context(_sumber())
        s.enter_context(mock.patch.object(rekap_waktu, "_cetak_rekap", lambda j: urutan.append("rekap")))
        s.enter_context(mock.patch.object(rekap_waktu.wajib_cek, "jalankan",
                                          lambda j: urutan.append("wajib") or None))
        s.enter_context(mock.patch.object(rekap_waktu.wajib_cek, "baca", lambda: {
            "judul": "TIPE 1", "epoch": 5000.0, "level": "bahaya", "pesan": "ADA PESANAN", "kartu": []}))
        s.enter_context(mock.patch.object(ls, "FOLDER_LABEL", Path(tmp)))
        s.enter_context(mock.patch.object(rekap_waktu.unggah_gdrive, "unggah_sesi",
                                          lambda sesi: {"status": "ok", "pesan": "x", "tujuan": None, "peringatan": []}))
        s.enter_context(mock.patch.object(jaringan, "baca_sejak", lambda e, file=None: []))
        s.enter_context(mock.patch.object(sys, "argv", ["rekap_waktu.py", "TIPE 1", "A:1000:2000"]))
        s.enter_context(mock.patch.dict(os.environ, {"LABEL_SESI_DIR": "2026-12-03/2", ls.ENV_GAGAL: "",
                                                     ls.ENV_UJI: ""}))
        rekap_waktu.main()
        teks = (Path(tmp) / "2026-12-03" / "2" / "laporan-sesi-2.txt").read_text("utf-8")
    assert urutan == ["rekap", "wajib"], urutan
    assert teks.startswith("PERLU TINDAKAN:\n1. WAJIB CEK: ADA PESANAN"), teks
    print("  rekap_waktu: laporan ditulis setelah WAJIB CEK, hasil WAJIB CEK ikut terbaca")


def uji_wajib_cek_dari_proses_lain_tidak_dipakai():
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as s:
        s.enter_context(_sumber())
        s.enter_context(mock.patch.object(rekap_waktu, "_cetak_rekap", lambda j: None))
        s.enter_context(mock.patch.object(rekap_waktu.wajib_cek, "jalankan", lambda j: None))
        s.enter_context(mock.patch.object(rekap_waktu.wajib_cek, "baca", lambda: {
            "judul": "TIPE 2", "epoch": 5000.0, "level": "bahaya", "pesan": "LAMA", "kartu": []}))
        s.enter_context(mock.patch.object(ls, "FOLDER_LABEL", Path(tmp)))
        s.enter_context(mock.patch.object(rekap_waktu.unggah_gdrive, "unggah_sesi",
                                          lambda sesi: {"status": "ok", "pesan": "x", "tujuan": None, "peringatan": []}))
        s.enter_context(mock.patch.object(jaringan, "baca_sejak", lambda e, file=None: []))
        s.enter_context(mock.patch.object(sys, "argv", ["rekap_waktu.py", "TIPE 1", "A:1000:2000"]))
        s.enter_context(mock.patch.dict(os.environ, {"LABEL_SESI_DIR": "2026-12-03/2", ls.ENV_GAGAL: "",
                                                     ls.ENV_UJI: ""}))
        rekap_waktu.main()
        teks = (Path(tmp) / "2026-12-03" / "2" / "laporan-sesi-2.txt").read_text("utf-8")
    assert teks.startswith(ls.KALIMAT_LANCAR), teks
    print("  hasil WAJIB CEK milik TIPE/proses lain diabaikan")


def uji_rekap_waktu_unggah_gagal_menulis_ulang_laporan_dengan_butir_gdrive():
    panggilan = []

    def unggah(sesi):
        panggilan.append(sesi)
        return {"status": "gagal", "pesan": "folder Google Drive tidak ditemukan", "tujuan": None,
                "peringatan": []}

    with tempfile.TemporaryDirectory() as tmp, ExitStack() as s:
        s.enter_context(_sumber())
        s.enter_context(mock.patch.object(rekap_waktu, "_cetak_rekap", lambda j: None))
        s.enter_context(mock.patch.object(rekap_waktu.wajib_cek, "jalankan", lambda j: None))
        s.enter_context(mock.patch.object(rekap_waktu.wajib_cek, "baca", lambda: None))
        s.enter_context(mock.patch.object(rekap_waktu.unggah_gdrive, "unggah_sesi", unggah))
        salin = []      # JANGAN menyalin ke Drive sungguhan
        s.enter_context(mock.patch.object(rekap_waktu.unggah_gdrive, "salin_laporan",
                                          lambda sesi: salin.append(sesi) or {"status": "ok", "pesan": "x"}))
        s.enter_context(mock.patch.object(ls, "FOLDER_LABEL", Path(tmp)))
        s.enter_context(mock.patch.object(jaringan, "baca_sejak", lambda e, file=None: []))
        s.enter_context(mock.patch.object(sys, "argv", ["rekap_waktu.py", "TIPE 1", "A:1000:2000"]))
        s.enter_context(mock.patch.dict(os.environ, {"LABEL_SESI_DIR": "2026-12-03/4", ls.ENV_GAGAL: "",
                                                     ls.ENV_UJI: ""}))
        rekap_waktu.main()
        teks = (Path(tmp) / "2026-12-03" / "4" / "laporan-sesi-4.txt").read_text("utf-8")
    assert panggilan == ["2026-12-03/4"], panggilan
    assert salin == ["2026-12-03/4"], "laporan yang ditulis ulang harus disalin lagi ke Drive"
    assert teks.startswith("PERLU TINDAKAN:\n1. Zip sesi TIDAK terunggah ke Google Drive"), teks
    assert "mengunggah ulang sesi 2026-12-03/4" in " ".join(teks.split()), teks
    print("  upload Drive gagal -> laporan ditulis ulang dengan butir + perintah unggah ulang")


def uji_mode_uji_tidak_mengunggah_ke_drive():
    panggilan = []
    with tempfile.TemporaryDirectory() as tmp, ExitStack() as s:
        s.enter_context(_sumber())
        s.enter_context(mock.patch.object(rekap_waktu, "_cetak_rekap", lambda j: None))
        s.enter_context(mock.patch.object(rekap_waktu.wajib_cek, "jalankan", lambda j: None))
        s.enter_context(mock.patch.object(rekap_waktu.wajib_cek, "baca", lambda: None))
        s.enter_context(mock.patch.object(rekap_waktu.unggah_gdrive, "unggah_sesi",
                                          lambda sesi: panggilan.append(sesi)))
        s.enter_context(mock.patch.object(ls, "FOLDER_LABEL", Path(tmp)))
        s.enter_context(mock.patch.object(sys, "argv", ["rekap_waktu.py", "TIPE 1", "A:1000:2000"]))
        s.enter_context(mock.patch.dict(os.environ, {"LABEL_SESI_DIR": "2026-12-03/5", ls.ENV_GAGAL: "",
                                                     ls.ENV_UJI: "1"}))
        rekap_waktu.main()
    assert panggilan == [], panggilan
    print("  mode uji: laporan & upload Drive sama-sama dilewati")


def uji_butir_gdrive_gagal_peringatan_dan_ok():
    assert ls.butir_gdrive({"status": "ok", "peringatan": []}, "x/1") == []
    assert ls.butir_gdrive({"status": "nonaktif", "peringatan": []}, "x/1") == []
    assert ls.butir_gdrive(None, "x/1") == []
    w = ls.butir_gdrive({"status": "ok", "peringatan": ["Drive for Desktop tidak berjalan"]}, "x/1")
    assert len(w) == 1 and "Drive for Desktop tidak berjalan" in w[0] and "Tindakan:" in w[0]
    print("  butir_gdrive: ok/nonaktif = kosong; peringatan & gagal = butir tindakan")


# ------------------------------------------------------------------ perbarui laporan setelah unggah ulang Drive
BUTIR_TAK_TERSENTUH = ("Pesanan tidak tersentuh proses mana pun: [03-12-2026 15:20] 6 pesanan Siap Proses dipesan "
                       "SEBELUM hari ini\n   Yang perlu dilakukan: periksa di Jubelio dan proses manual.")
BUTIR_WAJIB = ("WAJIB CEK: 2 PESANAN BATAS HARI INI BELUM DIPROSES - PROSES SEKARANG!\n"
               "   Yang perlu dilakukan: buka Jubelio, periksa dan proses pesanan.")
BUTIR_DRIVE_LAMA = ("Zip sesi TIDAK terunggah ke Google Drive: gagal menyalin zip (ukuran 6291456 != 6309438)\n"
                    "   Yang perlu dilakukan: perbaiki penyebabnya, lalu jalankan: unggah_gdrive.py --sesi 2026-12-03/1")


def _tulis_laporan(tmp, butir, sesi="2026-12-03/1", judul="KUSTOM"):
    from datetime import datetime as dt

    file = Path(tmp) / sesi / ls.nama_file(sesi)
    file.parent.mkdir(parents=True, exist_ok=True)
    ls.tulis_atomik(file, ls.susun_teks(butir, judul, sesi, dt(2026, 12, 3, 15, 22)))
    return file


def uji_baca_laporan_bolak_balik_persis_sama():
    with tempfile.TemporaryDirectory() as tmp:
        butir = [BUTIR_TAK_TERSENTUH, BUTIR_WAJIB, BUTIR_DRIVE_LAMA]
        file = _tulis_laporan(tmp, butir)
        isi = ls.baca_laporan(file)
        assert isi["butir"] == butir, isi["butir"]
        assert (isi["judul"], isi["sesi"], isi["dibuat"], isi["diperbarui"]) == ("KUSTOM", "2026-12-03/1",
                                                                                "03-12-2026 15.22", None)
        lancar = _tulis_laporan(tmp, [], sesi="2026-12-03/2")
        assert ls.baca_laporan(lancar)["butir"] == []
        asli = file.read_text("utf-8")
        from datetime import datetime as dt
        assert ls.susun_teks(isi["butir"], isi["judul"], isi["sesi"], dt(2026, 12, 3, 15, 22), dibuat=isi["dibuat"]) == asli
    print("  baca_laporan(): butir, judul, sesi, waktu dibuat terbaca; susun ulang menghasilkan teks yang sama persis")


def uji_awalan_butir_gdrive_selalu_sinkron_dengan_pembuatnya():
    gagal = ls.butir_gdrive({"status": "gagal", "pesan": "x", "peringatan": []}, "2026-12-03/1")
    peringatan = ls.butir_gdrive({"status": "ok", "pesan": "", "peringatan": ["a", "b"]}, "2026-12-03/1")
    assert len(gagal) == 1 and len(peringatan) == 2
    assert all(b.startswith(ls.AWALAN_BUTIR_GDRIVE) for b in gagal + peringatan), gagal + peringatan
    assert not any(b.startswith(ls.AWALAN_BUTIR_GDRIVE) for b in (BUTIR_TAK_TERSENTUH, BUTIR_WAJIB))
    print("  butir yang dibuat butir_gdrive() semuanya dikenali AWALAN_BUTIR_GDRIVE; butir lain tidak ikut terhapus")


def uji_perbarui_butir_gdrive_membuang_hanya_butir_drive_dan_menjaga_yang_lain():
    from datetime import datetime as dt

    with tempfile.TemporaryDirectory() as tmp:
        file = _tulis_laporan(tmp, [BUTIR_TAK_TERSENTUH, BUTIR_WAJIB, BUTIR_DRIVE_LAMA])
        r = ls.perbarui_butir_gdrive("2026-12-03/1", None, Path(tmp), dt(2026, 12, 3, 15, 40))
        assert r["berubah"] and (r["dihapus"], r["ditambah"], r["lancar"]) == (1, 0, False), r
        isi = ls.baca_laporan(file)
        assert isi["butir"] == [BUTIR_TAK_TERSENTUH, BUTIR_WAJIB], "butir non-Drive utuh & dinomori ulang"
        teks = file.read_text("utf-8")
        assert "TIDAK terunggah" not in teks and teks.startswith("PERLU TINDAKAN:\n1. Pesanan tidak tersentuh")
        assert "\n2. WAJIB CEK" in teks
        assert (isi["dibuat"], isi["judul"]) == ("03-12-2026 15.22", "KUSTOM"), "Dibuat asli dipertahankan"
        assert isi["diperbarui"].startswith("03-12-2026 15.40"), isi["diperbarui"]
        # idempoten: dipanggil lagi tanpa perubahan -> berkas tidak ditulis ulang
        sebelum = file.read_bytes()
        assert ls.perbarui_butir_gdrive("2026-12-03/1", None, Path(tmp))["berubah"] is False
        assert file.read_bytes() == sebelum
    print("  perbarui: butir Drive lama dibuang, butir lain utuh & dinomori ulang, Dibuat asli tetap, idempoten")


def uji_perbarui_jadi_lancar_ganti_butir_gagal_baru_dan_laporan_belum_ada():
    from datetime import datetime as dt

    with tempfile.TemporaryDirectory() as tmp:
        file = _tulis_laporan(tmp, [BUTIR_DRIVE_LAMA])
        r = ls.perbarui_butir_gdrive("2026-12-03/1", None, Path(tmp), dt(2026, 12, 3, 16, 0))
        assert r["lancar"] and (r["dihapus"], r["ditambah"]) == (1, 0)
        assert file.read_text("utf-8").splitlines()[0] == ls.KALIMAT_LANCAR, "tinggal butir Drive -> lancar"
        # unggah kali ini gagal lagi dengan sebab lain: butir lama diganti butir baru (bukan menumpuk)
        file2 = _tulis_laporan(tmp, [BUTIR_WAJIB, BUTIR_DRIVE_LAMA], sesi="2026-12-03/2")
        hasil = {"status": "gagal", "pesan": "folder Google Drive tidak ada: G:\\My Drive", "peringatan": []}
        r2 = ls.perbarui_butir_gdrive("2026-12-03/2", hasil, Path(tmp), dt(2026, 12, 3, 16, 5))
        assert (r2["dihapus"], r2["ditambah"], r2["lancar"]) == (1, 1, False), r2
        butir = ls.baca_laporan(file2)["butir"]
        assert len(butir) == 2 and butir[0] == BUTIR_WAJIB and "folder Google Drive tidak ada" in butir[1], butir
        assert "6291456" not in file2.read_text("utf-8")
        # peringatan (Drive for Desktop mati) juga jadi butir
        r3 = ls.perbarui_butir_gdrive("2026-12-03/2", {"status": "ok", "peringatan": ["Drive for Desktop tidak berjalan"]},
                                      Path(tmp))
        assert r3["ditambah"] == 1 and len(ls.baca_laporan(file2)["butir"]) == 2
        # laporan belum ada -> None, tidak membuat berkas
        assert ls.perbarui_butir_gdrive("2026-12-03/9", None, Path(tmp)) is None
        assert not (Path(tmp) / "2026-12-03" / "9").exists()
    print("  perbarui: tinggal butir Drive -> 'lancar'; gagal lagi = butir diganti (tidak menumpuk); tidak ada laporan = None")


def uji_versi_whatsapp_ringkas_txt_tetap_lengkap():
    sumber = _sumber(tanpa_resi=[f"1 pesanan picklist PICK-{i} (SKU A) belum dapat resi: SO{i}. Kemungkinan cancel"
                                 for i in range(14)])
    with tempfile.TemporaryDirectory() as tmp:
        f = _tulis(tmp, sumber=sumber)
        lengkap = f.read_text("utf-8")
        wa = (f.parent / "laporan-sesi-1-wa.txt").read_text("utf-8")
        assert ls.nama_file_wa("2026-12-03/3-PEMULIHAN") == "laporan-sesi-3-PEMULIHAN-wa.txt"
        # lancar -> versi WA juga ada
        g = _tulis(tmp, sesi="2026-12-03/2")
        assert "Proses berjalan lancar" in (g.parent / "laporan-sesi-2-wa.txt").read_text("utf-8")
    assert lengkap.splitlines()[0] == "PERLU TINDAKAN:" and "- SO9" in lengkap and "dan 4 lainnya" in lengkap
    assert wa.startswith("*LAPORAN SESI 1*") and "*14 pesanan belum dapat resi" in wa, wa
    assert "- SO2" in wa and "- SO3" not in wa and "dan 11 lainnya" in wa, wa
    assert "Tindakan:" not in wa and len(wa.splitlines()) < len(lengkap.splitlines()), wa
    print("  versi WhatsApp: ringkas (maks 3 nomor, tindakan 1 kalimat); txt tetap lengkap; lancar juga ada")


if __name__ == "__main__":
    for nama, f in list(globals().items()):
        if nama.startswith("uji_"):
            print(nama)
            f()
    print("SEMUA UJI LULUS")
