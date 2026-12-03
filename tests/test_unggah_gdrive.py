"""Uji unggah_gdrive.py (zip sesi + salin ke folder Google Drive for Desktop).

Tanpa Drive sungguhan: "folder Drive" = folder sementara, status proses Drive ditiru.
Jalankan:  .venv\\Scripts\\python tests\\test_unggah_gdrive.py
"""
import sys
import tempfile
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import unggah_gdrive as ug  # noqa: E402

SESI = "2026-12-03/1"
SEMUA_AKTIF = lambda kunci: None            # noqa: E731  (tidak ada env: upload aktif, folder dicari otomatis)


class Lingkungan:
    """Folder label sesi + folder 'Drive' + folder zip/catatan, semuanya sementara."""

    def __init__(self, tmp: str):
        t = Path(tmp)
        self.label, self.drive, self.zip = t / "label", t / "My Drive", t / "zip"
        self.catatan = t / "catatan.json"
        self.drive.mkdir()
        self.sesi = self.label / "2026-12-03" / "1"
        (self.sesi / "SPESIAL").mkdir(parents=True)
        (self.sesi / "SPESIAL" / "PICK-1.pdf").write_bytes(b"%PDF-1 isi label" * 100)
        (self.sesi / "PICKLIST.xlsx").write_bytes(b"PK xlsx")
        (self.sesi / "laporan-sesi-1.txt").write_text("PERLU TINDAKAN: Proses berjalan lancar.\n")
        (self.sesi / "~$PICKLIST.xlsx").write_bytes(b"kunci excel")       # harus diabaikan
        (self.sesi / "sisa.zip.tmp").write_bytes(b"x")                    # harus diabaikan

    def unggah(self, sesi=SESI, **kw):
        kw.setdefault("proses", lambda: True)
        kw.setdefault("tidur", lambda s: None)
        kw.setdefault("env", SEMUA_AKTIF)
        return ug.unggah_sesi(sesi, folder_label=self.label, folder_drive=self.drive,
                              folder_zip=self.zip, file_catatan=self.catatan, **kw)

    @property
    def zip_tujuan(self):
        return self.drive / "label-pengiriman" / "2026-12-03" / "1" / "label-pengiriman-2026-12-03-sesi-1.zip"


# ------------------------------------------------------------------ nama & zip
def uji_nama_zip_dan_pecah_sesi():
    assert ug.nama_zip("2026-12-03/1") == "label-pengiriman-2026-12-03-sesi-1.zip"
    assert ug.nama_zip("2026-12-03\\3-PEMULIHAN") == "label-pengiriman-2026-12-03-sesi-3-PEMULIHAN.zip"
    for salah in ("2026-12-03", "", "a/b/c"):
        try:
            ug.pecah_sesi(salah)
        except ug.GDriveError:
            continue
        raise AssertionError(salah)
    print("  nama zip & format sesi (termasuk -PEMULIHAN) benar, format salah ditolak")


def uji_zip_berisi_seluruh_sesi_tanpa_berkas_sementara():
    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        z = ug.buat_zip(e.sesi, e.zip / "a.zip", "2026-12-03-sesi-1")
        with zipfile.ZipFile(z) as f:
            nama = sorted(f.namelist())
        assert nama == ["2026-12-03-sesi-1/PICKLIST.xlsx", "2026-12-03-sesi-1/SPESIAL/PICK-1.pdf",
                        "2026-12-03-sesi-1/laporan-sesi-1.txt"], nama
        assert not list(e.zip.glob("*.tmp"))
        (e.sesi / "SPESIAL" / "PICK-1.pdf").unlink()
        for p in list(e.sesi.rglob("*")):
            if p.is_file():
                p.unlink()
        try:
            ug.buat_zip(e.sesi, e.zip / "b.zip", "x")
        except ug.GDriveError as err:
            assert "kosong" in str(err)
        else:
            raise AssertionError
    print("  zip: semua berkas sesi ikut (laporan juga), ~$ dan .tmp diabaikan, folder kosong ditolak")


# ------------------------------------------------------------------ unggah
def uji_unggah_ok_struktur_folder_label_pengiriman_tanggal_sesi():
    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        h = e.unggah()
        assert h["status"] == "ok" and h["peringatan"] == [], h
        assert e.zip_tujuan.is_file(), list(e.drive.rglob("*"))
        assert not list(e.drive.rglob("*.part")), "sisa file sementara"
        assert not list(e.zip.glob("*.zip")), "zip sementara lokal harus dihapus"
        with zipfile.ZipFile(e.zip_tujuan) as f:
            assert "2026-12-03-sesi-1/laporan-sesi-1.txt" in f.namelist()
        assert ug._baca_catatan(e.catatan)[SESI]["sha256"]
    print("  unggah: <Drive>/label-pengiriman/<tanggal>/<sesi>/<zip> dibuat, zip lokal & .part bersih")


def uji_unggah_ulang_identik_dilewati_dan_berubah_diunggah_lagi():
    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        assert e.unggah()["status"] == "ok"
        awal = e.zip_tujuan.stat().st_mtime_ns
        assert e.unggah()["status"] == "sudah"
        assert e.zip_tujuan.stat().st_mtime_ns == awal
        (e.sesi / "laporan-sesi-1.txt").write_text("PERLU TINDAKAN:\n1. baru\n")
        assert e.unggah()["status"] == "ok"
        with zipfile.ZipFile(e.zip_tujuan) as f:
            assert b"baru" in f.read("2026-12-03-sesi-1/laporan-sesi-1.txt")
        e.zip_tujuan.unlink()
        assert e.unggah()["status"] == "ok", "zip hilang dari Drive -> diunggah lagi walau sidik sama"
    print("  unggah ulang: identik dilewati; isi berubah / file hilang dari Drive -> diunggah lagi")


def uji_drive_for_desktop_mati_tetap_disalin_tapi_ada_peringatan():
    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        h = e.unggah(proses=lambda: False)
        assert h["status"] == "ok" and len(h["peringatan"]) == 1 and "BELUM tersinkron" in h["peringatan"][0], h
        assert e.zip_tujuan.is_file()
        assert e.unggah(proses=lambda: None)["peringatan"] == [], "status tak diketahui bukan peringatan"
    print("  Drive for Desktop mati -> zip tetap disalin + peringatan 'BELUM tersinkron'")


# ------------------------------------------------------------------ kegagalan (tidak boleh melempar error)
def uji_gagal_dengan_pesan_jelas_bukan_exception():
    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        h = ug.unggah_sesi(SESI, folder_label=e.label, folder_drive=e.drive / "tidak-ada", folder_zip=e.zip,
                           file_catatan=e.catatan, env=SEMUA_AKTIF, proses=lambda: True)
        assert h["status"] == "gagal" and "tidak ada" in h["pesan"], h
        h = e.unggah(sesi="2026-12-03/9")
        assert h["status"] == "gagal" and "folder sesi tidak ditemukan" in h["pesan"], h
        h = e.unggah(sesi="salah")
        assert h["status"] == "gagal" and "format sesi" in h["pesan"], h
        with mock.patch.object(ug, "cari_folder_drive", lambda env=None: None):
            h = ug.unggah_sesi(SESI, folder_label=e.label, folder_zip=e.zip, file_catatan=e.catatan,
                               env=SEMUA_AKTIF)
        assert h["status"] == "gagal" and "Drive for Desktop" in h["pesan"] and "GDRIVE_FOLDER" in h["pesan"], h
        assert not list(e.zip.glob("*.zip"))
    print("  gagal (Drive tak ada, sesi tak ada, format salah, Drive tak terdeteksi) -> status gagal + pesan jelas")


def uji_salin_gagal_sesaat_diulang_dan_gagal_terus_membersihkan_part():
    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        asli = ug.shutil.copyfile
        n = []

        def salin_gagal_dua_kali(src, dst):
            n.append(1)
            if len(n) <= 2:
                raise OSError("drive virtual sibuk")
            return asli(src, dst)

        with mock.patch.object(ug.shutil, "copyfile", salin_gagal_dua_kali):
            assert e.unggah()["status"] == "ok" and len(n) == 4      # zip: 2 gagal + 1 berhasil, lalu laporan 1x
        e.zip_tujuan.unlink()
        ug._simpan_catatan(e.catatan, {})
        with mock.patch.object(ug.shutil, "copyfile", side_effect=OSError("disk penuh")):
            h = e.unggah()
        assert h["status"] == "gagal" and "disk penuh" in h["pesan"], h
        assert not list(e.drive.rglob("*.part")) and not e.zip_tujuan.exists()
    print("  salin gagal sesaat -> diulang & berhasil; gagal terus -> status gagal, tanpa sisa .part")


def uji_nonaktif_dan_konfigurasi_env():
    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        env = {"GDRIVE_UPLOAD": "0"}.get
        h = e.unggah(env=env)
        assert h["status"] == "nonaktif" and not list(e.drive.rglob("*.zip")), h
        env2 = {"GDRIVE_FOLDER": str(e.drive)}.get
        assert ug.cari_folder_drive(env2) == e.drive
        calon = lambda: [Path(tmp) / "A", e.drive]                          # noqa: E731
        assert ug.cari_folder_drive(SEMUA_AKTIF, calon=calon) == e.drive       # otomatis: yang ada
        assert ug.cari_folder_drive(SEMUA_AKTIF, calon=lambda: [Path(tmp) / "A"]) is None
        f = Path(tmp) / ".env"
        f.write_text('# komentar\nGDRIVE_FOLDER="D:\\My Drive"\n', encoding="utf-8")
        assert ug._env_dari_file("GDRIVE_FOLDER", f) == "D:\\My Drive"
    print("  GDRIVE_UPLOAD=0 mematikan; GDRIVE_FOLDER menimpa; deteksi otomatis memilih folder yang ada")


def uji_cek_konfigurasi_dan_status_proses():
    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        env = {"GDRIVE_FOLDER": str(e.drive)}.get
        baris = ug.cek_konfigurasi(env, proses=lambda: True)
        assert any(b.startswith("OK") and str(e.drive) in b for b in baris), baris
        assert not list(e.drive.iterdir()), "--cek tidak boleh menulis apa pun"
        assert any(b.startswith("GAGAL") for b in ug.cek_konfigurasi(env, proses=lambda: False))
        assert any(b.startswith("GAGAL") for b in ug.cek_konfigurasi({"GDRIVE_FOLDER": tmp + "\\x"}.get,
                                                                      proses=lambda: True))
    assert ug.drive_berjalan(lambda: "GoogleDriveFS.exe   123 Console") is True
    assert ug.drive_berjalan(lambda: "INFO: No tasks are running") is False

    def rusak():
        raise OSError("tasklist tidak ada")
    assert ug.drive_berjalan(rusak) is None
    print("  --cek read-only; deteksi proses GoogleDriveFS (jalan/mati/tak diketahui)")


def uji_cli_sesi_dan_tanggal():
    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        (e.label / "2026-12-03" / "2").mkdir()
        (e.label / "2026-12-03" / "2" / "a.pdf").write_bytes(b"%PDF")
        with mock.patch.multiple(ug, FOLDER_LABEL=e.label, FOLDER_ZIP=e.zip, FILE_CATATAN=e.catatan,
                                 cari_folder_drive=lambda env=None: e.drive,
                                 drive_berjalan=lambda *a: True):
            assert ug.main(["--tanggal", "2026-12-03"]) == 0
            assert (e.drive / "label-pengiriman" / "2026-12-03" / "2" /
                    "label-pengiriman-2026-12-03-sesi-2.zip").is_file()
            assert ug.main(["--sesi", "2026-12-03/9"]) == 1          # sesi tak ada -> exit 1
            assert ug.main(["--tanggal", "2000-01-01"]) == 1
    print("  CLI: --tanggal mengunggah semua sesi; sesi/tanggal tak ada -> exit 1")


# ------------------------------------------------------------------ laporan-sesi-N.txt polos di Drive
def uji_laporan_sesi_ada_polos_di_samping_zip_terbaca_tanpa_extract():
    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        h = e.unggah()
        lap = e.zip_tujuan.parent / "laporan-sesi-1.txt"
        assert h["laporan"]["status"] == "ok" and lap.is_file(), h
        assert lap.read_text("utf-8") == "PERLU TINDAKAN: Proses berjalan lancar.\n"
        assert e.zip_tujuan.parent == lap.parent                    # folder sesi yang sama dengan zip
        assert not list(e.drive.rglob("*.part"))
    print("  laporan-sesi-1.txt disalin polos ke folder sesi di Drive (di samping zip), isi persis sama")


def uji_laporan_di_drive_diperbarui_saat_berubah_dan_dilewati_saat_sama():
    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        e.unggah()
        assert ug.salin_laporan(SESI, e.label, e.drive, SEMUA_AKTIF)["status"] == "sudah"
        (e.sesi / "laporan-sesi-1.txt").write_text("PERLU TINDAKAN:\n1. baru\n", encoding="utf-8")
        assert ug.salin_laporan(SESI, e.label, e.drive, SEMUA_AKTIF)["status"] == "ok"
        assert "1. baru" in (e.zip_tujuan.parent / "laporan-sesi-1.txt").read_text("utf-8")
    print("  laporan di Drive ditimpa dengan isi terbaru; identik dilewati")


def uji_laporan_tetap_disalin_walau_zip_gagal_dan_tanpa_laporan_bukan_peringatan():
    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        with mock.patch.object(ug, "buat_zip", side_effect=ug.GDriveError("zip rusak")):
            h = e.unggah()
        assert h["status"] == "gagal" and h["laporan"]["status"] == "ok", h
        assert (e.zip_tujuan.parent / "laporan-sesi-1.txt").is_file() and not e.zip_tujuan.exists()
        (e.sesi / "laporan-sesi-1.txt").unlink()
        e.zip_tujuan.parent.joinpath("laporan-sesi-1.txt").unlink()
        h = e.unggah()
        assert h["status"] == "ok" and h["laporan"]["status"] == "tidak-ada" and h["peringatan"] == [], h
    print("  zip gagal -> laporan tetap tersalin (sebab terbaca di Drive); laporan belum ada bukan peringatan")


def uji_laporan_gagal_disalin_jadi_peringatan_dan_nonaktif_dilewati():
    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        with mock.patch.object(ug, "salin_laporan", lambda *a, **k: {"status": "gagal", "pesan": "disk penuh",
                                                                     "tujuan": None}):
            h = e.unggah()
        assert h["status"] == "ok" and any("laporan sesi (.txt) gagal disalin" in p for p in h["peringatan"]), h
        assert ug.salin_laporan(SESI, e.label, e.drive, {"GDRIVE_UPLOAD": "0"}.get)["status"] == "nonaktif"
    print("  laporan gagal disalin (zip ok) -> peringatan; GDRIVE_UPLOAD=0 -> dilewati")


# ------------------------------------------------------------------ drive virtual melaporkan ukuran terlambat
BATAS_6_MIB = 6 * 1024 * 1024


def _salin_tertunda(asli, hanya_akhiran=".zip.part", jeda=0.3):
    """Tiruan perilaku nyata Drive for Desktop (insiden 2026-12-03): tepat setelah copyfile ukuran baru 6 MiB, ukuran
    penuh baru terlihat `jeda` detik kemudian."""
    import threading

    def salin(src, dst, *a, **kw):
        data = Path(src).read_bytes()
        if str(dst).endswith(hanya_akhiran) and len(data) > BATAS_6_MIB:
            Path(dst).write_bytes(data[:BATAS_6_MIB])
            threading.Timer(jeda, lambda: Path(dst).write_bytes(data)).start()
            return dst
        return asli(src, dst, *a, **kw)
    return salin


def uji_ukuran_drive_virtual_tertunda_ditunggu_bukan_dianggap_gagal():
    """Reproduksi kegagalan di lapangan: zip 6,3 MB, ukuran tepat setelah salin = 6291456 != 6309438."""
    import os
    import time

    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        (e.sesi / "besar.pdf").write_bytes(os.urandom(6_309_438))        # acak: zip tetap > 6 MiB
        asli = ug.shutil.copyfile
        n = []
        pembungkus = _salin_tertunda(asli)

        def hitung(src, dst, *a, **kw):
            n.append(str(dst))
            return pembungkus(src, dst, *a, **kw)
        with mock.patch.object(ug.shutil, "copyfile", hitung):
            h = e.unggah(tidur=lambda s: time.sleep(0.02))
        assert h["status"] == "ok" and h["peringatan"] == [], h
        assert sum(1 for x in n if x.endswith(".zip.part")) == 1, "ditunggu, BUKAN disalin ulang"
        assert zipfile.ZipFile(e.zip_tujuan).testzip() is None
        assert e.zip_tujuan.stat().st_size > BATAS_6_MIB and not list(e.drive.rglob("*.part"))
    print("  ukuran drive virtual tertunda (6 MiB dulu): ditunggu sampai penuh, zip utuh, tanpa salin ulang")


def uji_tunggu_ukuran_unit_dengan_jam_palsu():
    class Berkas:
        def __init__(self, ukuran):
            self.urutan = list(ukuran)

        def stat(self):
            return type("S", (), {"st_size": self.urutan.pop(0) if len(self.urutan) > 1 else self.urutan[0]})()
    waktu = [0.0]

    def jam():
        return waktu[0]

    def tidur(d):
        waktu[0] += d
    assert ug.tunggu_ukuran(Berkas([6291456, 6291456, 6309438]), 6309438, tidur, jam) == 6309438
    assert waktu[0] == 2 * ug.JEDA_CEK_UKURAN_S
    waktu[0] = 0.0
    assert ug.tunggu_ukuran(Berkas([100]), 200, tidur, jam, batas_s=1.0) == 100         # tak pernah sama: menyerah
    assert 1.0 <= waktu[0] < 1.0 + ug.JEDA_CEK_UKURAN_S + 1e-9
    waktu[0] = 0.0
    assert ug.tunggu_ukuran(Berkas([5]), 5, tidur, jam) == 5 and waktu[0] == 0.0           # sudah sama: tanpa menunggu
    print("  tunggu_ukuran(): menunggu bertahap, menyerah di batas waktu, langsung kembali kalau sudah sama")


def uji_ukuran_tak_kunjung_sama_atau_isi_beda_tetap_gagal_dan_bersih():
    import os

    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        sumber = Path(tmp) / "sumber.zip"
        sumber.write_bytes(os.urandom(2000))
        tujuan = e.drive / "label-pengiriman" / "x" / "1" / "sumber.zip"
        # (a) salinan terpotong selamanya
        with mock.patch.object(ug, "TUNGGU_UKURAN_S", 0.2), mock.patch.object(
                ug.shutil, "copyfile", lambda s, d, *a, **k: Path(d).write_bytes(Path(s).read_bytes()[:1000])):
            try:
                ug.salin_utuh(sumber, tujuan, tidur=lambda s: None)
            except ug.GDriveError as err:
                assert "ukuran hasil salinan 1000 != 2000" in str(err) and "sudah ditunggu" in str(err), err
            else:
                raise AssertionError("terpotong selamanya harus gagal")
        assert not tujuan.exists() and not list(e.drive.rglob("*.part"))
        # (b) ukuran sama tapi isi rusak -> ditolak checksum
        with mock.patch.object(ug.shutil, "copyfile", lambda s, d, *a, **k: Path(d).write_bytes(b"x" * 2000)):
            try:
                ug.salin_utuh(sumber, tujuan, tidur=lambda s: None)
            except ug.GDriveError as err:
                assert "checksum" in str(err), err
            else:
                raise AssertionError("isi beda harus ditolak")
        assert not tujuan.exists() and not list(e.drive.rglob("*.part"))
        # (c) normal: kembalian untuk metrik
        info = ug.salin_utuh(sumber, tujuan, tidur=lambda s: None)
        assert info["percobaan"] == 1 and info["tunggu_ukuran_s"] >= 0 and tujuan.read_bytes() == sumber.read_bytes()
    print("  salinan terpotong selamanya / isi beda walau ukuran sama: ditolak (ukuran/checksum), tanpa sisa .part")


# ------------------------------------------------------------------ unggah ulang memperbaiki laporan sesi
def _laporan_usang(e: "Lingkungan") -> Path:
    """Laporan seperti insiden 2026-12-03: butir non-Drive + butir 'zip TIDAK terunggah' dari proses lama."""
    teks = ("PERLU TINDAKAN:\n"
            "1. Pesanan tidak tersentuh proses mana pun: 6 pesanan\n   Yang perlu dilakukan: proses manual.\n"
            "2. Zip sesi TIDAK terunggah ke Google Drive: ukuran hasil salinan 6291456 != 6309438\n"
            "   Yang perlu dilakukan: jalankan unggah_gdrive.py --sesi 2026-12-03/1\n\n"
            "Proses: KUSTOM\nSesi: 2026-12-03/1\nDibuat: 03-12-2026 15.22\n")
    f = e.sesi / "laporan-sesi-1.txt"
    f.write_text(teks, encoding="utf-8")
    return f


def _unggah_ulang(e: "Lingkungan", **kw):
    kw.setdefault("proses", lambda: True)
    kw.setdefault("tidur", lambda s: None)
    kw.setdefault("env", SEMUA_AKTIF)
    return ug.unggah_dan_perbarui_laporan(SESI, folder_label=e.label, folder_drive=e.drive, folder_zip=e.zip,
                                          file_catatan=e.catatan, **kw)


def uji_unggah_ulang_berhasil_membersihkan_butir_drive_di_lokal_drive_dan_zip():
    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        lokal = _laporan_usang(e)
        h = _unggah_ulang(e)
        assert h["status"] == "ok" and h["laporan_sesi"] == {"dihapus": 1, "ditambah": 0, "lancar": False}, h
        teks = lokal.read_text("utf-8")
        assert "TIDAK terunggah" not in teks and "1. Pesanan tidak tersentuh" in teks, teks
        assert "\n2." not in teks, "tinggal satu butir, dinomori ulang"
        assert "Diperbarui:" in teks and "Dibuat: 03-12-2026 15.22" in teks
        polos = e.zip_tujuan.parent / "laporan-sesi-1.txt"
        assert polos.read_text("utf-8") == teks, "salinan polos di Drive = laporan lokal yang sudah bersih"
        with zipfile.ZipFile(e.zip_tujuan) as z:
            isi_zip = z.read("2026-12-03-sesi-1/laporan-sesi-1.txt").decode("utf-8")
            # akhir baris Windows (CRLF) dinormalkan: read_text() di atas juga menormalkannya
            assert isi_zip.replace(chr(13) + chr(10), chr(10)) == teks, "laporan DI DALAM zip juga bersih"
    print("  unggah ulang berhasil: butir 'TIDAK terunggah' hilang dari laporan lokal, salinan polos Drive, dan isi zip")


def uji_unggah_ulang_yang_hanya_punya_butir_drive_jadi_lancar():
    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        lokal = e.sesi / "laporan-sesi-1.txt"
        lokal.write_text("PERLU TINDAKAN:\n1. Zip sesi TIDAK terunggah ke Google Drive: x\n   Yang perlu dilakukan: y\n\n"
                         "Proses: TIPE 1\nSesi: 2026-12-03/1\nDibuat: 03-12-2026 15.22\n", encoding="utf-8")
        h = _unggah_ulang(e)
        assert h["laporan_sesi"]["lancar"] is True
        assert lokal.read_text("utf-8").splitlines()[0] == "PERLU TINDAKAN: Proses berjalan lancar."
        assert (e.zip_tujuan.parent / "laporan-sesi-1.txt").read_text("utf-8") == lokal.read_text("utf-8")
    print("  unggah ulang berhasil dan hanya butir Drive yang ada: laporan jadi 'Proses berjalan lancar.'")


def uji_unggah_ulang_gagal_mengganti_butir_lama_dengan_butir_baru():
    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        lokal = _laporan_usang(e)
        h = ug.unggah_dan_perbarui_laporan(SESI, folder_label=e.label, folder_drive=e.drive / "tidak-ada",
                                           folder_zip=e.zip, file_catatan=e.catatan, env=SEMUA_AKTIF,
                                           proses=lambda: True, tidur=lambda s: None)
        assert h["status"] == "gagal" and h["laporan_sesi"]["dihapus"] == 1 and h["laporan_sesi"]["ditambah"] == 1, h
        teks = lokal.read_text("utf-8")
        assert "6291456" not in teks and "folder Google Drive tidak ada" in teks and "1. Pesanan tidak tersentuh" in teks
        assert teks.count("TIDAK terunggah ke Google Drive") == 1, "butir lama diganti, tidak menumpuk"
    print("  unggah ulang gagal lagi: butir lama diganti butir dengan sebab TERBARU, butir lain tetap")


def uji_unggah_ulang_drive_mati_menambah_butir_peringatan_dan_menyalin_ulang_laporan():
    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        lokal = _laporan_usang(e)
        h = _unggah_ulang(e, proses=lambda: False)
        assert h["status"] == "ok" and h["laporan_sesi"] == {"dihapus": 1, "ditambah": 1, "lancar": False}, h
        teks = lokal.read_text("utf-8")
        assert "Google Drive: Drive for Desktop tidak berjalan" in teks and "TIDAK terunggah" not in teks
        assert (e.zip_tujuan.parent / "laporan-sesi-1.txt").read_text("utf-8") == teks, "salinan polos ikut diperbarui"
    print("  unggah ulang tapi Drive for Desktop mati: butir lama hilang, peringatan baru ditulis & disalin ke Drive")


def uji_unggah_ulang_dimatikan_atau_tanpa_laporan_tidak_menyentuh_apa_pun():
    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        lokal = _laporan_usang(e)
        sebelum = lokal.read_bytes()
        h = _unggah_ulang(e, env={"GDRIVE_UPLOAD": "0"}.get)
        assert h["status"] == "nonaktif" and lokal.read_bytes() == sebelum, "upload dimatikan: laporan tidak disentuh"
        lokal.unlink()                                       # sesi lama sebelum fitur laporan ada
        h = _unggah_ulang(e)
        assert h["status"] == "ok" and h["laporan_sesi"] is None and not lokal.exists(), h
    print("  GDRIVE_UPLOAD=0: laporan tidak disentuh; sesi tanpa laporan: unggah tetap jalan, tidak membuat laporan")


def uji_cli_unggah_ulang_memperbaiki_laporan_dengan_folder_yang_dipatch():
    """CLI --sesi memakai FOLDER_LABEL modul ini (bukan folder asli laporan_sesi): laporan asli tidak boleh tersentuh."""
    import io
    from contextlib import redirect_stdout

    import laporan_sesi as lap

    with tempfile.TemporaryDirectory() as tmp:
        e = Lingkungan(tmp)
        lokal = _laporan_usang(e)
        asli_folder = lap.FOLDER_LABEL
        keluar = io.StringIO()
        with mock.patch.multiple(ug, FOLDER_LABEL=e.label, FOLDER_ZIP=e.zip, FILE_CATATAN=e.catatan,
                                 cari_folder_drive=lambda env=None: e.drive, drive_berjalan=lambda *a: True), \
                redirect_stdout(keluar):
            assert ug.main(["--sesi", SESI]) == 0
        assert lap.FOLDER_LABEL == asli_folder
        assert "TIDAK terunggah" not in lokal.read_text("utf-8")
        teks = keluar.getvalue()
        assert "isi laporan sesi diperbarui: 1 butir Drive lama dihapus, 0 butir baru" in teks, teks
    print("  CLI --sesi: laporan diperbaiki di folder yang dipatch, ringkasan 'isi laporan sesi diperbarui' tampil")


if __name__ == "__main__":
    for nama, f in list(globals().items()):
        if nama.startswith("uji_"):
            print(nama)
            f()
    print("SEMUA UJI LULUS")
