"""Uji alur.py (satu sumber definisi langkah/TIPE/flag) dan menu_konsol.py (menu konsol yang
dipanggil semua bat\\proses-*.bat) - TANPA menyentuh Jubelio: proses main.py/rekap_waktu.py
ditiru dengan fungsi kecil, ketikan keyboard ditiru dengan daftar.

Menggantikan uji lama yang membaca isi .bat (simulasi cmd.exe tiap TIPE, kesamaan .bat vs
KATALOG UI): kini tidak ada daftar langkah di .bat yang bisa menyimpang.

Jalankan:  .venv\\Scripts\\python tests\\test_alur.py
"""
import shlex
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import tempfile  # noqa: E402

import alur  # noqa: E402
import coba_ulang  # noqa: E402
import main as m  # noqa: E402
import menu_konsol as mk  # noqa: E402

coba_ulang.FOLDER_LOG = Path(tempfile.mkdtemp())     # jangan baca logs/ sungguhan

JUMLAH_LANGKAH = {"TIPE 1": 14, "TIPE 2": 17, "TIPE 3": 14, "TIPE 4": 17, "MALAM": 10,
                  "EVENT - TIPE 1": 25, "EVENT - TIPE 2": 24, "EVENT - TIPE 3": 19,
                  "EVENT - TIPE 4": 22, "EVENT - MALAM": 15}


def _katalog(judul):
    return alur.FLAG_EVENT if judul in alur.JUDUL_EVENT else alur.FLAG


def _urut(judul):
    return alur.langkah_urut(judul, alur.PRESET[judul])


def uji_preset_lengkap_dan_nama_ada_di_katalog():
    assert set(alur.PRESET) == set(JUMLAH_LANGKAH), set(alur.PRESET) ^ set(JUMLAH_LANGKAH)
    for judul, jumlah in JUMLAH_LANGKAH.items():
        assert judul in alur.JUDUL_VALID
        assert len(set(alur.PRESET[judul])) == len(alur.PRESET[judul]), f"{judul}: langkah ganda"
        asing = [n for n in alur.PRESET[judul] if n not in _katalog(judul)]
        assert not asing, (judul, asing)
        assert len(_urut(judul)) == jumlah, (judul, len(_urut(judul)))
    for katalog, judul_katalog in ((alur.KATALOG, [j for j in alur.PRESET if j not in alur.JUDUL_EVENT]),
                                   (alur.KATALOG_EVENT, [j for j in alur.PRESET if j in alur.JUDUL_EVENT])):
        nama = [n for n, _ in katalog]
        assert len(set(nama)) == len(nama), "nama langkah ganda dalam satu katalog"
        terpakai = {n for j in judul_katalog for n in alur.PRESET[j]}
        assert terpakai == set(nama), f"langkah katalog tak dipakai preset mana pun: {set(nama) - terpakai}"
    print(f"  {len(alur.PRESET)} preset: tanpa langkah ganda, semua nama ada di katalognya, jumlah langkah tetap")


def uji_langkah_urut_mengikuti_katalog_bukan_urutan_kiriman():
    acak = ["Upload faktur & pesanan ke IRESIS", "J&T Spesial", "Urgent Lazada", "Recheck stok", "tidak ada"]
    assert alur.langkah_urut("TIPE 1", acak) == [
        "Recheck stok", "Urgent Lazada", "J&T Spesial", "Upload faktur & pesanan ke IRESIS"]
    print("  langkah_urut(): urutan katalog, nama tak dikenal dibuang")


def uji_semua_langkah_diterima_argparse_main_sungguhan():
    """Tiap langkah di KATALOG/KATALOG_EVENT, dalam mode sungguhan & uji, lolos argparse main.py +
    validasi mode event (berhenti tepat sebelum muat_env/login): salah ketik flag ketahuan di sini,
    bukan di hari event."""

    class Berhenti(Exception):
        pass

    total = 0
    for judul in alur.PRESET:
        for nama in _urut(judul):
            for uji in (False, True):
                argumen = alur.susun_argumen(judul, nama, uji)
                with mock.patch.object(sys, "argv", ["main.py", *argumen]), \
                        mock.patch.object(m, "muat_env", side_effect=Berhenti):
                    try:
                        m._main()
                    except Berhenti:
                        total += 1
                    except SystemExit as e:
                        raise AssertionError(f"{judul}/{nama}: argparse menolak {argumen} (exit {e.code})")
    assert total == 2 * sum(JUMLAH_LANGKAH.values()), total
    print(f"  {total} perintah (preset x sungguhan/uji): semuanya diterima argparse & validasi mode event")


def uji_susun_argumen_jalankan_lewati_malam_dan_non_wajib():
    s = alur.susun_argumen
    assert s("TIPE 1", "Urgent Lazada") == ["--urgent", "--channel", "lazada", "--jalankan", "--lewati-malam"]
    assert s("TIPE 1", "Urgent Lazada", uji=True) == ["--urgent", "--channel", "lazada", "--lewati-malam"]
    assert s("TIPE 2", "Urgent Lazada") == ["--urgent", "--channel", "lazada", "--jalankan"]
    assert s("MALAM", "Urgent Lazada") == ["--urgent", "--channel", "lazada", "--jalankan"]
    assert s("EVENT - TIPE 3", "Urgent GTL & SiCepat")[-1] == "--lewati-malam"
    assert s("EVENT - TIPE 2", "Urgent GTL & SiCepat")[-1] == "--jalankan"
    for nama in ("J&T Spesial", "SPX Spesial"):
        assert s("TIPE 1", nama)[-1] == "--non-wajib-sore"
        assert s("TIPE 4", nama)[-1] == "--non-wajib"
    assert s("TIPE 2", "SPX Spesial")[-1] == "--non-wajib" and "--non-wajib" not in s("TIPE 2", "J&T Spesial")
    assert "--non-wajib" not in s("MALAM", "SPX Spesial")
    assert s("EVENT - TIPE 2", "SPX Hemat Spesial") == [
        "--label", "--event", "--kurir", "spx-hemat", "--tanpa-reguler", "--jalankan"]
    print("  susun_argumen(): --jalankan, --lewati-malam (TIPE 1/KUSTOM/EVENT 1,3,4), --non-wajib(-sore)")


def uji_aturan_bisnis_harian():
    """Aturan yang tidak boleh bergeser diam-diam (dulu dikunci lewat isi .bat)."""
    for judul in ("TIPE 1", "TIPE 2", "TIPE 3", "TIPE 4"):
        urut = _urut(judul)
        assert urut[:2] == ["Recheck stok", "Sampel TikTok (nilai 0)"], judul
        assert urut[-1] == alur.LANGKAH_IRESIS, judul
        pagi, siang = "SPX ≤ 12.00 (Resi Pagi)" in urut, "J&T ≤ 15.00 (Resi Siang)" in urut
        assert (pagi, siang) == (judul == "TIPE 2", judul == "TIPE 4"), judul
        if pagi:   # urut: spesial -> satuan -> sisanya (kombinasi) per blok
            i = urut.index("Spesial SPX ≤ 12.00 (Resi Pagi)")
            assert urut[i:i + 3] == ["Spesial SPX ≤ 12.00 (Resi Pagi)", "Satuan SPX ≤ 12.00 (Resi Pagi)",
                                     "SPX ≤ 12.00 (Resi Pagi)"], judul
            assert alur.susun_argumen(judul, "Satuan SPX ≤ 12.00 (Resi Pagi)")[:2] == ["--shopee-pagi", "--satuan-saja"]
            assert alur.susun_argumen(judul, "Spesial SPX ≤ 12.00 (Resi Pagi)")[:2] == ["--shopee-pagi", "--spesial-saja"]
        else:
            assert "Spesial SPX ≤ 12.00 (Resi Pagi)" not in urut, judul
        nw = [n for n in urut if alur.flag_non_wajib(judul, n)]
        assert len(nw) == (6 if judul in ("TIPE 1", "TIPE 4") else 3), (judul, nw)
    for judul in ("TIPE 1", "TIPE 2", "TIPE 3", "TIPE 4", "MALAM"):   # J&T & SPX wajib selalu dipisah
        urut = _urut(judul)
        assert [n for n in urut if n in alur.LANGKAH_JNT + alur.LANGKAH_SPX] == [
            *alur.LANGKAH_JNT, *alur.LANGKAH_SPX], (judul, urut)
        for nama in urut:
            argumen = alur.susun_argumen(judul, nama)
            if "--label" in argumen or "--reguler" in argumen:
                kurir = argumen[argumen.index("--kurir") + 1]
                assert kurir == ("jnt" if nama in alur.LANGKAH_JNT else "spx"), (judul, nama, argumen)
    assert LANGKAH_MALAM_HARIAN == _urut("MALAM")
    assert alur.LANGKAH_IRESIS not in _urut("MALAM")
    print("  harian: recheck+sampel+IRESIS di TIPE 1-4, Resi Pagi hanya TIPE 2, Resi Siang hanya TIPE 4, "
          "J&T & SPX selalu dipisah, MALAM tanpa IRESIS, non wajib 6/3/3/6 langkah")


LANGKAH_MALAM_HARIAN = ["Urgent Lazada", "Spesial GTL & SiCepat", "Urgent GTL & SiCepat", "Urgent JNE & LEX",
                        "J&T Spesial", "J&T 1 qty reguler", "J&T Kombinasi",
                        "SPX Spesial", "SPX 1 qty reguler", "SPX Kombinasi"]


def uji_spx_instant_di_semua_tipe_kecuali_malam():
    """Langkah SPX Instant ada di semua preset kecuali MALAM & EVENT - MALAM, mendahului setiap langkah SPX/Shopee, dan tidak pernah dilewati
    di jendela malam (langkah SPX lain tidak mengambil pesanannya)."""
    for judul in alur.PRESET:
        urut = _urut(judul)
        if judul in ("MALAM", "EVENT - MALAM"):
            assert "Urgent SPX Instant" not in urut, judul
            continue
        i = urut.index("Urgent SPX Instant")
        shopee = [n for n, nama in enumerate(urut) if "SPX" in nama and nama != "Urgent SPX Instant"]
        assert shopee and i < min(shopee), (judul, urut)
        for uji in (False, True):
            argumen = alur.susun_argumen(judul, "Urgent SPX Instant", uji)
            assert argumen == ["--urgent", "--channel", "spx-instant"] + ([] if uji else ["--jalankan"]), argumen
    print("  SPX Instant: tidak di MALAM; di preset lain sebelum langkah SPX mana pun, tanpa --lewati-malam")


def uji_aturan_bisnis_event():
    pagi_nama = {"Spesial SPX Standard Pagi ≤ 12.00", "SPX Standard Pagi ≤ 12.00 (per blok)", "SPX Hemat Pagi Spesial",
                 "SPX Hemat Pagi 1 qty reguler", "SPX Hemat Pagi Kombinasi"}
    for judul in (j for j in alur.PRESET if j in alur.JUDUL_EVENT):
        urut = _urut(judul)
        malam = judul == "EVENT - MALAM"
        for nama in urut:
            flag = alur.FLAG_EVENT[nama]
            if "--label" in flag or "--reguler" in flag:   # J&T/SPX Hemat selalu dengan --event
                assert "--event" in flag and flag[flag.index("--kurir") + 1] in (
                    "jnt", "jnt-ndd", "spx-hemat", "spx-hemat-pagi", "jnt-kemarin", "spx-kemarin"), (judul, nama)
        urgent = [n for n in urut if alur.FLAG_EVENT[n][:1] == ["--urgent"]]
        assert len(urgent) == (4 if malam else 5) and ("Urgent SPX Instant" in urgent) != malam, (judul, urgent)
        lewati = {judul in alur.JUDUL_LEWATI_MALAM}
        assert all(("--lewati-malam" in alur.susun_argumen(judul, n)) in lewati for n in urgent if n != "Urgent SPX Instant"), judul
        assert (urut[-1] == alur.LANGKAH_IRESIS) == (not malam), judul
        assert (urut[0] == "Recheck stok" and urut[1] == "Sampel TikTok (nilai 0)") == (not malam), judul
        assert ("J&T ≤ 15.00 (Resi Siang)" in urut) == (judul == "EVENT - TIPE 4"), judul
        pagi = [i for i, n in enumerate(urut) if n in pagi_nama]
        assert len(pagi) == (5 if judul == "EVENT - TIPE 2" else 0), (judul, pagi)
        assert not any(alur.flag_non_wajib(judul, n) for n in urut), judul
        # pesanan kemarin: hanya TIPE 1, J&T lalu SPX, sesudah urgent & sebelum semua langkah hari ini
        kemarin = [n for n in urut if n.endswith("Kemarin")]
        if judul == "EVENT - TIPE 1":
            assert kemarin == [f"{kr} {b} Kemarin" for kr in ("J&T", "SPX")
                               for b in ("Spesial", "Satuan", "Kombinasi")], kemarin
            i = urut.index(kemarin[0])
            assert urut[i - 1] == "Urgent JNE & LEX" and urut[i:i + 6] == kemarin, urut
        else:
            assert not kemarin, (judul, kemarin)
        # SPX Standard: spesial SELALU diambil dulu, di SEMUA tipe event (pagi di TIPE 2, seharian di semuanya)
        assert urut.index("Spesial SPX Standard") + 1 == urut.index("SPX Standard (per blok)"), judul
        assert alur.FLAG_EVENT["Spesial SPX Standard"] == ["--spx-standard", "--spesial-saja"]
        if judul == "EVENT - TIPE 2":
            assert urut.index("Spesial SPX Standard Pagi ≤ 12.00") + 1 ==                 urut.index("SPX Standard Pagi ≤ 12.00 (per blok)"), judul
    urut = _urut("EVENT - TIPE 2")
    idx_pagi = [i for i, n in enumerate(urut) if n in pagi_nama]
    harian = [i for i, n in enumerate(urut) if n in ("J&T Spesial", "SPX Hemat Spesial", "SPX Standard (per blok)")]
    assert idx_pagi == list(range(idx_pagi[0], idx_pagi[0] + 5)) and min(harian) > max(idx_pagi), \
        "Shopee Pagi harus selesai sebelum langkah seharian"
    print("  event: --event pada J&T/Hemat, Shopee Pagi hanya TIPE 2 & mendahului seharian, Resi Siang hanya "
          "TIPE 4, MALAM tanpa recheck/sampel/IRESIS, --lewati-malam sesuai")


def uji_preset_dan_nama_langkah_ada_di_ui_html():
    """UI (index.html) masih punya salinan nama langkah sendiri: semua nama di alur.py harus ada
    di sana (salah ketik = tombol UI tidak cocok katalog server)."""
    html = (ROOT / "data" / "prototype-desktop" / "index.html").read_text(encoding="utf-8")
    hilang = sorted({n for k in (alur.KATALOG, alur.KATALOG_EVENT) for n, _ in k
                     if n not in html})
    assert not hilang, f"nama langkah tidak ada di index.html: {hilang}"
    for judul in alur.PRESET:
        if judul in ("TIPE 1", "TIPE 2", "TIPE 3", "TIPE 4", "MALAM") or judul in alur.JUDUL_EVENT:
            assert judul.replace("EVENT - ", "") in html or judul in html, judul
    print("  semua nama langkah alur.py ada di index.html")


# ----------------------------------------------------------------------------- menu konsol
class Papan:
    """Ketikan keyboard palsu + catatan proses yang dijalankan."""

    def __init__(self, *ketikan):
        self.ketikan, self.panggilan, self.cetak_ = list(ketikan), [], []

    def masukan(self, prompt=""):
        self.cetak_.append(prompt)
        assert self.ketikan, f"menu minta ketikan lagi: {prompt!r}"
        return self.ketikan.pop(0)

    def jalankan(self, argumen, env):
        self.panggilan.append((list(argumen), dict(env)))
        return 0

    def cetak(self, teks=""):
        self.cetak_.append(teks)

    def flag_main(self):
        return [shlex.join(a[2:]) for a, _ in self.panggilan if Path(a[1]).name == "main.py"]

    def rekap(self):
        return [a[2] for a, _ in self.panggilan if Path(a[1]).name == "rekap_waktu.py"]


def _menu(papan, mode="harian", uji=False, jam_ok=True):
    mk.menu(mode, uji, "2026-10-12/3", masukan=papan.masukan, cetak=papan.cetak,
            dalam_jam=lambda kunci: jam_ok, jalankan=papan.jalankan, sekarang=iter(range(1000, 9999)).__next__)


def uji_menu_tiap_tipe_menjalankan_tepat_langkah_alur_sekali():
    for mode, judul_list in (("harian", ["TIPE 1", "TIPE 2", "TIPE 3", "TIPE 4"]),
                             ("event", ["EVENT - TIPE 1", "EVENT - TIPE 2", "EVENT - TIPE 3",
                                        "EVENT - TIPE 4", "EVENT - MALAM"])):
        for no, judul in enumerate(judul_list, 1):
            papan = Papan(str(no), "Y", "", "0")
            _menu(papan, mode)
            harapan = [shlex.join(alur.susun_argumen(judul, n)) for n in _urut(judul)]
            assert papan.flag_main() == harapan, (mode, judul, papan.flag_main(), harapan)
            assert papan.rekap() == [judul], (judul, papan.rekap())
            rekap_argv = papan.panggilan[-1][0]
            assert len(rekap_argv) == 3 + len(harapan) and rekap_argv[3].startswith("RECHECK STOK:" if "MALAM" not in judul
                                                                                    else "URGENT LAZADA:"), rekap_argv
            assert all(env["LABEL_SESI_DIR"] == "2026-10-12/3" and float(env["WAKTU_MENU_MULAI"]) > 0
                       for _, env in papan.panggilan)
            assert "--jalankan" in harapan[0] and all("--jalankan" in h for h in papan.flag_main())
            # satu snapshot Siap Proses per TIPE: path sama di semua langkah
            assert len({env["SNAPSHOT_SIAP_PROSES"] for _, env in papan.panggilan}) == 1
    print("  menu harian & event: tiap pilihan menjalankan tepat langkah preset-nya, berurutan, sekali, "
          "lalu rekap; LABEL_SESI_DIR & WAKTU_MENU_MULAI terisi")


def uji_menu_tipe_kedua_di_cmd_yang_sama_mendapat_sesi_baru():
    """Insiden 2026-10-22: TIPE 1 jam 07.00, cmd tidak ditutup, TIPE 1 jam 08.15 -> harus sesi 2."""
    baru = iter(["2026-10-12/4", "2026-10-12/5"])
    papan = Papan("1", "Y", "", "1", "Y", "", "2", "N", "1", "N", "0")   # run, run, batal, batal
    mk.menu("harian", False, "2026-10-12/3", masukan=papan.masukan, cetak=papan.cetak,
            dalam_jam=lambda kunci: True, jalankan=papan.jalankan,
            sekarang=iter(range(1000, 9999)).__next__, sesi_baru=lambda: next(baru))
    per_run = [env["LABEL_SESI_DIR"] for a, env in papan.panggilan if Path(a[1]).name == "rekap_waktu.py"]
    assert per_run == ["2026-10-12/3", "2026-10-12/4"], per_run
    sesi_main = {env["LABEL_SESI_DIR"] for a, env in papan.panggilan if Path(a[1]).name == "main.py"}
    assert sesi_main == {"2026-10-12/3", "2026-10-12/4"} and next(baru) == "2026-10-12/5", \
        "run yang dibatalkan (N) tidak boleh menghabiskan nomor sesi"
    print("  menu: TIPE kedua di cmd yang sama = sesi baru; batal (N) tidak membuat sesi")


def uji_menu_keluar_batal_dan_pilihan_salah_tidak_menjalankan_apa_pun():
    papan = Papan("0")
    _menu(papan)
    assert not papan.panggilan
    papan = Papan("1", "N", "0")          # jawab N di konfirmasi
    _menu(papan)
    assert not papan.panggilan
    papan = Papan("9", "", "x", "", "0")  # pilihan tidak dikenal
    _menu(papan)
    assert not papan.panggilan and any("tidak dikenali" in t for t in papan.cetak_)
    papan = Papan("1", "n", "0")          # huruf kecil = bukan Y
    _menu(papan)
    assert not papan.panggilan
    print("  menu: 0 keluar, N membatalkan, pilihan tak dikenal diulang; tidak ada main.py yang jalan")


def uji_menu_cek_jam_peringatan_y_n():
    papan = Papan("2", "N", "0")           # di luar jam, jawab N -> batal sebelum konfirmasi
    _menu(papan, jam_ok=False)
    assert not papan.panggilan and any("di luar jam" in t for t in papan.cetak_)
    assert not any(p.startswith("Lanjutkan TIPE 2") for p in papan.cetak_)
    papan = Papan("2", "Y", "Y", "", "0")  # di luar jam, tetap lanjut
    _menu(papan, jam_ok=False)
    assert len(papan.flag_main()) == len(_urut("TIPE 2"))
    papan = Papan("5", "Y", "", "0")       # EVENT - MALAM tidak punya cek jam
    _menu(papan, "event", jam_ok=False)
    assert len(papan.flag_main()) == len(_urut("EVENT - MALAM")) and not any("di luar jam" in t for t in papan.cetak_)
    print("  cek jam: di luar jam -> tanya Y/N; MALAM event tanpa cek jam")


def uji_mode_uji_tanpa_jalankan_dan_tanpa_konfirmasi():
    for mode, judul in (("harian", "TIPE 1"), ("event", "EVENT - TIPE 2")):
        no = "1" if mode == "harian" else "2"
        papan = Papan(no, "", "0")         # TIDAK ada ketikan Y/N
        _menu(papan, mode, uji=True)
        assert len(papan.flag_main()) == len(_urut(judul)) and not any("--jalankan" in f for f in papan.flag_main())
        assert papan.rekap() == [judul]
    print("  --uji: tanpa konfirmasi Y/N, tanpa --jalankan")


def uji_malam_langsung_tanpa_menu_dan_tanpa_iresis():
    papan = Papan("Y", "")
    mk.malam(False, "s/1", masukan=papan.masukan, cetak=papan.cetak, jalankan=papan.jalankan,
             sekarang=iter(range(1000, 9999)).__next__)
    assert papan.flag_main() == [shlex.join(alur.susun_argumen("MALAM", n)) for n in LANGKAH_MALAM_HARIAN]
    assert papan.rekap() == ["MALAM"] and not any("upload-iresis" in f for f in papan.flag_main())
    papan = Papan("N")
    mk.malam(False, "s/1", masukan=papan.masukan, cetak=papan.cetak, jalankan=papan.jalankan)
    assert not papan.panggilan
    papan = Papan("Y", "")
    mk.malam(True, "s/1", masukan=papan.masukan, cetak=papan.cetak, jalankan=papan.jalankan)
    assert papan.flag_main() and not any("--jalankan" in f for f in papan.flag_main())
    print("  malam: tanpa menu, 10 langkah, tanpa IRESIS; N membatalkan; --uji tanpa --jalankan")


def uji_nama_langkah_aman_untuk_konsol():
    assert mk.tampil("SPX ≤ 12.00 (Resi Pagi)") == "SPX <= 12.00 (Resi Pagi)"
    papan = Papan("4", "Y", "", "0")
    _menu(papan)
    assert all("≤" not in t for t in papan.cetak_)
    assert all("≤" not in e for a, _ in papan.panggilan for e in a[3:] if Path(a[1]).name == "rekap_waktu.py")
    print("  nama langkah: tanda kurang-dari-sama-dengan diganti '<=' di banner & rekap (konsol Windows cp1252/cp437)")


def uji_main_buka_menu_lalu_keluar_tidak_membuat_sesi():
    with mock.patch.object(m, "sesi_label_baru", return_value="2026-10-12/9") as sesi, \
            mock.patch("builtins.input", side_effect=["0"]):
        assert mk.main(["harian", "--uji"]) == 0
    assert sesi.call_count == 0
    try:
        mk.main(["tidak-ada"])
    except SystemExit as e:
        assert e.code == 2
    else:
        raise AssertionError("mode tak dikenal harus ditolak argparse")
    print("  main(): buka menu lalu keluar tidak membuat sesi, mode tak dikenal ditolak")


def uji_menu_tanpa_sesi_awal_membuat_sesi_saat_tipe_dijalankan():
    for uji, buat in ((False, True), (True, False)):
        papan = Papan("1", "", "0") if uji else Papan("1", "Y", "", "0")     # mode uji tanpa konfirmasi
        with mock.patch.object(m, "sesi_label_baru", return_value="2026-10-12/4") as sesi:
            mk.menu("harian", uji, masukan=papan.masukan, cetak=papan.cetak, dalam_jam=lambda kunci: True,
                    jalankan=papan.jalankan, sekarang=iter(range(1000, 9999)).__next__)
        assert sesi.call_args_list == [mock.call(buat)], (uji, sesi.call_args_list)
        assert {env["LABEL_SESI_DIR"] for _, env in papan.panggilan} == {"2026-10-12/4"}
    print("  menu: sesi dibuat saat TIPE dijalankan; mode uji tidak membuat foldernya")


if __name__ == "__main__":
    for nama, f in list(globals().items()):
        if nama.startswith("uji_"):
            print(nama)
            f()
    print("SEMUA UJI LULUS")
