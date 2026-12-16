"""Uji ringkasan_harian.py: ringkasan sehari dari metrik/jurnal/laporan sesi buatan (folder sementara, tanpa Jubelio).
Jalankan:  .venv\\Scripts\\python tests\\test_ringkasan_harian.py
"""
import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import laporan_sesi as ls  # noqa: E402
import ringkasan_harian as rh  # noqa: E402

TGL = "2026-12-15"


def _e(jam, menit=0):
    return datetime.strptime(f"{TGL} {jam:02d}:{menit:02d}", "%Y-%m-%d %H:%M").timestamp()


def _k(jenis, nama, jam, menit=0, durasi=1.0, ok=True, mulai=None, **ctx):
    e = _e(jam, menit)
    return {"jenis": jenis, "nama": nama, "epoch": e, "mulai": mulai if mulai is not None else e - durasi,
            "durasi_s": durasi, "ok": ok, "ctx": ctx}


def _tulis_jsonl(f, baris):
    f.write_text("\n".join(json.dumps(b) for b in baris) + "\n", encoding="utf-8")


def _siapkan(tmp):
    log, label = Path(tmp) / "logs", Path(tmp) / "label"
    log.mkdir()
    (label / TGL / "1").mkdir(parents=True)
    tipe = _k("tipe", "TIPE 1", 11, 5, 4200.0, ok=False)
    tipe["sesi"] = f"{TGL}/1"       # seperti metrik.catat() sungguhan: "sesi" di tingkat atas
    kej = [tipe,
           _k("langkah", "J&T SPESIAL", 10, 37, 1260.0, ok=False),
           _k("langkah", "SPX 1 QTY REGULER", 14, 54, 720.0),
           _k("http_lambat", "GET x", 10, 5), _k("http_lambat", "GET y", 10, 6),
           _k("fase", "resi", 10, 10, ok=False), _k("picklist", "buat", 10, 11, ok=False),
           _k("picklist", "buat", 10, 12), _k("picklist", "langkah_3_6", 10, 13),
           _k("picklist", "langkah_3_6", 10, 14, ok=False), _k("pemutus", "buka", 10, 20, ok=False)]
    # 3 TIPE 1 normal sebelumnya (~20 menit) -> hari ini 70 menit = molor
    for h in (1, 2, 3):
        e = _e(9) - h * 86400
        kej.append({"jenis": "tipe", "nama": "TIPE 1", "epoch": e, "mulai": e - 1200, "durasi_s": 1200.0, "ok": True,
                    "ctx": {}})
    _tulis_jsonl(log / "metrik-2026-12.jsonl", kej)
    _tulis_jsonl(log / "gangguan_jaringan.jsonl",
                 [{"epoch": _e(10, 30), "hasil": "menyerah", "lama_s": 120, "nama": "jubelio"},
                  {"epoch": _e(10, 40), "hasil": "pulih", "lama_s": 30, "nama": "jubelio"}])
    (log / "wajib_cek.json").write_text(json.dumps({
        "tanggal": TGL, "jam": "15.26", "level": "bahaya", "pesan": "11 PESANAN BELUM DIPROSES",
        "kartu": [{"label": "BATAS KIRIM HARI INI", "tanggal": "15/12", "angka": 11, "rincian": ["Siap Proses: 4"]}],
        "kirim": {"judul": "BELUM TERKIRIM: 6485", "rincian": ["642 tanpa resi"]}, "catatan": ["8 tanpa info"]}),
        encoding="utf-8")
    ls.tulis_atomik(label / TGL / "1" / "laporan-sesi-1.txt", ls.susun_teks(
        ["Langkah \"J&T Spesial\" berhenti karena error. Yang perlu dilakukan: ulangi."], "TIPE 1", f"{TGL}/1",
        datetime(2026, 12, 15, 11, 6)))
    return log, label


def uji_ringkasan_memuat_semua_bagian_dan_menandai_molor_gagal_dan_jam_ramai():
    with tempfile.TemporaryDirectory() as tmp:
        log, label = _siapkan(tmp)
        t = rh.buat(TGL, log, label, dibuat=datetime(2026, 12, 16, 8, 0))
    assert t.startswith("RINGKASAN HARIAN 2026-12-15") and "Dibuat: 16-12-2026 08.00" in t, t[:80]
    assert "TIPE 1 sesi 1: 70 mnt" in t and "ADA LANGKAH GAGAL" in t and "MOLOR (biasanya ~20 mnt)" in t, t
    assert "21 mnt  J&T SPESIAL" in t and "<- GAGAL" in t, t
    assert "10.xx" in t and "09.xx" not in t, t
    jam10 = next(b for b in t.splitlines() if b.strip().startswith("10.xx")).split()
    assert jam10[1:5] == ["2", "1", "2", "1"], jam10     # lambat 2, putus 1 (pulih tidak dihitung), gagal 2, pemutus 1
    assert "Dibuat: 1, gagal dibuat: 1" in t and "selesai: 1, terhenti di tengah: 1" in t, t
    assert "[BAHAYA]  11 PESANAN BELUM DIPROSES" in t and "642 tanpa resi" in t and "8 tanpa info" in t, t
    assert "Sesi 1 (TIPE 1): 1 butir" in t and "J&T Spesial" in t, t
    print("  ringkasan: TIPE (molor/gagal), langkah terlama, gangguan per jam, picklist, WAJIB CEK, laporan sesi")


def uji_hari_kosong_tidak_error_dan_menyatakan_tidak_ada_data():
    with tempfile.TemporaryDirectory() as tmp:
        log, label = Path(tmp) / "logs", Path(tmp) / "label"
        t = rh.buat(TGL, log, label)
    assert "tidak ada TIPE yang selesai" in t and "Tidak ada gangguan tercatat" in t, t
    assert "belum ada hasil WAJIB CEK" in t and "belum ada laporan sesi" in t, t
    print("  ringkasan: hari tanpa data tetap menghasilkan teks yang jujur")


def uji_wajib_cek_hari_lain_tidak_dipakai():
    with tempfile.TemporaryDirectory() as tmp:
        log, _ = _siapkan(tmp)
        assert rh.baca_wajib_cek(log, "2026-12-14") is None and rh.baca_wajib_cek(log, TGL)["jam"] == "15.26"
    print("  WAJIB CEK hanya dipakai bila tanggalnya sama")


def uji_tulis_membuat_file_di_folder_tanggal_dan_idempoten():
    with tempfile.TemporaryDirectory() as tmp:
        log, label = _siapkan(tmp)
        f = rh.tulis(TGL, log, label)
        assert f == label / TGL / f"ringkasan-harian-{TGL}.txt" and f.is_file()
        awal = f.read_text(encoding="utf-8")
        rh.tulis(TGL, log, label)
        assert "TIPE 1 sesi 1" in awal and len(list((label / TGL).glob("ringkasan-harian-*"))) == 1
        assert not list((label / TGL).glob("*.tmp")) and not list((label / TGL).glob("*.part"))
    print("  tulis: file di label-pengiriman/<tanggal>/, ditimpa tanpa file sisa")


def uji_cetak_dan_satu_baris():
    assert rh._satu_baris("a b\n  c") == "a b c"
    panjang = "kata " * 60
    r = rh._satu_baris(panjang)
    assert len(r) <= 120 and r.endswith("...") and "  " not in r
    assert rh._durasi(45) == "45 dtk" and rh._durasi(600) == "10 mnt" and rh._durasi(7500) == "2 j 05 mnt"
    print("  pembantu format: satu baris, durasi")


if __name__ == "__main__":
    n = 0
    for nama, fn in sorted(globals().items()):
        if nama.startswith("uji_") and callable(fn):
            print(nama)
            fn()
            n += 1
    print(f"SEMUA UJI LULUS ({n})")
