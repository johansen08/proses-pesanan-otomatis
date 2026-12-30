"""Uji print_spesial.py (bagian logika murni - pencarian folder sesi & penyaringan
label SPESIAL di subfolder SPESIAL folder sesi). Bagian yang menjalankan
SumatraPDF/subprocess sungguhan TIDAK diuji di sini (perlu SumatraPDF + printer
sungguhan).

Jalankan:  .venv\\Scripts\\python tests\\test_print_spesial.py
"""
import os
import re
import sys
import tempfile
from pathlib import Path

os.environ["CETAK_TANPA_PERINGATAN"] = "1"   # tes tidak boleh memunculkan pop up/suara sungguhan
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import print_spesial as ps  # noqa: E402

# JANGAN menyentuh logs/ asli (cetak_sebagian.json + .lock, sudah_dicetak.txt dipakai proses cetak sungguhan)
_LOG_TES = Path(tempfile.mkdtemp(prefix="uji-print-log-"))
ps.FILE_SEBAGIAN = _LOG_TES / "cetak_sebagian.json"
ps.FILE_SUDAH_DICETAK = _LOG_TES / "sudah_dicetak.txt"
ps.FOLDER_LOG = _LOG_TES   # catatan per resi


def _buat(folder: Path, *nama: str) -> None:
    for n in nama:
        (folder / n).write_bytes(b"%PDF-1.4")


def uji_folder_sesi_terbaru_pilih_tanggal_lalu_nomor_terbesar():
    with tempfile.TemporaryDirectory() as tmp:
        label = Path(tmp)
        for tanggal, nomor in (("2026-09-30", "1"), ("2026-09-30", "9"), ("2026-09-30", "10"),
                               ("2026-10-01", "1"), ("2026-10-01", "2")):
            (label / tanggal / nomor).mkdir(parents=True)
        (label / "bukan-folder-sesi").mkdir()
        (label / "bukan-folder.txt").write_text("x")
        terbaru = ps.folder_sesi_terbaru(label)
        assert terbaru.name == "2" and terbaru.parent.name == "2026-10-01", terbaru
        print("  folder_sesi_terbaru: pilih tanggal terbaru lalu nomor urut terbesar")


def uji_folder_sesi_terbaru_bandingkan_nomor_sebagai_angka_bukan_teks():
    with tempfile.TemporaryDirectory() as tmp:
        label = Path(tmp)
        for nomor in ("2", "10"):
            (label / "2026-10-01" / nomor).mkdir(parents=True)
        terbaru = ps.folder_sesi_terbaru(label)
        assert terbaru.name == "10", terbaru.name   # bukan "2" (perbandingan teks)
        print("  folder_sesi_terbaru: 10 > 2 (dibandingkan sebagai angka)")


def uji_folder_sesi_terbaru_tidak_ada_folder_sesi():
    with tempfile.TemporaryDirectory() as tmp:
        try:
            ps.folder_sesi_terbaru(Path(tmp))
        except ps.CetakError:
            pass
        else:
            raise AssertionError("seharusnya CetakError kalau tidak ada folder sesi")
        print("  folder_sesi_terbaru: CetakError kalau folder label kosong/tidak ada sesi")


def uji_daftar_label_spesial_hanya_bertanda_spesial_urut_nomor_pick():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        subfolder = folder / "SPESIAL"
        subfolder.mkdir()
        _buat(subfolder,
             "PICK-000155622_SPESIAL_TRC4_2026-10-01_080320.pdf",
             "PICK-000155621_SPESIAL_TRC1_2026-10-01_080302.pdf",
             "PICK-000155700_SPESIAL_TRC9_2026-10-01_090000.pdf",
             "catatan.txt")
        _buat(folder,
             "PICK-000155999_1QTY-REGULER_2026-10-01_091500.pdf",   # bukan spesial, di folder sesi
             "PICK-000156000_KOMBINASI-REGULER_2026-10-01_091600.pdf")   # bukan spesial
        hasil = ps.daftar_label(folder, "spesial")
        assert [f.name for f in hasil] == [
            "PICK-000155621_SPESIAL_TRC1_2026-10-01_080302.pdf",
            "PICK-000155622_SPESIAL_TRC4_2026-10-01_080320.pdf",
            "PICK-000155700_SPESIAL_TRC9_2026-10-01_090000.pdf",
        ], [f.name for f in hasil]
        print("  daftar_label_spesial: hanya file _SPESIAL_ di subfolder SPESIAL, urut nomor PICK naik")


def uji_daftar_label_spesial_gabung_folder_jnt_spx_dan_gabungan():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        subfolder_gabungan = folder / "SPESIAL"
        subfolder_gabungan.mkdir()
        _buat(subfolder_gabungan, "PICK-000155621_SPESIAL_TRC1_2026-10-01_080302.pdf")
        subfolder_jnt = folder / "JNT_SPESIAL"
        subfolder_jnt.mkdir()
        _buat(subfolder_jnt, "PICK-000155622_JNT_SPESIAL_TRC4_2026-10-01_080320.pdf")
        subfolder_spx = folder / "SPX_SPESIAL"
        subfolder_spx.mkdir()
        _buat(subfolder_spx, "PICK-000155700_SPX_SPESIAL_TRC9_2026-10-01_090000.pdf")
        hasil = ps.daftar_label(folder, "spesial")
        assert [f.name for f in hasil] == [
            "PICK-000155621_SPESIAL_TRC1_2026-10-01_080302.pdf",
            "PICK-000155622_JNT_SPESIAL_TRC4_2026-10-01_080320.pdf",
            "PICK-000155700_SPX_SPESIAL_TRC9_2026-10-01_090000.pdf",
        ], [f.name for f in hasil]
        print("  daftar_label_spesial: subfolder SPESIAL (gabungan), JNT_SPESIAL, SPX_SPESIAL "
              "(dari --kurir) semuanya ikut dicari & digabung, urut nomor PICK naik")


def uji_jenis_tanpa_kurir_mencetak_jnt_dulu_lalu_spx_tidak_berselang_seling():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for sub, nomor in (("SPX_SATUAN", (10, 13)), ("JNT_SATUAN", (11, 12))):
            (folder / sub).mkdir()
            _buat(folder / sub, *[f"PICK-{n:09d}_{sub[:3]}-1QTY-REGULER-BLOK-B_2026-12-07_080000.pdf" for n in nomor])
        hasil = ps.daftar_label(folder, "satuan")
        assert [f.parent.name for f in hasil] == ["JNT_SATUAN"] * 2 + ["SPX_SATUAN"] * 2, hasil
        assert ps.cari_nomor_terlompat(hasil, "satuan") == []     # 10-13 lengkap walau urutan cetak bukan nomor
        (folder / "SPX_SATUAN" / "PICK-000000013_SPX-1QTY-REGULER-BLOK-B_2026-12-07_080000.pdf").rename(
            folder / "SPX_SATUAN" / "PICK-000000015_SPX-1QTY-REGULER-BLOK-B_2026-12-07_080000.pdf")
        assert ps.cari_nomor_terlompat(ps.daftar_label(folder, "satuan"), "satuan") == [13, 14]
    print("  jenis satuan: J&T dulu lalu SPX; deteksi nomor terlompat tetap benar")


def uji_daftar_label_spesial_folder_kosong():
    with tempfile.TemporaryDirectory() as tmp:
        assert ps.daftar_label(Path(tmp), "spesial") == []
        print("  daftar_label_spesial: list kosong kalau tidak ada label spesial")


def uji_spx_standard_spesial_terpisah_dari_spx_standard():
    """SPX Standard spesial (seharian & pagi) wajib tidak tercampur dengan SPX Standard per blok / Shopee Pagi
    spesial - baik di sesi baru (folder SPX-STANDARD-SPESIAL) maupun sesi lama (folder SPX_STANDARD & SPX-PAGI-SPESIAL)."""
    blok = "PICK-000400001_SPX-STANDARD-BLOK-A_2026-12-12_080000.pdf"
    spesial = "PICK-000400002_SPX-STANDARD-SPESIAL-SKU-A_2026-12-12_080100.pdf"
    pagi_spesial = "PICK-000400003_SHOPEE-PAGI-SPX-STANDARD-SPESIAL-SKU-B_2026-12-12_080200.pdf"
    hemat_spesial = "PICK-000400004_SHOPEE-PAGI-SPESIAL-SKU-C_2026-12-12_080300.pdf"
    pagi_blok = "PICK-000400005_SHOPEE-PAGI-SPX-STANDARD-BLOK-A_2026-12-12_080400.pdf"
    with tempfile.TemporaryDirectory() as tmp:
        baru, lama = Path(tmp) / "1", Path(tmp) / "2"
        # sesi baru: spesial (seharian + pagi) di folder sendiri
        for sub, nama in (("SPX_STANDARD", blok), ("SPX-STANDARD-SPESIAL", spesial),
                          ("SPX-STANDARD-SPESIAL", pagi_spesial), ("SPX-PAGI-SPESIAL", hemat_spesial),
                          ("SPX_PAGI", pagi_blok)):
            (baru / sub).mkdir(parents=True, exist_ok=True)
            _buat(baru / sub, nama)
        # sesi lama: spesial tercampur di SPX_STANDARD (seharian) & SPX-PAGI-SPESIAL (pagi)
        for sub, nama in (("SPX_STANDARD", blok), ("SPX_STANDARD", spesial),
                          ("SPX-PAGI-SPESIAL", pagi_spesial), ("SPX-PAGI-SPESIAL", hemat_spesial)):
            (lama / sub).mkdir(parents=True, exist_ok=True)
            _buat(lama / sub, nama)
        for folder in (baru, lama):
            nama = lambda j: sorted(f.name for f in ps.daftar_label(folder, j))
            assert nama("spx-standard") == [blok], (folder, nama("spx-standard"))
            assert nama("spx-standard-spesial") == sorted([spesial, pagi_spesial]), nama("spx-standard-spesial")
            assert nama("spx-pagi-spesial") == [hemat_spesial], nama("spx-pagi-spesial")
            assert not set(nama("spx-standard")) & set(nama("spx-standard-spesial"))
        # paket SPX Standard: tiap jenis dicetak sendiri-sendiri (spesial dulu), tak ada file ganda/tercampur
        assert ps.PAKET["spx-standard"][1] == ["spx-standard-spesial", "spx-pagi", "spx-standard"]
        urut, lap = ps.kumpulkan_label(baru, ps.PAKET["spx-standard"][1], sudah=set())
        assert [l["jenis"] for l in lap] == ["spx-standard-spesial", "spx-pagi", "spx-standard"]
        assert [l["akan_dicetak"] for l in lap] == [2, 1, 1], lap
        assert [f.name for f in urut[:2]] == [spesial, pagi_spesial] and urut[2].name == pagi_blok and urut[3].name == blok
        assert ps.JENIS_LABEL["spx-standard-spesial"][0] == "SPX-STANDARD-SPESIAL"
    # tersedia di menu (pilihan satu jenis + grup HARIAN) dan UI
    assert any(j == ["spx-standard-spesial"] for _, grup in ps.MENU for _, j in grup)
    import server_ui
    assert ("SPX Standard Spesial", "spx-standard-spesial") in server_ui.JENIS_UI
    assert [j for _, j in server_ui.JENIS_UI].index("spx-standard-spesial") < [j for _, j in server_ui.JENIS_UI].index("spx-pagi-spesial")
    print("  SPX Standard spesial: jenis sendiri, tidak tercampur dengan spx-standard / spx-pagi-spesial (sesi baru & lama)")


def uji_daftar_label_gtl_sicepat_hanya_file_gtl_sicepat():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        subfolder = folder / "URGENT"
        subfolder.mkdir()
        _buat(subfolder,
             "PICK-000155622_GTL-SICEPAT-BLOK-B_2026-10-01_080320.pdf",
             "PICK-000155621_LAZADA_2026-10-01_080302.pdf",
             "catatan.txt")
        _buat(folder, "PICK-000155999_1QTY-REGULER-BLOK-B_2026-10-01_091500.pdf")
        _buat(subfolder, "PICK-000155620_GTL-SICEPAT-BLOK-A_2026-10-01_080250.pdf")
        hasil = ps.daftar_label(folder, "gtl-sicepat")
        assert [f.name for f in hasil] == [
            "PICK-000155620_GTL-SICEPAT-BLOK-A_2026-10-01_080250.pdf",
            "PICK-000155622_GTL-SICEPAT-BLOK-B_2026-10-01_080320.pdf",
        ], [f.name for f in hasil]
        semua = ps.daftar_label(folder, "gtl-sicepat", saring_nama=False)
        assert len(semua) == 3, [f.name for f in semua]
        print("  daftar_label(gtl-sicepat): hanya PDF GTL-SICEPAT di subfolder URGENT (Lazada "
             "tidak ikut), urut nomor PICK naik, file di folder sesi (bukan subfolder) diabaikan")


def uji_daftar_label_lazada_hanya_file_lazada():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        subfolder = folder / "URGENT"
        subfolder.mkdir()
        _buat(subfolder,
             "PICK-000155623_LAZADA_2026-10-01_090000.pdf",
             "PICK-000155622_GTL-SICEPAT-BLOK-B_2026-10-01_080320.pdf",
             "PICK-000155621_LAZADA_2026-10-01_080302.pdf",
             "PICK-000155624_JNE-LEX_2026-10-01_091000.pdf")
        hasil = ps.daftar_label(folder, "lazada")
        assert [f.name for f in hasil] == [
            "PICK-000155621_LAZADA_2026-10-01_080302.pdf",
            "PICK-000155623_LAZADA_2026-10-01_090000.pdf",
        ], [f.name for f in hasil]
        assert all(ps.POLA_LAZADA.match(f.name) for f in hasil)
        assert not any(ps.POLA_LAZADA.match(f.name) for f in ps.daftar_label(folder, "gtl-sicepat"))
        print("  daftar_label(lazada): hanya PDF LAZADA di subfolder URGENT (GTL-SiCepat/JNE-LEX tidak ikut)")


def _pdf_ukuran(path: Path, *ukuran_pt: tuple[float, float]) -> None:
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=ukuran_pt[0])
    for i, (lebar, tinggi) in enumerate(ukuran_pt):
        c.setPageSize((lebar, tinggi))
        c.rect(5, 5, lebar - 10, tinggi - 10)
        c.drawString(20, tinggi - 30, f"halaman {i + 1}")
        c.showPage()
    c.save()


A5_PT = (419.528, 595.276)


def uji_salinan_skala_lazada_a5_jadi_100x150_isi_68_persen():
    from pypdf import PdfReader
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        a5, hasil = folder / "a5.pdf", folder / "hasil.pdf"
        _pdf_ukuran(a5, A5_PT, A5_PT, A5_PT)
        assert ps.buat_salinan_skala(a5, hasil) is True
        halaman = PdfReader(hasil).pages
        assert len(halaman) == 3, "jumlah halaman harus tetap (cetak terputus memakai nomor halaman)"
        lebar_k, tinggi_k = ps.KERTAS_LABEL_PT
        for h in halaman:
            assert abs(float(h.mediabox.width) - lebar_k) < 0.01 and abs(float(h.mediabox.height) - tinggi_k) < 0.01
            assert [round(float(x), 2) for x in h.cropbox] == [round(float(x), 2) for x in h.mediabox]
            isi = h.get_contents().get_data()
            cm = re.search(rb"([\d.-]+) ([\d.-]+) ([\d.-]+) ([\d.-]+) ([\d.-]+) ([\d.-]+) cm", isi)
            a, b, c, d, tx, ty = (float(x) for x in cm.groups())
            assert (a, b, c, d) == (0.68, 0, 0, 0.68), isi[:200]
            # di tengah kertas: sisa ruang kiri = kanan, atas = bawah
            assert abs(tx - (lebar_k - A5_PT[0] * 0.68) / 2) < 0.01, tx
            assert abs(ty - (tinggi_k - A5_PT[1] * 0.68) / 2) < 0.01, ty
        # label yang sudah 100x150 mm (label Lazada lama, sebelum isFromLz) tidak disalin
        kecil, hasil2 = folder / "kecil.pdf", folder / "hasil2.pdf"
        _pdf_ukuran(kecil, ps.KERTAS_LABEL_PT)
        assert ps.buat_salinan_skala(kecil, hasil2) is False and not hasil2.exists()
        rusak = folder / "rusak.pdf"
        rusak.write_bytes(b"bukan pdf")
        try:
            ps.buat_salinan_skala(rusak, folder / "x.pdf")
        except ps.CetakError:
            pass
        else:
            raise AssertionError("PDF rusak harus jadi CetakError")
        print("  buat_salinan_skala: A5 -> halaman 100x150 mm, isi 68%, jumlah halaman tetap; "
              "100x150 tidak disalin; PDF rusak -> CetakError")


def uji_cetak_lazada_kirim_salinan_skala_noscale():
    import subprocess
    from unittest import mock
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        lazada = folder / "PICK-000161828_LAZADA_2026-10-13_131252.pdf"
        lazada_lama = folder / "PICK-000157489_LAZADA_2026-10-07_073503.pdf"
        gtl = folder / "PICK-000161829_GTL-SICEPAT-BLOK-A_2026-10-13_131300.pdf"
        _pdf_ukuran(lazada, A5_PT, A5_PT)
        _pdf_ukuran(lazada_lama, ps.KERTAS_LABEL_PT)
        _pdf_ukuran(gtl, ps.KERTAS_LABEL_PT)
        dikirim = []

        def palsu(cmd, **kw):
            berkas = Path(cmd[-1])
            dikirim.append((cmd, berkas, berkas.is_file()))
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with mock.patch.object(ps.subprocess, "run", palsu):
            assert ps.cetak(Path("SumatraPDF.exe"), "P", lazada, False) is True
            assert ps.cetak(Path("SumatraPDF.exe"), "P", lazada, False, "2-2") is True
            assert ps.cetak(Path("SumatraPDF.exe"), "P", lazada_lama, False) is True
            assert ps.cetak(Path("SumatraPDF.exe"), "P", gtl, False) is True
        (c1, f1, ada1), (c2, f2, ada2), (c3, f3, _), (c4, f4, _) = dikirim
        assert f1 != lazada and f1.name == lazada.name and ada1, "Lazada harus dikirim sebagai salinan"
        assert c1[c1.index("-print-settings") + 1] == "noscale", c1
        assert c2[c2.index("-print-settings") + 1] == "2-2,noscale", c2
        assert not f1.exists() and not f2.exists(), "salinan sementara harus dihapus setelah cetak"
        assert f3 == lazada_lama and "-print-settings" not in c3, c3
        assert f4 == gtl and "-print-settings" not in c4, c4
        print("  cetak: label Lazada A5 dikirim sebagai salinan skala 68% + noscale (juga dengan "
              "rentang halaman), salinan dihapus; Lazada 100x150 & GTL dikirim apa adanya")


def uji_daftar_label_gtl_sicepat_tidak_ada_varian_kurir():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "JNT_URGENT").mkdir()
        _buat(folder / "JNT_URGENT", "PICK-000155621_GTL-SICEPAT-BLOK-A_2026-10-01_080302.pdf")
        assert ps.daftar_label(folder, "gtl-sicepat") == []
        print("  daftar_label(gtl-sicepat): subfolder JNT_URGENT TIDAK dicari (tidak "
             "punya varian kurir)")


def uji_daftar_label_satuan_gabung_variasi_kurir():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "SATUAN").mkdir()
        _buat(folder / "SATUAN", "PICK-000155621_1QTY-REGULER-BLOK-B_2026-10-01_080302.pdf")
        (folder / "JNT_SATUAN").mkdir()
        _buat(folder / "JNT_SATUAN",
             "PICK-000155622_JNT-1QTY-REGULER-BLOK-C_2026-10-01_080320.pdf")
        (folder / "SPX_SATUAN").mkdir()
        _buat(folder / "SPX_SATUAN",
             "PICK-000155700_SPX-1QTY-REGULER-LAINNYA_2026-10-01_090000.pdf")
        hasil = ps.daftar_label(folder, "satuan")
        assert [f.name for f in hasil] == [
            "PICK-000155621_1QTY-REGULER-BLOK-B_2026-10-01_080302.pdf",
            "PICK-000155622_JNT-1QTY-REGULER-BLOK-C_2026-10-01_080320.pdf",
            "PICK-000155700_SPX-1QTY-REGULER-LAINNYA_2026-10-01_090000.pdf",
        ], [f.name for f in hasil]
        print("  daftar_label(satuan): subfolder SATUAN + JNT_SATUAN + SPX_SATUAN "
             "digabung, urut nomor PICK naik")


def uji_daftar_label_kombinasi_gabung_variasi_kurir():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "KOMBINASI").mkdir()
        _buat(folder / "KOMBINASI",
             "PICK-000155621_KOMBINASI-REGULER-BLOK-A_2026-10-01_080302.pdf")
        (folder / "SPX_KOMBINASI").mkdir()
        _buat(folder / "SPX_KOMBINASI",
             "PICK-000155622_SPX-KOMBINASI-REGULER-BLOK-B_2026-10-01_080320.pdf")
        hasil = ps.daftar_label(folder, "kombinasi")
        assert [f.name for f in hasil] == [
            "PICK-000155621_KOMBINASI-REGULER-BLOK-A_2026-10-01_080302.pdf",
            "PICK-000155622_SPX-KOMBINASI-REGULER-BLOK-B_2026-10-01_080320.pdf",
        ], [f.name for f in hasil]
        print("  daftar_label(kombinasi): subfolder KOMBINASI + SPX_KOMBINASI digabung, "
             "urut nomor PICK naik")


def uji_daftar_label_per_kurir_hanya_subfolder_kurir_itu():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for sub, nama in (("JNT_SPESIAL", "PICK-000155622_JNT_SPESIAL_TRC4_2026-10-01_080320.pdf"),
                          ("SPX_SPESIAL", "PICK-000155700_SPX_SPESIAL_TRC9_2026-10-01_090000.pdf"),
                          ("JNT_SATUAN", "PICK-000155800_JNT-1QTY-REGULER-BLOK-B_2026-10-01_091500.pdf"),
                          ("SPX_SATUAN", "PICK-000155801_SPX-1QTY-REGULER-BLOK-B_2026-10-01_091600.pdf"),
                          ("JNT_KOMBINASI", "PICK-000155900_JNT-KOMBINASI-REGULER-BLOK-A_2026-10-01_092000.pdf"),
                          ("SPX_KOMBINASI", "PICK-000155901_SPX-KOMBINASI-REGULER-BLOK-A_2026-10-01_092100.pdf"),
                          ("SPX_PAGI", "PICK-000156000_SHOPEE-PAGI-BLOK-A_2026-10-01_130000.pdf"),
                          ("JNT_SIANG", "PICK-000156100_JNT-SIANG-BLOK-B_2026-10-01_150000.pdf")):
            (folder / sub).mkdir()
            _buat(folder / sub, nama)
        harapan = {
            "spesial-jnt": ["PICK-000155622_JNT_SPESIAL_TRC4_2026-10-01_080320.pdf"],
            "spesial-spx": ["PICK-000155700_SPX_SPESIAL_TRC9_2026-10-01_090000.pdf"],
            "satuan-jnt": ["PICK-000155800_JNT-1QTY-REGULER-BLOK-B_2026-10-01_091500.pdf"],
            "satuan-spx": ["PICK-000155801_SPX-1QTY-REGULER-BLOK-B_2026-10-01_091600.pdf"],
            "kombinasi-jnt": ["PICK-000155900_JNT-KOMBINASI-REGULER-BLOK-A_2026-10-01_092000.pdf"],
            "kombinasi-spx": ["PICK-000155901_SPX-KOMBINASI-REGULER-BLOK-A_2026-10-01_092100.pdf"],
            "spx-pagi": ["PICK-000156000_SHOPEE-PAGI-BLOK-A_2026-10-01_130000.pdf"],
            "jnt-siang": ["PICK-000156100_JNT-SIANG-BLOK-B_2026-10-01_150000.pdf"],
        }
        for jenis, nama in harapan.items():
            hasil = [f.name for f in ps.daftar_label(folder, jenis)]
            assert hasil == nama, (jenis, hasil)
        # jenis gabungan tetap menggabung kedua kurir
        assert len(ps.daftar_label(folder, "spesial")) == 2
        assert len(ps.daftar_label(folder, "satuan")) == 2
        assert len(ps.daftar_label(folder, "kombinasi")) == 2
        print("  daftar_label per kurir/spx-pagi/jnt-siang: hanya subfolder masing-masing; "
              "jenis gabungan tetap menggabung J&T+SPX")


def uji_nomor_terlompat_abaikan_nomor_yang_ada_di_jenis_kurir_lain():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for sub, nama in (("JNT_SPESIAL", "PICK-000000100_JNT_SPESIAL_A_2026-10-01_080000.pdf"),
                          ("SPX_SPESIAL", "PICK-000000101_SPX_SPESIAL_B_2026-10-01_080100.pdf"),
                          ("JNT_SPESIAL", "PICK-000000102_JNT_SPESIAL_C_2026-10-01_080200.pdf"),
                          ("SATUAN", "PICK-000000103_1QTY_2026-10-01_080300.pdf")):
            (folder / sub).mkdir(exist_ok=True)
            _buat(folder / sub, nama)
        jnt = ps.daftar_label(folder, "spesial-jnt", saring_nama=False)
        assert ps.cari_nomor_terlompat(jnt, "spesial-jnt") == [101]
        assert ps.cari_nomor_terlompat(jnt, "spesial-jnt", ps.nomor_pick_sesi(folder)) == []
        assert ps.cari_nomor_terlompat(jnt, "spesial-jnt", {100, 102}) == [101]
        print("  cari_nomor_terlompat: nomor yang ada di kurir/jenis lain di sesi sama tidak dihitung hilang")


def uji_sudah_dicetak_dilewati_dan_urutan_dipertahankan():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        a, b, c = (folder / n for n in ("PICK-1_a.pdf", "PICK-2_b.pdf", "PICK-3_c.pdf"))
        _buat(folder, a.name, b.name, c.name)
        catatan = folder / "logs" / "sudah.txt"
        assert ps.baca_sudah_dicetak(catatan) == set()
        ps.catat_sudah_dicetak(b, catatan)
        sudah = ps.baca_sudah_dicetak(catatan)
        belum, lewat = ps.saring_belum_dicetak([a, b, c], sudah)
        assert belum == [a, c] and lewat == [b], (belum, lewat)
        print("  sudah_dicetak: file tercatat dilewati, sisanya tetap urut")


def uji_cari_nomor_terlompat_berurut_sempurna():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        subfolder = folder / "SPESIAL"
        subfolder.mkdir()
        _buat(subfolder,
             "PICK-000155621_SPESIAL_TRC1_2026-10-01_080302.pdf",
             "PICK-000155622_SPESIAL_TRC4_2026-10-01_080320.pdf",
             "PICK-000155623_SPESIAL_TRC9_2026-10-01_090000.pdf")
        file_pdf = ps.daftar_label(folder, "spesial")
        assert ps.cari_nomor_terlompat(file_pdf, "spesial") == []
        print("  cari_nomor_terlompat: list kosong kalau nomor PICK berurut sempurna")


def uji_cari_nomor_terlompat_ada_yang_hilang():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        subfolder = folder / "SPESIAL"
        subfolder.mkdir()
        _buat(subfolder,
             "PICK-000155621_SPESIAL_TRC1_2026-10-01_080302.pdf",
             "PICK-000155622_SPESIAL_TRC4_2026-10-01_080320.pdf",
             "PICK-000155625_SPESIAL_TRC9_2026-10-01_090000.pdf")
        file_pdf = ps.daftar_label(folder, "spesial")
        assert ps.cari_nomor_terlompat(file_pdf, "spesial") == [155623, 155624]
        print("  cari_nomor_terlompat: deteksi nomor PICK yang hilang di tengah")


def uji_cari_nomor_terlompat_kurang_dari_2_file():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        subfolder = folder / "SPESIAL"
        subfolder.mkdir()
        _buat(subfolder, "PICK-000155621_SPESIAL_TRC1_2026-10-01_080302.pdf")
        file_pdf = ps.daftar_label(folder, "spesial")
        assert ps.cari_nomor_terlompat(file_pdf, "spesial") == []
        assert ps.cari_nomor_terlompat([], "spesial") == []
        print("  cari_nomor_terlompat: list kosong kalau <2 file (tidak ada rentang untuk dicek)")


def uji_gtl_sicepat_spesial_folder_sendiri_terpisah_dari_urgent():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "GTL_SICEPAT_SPESIAL").mkdir()
        (folder / "URGENT").mkdir()
        _buat(folder / "GTL_SICEPAT_SPESIAL",
              "PICK-000000001_GTL-SICEPAT-SPESIAL-SKU-A_2026-10-23_100000.pdf",
              "PICK-000000002_GTL-SICEPAT-SPESIAL-SKU-B_2026-10-23_100000.pdf")
        _buat(folder / "URGENT",
              "PICK-000000003_GTL-SICEPAT-BLOK-A_2026-10-23_100000.pdf",
              "PICK-000000004_LAZADA_2026-10-23_100000.pdf")
        assert ps.JENIS_LABEL["gtl-spesial"] == ["GTL_SICEPAT_SPESIAL"]
        assert [p.name[:14] for p in ps.daftar_label(folder, "gtl-spesial")] == ["PICK-000000001", "PICK-000000002"]
        assert [p.name[:14] for p in ps.daftar_label(folder, "gtl-sicepat")] == ["PICK-000000003"]
        print("  gtl-spesial: subfolder GTL_SICEPAT_SPESIAL sendiri; gtl-sicepat (URGENT) tidak memuatnya")


def uji_spx_pagi_spesial_folder_sendiri_terpisah_dari_spx_pagi():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "SPX-PAGI-SPESIAL").mkdir()
        (folder / "SPX_PAGI").mkdir()
        _buat(folder / "SPX-PAGI-SPESIAL", "PICK-000000001_SHOPEE-PAGI-SPESIAL-SKU-A_2026-10-23_100000.pdf")
        (folder / "SPX-PAGI-SPESIAL" / "detail-resi-spesial-spx-pagi.xlsx").write_bytes(b"x")   # Excel ikut di folder, bukan label
        _buat(folder / "SPX_PAGI", "PICK-000000002_SHOPEE-PAGI-BLOK-A_2026-10-23_100000.pdf")
        assert ps.JENIS_LABEL["spx-pagi-spesial"] == ["SPX-PAGI-SPESIAL"]
        assert [p.name[:14] for p in ps.daftar_label(folder, "spx-pagi-spesial")] == ["PICK-000000001"]
        assert [p.name[:14] for p in ps.daftar_label(folder, "spx-pagi")] == ["PICK-000000002"]
        print("  spx-pagi-spesial: subfolder SPX-PAGI-SPESIAL sendiri; spx-pagi (SPX_PAGI) tidak memuatnya")


def uji_jnt_siang_spesial_dan_satuan_folder_sendiri():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for sub in ("JNT-SIANG-SPESIAL", "JNTSIANG_SATUAN", "JNT_SIANG"):
            (folder / sub).mkdir()
        _buat(folder / "JNT-SIANG-SPESIAL", "PICK-000000001_JNT-SIANG-SPESIAL-SKU-A_2026-10-23_150000.pdf")
        (folder / "JNT-SIANG-SPESIAL" / "detail-resi-spesial-jnt-siang.xlsx").write_bytes(b"x")
        _buat(folder / "JNTSIANG_SATUAN", "PICK-000000002_JNTSIANG-1QTY-REGULER-BLOK-B_2026-10-23_150001.pdf")
        _buat(folder / "JNT_SIANG", "PICK-000000003_JNT-SIANG-BLOK-A_2026-10-23_150002.pdf")
        assert ps.JENIS_LABEL["jnt-siang-spesial"] == ["JNT-SIANG-SPESIAL"]
        assert ps.JENIS_LABEL["satuan-jnt-siang"] == ["JNTSIANG_SATUAN"]
        assert [p.name[:14] for p in ps.daftar_label(folder, "jnt-siang-spesial")] == ["PICK-000000001"]
        assert [p.name[:14] for p in ps.daftar_label(folder, "satuan-jnt-siang")] == ["PICK-000000002"]
        assert [p.name[:14] for p in ps.daftar_label(folder, "jnt-siang")] == ["PICK-000000003"]
        print("  jnt-siang-spesial & satuan-jnt-siang: folder sendiri (JNT-SIANG-SPESIAL, JNTSIANG_SATUAN), terpisah dari jnt-siang (JNT_SIANG)")


def uji_shopee_pagi_satuan_folder_sendiri():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for sub in ("SPXPAGI_SATUAN", "SPX_PAGI", "SPX_SATUAN"):
            (folder / sub).mkdir()
        _buat(folder / "SPXPAGI_SATUAN", "PICK-000000001_SPXPAGI-1QTY-REGULER-BLOK-B1-2_2026-10-23_130000.pdf")
        _buat(folder / "SPX_PAGI", "PICK-000000002_SHOPEE-PAGI-BLOK-A_2026-10-23_130001.pdf")
        _buat(folder / "SPX_SATUAN", "PICK-000000003_SPX-1QTY-REGULER-BLOK-A_2026-10-23_130002.pdf")
        assert [p.name[:14] for p in ps.daftar_label(folder, "satuan-spx-pagi")] == ["PICK-000000001"]
        assert [p.name[:14] for p in ps.daftar_label(folder, "spx-pagi")] == ["PICK-000000002"]
        assert [p.name[:14] for p in ps.daftar_label(folder, "satuan-spx")] == ["PICK-000000003"]
        print("  satuan-spx-pagi: folder sendiri (SPXPAGI_SATUAN), terpisah dari spx-pagi (SPX_PAGI) & satuan-spx")


def uji_cari_nomor_terlompat_jenis_gtl_sicepat_hitung_dari_semua_urgent():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        subfolder = folder / "URGENT"
        subfolder.mkdir()
        _buat(subfolder,
             "PICK-000155621_GTL-SICEPAT-BLOK-A_2026-10-01_080302.pdf",
             "PICK-000155622_LAZADA_2026-10-01_080400.pdf",
             "PICK-000155625_GTL-SICEPAT-BLOK-A_2026-10-01_090000.pdf")
        semua = ps.daftar_label(folder, "gtl-sicepat", saring_nama=False)
        # picklist Lazada (622) bukan nomor hilang; hanya 623 & 624 yang benar-benar terlompat
        assert ps.cari_nomor_terlompat(semua, "gtl-sicepat") == [155623, 155624]
        print("  cari_nomor_terlompat: gap dihitung dari SEMUA PDF subfolder URGENT, jadi picklist "
             "Lazada di antara nomor GTL-SiCepat tidak dianggap hilang")


def uji_simpan_dan_baca_daftar_gagal_roundtrip():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        gagal = [folder / "a.pdf", folder / "b.pdf"]
        for f in gagal:
            f.write_bytes(b"%PDF-1.4")
        ps.FOLDER_LOG = folder / "logs"
        file_daftar = ps.simpan_daftar_gagal(gagal)
        assert file_daftar.is_file()
        dibaca = ps.baca_daftar_ulang(file_daftar)
        assert [p.name for p in dibaca] == ["a.pdf", "b.pdf"], dibaca
        print("  simpan_daftar_gagal + baca_daftar_ulang: roundtrip cocok, urutan dipertahankan")


def uji_baca_daftar_ulang_lewati_file_yang_sudah_tidak_ada():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        ada = folder / "ada.pdf"
        ada.write_bytes(b"%PDF-1.4")
        file_daftar = folder / "daftar.txt"
        file_daftar.write_text(f"{ada}\n{folder / 'sudah-dihapus.pdf'}\n", encoding="utf-8")
        hasil = ps.baca_daftar_ulang(file_daftar)
        assert [p.name for p in hasil] == ["ada.pdf"], hasil
        print("  baca_daftar_ulang: file yang sudah tidak ada dilewati, bukan error")


def uji_baca_daftar_ulang_file_tidak_ada():
    try:
        ps.baca_daftar_ulang(Path("tidak-ada-file-ini.txt"))
    except ps.CetakError:
        pass
    else:
        raise AssertionError("seharusnya CetakError kalau file daftar tidak ditemukan")
    print("  baca_daftar_ulang: CetakError kalau file daftar sendiri tidak ditemukan")


def uji_cetak_timeout_jadi_cetak_error_dan_batch_lanjut():
    import subprocess
    from unittest import mock
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        a, b = folder / "a.pdf", folder / "b.pdf"
        a.write_bytes(b"%PDF-1.4")
        b.write_bytes(b"%PDF-1.4")
        panggilan = []

        def palsu(cmd, **kw):
            panggilan.append(cmd)
            if cmd[0] == "powershell":      # _matikan_sumatra() lewat PowerShell
                return subprocess.CompletedProcess(cmd, 0, "", "")
            if str(a) in cmd:
                raise subprocess.TimeoutExpired(cmd, 1)
            return subprocess.CompletedProcess(cmd, 0, "", "")

        dicatat = []
        with mock.patch.object(ps.subprocess, "run", palsu),                 mock.patch.object(ps, "catat_sudah_dicetak", dicatat.append),                 mock.patch.object(ps, "JEDA_ANTAR_CETAK_S", 0),                 mock.patch.object(ps, "JEDA_ULANG_CETAK_S", 0):
            berhasil, gagal = ps.cetak_semua(Path("SumatraPDF.exe"), "P", [a, b], False)
        assert gagal == [a] and berhasil == [b], (berhasil, gagal)
        sumatra_a = [c for c in panggilan if c[0] != "powershell" and str(a) in c]
        assert len(sumatra_a) == 1 + ps.PERCOBAAN_ULANG_CETAK, "file gagal harus dicoba ulang otomatis"
        assert not any(c[0] == "taskkill" for c in panggilan), "taskkill /IM mematikan cetak printer lain"
        mati = [c for c in panggilan if c[0] == "powershell" and "Stop-Process" in c[-1]]
        assert len(mati) == 1 + ps.PERCOBAAN_ULANG_CETAK, mati
        assert all(str(a) in m[-1] and str(b) not in m[-1] for m in mati), mati
        print("  cetak: timeout SumatraPDF -> file masuk gagal, hanya proses milik file itu dimatikan, batch lanjut")


def uji_timeout_sumatra_dari_env():
    import os
    from unittest import mock
    for nilai, harapan in (("600", 600), ("abc", 300), ("-5", 300), ("0", 300)):
        with mock.patch.dict(os.environ, {"SUMATRA_TIMEOUT_S": nilai}):
            assert ps._timeout_sumatra() == harapan, (nilai, ps._timeout_sumatra())
    with mock.patch.dict(os.environ, clear=False):
        os.environ.pop("SUMATRA_TIMEOUT_S", None)
        assert ps._timeout_sumatra() == 300
    print("  _timeout_sumatra: env SUMATRA_TIMEOUT_S dipakai, bawaan & tidak valid -> 300 detik (5 menit)")


# -------------------------------------------------- mode event (SPX Hemat / SPX Standard)
def uji_daftar_label_event_folder_terpisah_dan_tidak_masuk_jenis_gabungan():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        isi = {
            "JNT_SPESIAL": "PICK-000200001_JNT_SPESIAL_A_2026-10-10_080000.pdf",
            "SPXHEMAT_SPESIAL": "PICK-000200002_SPXHEMAT_SPESIAL_B_2026-10-10_080100.pdf",
            "SPXHEMATPAGI_SPESIAL": "PICK-000200003_SPXHEMATPAGI_SPESIAL_C_2026-10-10_080200.pdf",
            "SPXHEMAT_SATUAN": "PICK-000200004_SPXHEMAT-1QTY-REGULER-BLOK-B_2026-10-10_080300.pdf",
            "SPXHEMATPAGI_SATUAN": "PICK-000200005_SPXHEMATPAGI-1QTY-REGULER-BLOK-B_2026-10-10_080400.pdf",
            "SPXHEMAT_KOMBINASI": "PICK-000200006_SPXHEMAT-KOMBINASI-REGULER-BLOK-A_2026-10-10_080500.pdf",
            "SPXHEMATPAGI_KOMBINASI": "PICK-000200007_SPXHEMATPAGI-KOMBINASI-REGULER-BLOK-A_2026-10-10_080600.pdf",
            "SPX_STANDARD": "PICK-000200008_SPX-STANDARD-BLOK-A_2026-10-10_080700.pdf",
            "SPX_PAGI": "PICK-000200009_SHOPEE-PAGI-SPX-STANDARD-BLOK-A_2026-10-10_080800.pdf",
        }
        for sub, nama in isi.items():
            (folder / sub).mkdir()
            _buat(folder / sub, nama)
        harapan = {
            "spesial-spx-hemat": "SPXHEMAT_SPESIAL", "spesial-spx-hemat-pagi": "SPXHEMATPAGI_SPESIAL",
            "satuan-spx-hemat": "SPXHEMAT_SATUAN", "satuan-spx-hemat-pagi": "SPXHEMATPAGI_SATUAN",
            "kombinasi-spx-hemat": "SPXHEMAT_KOMBINASI",
            "kombinasi-spx-hemat-pagi": "SPXHEMATPAGI_KOMBINASI",
            "spx-standard": "SPX_STANDARD", "spx-pagi": "SPX_PAGI",
            "spesial-jnt": "JNT_SPESIAL",     # J&T mode event = folder & jenis yang sama dgn harian
        }
        for jenis, sub in harapan.items():
            assert [f.name for f in ps.daftar_label(folder, jenis)] == [isi[sub]], jenis
        # jenis gabungan harian TIDAK berubah: hanya folder harian, event tidak ikut
        assert [f.name for f in ps.daftar_label(folder, "spesial")] == [isi["JNT_SPESIAL"]]
        assert ps.daftar_label(folder, "satuan") == []
        assert ps.daftar_label(folder, "kombinasi") == []
        print("  jenis event: tiap folder (SPXHEMAT_*, SPXHEMATPAGI_*, SPX_STANDARD) punya jenis "
              "sendiri; jenis gabungan harian tidak ikut mencetak label event")


def uji_pola_spesial_mengenali_awalan_kurir_event():
    cocok = {
        "PICK-000000001_SPESIAL_X_2026-10-10_080000.pdf": 1,
        "PICK-000000002_JNT_SPESIAL_X_2026-10-10_080000.pdf": 2,
        "PICK-000000003_SPX_SPESIAL_X_2026-10-10_080000.pdf": 3,
        "PICK-000000004_SPXHEMAT_SPESIAL_X_2026-10-10_080000.pdf": 4,
        "PICK-000000005_SPXHEMATPAGI_SPESIAL_X_2026-10-10_080000.pdf": 5,
    }
    for nama, nomor in cocok.items():
        m = ps.POLA_SPESIAL.match(nama)
        assert m and int(m.group(1)) == nomor, nama
    assert not ps.POLA_SPESIAL.match("PICK-000000007_SPXHEMAT-1QTY-REGULER-BLOK-B_2026-10-10.pdf")
    print("  POLA_SPESIAL: mengenali awalan SPXHEMAT_/SPXHEMATPAGI_ selain JNT_/SPX_")


def uji_nomor_terlompat_event_tidak_menghitung_jenis_event_lain():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for sub, nama in (("SPXHEMAT_SPESIAL", "PICK-000000100_SPXHEMAT_SPESIAL_A_2026-10-10_080000.pdf"),
                          ("SPXHEMATPAGI_SPESIAL", "PICK-000000101_SPXHEMATPAGI_SPESIAL_B_2026-10-10_080100.pdf"),
                          ("SPXHEMAT_SPESIAL", "PICK-000000102_SPXHEMAT_SPESIAL_C_2026-10-10_080200.pdf"),
                          ("SPX_STANDARD", "PICK-000000103_SPX-STANDARD-BLOK-A_2026-10-10_080300.pdf")):
            (folder / sub).mkdir(exist_ok=True)
            _buat(folder / sub, nama)
        hemat = ps.daftar_label(folder, "spesial-spx-hemat", saring_nama=False)
        assert ps.cari_nomor_terlompat(hemat, "spesial-spx-hemat") == [101]
        assert ps.cari_nomor_terlompat(hemat, "spesial-spx-hemat", ps.nomor_pick_sesi(folder)) == [], \
            "101 ada di folder Shopee Pagi (jenis lain) -> bukan nomor hilang"
        print("  cari_nomor_terlompat: nomor di folder event lain (Pagi/Standard) tidak dihitung hilang")


def uji_folder_dan_nama_file_buatan_proses_label_terbaca_print_spesial():
    import proses_label as pl

    for kurir in ("spx-hemat", "spx-hemat-pagi"):
        assert ps.JENIS_LABEL[f"spesial-{kurir}"] == [pl._tag_spesial(kurir)], kurir
        assert ps.JENIS_LABEL[f"satuan-{kurir}"] == [pl._gabung_kurir(pl.SUBFOLDER_SATUAN, kurir)]
        assert ps.JENIS_LABEL[f"kombinasi-{kurir}"] == \
            [pl._gabung_kurir(pl.SUBFOLDER_KOMBINASI, kurir)]
        # nama file PDF spesial yang dibuat lanjutkan_picklist(): f"{picklist_no}_{tag}_{sku}_..."
        nama = f"PICK-000200123_{pl._tag_spesial(kurir)}_TRC1_2026-10-10_080000.pdf"
        assert ps.POLA_SPESIAL.match(nama), nama
    assert ps.JENIS_LABEL["spx-standard"] == [pl.SUBFOLDER_SPX_STANDARD]
    assert ps.JENIS_LABEL["spx-pagi"] == [pl.SUBFOLDER_SPX_PAGI]
    print("  folder/tag buatan proses_label (SPXHEMAT*, SPXHEMATPAGI*, SPX_STANDARD, SPX_PAGI) "
          "sama persis dengan yang dicari print_spesial")


def uji_bat_cetak_tinggal_menu_dan_empat_pintasan_harian():
    """Daftar .bat cetak sengaja dikunci: menu + 4 pintasan harian. Menambah .bat cetak baru
    harus disengaja (ubah daftar ini), bukan menumpuk lagi satu per jenis."""
    import re

    assert not list(ROOT.glob("cetak-label*.bat")), "semua .bat cetak harus di bat/"
    ada = sorted(f.name for f in (ROOT / "bat").glob("cetak-label*.bat"))
    assert ada == ["cetak-label-gtl-sicepat.bat", "cetak-label-kombinasi.bat",
                   "cetak-label-satuan.bat", "cetak-label-spesial.bat",
                   "cetak-label.bat"], ada
    # 4 pintasan harian memanggil tepat 1 jenis yang valid
    for nama, jenis in (("cetak-label-spesial.bat", "spesial"),
                        ("cetak-label-satuan.bat", "satuan"),
                        ("cetak-label-kombinasi.bat", "kombinasi"),
                        ("cetak-label-gtl-sicepat.bat", "gtl-sicepat")):
        panggil = re.findall(r"--jenis\s+(\S+)", (ROOT / "bat" / nama).read_text(encoding="utf-8"))
        assert panggil == [jenis] and jenis in ps.JENIS_LABEL, (nama, panggil)
    # menu: memanggil print_spesial.py tanpa --jenis/--paket (-> menu) dan meneruskan argumen (%*)
    isi = (ROOT / "bat" / "cetak-label.bat").read_text(encoding="utf-8")
    baris = [b for b in isi.splitlines() if b.startswith('".venv')]
    assert len(baris) == 1 and "print_spesial.py %*" in baris[0], baris
    assert "--jenis" not in baris[0] and "--paket" not in baris[0], baris
    print("  .bat cetak: cetak-label.bat (menu, meneruskan argumen) + 4 pintasan harian, "
          "tidak ada .bat per jenis lagi")


def uji_semua_jenis_dan_paket_terjangkau_dari_menu():
    dari_menu = {j for _, pilihan in ps.MENU for _, jenis in pilihan for j in jenis}
    assert dari_menu == set(ps.JENIS_LABEL), (set(ps.JENIS_LABEL) - dari_menu,
                                               dari_menu - set(ps.JENIS_LABEL))
    for kode, (judul, jenis) in ps.PAKET.items():
        assert judul and jenis and all(j in ps.JENIS_LABEL for j in jenis), kode
        assert len(jenis) == len(set(jenis)), f"paket {kode} berisi jenis ganda"
        assert any(pilihan_jenis == jenis for _, pilihan in ps.MENU
                   for _, pilihan_jenis in pilihan), f"paket {kode} tidak ada di menu"
    # SEMUA EVENT = J&T -> J&T NDD -> Hemat Pagi -> Hemat -> Standard, tanpa jenis harian gabungan
    semua = ps.PAKET["event-semua"][1]
    assert semua == (ps.PAKET["kemarin"][1] + ps.PAKET["jnt"][1] + ps.PAKET["jnt-ndd"][1] + ps.PAKET["spx-hemat-pagi"][1]
                     + ps.PAKET["spx-hemat"][1] + ps.PAKET["spx-standard"][1])
    assert not {"spesial", "satuan", "kombinasi", "gtl-sicepat", "jnt-siang"} & set(semua)
    assert ps.PAKET["event-urgent-siang"][1] == ["gtl-spesial", "gtl-sicepat", "jnt-siang-spesial", "satuan-jnt-siang", "jnt-siang"]
    print(f"  {len(ps.JENIS_LABEL)} jenis & {len(ps.PAKET)} paket semuanya terjangkau dari menu; "
          "SEMUA EVENT berurutan J&T -> J&T NDD -> Hemat Pagi -> Hemat -> Standard")


def _menu(masukan):
    """Jalankan menu_pilih_jenis() dengan ketikan `masukan` (list); kembalikan (hasil, layar)."""
    antre = list(masukan)
    layar = []

    def baca(prompt):
        if not antre:
            raise EOFError
        return antre.pop(0)
    return ps.menu_pilih_jenis(baca, layar.append), "\n".join(layar)


def uji_menu_memilih_jenis_paket_keluar_dan_salah_ketik():
    # grup 1 (HARIAN) pilihan 1-6 = J&T lalu SPX (spesial, satuan, kombinasi) - tidak ada pilihan gabungan
    assert [_menu(["1", str(n)])[0] for n in range(1, 7)] == [
        ["spesial-jnt"], ["satuan-jnt"], ["kombinasi-jnt"], ["spesial-spx"], ["satuan-spx"], ["kombinasi-spx"]]
    # pilihan 7 = GTL & SiCepat spesial, pilihan 8 = GTL & SiCepat per blok
    assert _menu(["1", "7"])[0] == ["gtl-spesial"]
    assert _menu(["1", "8"])[0] == ["gtl-sicepat"]
    # grup 2 (EVENT) pilihan 1 = SEMUA EVENT
    hasil, layar = _menu(["2", "1"])
    assert hasil == ps.PAKET["event-semua"][1]
    assert "SEMUA EVENT" in layar and "->" in layar
    # grup 2 pilihan 2 = paket J&T; grup 3 (PER KURIR) pilihan 2 = paket SPX
    assert _menu(["2", "2"])[0] == ps.PAKET["jnt"][1]
    assert _menu(["3", "2"])[0] == ps.PAKET["spx"][1]
    # grup terakhir: satu jenis, mis. pilihan 1 = jenis pertama urut abjad
    assert _menu([str(len(ps.MENU)), "1"])[0] == [sorted(ps.JENIS_LABEL)[0]]
    # 0 di menu utama = keluar; 0 di submenu = kembali (lalu keluar); input habis = keluar
    assert _menu(["0"])[0] is None
    assert _menu(["1", "0", "0"])[0] is None
    assert _menu([])[0] is None
    # salah ketik diulang, tidak meloncat atau menutup
    hasil, layar = _menu(["x", "9", "1", "99", "abc", "2"])
    assert hasil == ["satuan-jnt"] and layar.count("tidak dikenali") == 4, layar
    print("  menu: pilih jenis/paket per grup, 0 = kembali/keluar, input habis = keluar, "
          "salah ketik diulang")


def uji_parse_jenis_dan_pilih_jenis():
    from types import SimpleNamespace

    assert ps.parse_jenis("spesial") == ["spesial"]
    assert ps.parse_jenis("spesial-jnt, satuan-jnt,spesial-jnt") == ["spesial-jnt", "satuan-jnt"]
    for salah in ("", "tidak-ada", "spesial,hemat"):
        try:
            ps.parse_jenis(salah)
        except argparse_error():
            pass
        else:
            raise AssertionError(f"parse_jenis({salah!r}) harus ditolak")
    # urutan prioritas: --jenis, lalu --paket, lalu menu
    dari_menu = lambda: ["kombinasi"]    # noqa: E731
    assert ps.pilih_jenis(SimpleNamespace(jenis=["spesial"], paket=None), lambda p: "1") == ["spesial"]
    assert ps.pilih_jenis(SimpleNamespace(jenis=None, paket="jnt")) == ps.PAKET["jnt"][1]
    assert ps.pilih_jenis(SimpleNamespace(jenis=None, paket=None), lambda p: "1" if "Pilih" in p
                          else "", lambda s: None)[0] == "spesial-jnt"
    print("  parse_jenis: daftar dipisah koma (duplikat dibuang, jenis salah ditolak); "
          "pilih_jenis: --jenis, lalu --paket, lalu menu")


def argparse_error():
    import argparse
    return argparse.ArgumentTypeError


def uji_kumpulkan_label_beberapa_jenis_berurutan_tanpa_duplikat():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        isi = {
            "JNT_SPESIAL": ["PICK-000300005_JNT_SPESIAL_A_2026-10-10_080000.pdf",
                            "PICK-000300001_JNT_SPESIAL_B_2026-10-10_080100.pdf"],
            "JNT_SATUAN": ["PICK-000300003_JNT-1QTY-REGULER-BLOK-B_2026-10-10_080200.pdf"],
            "SPXHEMAT_SATUAN": ["PICK-000300002_SPXHEMAT-1QTY-REGULER-BLOK-B_2026-10-10_080300.pdf"],
        }
        for sub, nama_file in isi.items():
            (folder / sub).mkdir()
            _buat(folder / sub, *nama_file)

        urut, lap = ps.kumpulkan_label(folder, ["spesial-jnt", "satuan-jnt", "satuan-spx-hemat"],
                                       sudah=set())
        # tiap jenis urut nomor PICK-nya sendiri; jenis berikutnya menyusul setelahnya
        assert [f.name[:14] for f in urut] == [
            "PICK-000300001", "PICK-000300005", "PICK-000300003", "PICK-000300002"], urut
        assert [(x["jenis"], x["ditemukan"], x["akan_dicetak"]) for x in lap] == [
            ("spesial-jnt", 2, 2), ("satuan-jnt", 1, 1), ("satuan-spx-hemat", 1, 1)]

        # jenis gabungan + jenis per kurir: file yang sama hanya dicetak sekali (di jenis pertama)
        urut, lap = ps.kumpulkan_label(folder, ["spesial", "spesial-jnt"], sudah=set())
        assert len(urut) == 2 and lap[1]["ditemukan"] == 0, (urut, lap)

        # yang sudah tercetak dilewati, kecuali cetak_ulang_semua
        sudah = {str(urut[0].resolve())}
        urut2, lap2 = ps.kumpulkan_label(folder, ["spesial-jnt"], sudah=sudah)
        assert len(urut2) == 1 and lap2[0]["sudah_tercetak"] == 1
        urut3, _ = ps.kumpulkan_label(folder, ["spesial-jnt"], cetak_ulang_semua=True, sudah=sudah)
        assert len(urut3) == 2

        # jenis tanpa folder = kosong, bukan error
        assert ps.kumpulkan_label(folder, ["spx-standard"], sudah=set())[0] == []

        # nomor terlompat dihitung gabungan semua jenis; nomor di jenis lain sesi sama tidak hilang
        # nomor ...2 & ...3 ada di jenis lain sesi yang sama (bukan hilang); ...4 memang tidak ada
        assert ps.nomor_terlompat_semua(folder, ["spesial-jnt", "satuan-jnt"]) == [300004]
        assert ps.nomor_terlompat_semua(folder, ["spesial-jnt"]) == [300004]
        _buat(folder / "SPXHEMAT_SATUAN", "PICK-000300004_SPXHEMAT-1QTY-REGULER-BLOK-B_x.pdf")
        assert ps.nomor_terlompat_semua(folder, ["spesial-jnt", "satuan-jnt"]) == []
    print("  kumpulkan_label: beberapa jenis berurutan (tiap jenis urut PICK), file ganda sekali "
          "cetak, sudah-tercetak dilewati, folder kosong aman")


def uji_main_jenis_banyak_pilih_printer_sekali():
    """Alur main(): 2 jenis -> pilih printer SEKALI, konfirmasi SEKALI, semua file tercetak
    berurutan (SumatraPDF/printer ditiru)."""
    import sys
    from unittest import mock

    with tempfile.TemporaryDirectory() as tmp:
        label = Path(tmp) / "label-pengiriman"
        folder = label / "2026-10-10" / "1"
        for sub, nama_file in (("JNT_SPESIAL", "PICK-000400001_JNT_SPESIAL_A_2026-10-10_080000.pdf"),
                               ("JNT_SATUAN", "PICK-000400002_JNT-1QTY-REGULER-BLOK-B_2026-10-10_080100.pdf")):
            (folder / sub).mkdir(parents=True)
            _buat(folder / sub, nama_file)
        log_dir = Path(tmp) / "logs"
        dicetak = []
        panggilan = {"printer": 0, "konfirmasi": 0}

        def pilih_printer(daftar):
            panggilan["printer"] += 1
            return "PRINTER-X"

        def input_palsu(prompt=""):
            panggilan["konfirmasi"] += 1
            return "y"

        with mock.patch.object(ps, "FOLDER_LABEL", label), mock.patch.object(ps, "FOLDER_LOG", log_dir), \
                mock.patch.object(ps, "FILE_SUDAH_DICETAK", log_dir / "sudah_dicetak.txt"), \
                mock.patch.object(ps, "cari_sumatra", return_value=Path("sumatra.exe")), \
                mock.patch.object(ps, "daftar_printer", return_value=["PRINTER-X"]), \
                mock.patch.object(ps, "pilih_printer", side_effect=pilih_printer), \
                mock.patch.object(ps, "dukungan_pemantauan_job", return_value=False), \
                mock.patch.object(ps, "cetak", side_effect=lambda s, p, f, pantau: dicetak.append(f.name) or True), \
                mock.patch.object(ps, "JEDA_ANTAR_CETAK_S", 0), \
                mock.patch.object(ps, "siapkan_log"), \
                mock.patch("builtins.input", input_palsu), \
                mock.patch.object(sys, "argv", ["print_spesial.py", "--folder", str(folder), "--jenis", "satuan-jnt,spesial-jnt"]):
            assert ps.main() == 0
        # urutan = urutan jenis yang diminta (satuan dulu), printer & konfirmasi masing-masing 1x
        assert dicetak == ["PICK-000400002_JNT-1QTY-REGULER-BLOK-B_2026-10-10_080100.pdf",
                           "PICK-000400001_JNT_SPESIAL_A_2026-10-10_080000.pdf"], dicetak
        assert panggilan == {"printer": 1, "konfirmasi": 1}, panggilan
        # dijalankan lagi: semuanya sudah tercatat tercetak -> tidak ada yang dicetak ulang
        dicetak.clear()
        with mock.patch.object(ps, "FOLDER_LABEL", label), mock.patch.object(ps, "FOLDER_LOG", log_dir), \
                mock.patch.object(ps, "FILE_SUDAH_DICETAK", log_dir / "sudah_dicetak.txt"), \
                mock.patch.object(ps, "siapkan_log"), \
                mock.patch.object(sys, "argv", ["print_spesial.py", "--folder", str(folder), "--paket", "jnt"]):
            assert ps.main() == 0
        assert dicetak == []
    print("  main(): --jenis a,b -> printer & konfirmasi 1x, dicetak berurutan sesuai daftar; "
          "jalan lagi = sudah tercatat, tidak dicetak ulang")


def uji_daftar_folder_sesi_dua_hari_terlama_ke_terbaru():
    from datetime import date

    with tempfile.TemporaryDirectory() as tmp:
        label = Path(tmp)
        for tanggal, nomor in (("2026-10-06", "4"), ("2026-10-07", "10"), ("2026-10-07", "2"),
                               ("2026-10-08", "1"), ("2026-10-09", "1"), ("2026-13-45", "1")):
            (label / tanggal / nomor).mkdir(parents=True)
        (label / "2026-10-07" / "bukan-sesi").mkdir()
        (label / "bukan-folder-sesi").mkdir()
        nama = lambda hari: [f"{p.parent.name}/{p.name}"    # noqa: E731
                             for p in ps.daftar_folder_sesi(label, hari, date(2026, 10, 8))]
        # 2 hari = kemarin + hari ini; masa depan tidak dibuang; urut angka, bukan teks
        assert nama(2) == ["2026-10-07/2", "2026-10-07/10", "2026-10-08/1", "2026-10-09/1"], nama(2)
        assert nama(1) == ["2026-10-08/1", "2026-10-09/1"], nama(1)
        assert nama(3)[0] == "2026-10-06/4"
        assert ps.daftar_folder_sesi(Path(tmp) / "tidak-ada", 2) == []
    print("  daftar_folder_sesi: N hari terakhir, terlama -> terbaru, nomor sebagai angka, "
          "tanggal/folder tidak valid dibuang")


def uji_tanya_cakupan_sesi():
    def tanya(masukan):
        antre = list(masukan)

        def baca(prompt):
            if not antre:
                raise EOFError
            return antre.pop(0)
        layar = []
        return ps.tanya_cakupan_sesi(2, baca, layar.append), "\n".join(layar)

    assert tanya(["2"])[0] is True
    assert tanya(["1"])[0] is False and tanya([""])[0] is False and tanya([])[0] is False
    hasil, layar = tanya(["x", "3", "2"])
    assert hasil is True and layar.count("tidak dikenali") == 2, layar
    print("  tanya_cakupan_sesi: 2 = semua sesi, 1/Enter/EOF = terbaru, salah ketik diulang")


def uji_main_semua_sesi_malam_dan_pagi_sekali_jalan():
    """--semua-sesi: sesi malam (kemarin) + pagi (hari ini) tercetak dalam SATU sesi cetak,
    terlama dulu; yang sudah tercetak dilewati; nomor terlompat dicek per sesi."""
    import sys
    from datetime import date, timedelta
    from unittest import mock

    kemarin = (date.today() - timedelta(days=1)).isoformat()
    hari_ini = date.today().isoformat()
    lama = (date.today() - timedelta(days=5)).isoformat()
    with tempfile.TemporaryDirectory() as tmp:
        label = Path(tmp) / "label-pengiriman"
        for tanggal, sesi, nomor in ((lama, "1", 100), (kemarin, "5", 200), (kemarin, "6", 300),
                                     (hari_ini, "1", 400)):
            folder = label / tanggal / sesi / "JNT_SATUAN"
            folder.mkdir(parents=True)
            _buat(folder, f"PICK-{nomor:09d}_JNT-1QTY-REGULER-BLOK-B_x.pdf")
        log_dir = Path(tmp) / "logs"
        dicetak, panggilan = [], {"printer": 0, "input": 0}

        def pilih_printer(daftar):
            panggilan["printer"] += 1
            return "PRINTER-X"

        def input_palsu(prompt=""):
            panggilan["input"] += 1
            return "y"

        asli_terbaru = ps.folder_sesi_terbaru

        def jalankan(*argumen):
            dicetak.clear()
            with mock.patch.object(ps, "FOLDER_LABEL", label), mock.patch.object(ps, "FOLDER_LOG", log_dir), \
                    mock.patch.object(ps, "folder_sesi_terbaru", lambda: asli_terbaru(label)), \
                    mock.patch.object(ps, "FILE_SUDAH_DICETAK", log_dir / "sudah_dicetak.txt"), \
                    mock.patch.object(ps, "cari_sumatra", return_value=Path("sumatra.exe")), \
                    mock.patch.object(ps, "daftar_printer", return_value=["PRINTER-X"]), \
                    mock.patch.object(ps, "pilih_printer", side_effect=pilih_printer), \
                    mock.patch.object(ps, "dukungan_pemantauan_job", return_value=False), \
                    mock.patch.object(ps, "cetak", side_effect=lambda s, p, f, pantau: dicetak.append(f.parent.parent.parent.name + "/" + f.parent.parent.name) or True), \
                    mock.patch.object(ps, "JEDA_ANTAR_CETAK_S", 0), \
                    mock.patch.object(ps, "siapkan_log"), \
                    mock.patch("builtins.input", input_palsu), \
                    mock.patch.object(sys, "argv", ["print_spesial.py", *argumen]):
                return ps.main()

        assert jalankan("--jenis", "satuan-jnt", "--semua-sesi") == 0
        # sesi 5 harian lama (5 hari lalu) tidak ikut; urut kemarin/5, kemarin/6, hari ini/1
        assert dicetak == [f"{kemarin}/5", f"{kemarin}/6", f"{hari_ini}/1"], dicetak
        assert panggilan == {"printer": 1, "input": 1}, panggilan   # printer & konfirmasi 1x
        # dijalankan lagi (pagi): semuanya sudah tercatat -> tidak ada yang dicetak dobel
        assert jalankan("--jenis", "satuan-jnt", "--semua-sesi") == 0 and dicetak == []
        # --hari 7 menjangkau sesi lama juga, sisanya sudah tercetak
        assert jalankan("--jenis", "satuan-jnt", "--semua-sesi", "--hari", "7") == 0
        assert dicetak == [f"{lama}/1"], dicetak
        # tanpa --semua-sesi (dan tanpa menu) tetap sesi terbaru saja, perilaku lama
        assert jalankan("--jenis", "satuan-jnt", "--cetak-ulang-semua") == 0
        assert dicetak == [f"{hari_ini}/1"], dicetak
        # tidak bisa digabung dengan --folder
        try:
            jalankan("--jenis", "satuan-jnt", "--semua-sesi", "--folder", str(label))
        except SystemExit as e:
            assert e.code == 2
        else:
            raise AssertionError("--semua-sesi + --folder harus ditolak")
    print("  main(--semua-sesi): sesi malam + pagi dicetak sekali jalan terlama dulu, printer 1x, "
          "ulang = tidak dobel, --hari melebarkan, tanpa flag = sesi terbaru")


def uji_pilih_file_spesifik_validasi_dan_urutan():
    with tempfile.TemporaryDirectory() as tmp:
        label = Path(tmp) / "label-pengiriman"
        folder = label / "2026-10-07" / "1" / "SPESIAL"
        folder.mkdir(parents=True)
        _buat(folder, "PICK-000000002_SPESIAL_B_x.pdf", "PICK-000000001_SPESIAL_A_x.pdf")
        (folder / "catatan.txt").write_text("x")
        luar = Path(tmp) / "luar.pdf"
        luar.write_bytes(b"%PDF-1.4")
        rel_b = "2026-10-07/1/SPESIAL/PICK-000000002_SPESIAL_B_x.pdf"
        abs_a = str(folder / "PICK-000000001_SPESIAL_A_x.pdf")
        hasil = ps.pilih_file_spesifik([rel_b, abs_a, rel_b], label)   # relatif+absolut, duplikat
        assert [f.name for f in hasil] == ["PICK-000000002_SPESIAL_B_x.pdf",
                                           "PICK-000000001_SPESIAL_A_x.pdf"], hasil  # urutan pilihan
        for buruk in ([str(luar)], ["../../luar.pdf"], ["2026-10-07/1/SPESIAL/catatan.txt"],
                      ["2026-10-07/1/SPESIAL/tidak-ada.pdf"], [], ["  "]):
            try:
                ps.pilih_file_spesifik(buruk, label)
            except ps.CetakError:
                pass
            else:
                raise AssertionError(f"harus ditolak: {buruk}")
        daftar = Path(tmp) / "pilihan.txt"
        daftar.write_text(rel_b + "\n\n" + abs_a + "\n", encoding="utf-8")
        assert len(ps.pilih_file_spesifik(ps.baca_file_dari(daftar), label)) == 2
    print("  pilih_file_spesifik: urutan pilihan, duplikat dibuang, di luar folder/non-PDF/hilang ditolak")


def uji_main_file_cetak_hanya_pilihan_dan_lewati_yang_sudah_tercetak():
    from unittest import mock

    with tempfile.TemporaryDirectory() as tmp:
        label = Path(tmp) / "label-pengiriman"
        folder = label / "2026-10-07" / "1" / "SPESIAL"
        folder.mkdir(parents=True)
        _buat(folder, "PICK-000000001_SPESIAL_A_x.pdf", "PICK-000000002_SPESIAL_B_x.pdf",
              "PICK-000000003_SPESIAL_C_x.pdf")
        log_dir = Path(tmp) / "logs"
        dicetak = []

        def jalankan(*argumen):
            dicetak.clear()
            with mock.patch.object(ps, "FOLDER_LABEL", label), mock.patch.object(ps, "FOLDER_LOG", log_dir),                     mock.patch.object(ps, "FILE_SUDAH_DICETAK", log_dir / "sudah_dicetak.txt"),                     mock.patch.object(ps, "cari_sumatra", return_value=Path("sumatra.exe")),                     mock.patch.object(ps, "daftar_printer", return_value=["PRINTER-X"]),                     mock.patch.object(ps, "pilih_printer", return_value="PRINTER-X"),                     mock.patch.object(ps, "dukungan_pemantauan_job", return_value=False),                     mock.patch.object(ps, "cetak", side_effect=lambda s, p, f, pantau: dicetak.append(f.name) or True),                     mock.patch.object(ps, "JEDA_ANTAR_CETAK_S", 0),                     mock.patch.object(ps, "siapkan_log"),                     mock.patch("builtins.input", lambda prompt="": "y"),                     mock.patch.object(sys, "argv", ["print_spesial.py", *argumen]):
                return ps.main()

        c, a = "2026-10-07/1/SPESIAL/PICK-000000003_SPESIAL_C_x.pdf", "2026-10-07/1/SPESIAL/PICK-000000001_SPESIAL_A_x.pdf"
        assert jalankan("--file", c, "--file", a) == 0
        assert dicetak == ["PICK-000000003_SPESIAL_C_x.pdf", "PICK-000000001_SPESIAL_A_x.pdf"], dicetak
        # file yang sama lagi: sudah tercatat -> tidak dicetak dobel; B tidak pernah ikut
        assert jalankan("--file", c, "--file", "2026-10-07/1/SPESIAL/PICK-000000002_SPESIAL_B_x.pdf") == 0
        assert dicetak == ["PICK-000000002_SPESIAL_B_x.pdf"], dicetak
        assert jalankan("--file", c) == 0 and dicetak == []
        assert jalankan("--file", c, "--cetak-ulang-semua") == 0 and dicetak == ["PICK-000000003_SPESIAL_C_x.pdf"]
        # --printer: nama valid melewati tanya printer; nama tidak ada -> error, tidak mencetak
        assert jalankan("--file", c, "--cetak-ulang-semua", "--printer", "PRINTER-X") == 0
        assert dicetak == ["PICK-000000003_SPESIAL_C_x.pdf"], dicetak
        assert jalankan("--file", c, "--cetak-ulang-semua", "--printer", "TIDAK-ADA") == 1 and dicetak == []
        # path buruk -> error (exit 1) dan tidak ada yang dicetak; gabung --jenis ditolak
        assert jalankan("--file", "2026-10-07/1/SPESIAL/tidak-ada.pdf") == 1 and dicetak == []
        try:
            jalankan("--file", c, "--jenis", "spesial")
        except SystemExit as e:
            assert e.code == 2
        else:
            raise AssertionError("--file + --jenis harus ditolak")
    print("  main(--file): hanya file pilihan, urutan pilihan, yang sudah tercetak dilewati, "
          "path buruk ditolak, tidak bisa digabung --jenis")


def uji_catat_sudah_dicetak_aman_dicetak_bersamaan():
    """Dua+ proses cetak bersamaan (printer berbeda) menulis catatan yang sama: tidak ada baris
    hilang/rusak, dan kunci dilepas. Kunci basi (proses mati) dibuang."""
    import os
    import threading
    import time
    with tempfile.TemporaryDirectory() as tmp:
        catatan = Path(tmp) / "sudah_dicetak.txt"
        file_pdf = []
        for i in range(60):
            f = Path(tmp) / f"f{i}.pdf"
            f.write_bytes(b"%PDF-1.4")
            file_pdf.append(f)
        ts = [threading.Thread(target=lambda sub=file_pdf[k::4]: [ps.catat_sudah_dicetak(f, catatan) for f in sub])
              for k in range(4)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        baris = catatan.read_text(encoding="utf-8").splitlines()
        assert sorted(baris) == sorted(str(f.resolve()) for f in file_pdf), len(baris)
        assert not (Path(tmp) / "sudah_dicetak.txt.lock").exists(), "kunci harus dilepas"
        # kunci basi dari proses yang mati -> dibuang, bukan menggantung
        kunci = Path(tmp) / "sudah_dicetak.txt.lock"
        kunci.write_text("")
        lama = time.time() - 120
        os.utime(kunci, (lama, lama))
        ps.catat_sudah_dicetak(file_pdf[0], catatan)
        assert not kunci.exists()
    print("  catat_sudah_dicetak: 4 penulis bersamaan tidak kehilangan baris, kunci dilepas, kunci basi dibuang")


def uji_cetak_terputus_dicatat_dan_dilanjutkan_dari_halaman_sisa():
    from unittest import mock
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        pdf = folder / "a.pdf"
        pdf.write_bytes(b"%PDF-1.4")
        catatan = folder / "sebagian.json"
        urutan = iter([("Printing", 2, 10), ("PaperOut", 4, 10)])
        with mock.patch.object(ps, "FILE_SEBAGIAN", catatan), \
                mock.patch.object(ps, "_job_info", lambda p, j: next(urutan)), \
                mock.patch.object(ps.time, "sleep", lambda s: None), \
                mock.patch("builtins.input", lambda prompt="": "lewati"):
            assert ps._tunggu_job_bersih("P", "7", "a.pdf", pdf) is False
        d = ps.baca_sebagian(catatan)[str(pdf.resolve())]
        assert (d["halaman_tercetak"], d["total"], d["job_id"]) == (4, 10, "7"), d

        panggilan = []

        def cetak_palsu(sumatra, printer, f, pantau, halaman=None):
            panggilan.append(halaman)
            return True

        dicatat = []
        with mock.patch.object(ps, "FILE_SEBAGIAN", catatan), \
                mock.patch.object(ps, "cetak", cetak_palsu), \
                mock.patch.object(ps, "_buang_job_sisa", lambda p, j: None), \
                mock.patch.object(ps, "catat_sudah_dicetak", dicatat.append), \
                mock.patch.object(ps, "JEDA_ANTAR_CETAK_S", 0):
            sisa = ps.lanjutkan_sebagian(Path("s.exe"), "P", True, interaktif=False)
            assert sisa == 0 and panggilan == ["5-10"], (sisa, panggilan)
            assert dicatat == [pdf] and ps.baca_sebagian(catatan) == {}
        # dari UI: hanya file terpilih, halaman mulai ditentukan, tanpa tanya
        pdf2 = folder / "b.pdf"
        pdf2.write_bytes(b"%PDF-1.4")
        with mock.patch.object(ps, "FILE_SEBAGIAN", catatan):
            ps.catat_sebagian(pdf, "P", "7", 4, 10)
            ps.catat_sebagian(pdf2, "P", "8", 1, 3)
        panggilan.clear()
        with mock.patch.object(ps, "FILE_SEBAGIAN", catatan),                 mock.patch.object(ps, "cetak", lambda s, p, f, pt, halaman=None: panggilan.append((f.name, halaman)) or True),                 mock.patch.object(ps, "_buang_job_sisa", lambda p, j: None),                 mock.patch.object(ps, "catat_sudah_dicetak", lambda f: None),                 mock.patch.object(ps, "JEDA_ANTAR_CETAK_S", 0):
            ps.lanjutkan_sebagian(Path("s.exe"), "P", True, interaktif=False, mulai_dari={str(pdf2): 2})
            assert panggilan == [("b.pdf", "2-3")], panggilan
            assert list(ps.baca_sebagian(catatan)) == [str(pdf.resolve())]
        assert ps.rentang_lanjut(10, 10) == "10"
        print("  cetak terputus: halaman tercetak dicatat, dilanjutkan dari halaman sisa (5-10), catatan dibersihkan")


def uji_cetak_bulk_hasil_pilah_satuan_dan_satuan_dikurasi():
    import kurasi_satuan
    from unittest import mock

    with tempfile.TemporaryDirectory() as tmp:
        label = Path(tmp) / "label-pengiriman"
        tgl = label / "2026-10-13"
        for sesi in ("1", "2", "3"):
            folder_satuan = tgl / sesi / "SATUAN"
            folder_satuan.mkdir(parents=True)
            _buat(folder_satuan, f"PICK-00000000{sesi}_1QTY-REGULER-BLOK-B_2026-10-13_081500.pdf")
        for awalan, nama in (("SPESIAL-SATUAN-1-2-3", "SPESIAL-SATUAN_B_3resi.pdf"),
                             ("SPESIAL-SATUAN-1-2-3", "SPESIAL-SATUAN_A_4resi.pdf"),
                             ("SISA-SATUAN-1-2-3", "SISA-SATUAN_1QTY-REGULER-BLOK-B_9resi.pdf")):
            (tgl / awalan).mkdir(exist_ok=True)
            _buat(tgl / awalan, nama)
        (tgl / "SPESIAL-SATUAN-1-2-3" / "detail-resi-spesial-satuan-1-2-3.xlsx").write_bytes(b"x")   # bukan PDF
        # jenis terdaftar & terjangkau menu; hasil dilampirkan ke sesi TERAKHIR tanggal itu saja
        assert "spesial-satuan" in ps.JENIS_LABEL and "sisa-satuan" in ps.JENIS_LABEL
        assert [f.name for f in ps.daftar_label(tgl / "3", "spesial-satuan")] == [
            "SPESIAL-SATUAN_A_4resi.pdf", "SPESIAL-SATUAN_B_3resi.pdf"]       # urut nama, xlsx tidak ikut
        assert [f.name for f in ps.daftar_label(tgl / "3", "sisa-satuan")] == ["SISA-SATUAN_1QTY-REGULER-BLOK-B_9resi.pdf"]
        assert ps.daftar_label(tgl / "1", "spesial-satuan") == [] == ps.daftar_label(tgl / "2", "sisa-satuan")
        assert ps.nomor_terlompat_semua(tgl / "3", ["spesial-satuan", "sisa-satuan"]) == []
        assert any(j == ["spesial-satuan", "sisa-satuan"] for _, g in ps.MENU for _, j in g)   # ada di menu
        # satuan asal yang sudah dikurasi dilewati cetak bulk (seperti sudah tercetak); hasil pilah ikut dicetak
        asal = sorted(tgl.glob("*/SATUAN/*.pdf"))
        catatan = Path(tmp) / "logs"
        with mock.patch.object(ps, "FILE_SUDAH_DICETAK", catatan / "sudah.txt"), \
                mock.patch.object(kurasi_satuan, "FILE_KURASI", catatan / "kurasi.json"):
            belum, lap = ps.kumpulkan_label(tgl / "3", ["satuan"])
            assert len(belum) == 1 and lap[0]["akan_dicetak"] == 1          # sesi 3: 1 file satuan, belum dikurasi
            kurasi_satuan.catat(asal, "1-2-3")
            belum, lap = ps.kumpulkan_label(tgl / "3", ["satuan"])
            assert belum == [] and lap[0]["sudah_tercetak"] == 1, lap       # dikurasi -> dilewati
            belum, _ = ps.kumpulkan_label(tgl / "3", ["satuan"], cetak_ulang_semua=True)
            assert len(belum) == 1                                          # --cetak-ulang-semua tetap bisa
            belum, lap = ps.kumpulkan_label(tgl / "3", ["spesial-satuan", "sisa-satuan"])
            assert [f.name for f in belum] == ["SPESIAL-SATUAN_A_4resi.pdf", "SPESIAL-SATUAN_B_3resi.pdf",
                                               "SISA-SATUAN_1QTY-REGULER-BLOK-B_9resi.pdf"], belum
            ps.catat_sudah_dicetak(belum[0])
            assert len(ps.kumpulkan_label(tgl / "3", ["spesial-satuan", "sisa-satuan"])[0]) == 2   # tercetak dilewati
            # lupakan_sudah_dicetak: hanya yang diminta dihapus dari catatan
            assert ps.lupakan_sudah_dicetak([belum[0], belum[1]]) == 1
            assert ps.baca_sudah_dicetak() == set()
            # folder hasil dihapus -> penanda kurasi tidak berlaku lagi
            import shutil
            shutil.rmtree(tgl / "SPESIAL-SATUAN-1-2-3")
            shutil.rmtree(tgl / "SISA-SATUAN-1-2-3")
            assert len(ps.kumpulkan_label(tgl / "3", ["satuan"])[0]) == 1
    print("  cetak bulk: spesial-satuan/sisa-satuan (folder tingkat tanggal, sesi terakhir), satuan dikurasi dilewati")


def uji_cetak_dokumen_panjang_dipotong_per_50_halaman():
    from unittest import mock
    assert ps._potongan(1, 106) == [(1, 50), (51, 100), (101, 106)]
    assert ps._potongan(30, 106) == [(30, 79), (80, 106)]
    assert ps._rentang_job(None, 106) == (1, 106) and ps._rentang_job("30-106", 106) == (30, 106)
    assert ps._rentang_job("5", 10) == (5, 5)
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        pdf = folder / "PICK-1_X.pdf"
        pdf.write_bytes(b"%PDF-1.4")
        catatan = folder / "sebagian.json"
        kirim = []
        hasil = {}   # nomor potongan (urutan kirim) -> hasil palsu

        def satu_job(sumatra, printer, k, nama, file, pengaturan, pantau):
            kirim.append(pengaturan)
            r = hasil.get(len(kirim), True)
            if isinstance(r, Exception):
                raise r
            if r is False:   # dilewati user: _pantau_job mencatat relatif potongan (3 dari 50)
                ps.catat_sebagian(file, printer, "9", 3, 50, catatan)
            return r

        def jalankan(halaman=None, total=106):
            kirim.clear()
            with mock.patch.object(ps, "FILE_SEBAGIAN", catatan),                     mock.patch.object(ps, "_jumlah_halaman", lambda f: total),                     mock.patch.object(ps, "_kirim_satu_job", satu_job),                     mock.patch.object(ps.time, "sleep", lambda s: None):
                return ps.cetak(Path("s.exe"), "P", pdf, True, halaman)

        assert jalankan() is True and kirim == ["1-50", "51-100", "101-106"], kirim
        assert jalankan(total=50) is True and kirim == [""], kirim   # <= 50 halaman: 1 job utuh
        assert jalankan("30-106") is True and kirim == ["30-79", "80-106"], kirim   # lanjutan ikut dipotong
        # potongan ke-2 dilewati -> catatan terputus relatif seluruh dokumen: 50 + 3 dari 106
        hasil.clear()
        hasil[2] = False
        assert jalankan() is False and kirim == ["1-50", "51-100"], kirim
        d = ps.baca_sebagian(catatan)[str(pdf.resolve())]
        assert (d["halaman_tercetak"], d["total"]) == (53, 106), d
        # potongan ke-2 gagal terus (CetakError) -> potongan 1 TIDAK dicetak ulang, lanjut dari 51
        hasil.clear()
        hasil.update({2: ps.CetakError("x"), 3: ps.CetakError("x"), 4: ps.CetakError("x")})
        with mock.patch.object(ps, "Peringatan"):
            assert jalankan() is False and kirim == ["1-50"] + ["51-100"] * 3, kirim
        d = ps.baca_sebagian(catatan)[str(pdf.resolve())]
        assert (d["halaman_tercetak"], d["total"]) == (50, 106), d
        # potongan ke-2 gagal sekali lalu berhasil
        hasil.clear()
        hasil[2] = ps.CetakError("x")
        assert jalankan() is True and kirim == ["1-50", "51-100", "51-100", "101-106"], kirim
    print("  cetak dokumen panjang: dipotong 50 halaman, retry per potongan, catatan terputus relatif seluruh dokumen")


def uji_bagi_ke_printer_blok_berurutan_dan_seimbang():
    def bagi(bobot, n):
        fs = [Path(f"f{i}.pdf") for i in range(len(bobot))]
        blok = ps.bagi_ke_printer(fs, n, dict(zip(fs, bobot)))
        assert [f for b in blok for f in b] == fs, "urutan & kelengkapan harus terjaga"
        return [[int(f.name[1:-4]) for f in b] for b in blok], [sum(bobot[int(f.name[1:-4])] for f in b) for b in blok]
    assert bagi([10] * 10, 5) == ([[0, 1], [2, 3], [4, 5], [6, 7], [8, 9]], [20] * 5)
    idx, berat = bagi([50, 3, 3, 3, 3, 3, 3, 40, 40, 2], 5)
    assert max(berat) == 50 and len(idx) == 5, (idx, berat)   # terberat tidak lebih dari file terbesar
    assert bagi([5, 5], 5)[0] == [[0], [1]]                   # printer berlebih tidak dipakai
    assert bagi([7], 3)[0] == [[0]]
    assert ps.bagi_ke_printer([], 3) == []
    try:
        ps.bagi_ke_printer([Path("a.pdf")], 0)
        raise AssertionError("harus CetakError")
    except ps.CetakError:
        pass
    print("  bagi_ke_printer: blok berurutan, bobot terberat diminimalkan, printer berlebih tidak dipakai")


def uji_catatan_sebagian_aman_ditulis_bersamaan():
    from unittest import mock
    import threading
    with tempfile.TemporaryDirectory() as tmp:
        catatan = Path(tmp) / "sebagian.json"
        pdfs = []
        for i in range(24):
            f = Path(tmp) / f"f{i}.pdf"
            f.write_bytes(b"%PDF-1.4")
            pdfs.append(f)
        with mock.patch.object(ps, "FILE_SEBAGIAN", catatan):
            ts = [threading.Thread(target=lambda sub=pdfs[k::4]: [ps.catat_sebagian(f, f"P{k}", "1", 1, 5, catatan) for f in sub])
                  for k in range(4)]
            [t.start() for t in ts]
            [t.join() for t in ts]
            assert len(ps.baca_sebagian(catatan)) == 24, len(ps.baca_sebagian(catatan))
            ts = [threading.Thread(target=lambda sub=pdfs[k::4]: [ps.hapus_sebagian(f, catatan) for f in sub])
                  for k in range(4)]
            [t.start() for t in ts]
            [t.join() for t in ts]
            assert ps.baca_sebagian(catatan) == {}
    print("  catatan cetak terputus: 4 penulis bersamaan tidak saling menimpa (dikunci)")


def uji_peringatan_cetak_terhenti_menyala_dan_padam():
    from unittest import mock
    muncul = []

    class Palsu(ps.Peringatan):
        def nyalakan(self, teks):
            if self.aktif:
                return
            muncul.append(teks)
            self.aktif = True

    # 1) printer bermasalah lalu pulih -> peringatan menyala sekali, dipadamkan, file tetap selesai
    urutan = iter([("Printing", 1, 5), ("PaperOut", 1, 5), ("PaperOut", 1, 5), ("Printing", 2, 5), ("Completed", 5, 5)])
    with mock.patch.object(ps, "Peringatan", Palsu),             mock.patch.object(ps, "_job_info", lambda p, j: next(urutan)),             mock.patch.object(ps.time, "sleep", lambda s: None),             mock.patch("builtins.input", lambda prompt="": ""):
        assert ps._tunggu_job_bersih("P", "7", "a.pdf", None) is True
    assert len(muncul) == 1 and "PRINTER BERMASALAH" in muncul[0] and "a.pdf" in muncul[0], muncul

    # 2) job menggantung (status normal tanpa kemajuan halaman > batas) -> peringatan macet sekali
    muncul.clear()
    jam = iter(range(0, 100000, 100))
    hitung = {"n": 0}

    def info(p, j):
        hitung["n"] += 1
        return ("Printing", 0, 5) if hitung["n"] < 8 else ("Completed", 5, 5)

    with mock.patch.object(ps, "Peringatan", Palsu),             mock.patch.object(ps, "_job_info", info),             mock.patch.object(ps.time, "sleep", lambda s: None),             mock.patch.object(ps.time, "monotonic", lambda: next(jam)):
        assert ps._tunggu_job_bersih("P", "8", "b.pdf", None) is True
    assert len(muncul) == 1 and "tidak ada kemajuan" in muncul[0], muncul

    # 3) timeout SumatraPDF + gagal akhir -> peringatan ikut muncul
    import subprocess
    muncul.clear()
    with tempfile.TemporaryDirectory() as tmp:
        a = Path(tmp) / "a.pdf"
        a.write_bytes(b"%PDF-1.4")

        def palsu(cmd, **kw):
            if cmd[0] != "powershell":
                raise subprocess.TimeoutExpired(cmd, 1)
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with mock.patch.object(ps, "Peringatan", Palsu),                 mock.patch.object(ps.subprocess, "run", palsu),                 mock.patch.object(ps, "JEDA_ANTAR_CETAK_S", 0), mock.patch.object(ps, "JEDA_ULANG_CETAK_S", 0):
            ps.cetak_semua(Path("SumatraPDF.exe"), "P", [a], False)
    assert len(muncul) == 1 + ps.PERCOBAAN_ULANG_CETAK + 1, muncul   # tiap timeout + gagal akhir
    assert any("CETAK GAGAL" in t for t in muncul)
    print("  Peringatan: printer bermasalah / job macet / timeout SumatraPDF memunculkan pop up+suara, padam saat pulih")


def uji_peringatan_nonaktif_lewat_env_tidak_membuat_thread():
    n = len(__import__("threading").enumerate())
    p = ps.Peringatan()
    p.nyalakan("x")
    p.nyalakan("y")   # diabaikan selagi aktif
    assert p.aktif and len(__import__("threading").enumerate()) == n
    p.padamkan()
    assert not p.aktif
    print("  Peringatan: CETAK_TANPA_PERINGATAN -> tidak ada pop up/suara/thread, hanya log")


def uji_folder_sesi_terbaru_lewati_sesi_kosong():
    with tempfile.TemporaryDirectory() as tmp:
        label = Path(tmp)
        berisi = label / "2026-10-01" / "2" / "SATUAN"
        berisi.mkdir(parents=True)
        (berisi / "PICK-000000001_1QTY-REGULER-BLOK-A_2026-10-01_080000.pdf").write_bytes(b"x")
        for kosong in ("2026-10-01/3", "2026-10-02/1"):
            (label / kosong / "SATUAN").mkdir(parents=True)
        assert ps.folder_sesi_terbaru(label) == label / "2026-10-01" / "2"
        # folder hasil pilah menempel ke sesi terakhir yang BERISI, bukan ke sesi kosong sesudahnya
        hasil = label / "2026-10-01" / "SISA-SATUAN-2-SPX"
        hasil.mkdir()
        (hasil / "SISA-SATUAN_SPX_BLOK-A_1resi.pdf").write_bytes(b"x")
        awalan = ps.kurasi_satuan.AWALAN_SISA
        assert len(ps.kurasi_satuan.daftar_hasil(label / "2026-10-01" / "2", awalan)) == 1
        assert ps.kurasi_satuan.daftar_hasil(label / "2026-10-01" / "3", awalan) == []
    print("  folder_sesi_terbaru: sesi tanpa PDF dilewati; hasil pilah ikut sesi terakhir yang berisi")


if __name__ == "__main__":
    for nama, f in list(globals().items()):
        if nama.startswith("uji_"):
            print(nama)
            f()
    print("SEMUA UJI LULUS")
