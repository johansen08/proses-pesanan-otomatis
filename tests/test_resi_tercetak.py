"""Uji catatan cetak per resi (resi_tercetak.py) dan penjaga cetak dobel di print_spesial.py & server_ui.py.
Tanpa printer/SumatraPDF: _kirim_satu_job & proses cetak ditiru.

Jalankan:  .venv\\Scripts\\python tests\\test_resi_tercetak.py
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

os.environ["CETAK_TANPA_PERINGATAN"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import print_spesial as ps  # noqa: E402
import resi_tercetak as rt  # noqa: E402
import server_ui as su  # noqa: E402
from test_pilah_satuan import _pdf_label  # noqa: E402


@contextmanager
def _lingkungan():
    """Folder label & log sementara; job cetak ditiru: `kirim` mencatat (file, print-settings)."""
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d).resolve()
        label, log_dir = tmp / "label-pengiriman", tmp / "logs"
        label.mkdir()
        log_dir.mkdir()
        kirim = []

        def satu_job(sumatra, printer, berkas, nama, file, pengaturan, pantau):
            kirim.append((nama, pengaturan))
            return True

        with mock.patch.object(ps, "FOLDER_LABEL", label), mock.patch.object(ps, "FOLDER_LOG", log_dir), \
                mock.patch.object(ps, "FILE_SUDAH_DICETAK", log_dir / "sudah_dicetak.txt"), \
                mock.patch.object(ps, "FILE_SEBAGIAN", log_dir / "cetak_sebagian.json"), \
                mock.patch.object(ps, "_kirim_satu_job", satu_job), mock.patch.object(ps, "_buang_job_sisa"), \
                mock.patch.object(ps, "JEDA_ANTAR_CETAK_S", 0):
            yield label, log_dir, kirim


def _pdf(label: Path, rel: str, resi: list[str]) -> Path:
    f = label / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    _pdf_label(f, [("O" + r, r) for r in resi])
    return f


def _cetak(files, jawab=None, kebijakan=None):
    lewati = ps.putuskan_dobel(files, kebijakan, baca=lambda p: jawab, tulis=lambda *a: None)
    if lewati is None:
        return None
    return ps.cetak_semua(Path("sumatra.exe"), "PRN", files, False, lewati)


def uji_kunci_halaman():
    assert rt.kunci_teks("x No Resi: jy123 y No Pesanan : A-1") == "R:JY123"
    assert rt.kunci_teks("Diserahkan ke\nDiantar oleh\nLXAD-1234567890\nXD") == "R:LXAD-1234567890"
    assert rt.kunci_teks("No Pesanan : A-1") == "O:A-1"
    a = rt.kunci_teks("Budi Jl Mawar Tgl Cetak 01-12-2026 10:00 Hal: 1 of 3")
    assert a.startswith("S:") and a == rt.kunci_teks("Budi Jl Mawar Tgl Cetak 05-12-2026 11:30 Hal: 2 of 9")
    assert rt.kunci_teks("  \n ") is None
    print("  resi dari 'No Resi', label Lazada, cadangan pesanan & sidik teks")


def uji_resi_sama_di_file_lain_ditanya_lewati_atau_cetak_ulang():
    with _lingkungan() as (label, log_dir, kirim):
        asli = _pdf(label, "2026-12-08/1/JNT_SATUAN/PICK-000000001_A.pdf", ["R1", "R2"])
        pulih = _pdf(label, "2026-12-08/2-PEMULIHAN/JNT_SATUAN/PICK-000000001_A.pdf", ["R1", "R2", "R3", "R4", "R5"])
        _cetak([asli])
        assert kirim == [("PICK-000000001_A.pdf", "")]
        assert {e["kunci"] for e in rt.baca(log_dir)} == {"R:R1", "R:R2"}
        kirim.clear()
        assert _cetak([pulih], jawab="b") is None and not kirim                   # batal
        _cetak([pulih], jawab="")                                               # Enter = lewati
        assert kirim == [("PICK-000000001_A.pdf", "3-5")], kirim
        assert {e["kunci"] for e in rt.baca(log_dir)} == {f"R:R{i}" for i in range(1, 6)}
        kirim.clear()
        _cetak([pulih], jawab="l")                                              # semua sudah tercetak
        assert not kirim and str(pulih) in ps.baca_sudah_dicetak()
        _cetak([pulih], jawab="c")                                              # cetak ulang disengaja
        assert kirim == [("PICK-000000001_A.pdf", "")]
    print("  resi yang sama di file lain: ditanya; lewati hanya halaman dobel; cetak ulang & batal berfungsi")


def uji_dobel_dalam_satu_pilihan_dan_label_dua_halaman():
    with _lingkungan() as (label, _, kirim):
        a = _pdf(label, "t/1/A.pdf", ["R1", "R1", "R2"])      # R1 dua halaman berurutan = satu label
        b = _pdf(label, "t/1/B.pdf", ["R3", "R2", "R4"])
        temuan = ps.periksa_dobel([a, b])
        assert list(temuan) == [b] and list(temuan[b]) == [2] and temuan[b][2]["alasan"] == "pilihan", temuan
        c = _pdf(label, "t/1/C.pdf", ["R1", "R1"])            # label 2 halaman yang dobel antar file: dua-duanya
        assert sorted(ps.periksa_dobel([a, c])[c]) == [1, 2]
        _cetak([a, b], kebijakan="skip")
        assert kirim == [("A.pdf", ""), ("B.pdf", "1-1"), ("B.pdf", "3-3")], kirim
    print("  resi dobel di antara file satu pilihan tercetak sekali; label 2 halaman tidak dianggap dobel")


def uji_halaman_lanjutan_tanpa_resi_ikut_label_sebelumnya():
    awal = "Penerima Budi No Resi: R1 No Pesanan : A-1"
    assert rt.kunci_halaman([awal, "Kaos Hitam 2 Hal: 2 of 5", "No Pesanan : A-1 Kaos Putih"]) == ["R:R1"] * 3
    # awal label lain yang resinya tak terbaca / pesanan lain TIDAK boleh menumpang label sebelumnya
    lain = rt.kunci_halaman([awal, "Penerima Sari tanpa nomor"])
    assert lain[1].startswith("S:"), lain
    assert rt.kunci_halaman([awal, "No Pesanan : B-2"])[1] == "O:B-2"
    assert rt.kunci_halaman([awal, "  "])[1] is None
    print("  halaman lanjutan tanpa nomor resi memakai resi label sebelumnya")


def uji_terputus_di_tengah_label_dua_halaman():
    with _lingkungan() as (label, log_dir, _):
        f = _pdf(label, "t/1/A.pdf", ["R1", "R2", "R2", "R3"])

        def putus(sumatra, printer, berkas, nama, file, pengaturan, pantau):
            ps.catat_sebagian(file, printer, "7", 2, 4)         # berhenti sesudah halaman pertama label R2
            return False

        with mock.patch.object(ps, "_kirim_satu_job", putus):
            _cetak([f])
        assert {e["kunci"] for e in rt.baca(log_dir)} == {"R:R1"}   # R2 belum lengkap
        panggil = []
        with mock.patch.object(ps, "_kirim_satu_job", lambda *a: panggil.append(a[5]) or True):
            ps.lanjutkan_sebagian(Path("s.exe"), "PRN", False, interaktif=False, tulis=lambda *a: None)
        assert panggil == ["3-4"], panggil                      # halaman kedua R2 tidak dilewati
        assert {e["kunci"] for e in rt.baca(log_dir)} == {"R:R1", "R:R2", "R:R3"}
    # label terbelah batas potongan job: potongan kedua gagal -> belum tercatat, bisa dilanjutkan
    with _lingkungan() as (label, log_dir, _):
        f = _pdf(label, "t/1/B.pdf", ["R1", "R2", "R2", "R3"])
        potongan = ps._potongan
        with mock.patch.object(ps, "POTONG_HALAMAN", 2), mock.patch.object(ps, "PERCOBAAN_ULANG_CETAK", 0), \
                mock.patch.object(ps, "_potongan", lambda a, b: potongan(a, b, 2)):
            with mock.patch.object(ps, "_kirim_satu_job", lambda *a: a[5] == "1-2"):
                _cetak([f])
            assert {e["kunci"] for e in rt.baca(log_dir)} == {"R:R1"}
            assert not ps.periksa_dobel([f], {f: (3, 4)})
    print("  terputus di tengah label 2 halaman: sisanya tetap dicetak, tidak dianggap dobel")


def uji_file_tercetak_sebelum_fitur_disusulkan():
    with _lingkungan() as (label, log_dir, kirim):
        lama = _pdf(label, "t/1/LAMA.pdf", ["R9"])
        ps.catat_sudah_dicetak(lama)
        baru = _pdf(label, "t/2/BARU.pdf", ["R9"])
        temuan = ps.periksa_dobel([baru])
        assert temuan[baru][1]["alasan"] == "tercetak" and temuan[baru][1]["printer"] == "(catatan lama)"
        ps.periksa_dobel([baru])
        assert len(rt.baca(log_dir)) == 1                      # disusulkan sekali saja
    print("  file yang sudah bertanda tercetak disusulkan ke catatan resi")


def uji_terputus_hanya_halaman_keluar_yang_tercatat():
    with _lingkungan() as (label, log_dir, _):
        f = _pdf(label, "t/1/A.pdf", ["R1", "R2", "R3", "R4"])

        def putus(sumatra, printer, berkas, nama, file, pengaturan, pantau):
            ps.catat_sebagian(file, printer, "7", 2, 4)
            return False

        with mock.patch.object(ps, "_kirim_satu_job", putus):
            _cetak([f])
        assert {e["kunci"] for e in rt.baca(log_dir)} == {"R:R1", "R:R2"}
        # lanjut dari halaman 3: tidak ada dobel, tanpa tanya
        panggil = []
        with mock.patch.object(ps, "_kirim_satu_job", lambda *a: panggil.append(a[5]) or True):
            ps.lanjutkan_sebagian(Path("s.exe"), "PRN", False, interaktif=False, tulis=lambda *a: None)
        assert panggil == ["3-4"], panggil
        # lanjut dari halaman 2 (sudah keluar): dilewati / dicetak ulang sesuai jawaban
        for dobel, harapan in (("skip", ["3-4"]), ("cetak", ["2-4"])):
            for berkas in log_dir.glob("resi-tercetak-*.jsonl"):
                berkas.write_text("".join(b + "\n" for b in berkas.read_text(encoding="utf-8").splitlines()
                                          if json.loads(b)["kunci"] in ("R:R1", "R:R2")), encoding="utf-8")
            (log_dir / "sudah_dicetak.txt").unlink(missing_ok=True)
            ps.catat_sebagian(f, "PRN", "7", 2, 4)
            panggil.clear()
            with mock.patch.object(ps, "_kirim_satu_job", lambda *a: panggil.append(a[5]) or True):
                ps.lanjutkan_sebagian(Path("s.exe"), "PRN", False, interaktif=False, tulis=lambda *a: None,
                                      mulai_dari={str(f): 2}, dobel=dobel)
            assert panggil == harapan, (dobel, panggil)
    print("  cetak terputus: hanya halaman yang keluar yang tercatat; lanjut dari halaman lama ikut dijaga")


def uji_cli_bertanya_walau_tanpa_konfirmasi_dan_menerima_titipan():
    with _lingkungan() as (label, log_dir, kirim):
        _cetak([_pdf(label, "t/1/A.pdf", ["R1"])])
        b = _pdf(label, "t/2/B.pdf", ["R1", "R2", "R3"])
        titipan = log_dir / "temuan.json"
        titipan.write_text(json.dumps({str(b): {"3": {"kunci": "R:R3", "alasan": "pilihan", "asal": "C.pdf",
                                                      "waktu": None, "printer": None}}}), encoding="utf-8")
        tanya = []

        def jalan(*opsi, jawab="b"):
            kirim.clear()
            tanya.clear()
            with mock.patch.object(ps, "cari_sumatra", return_value=Path("s.exe")),                     mock.patch.object(ps, "daftar_printer", return_value=["PRN"]),                     mock.patch.object(ps, "dukungan_pemantauan_job", return_value=False),                     mock.patch.object(ps, "siapkan_log"), mock.patch.object(ps.serah_terima, "ambil",
                                                                             return_value=(None, [])),                     mock.patch.object(ps.serah_terima, "lepas"), mock.patch.object(ps.serah_terima, "atur_folder"),                     mock.patch("builtins.input", lambda p="": tanya.append(p) or jawab),                     mock.patch.object(sys, "argv", ["print_spesial.py", "--file", str(b), "--printer", "PRN",
                                                    "--tanpa-konfirmasi", *opsi]):
                assert ps.main() == 0

        jalan()
        assert tanya == ["Pilih (L/C/B/O): "] and not kirim
        jalan("--dobel", "skip", "--dobel-dari", str(titipan))
        assert not tanya and kirim == [("B.pdf", "2-2")], kirim
    print("  CLI: bertanya walau --tanpa-konfirmasi; --dobel & titipan server dipakai")


def uji_server_minta_konfirmasi_sebelum_mencetak():
    with _lingkungan() as (label, log_dir, _):
        asli = _pdf(label, "t/1/A.pdf", ["R1"])
        salinan = _pdf(label, "t/2/B.pdf", ["R1", "R2"])
        _cetak([asli])
        perintah = []

        class Proses:
            stdout = iter(())

            def wait(self):
                return 0

        def popen(cmd, **kw):
            perintah.append(cmd)
            return Proses()

        su._jobs.clear()
        with mock.patch.object(su.subprocess, "Popen", popen), mock.patch.object(su, "_baca_keluaran"):
            try:
                su.mulai_cetak(["t/2/B.pdf"], "PRN")
                assert False, "harus minta konfirmasi"
            except su.PerluKonfirmasi as e:
                assert (e.ringkasan["jumlah"], e.ringkasan["total"]) == (1, 2), e.ringkasan
                assert e.ringkasan["daftar"][0]["resi"] == "resi R1"
            assert not perintah and not su._jobs
            su.mulai_cetak(["t/2/B.pdf"], "PRN", dobel="skip")
            cmd = perintah[-1]
            assert cmd[cmd.index("--dobel") + 1] == "skip"
            titipan = json.loads(Path(cmd[cmd.index("--dobel-dari") + 1]).read_text(encoding="utf-8"))
            assert list(titipan[str(salinan)]) == ["1"]
            # printer LAIN mengirim resi yang sedang dicetak (R2) -> ditahan juga
            _pdf(label, "t/3/C.pdf", ["R2"])
            try:
                su.mulai_cetak(["t/3/C.pdf"], "PRN-2")
                assert False, "resi sedang dicetak"
            except su.PerluKonfirmasi as e:
                assert "sedang dicetak di PRN" in e.ringkasan["daftar"][0]["ket"]
            su._jobs.clear()
            # banyak printer: dobel di antara dua bagian ketahuan sebelum dibagi
            _pdf(label, "t/4/D.pdf", ["R7"])
            _pdf(label, "t/4/E.pdf", ["R7"])
            perintah.clear()
            try:
                su.mulai_cetak_banyak(["t/4/D.pdf", "t/4/E.pdf"], ["P1", "P2"])
                assert False, "dobel lintas printer"
            except su.PerluKonfirmasi as e:
                assert e.ringkasan["jumlah"] == 1
            assert not perintah
            su.mulai_cetak_banyak(["t/4/D.pdf", "t/4/E.pdf"], ["P1", "P2"], dobel="skip")
            assert len(perintah) == 2 and sum("--dobel-dari" in c for c in perintah) == 1
            su._jobs.clear()
            try:
                su.mulai_cetak(["t/2/B.pdf"], "PRN", dobel="apa")
                assert False
            except ps.CetakError:
                pass
        su._jobs.clear()
    print("  server UI: tidak mencetak sebelum dijawab; resi di job lain & lintas printer ikut dijaga")


def uji_konsol_menampilkan_semua_resi_file_daftar_dan_buka_pdf():
    with _lingkungan() as (label, log_dir, _):
        asli = _pdf(label, "2026-12-08/1/JNT_SATUAN/PICK-000000001_A.pdf", ["R0", "R1", "R2"])
        pulih = _pdf(label, "2026-12-08/2-PEMULIHAN/JNT_SATUAN/PICK-000000001_A.pdf", ["R2", "R1", "R3"])
        _cetak([asli])
        temuan = ps.periksa_dobel([pulih])[pulih]
        assert temuan[1]["asal"] == "2026-12-08/1/JNT_SATUAN/PICK-000000001_A.pdf", temuan[1]
        assert (temuan[1]["asal_halaman"], temuan[2]["asal_halaman"]) == (3, 2)
        layar, dibuka, jawaban = [], [], iter(["o", "b"])
        with mock.patch.object(ps, "_buka", dibuka.append):
            assert ps.putuskan_dobel([pulih], baca=lambda p: next(jawaban), tulis=layar.append) is None
        teks = "\n".join(layar)
        assert "Ctrl+F): R2, R1" in teks, teks
        daftar = next(log_dir.glob("resi-dobel_*.txt"))
        isi = daftar.read_text(encoding="utf-8")
        assert str(daftar) in teks and "\nR2\nR1\n" in isi and str(pulih) in isi and str(asli) in isi, isi
        assert dibuka == [daftar, pulih, asli], dibuka
    print("  konsol: semua nomor resi + file daftar; 'O' membuka daftar & kedua PDF lalu bertanya lagi")


def uji_dua_jendela_cetak_bersamaan_tidak_sama_sama_lolos():
    with _lingkungan() as (label, log_dir, kirim):
        a = _pdf(label, "t/1/A.pdf", ["R1", "R2"])
        b = _pdf(label, "t/2/B.pdf", ["R2", "R3"])
        # jendela pertama = proses lain sungguhan: sudah memeriksa (lolos) tapi belum ada halaman keluar
        kode = ("import sys,time;from pathlib import Path;sys.path.insert(0,sys.argv[1]);"
                "import print_spesial as ps;ps.FOLDER_LOG=Path(sys.argv[2]);ps.FOLDER_LABEL=Path(sys.argv[3]);"
                "ps.FILE_SUDAH_DICETAK=ps.FOLDER_LOG/'sudah_dicetak.txt';"
                "assert ps.putuskan_dobel([Path(sys.argv[4])],printer='PRN-1')=={};"
                "print('siap',flush=True);time.sleep(60)")
        lain = subprocess.Popen([sys.executable, "-c", kode, str(ROOT / "src"), str(log_dir), str(label), str(a)],
                                stdout=subprocess.PIPE, text=True)
        try:
            assert lain.stdout.readline().strip() == "siap"
            temuan = ps.periksa_dobel([b])
            assert list(temuan[b]) == [1] and temuan[b][1]["alasan"] == "berjalan", temuan
            assert "sedang dicetak di PRN-1 dari t/1/A.pdf halaman 2" == rt.jelaskan(temuan[b][1])
            _cetak([b], jawab="l")
            assert kirim == [("B.pdf", "2-2")], kirim
        finally:
            lain.kill()
            lain.wait()
            lain.stdout.close()
        c = _pdf(label, "t/3/C.pdf", ["R1"])                   # jendela pertama mati tanpa mencetak
        assert not ps.periksa_dobel([c])
        ps.putuskan_dobel([c], printer="PRN")
        assert rt.NAMA_ANTRE in {f.name for f in log_dir.iterdir()}
        ps.lepas_antre_resi()
        assert json.loads((log_dir / rt.NAMA_ANTRE).read_text(encoding="utf-8")) == {}
    print("  dua proses cetak bersamaan: yang kedua ditanya; antrean proses mati / selesai diabaikan")


def uji_server_daftar_lengkap_buka_pdf_dan_balapan():
    with _lingkungan() as (label, _, _kirim):
        nomor = [f"R{i:04d}" for i in range(250)]
        asli = _pdf(label, "t/1/A.pdf", nomor)
        _pdf(label, "t/2/B.pdf", nomor)
        _cetak([asli])
        su._jobs.clear()
        try:
            su.mulai_cetak(["t/2/B.pdf"], "PRN")
            assert False
        except su.PerluKonfirmasi as e:
            r = e.ringkasan
        assert r["resi"] == 250 and [x["no"] for x in r["daftar"]] == nomor           # tidak dipotong
        x = r["daftar"][7]
        assert (x["rel"], x["halaman"], x["asal_rel"], x["asal_halaman"]) == ("t/2/B.pdf", 8, "t/1/A.pdf", 8), x

        server = su.Server(("127.0.0.1", 0), su.Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            def ambil(rel):
                url = f"http://127.0.0.1:{server.server_address[1]}/api/pdf?rel={urllib.parse.quote(rel)}"
                try:
                    with urllib.request.urlopen(url) as resp:
                        return resp.status, resp.headers["Content-Type"], resp.read()
                except urllib.error.HTTPError as err:
                    return err.code, None, b""

            assert ambil("t/1/A.pdf") == (200, "application/pdf", asli.read_bytes())
            (label.parent / "rahasia.pdf").write_bytes(b"x")
            for rel in ("../rahasia.pdf", str(label.parent / "rahasia.pdf"), "t/1/tidak-ada.pdf", ""):
                assert ambil(rel)[0] == 404, rel
        finally:
            server.shutdown()
            server.server_close()

        # dua permintaan lolos pemeriksaan bersamaan: yang kalah cepat ditolak, bukan ikut mencetak
        _pdf(label, "t/3/C.pdf", ["Z1"])
        asli_periksa = su._periksa_resi

        def disalip(files, rentang, dobel):
            hasil = asli_periksa(files, rentang, dobel)
            su._jobs["LAIN"] = {"status": "jalan", "files": set(), "resi": {"R:Z1": {}}}
            return hasil

        with mock.patch.object(su, "_periksa_resi", disalip), mock.patch.object(su.subprocess, "Popen") as popen:
            try:
                su.mulai_cetak(["t/3/C.pdf"], "PRN")
                assert False, "harus ditolak"
            except RuntimeError as e:
                assert "baru saja mulai dicetak" in str(e)
            assert not popen.called
        su._jobs.clear()
    print("  server UI: daftar tidak dipotong; PDF bisa dibuka (hanya di label-pengiriman); balapan ditolak")


def uji_label_tanpa_resi_memakai_nomor_pesanan():
    """Label SPX Instant tidak punya resi: kata di baris berikutnya ("PICK") tidak boleh dianggap nomor resi,
    kalau tidak semua label Instant tampak dobel dan dilewati saat dicetak."""
    a, b = (f"No Pesanan\n:\n2612170000000{n}\nNo Resi:\nPICK\n000000777\n" for n in "12")
    assert rt.kunci_teks(a) == "O:26121700000001", rt.kunci_teks(a)
    assert rt.kunci_halaman([a, b]) == ["O:26121700000001", "O:26121700000002"]
    assert rt.kunci_teks("No Resi: SPXID06952610490C\nPICK") == "R:SPXID06952610490C"
    print("  label tanpa resi dikenali per nomor pesanan")


if __name__ == "__main__":
    for nama, f in list(globals().items()):
        if nama.startswith("uji_"):
            print(nama)
            f()
    print("SEMUA UJI LULUS")
