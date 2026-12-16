"""Analisis metrik (`logs/metrik-*.jsonl`, lihat metrik.py): statistik durasi per proses, deteksi kejadian yang
jauh di atas biasanya (anomali) beserta petunjuk penyebabnya, daftar kegagalan, dan pembanding dua periode
(untuk membuktikan optimasi: median/p95 sebelum vs sesudah). READ-ONLY: hanya membaca file log.

Pemakaian:
    python src/analisis_metrik.py                           # 7 hari terakhir
    python src/analisis_metrik.py --hari 30 --jenis fase    # hanya jenis "fase"
    python src/analisis_metrik.py --dari 2026-12-01 --sampai 2026-12-03
    python src/analisis_metrik.py --bandingkan 2026-11-01 2026-11-15 2026-11-16 2026-11-30   # A lalu B
    python src/analisis_metrik.py --json                    # keluaran mesin (untuk analisis lanjutan)

Anomali = durasi di atas MAX(faktor x median, median + 3 x simpangan robust (MAD), median + selisih minimum),
hanya untuk proses yang punya >= `min_sampel` kejadian. Petunjuk penyebab = kejadian lain yang waktunya
BERTUMPUK dengan kejadian anomali (request lambat, gangguan jaringan, kegagalan, picklist yang sama).
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import metrik

ROOT = Path(__file__).resolve().parent.parent
FAKTOR_BAWAAN = 3.0
MIN_SAMPEL_BAWAAN = 5
MIN_SELISIH_S = 2.0
SIMPANGAN_ROBUST = 1.4826          # MAD -> simpangan baku untuk data normal
MAKS_PETUNJUK = 6


# ------------------------------------------------------------------ statistik
def persentil(nilai: list[float], p: float) -> float:
    """Persentil `p` (0-100) dengan interpolasi linier; `nilai` tidak boleh kosong."""
    u = sorted(nilai)
    if len(u) == 1:
        return u[0]
    pos = (len(u) - 1) * p / 100.0
    bawah = int(pos)
    atas = min(bawah + 1, len(u) - 1)
    return u[bawah] + (u[atas] - u[bawah]) * (pos - bawah)


def statistik(nilai: list[float]) -> dict:
    return {"n": len(nilai), "rata": round(statistics.fmean(nilai), 3),
            "median": round(statistics.median(nilai), 3), "p90": round(persentil(nilai, 90), 3),
            "p95": round(persentil(nilai, 95), 3), "maks": round(max(nilai), 3),
            "total": round(sum(nilai), 3)}


def kelompokkan(kejadian: list[dict]) -> dict[tuple[str, str], list[dict]]:
    """(jenis, nama) -> kejadian yang punya durasi."""
    hasil: dict[tuple[str, str], list[dict]] = {}
    for k in kejadian:
        if k.get("durasi_s") is not None:
            hasil.setdefault((k.get("jenis", "?"), k.get("nama", "?")), []).append(k)
    return hasil


def ringkasan(kejadian: list[dict]) -> list[dict]:
    """Statistik per (jenis, nama) + jumlah gagal, diurutkan menurut total waktu terbanyak."""
    baris = []
    for (jenis, nama), ks in kelompokkan(kejadian).items():
        s = statistik([k["durasi_s"] for k in ks])
        s.update(jenis=jenis, nama=nama, gagal=sum(1 for k in ks if not k.get("ok", True)))
        baris.append(s)
    return sorted(baris, key=lambda b: -b["total"])


# ------------------------------------------------------------------ anomali & penyebab
def batas_anomali(nilai: list[float], faktor: float = FAKTOR_BAWAAN, min_selisih_s: float = MIN_SELISIH_S) -> float:
    med = statistics.median(nilai)
    mad = statistics.median([abs(x - med) for x in nilai])
    return max(med * faktor, med + 3 * SIMPANGAN_ROBUST * mad, med + min_selisih_s)


def baca_gangguan(folder: Path, sejak: float | None, sampai: float | None) -> list[dict]:
    """Catatan logs/gangguan_jaringan.jsonl (lihat jaringan.py) pada rentang; dinormalkan ke bentuk kejadian."""
    f = Path(folder) / "gangguan_jaringan.jsonl"
    hasil = []
    if not f.is_file():
        return hasil
    for baris in f.read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(baris)
        except ValueError:
            continue
        akhir = d.get("epoch", 0)
        if (sejak is not None and akhir < sejak) or (sampai is not None and akhir > sampai):
            continue
        lama = d.get("lama_s") or 0
        hasil.append({"jenis": "jaringan", "nama": d.get("hasil", "?"), "mulai": akhir - lama, "epoch": akhir,
                      "durasi_s": lama, "ok": d.get("hasil") == "pulih", "galat": {"pesan": d.get("galat")},
                      "ctx": {"layanan": d.get("nama"), "percobaan": d.get("percobaan")}})
    return hasil


def _sama(a: dict, b: dict) -> bool:
    """Kejadian yang sama walau objeknya hasil baca terpisah."""
    return all(a.get(x) == b.get(x) for x in ("epoch", "pid", "jenis", "nama"))


def _bertumpuk(a: dict, b: dict) -> bool:
    return a.get("mulai", 0) <= b.get("epoch", 0) and b.get("mulai", 0) <= a.get("epoch", 0)


def petunjuk_penyebab(anomali: dict, semua: list[dict]) -> list[str]:
    """Kejadian lain yang bertumpuk waktu dengan `anomali` (atau satu picklist) - tempat mulai mencari sebab."""
    picklist = (anomali.get("ctx") or {}).get("picklist")
    hasil = []
    for k in semua:
        if k is anomali or _sama(k, anomali):
            continue
        sama_picklist = bool(picklist) and (k.get("ctx") or {}).get("picklist") == picklist
        penting = k.get("jenis") in ("http_lambat", "jaringan") or not k.get("ok", True)
        if penting and (sama_picklist or _bertumpuk(anomali, k)):
            pesan = (k.get("galat") or {}).get("pesan")
            ctx = k.get("ctx") or {}
            rincian = ctx.get("url") or ctx.get("layanan") or ""
            hasil.append(f"{k['jenis']}/{k['nama']} {k.get('durasi_s')}s"
                         + (f" [{rincian}]" if rincian else "") + (f" -> {pesan}" if pesan else ""))
    return hasil[:MAKS_PETUNJUK]


def deteksi_anomali(kejadian: list[dict], faktor: float = FAKTOR_BAWAAN, min_sampel: int = MIN_SAMPEL_BAWAAN,
                    min_selisih_s: float = MIN_SELISIH_S, pembanding: list[dict] | None = None) -> list[dict]:
    """Kejadian berdurasi jauh di atas biasanya per (jenis, nama). `pembanding` = kejadian tambahan untuk mencari
    petunjuk penyebab (bawaan: `kejadian` itu sendiri). Hasil terurut dari yang paling menyimpang."""
    semua = kejadian + (pembanding or [])
    hasil = []
    for (jenis, nama), ks in kelompokkan(kejadian).items():
        if len(ks) < min_sampel:
            continue
        nilai = [k["durasi_s"] for k in ks]
        batas, med = batas_anomali(nilai, faktor, min_selisih_s), statistics.median(nilai)
        for k in ks:
            if k["durasi_s"] > batas:
                hasil.append({"jenis": jenis, "nama": nama, "waktu": k.get("waktu"), "sesi": k.get("sesi"),
                              "durasi_s": k["durasi_s"], "median_s": round(med, 3), "batas_s": round(batas, 3),
                              "kali_median": round(k["durasi_s"] / med, 1) if med else None,
                              "ok": k.get("ok", True), "galat": k.get("galat"), "ctx": k.get("ctx"),
                              "petunjuk": petunjuk_penyebab(k, semua)})
    return sorted(hasil, key=lambda a: -(a["kali_median"] or 0))


def daftar_gagal(kejadian: list[dict]) -> list[dict]:
    return [{"waktu": k.get("waktu"), "jenis": k.get("jenis"), "nama": k.get("nama"), "sesi": k.get("sesi"),
             "durasi_s": k.get("durasi_s"), "galat": k.get("galat"), "ctx": k.get("ctx")}
            for k in kejadian if not k.get("ok", True)]


def daftar_menyusut(kejadian: list[dict], min_resi: int = 3) -> list[dict]:
    """Picklist yang MENYUSUT atau spesial berpesanan < `min_resi`: `picklist/buat` dengan diminta > pesanan,
    dan `picklist/langkah_3_6` ber-SKU "SPESIAL" dengan pesanan < min_resi (insiden PICK-000216945)."""
    hasil = []
    for k in kejadian:
        ctx = k.get("ctx") or {}
        if k.get("jenis") != "picklist":
            continue
        if k.get("nama") == "buat" and ctx.get("diminta") and ctx.get("pesanan") is not None \
                and ctx["diminta"] > ctx["pesanan"]:
            alasan = f"diminta {ctx['diminta']}, masuk {ctx['pesanan']}"
        elif k.get("nama") == "langkah_3_6" and "SPESIAL" in str(ctx.get("sku") or "").upper() \
                and (ctx.get("pesanan") or 0) < min_resi:
            alasan = f"picklist spesial hanya {ctx.get('pesanan')} pesanan (< {min_resi})"
        else:
            continue
        hasil.append({"waktu": k.get("waktu"), "sesi": k.get("sesi"), "picklist": ctx.get("picklist"),
                      "sku": ctx.get("sku"), "alasan": alasan})
    return hasil


# ------------------------------------------------------------------ pembanding periode
def bandingkan(a: list[dict], b: list[dict], min_sampel: int = 3) -> list[dict]:
    """Perubahan median & p95 per (jenis, nama) dari periode `a` (sebelum) ke `b` (sesudah). Negatif = lebih cepat."""
    ka, kb = kelompokkan(a), kelompokkan(b)
    hasil = []
    for kunci in sorted(set(ka) & set(kb)):
        if len(ka[kunci]) < min_sampel or len(kb[kunci]) < min_sampel:
            continue
        sa, sb = (statistik([k["durasi_s"] for k in ks]) for ks in (ka[kunci], kb[kunci]))

        def persen(x, y):
            return round((y - x) / x * 100, 1) if x else None
        hasil.append({"jenis": kunci[0], "nama": kunci[1], "n_a": sa["n"], "n_b": sb["n"],
                      "median_a": sa["median"], "median_b": sb["median"],
                      "median_ubah_persen": persen(sa["median"], sb["median"]),
                      "p95_a": sa["p95"], "p95_b": sb["p95"], "p95_ubah_persen": persen(sa["p95"], sb["p95"])})
    return sorted(hasil, key=lambda h: (h["median_ubah_persen"] is None, h["median_ubah_persen"] or 0))


# ------------------------------------------------------------------ keluaran
def _fmt(d) -> str:
    if d is None:
        return "-"
    return f"{d:.1f}s" if d < 120 else f"{d / 60:.1f}m"


def teks_laporan(ring: list[dict], anomali: list[dict], gagal: list[dict], judul: str,
                 menyusut: list[dict] | None = None) -> str:
    baris = [judul, "=" * len(judul), "", "RINGKASAN DURASI per proses (urut total waktu terbanyak)",
             f"{'jenis/nama':<34}{'n':>6}{'rata':>9}{'median':>9}{'p95':>9}{'maks':>9}{'gagal':>7}"]
    for r in ring:
        baris.append(f"{r['jenis'] + '/' + r['nama']:<34}{r['n']:>6}{_fmt(r['rata']):>9}{_fmt(r['median']):>9}"
                     f"{_fmt(r['p95']):>9}{_fmt(r['maks']):>9}{r['gagal']:>7}")
    baris += ["", f"ANOMALI ({len(anomali)}): durasi jauh di atas biasanya"]
    petunjuk_terakhir: list[str] | None = None
    for a in anomali[:30]:
        ctx = a.get("ctx") or {}
        baris.append(f"- {a['waktu']} {a['jenis']}/{a['nama']} {_fmt(a['durasi_s'])} = {a['kali_median']}x median "
                     f"({_fmt(a['median_s'])}), batas {_fmt(a['batas_s'])}"
                     + (f" | picklist {ctx['picklist']}" if ctx.get("picklist") else "")
                     + (f" | sesi {a['sesi']}" if a.get("sesi") else ""))
        petunjuk = list(dict.fromkeys(a["petunjuk"]))       # buang baris kembar dalam satu anomali
        if not petunjuk:
            baris.append("    petunjuk: (tidak ada kejadian lain yang bertumpuk - cek log teks di jam itu)")
        elif petunjuk == petunjuk_terakhir:
            baris.append("    petunjuk: sama dengan anomali di atasnya")     # insiden bersama, jangan diulang
        else:
            baris += [f"    petunjuk: {p}" for p in petunjuk]
        petunjuk_terakhir = petunjuk
    if len(anomali) > 30:
        baris.append(f"... dan {len(anomali) - 30} anomali lain (pakai --json atau persempit rentang/--jenis)")
    baris += ["", f"KEGAGALAN ({len(gagal)})"]
    for g in gagal[:30]:
        pesan = (g.get("galat") or {}).get("pesan") or "-"
        baris.append(f"- {g['waktu']} {g['jenis']}/{g['nama']} {_fmt(g['durasi_s'])} sesi {g.get('sesi') or '-'}: {pesan[:160]}")
    if menyusut:
        baris += ["", f"PICKLIST MENYUSUT / SPESIAL < MIN_RESI ({len(menyusut)})"]
        for m in menyusut[:30]:
            baris.append(f"- {m['waktu']} {m.get('picklist') or '-'} sesi {m.get('sesi') or '-'} "
                         f"{m.get('sku') or ''}: {m['alasan']}")
    return "\n".join(baris) + "\n"


def teks_bandingkan(h: list[dict], a: str, b: str) -> str:
    baris = [f"PEMBANDING  A = {a}   vs   B = {b}   (negatif = B lebih cepat)", "",
             f"{'jenis/nama':<34}{'n A/B':>10}{'median A':>10}{'median B':>10}{'ubah':>8}{'p95 A':>9}{'p95 B':>9}{'ubah':>8}"]
    for x in h:
        baris.append(f"{x['jenis'] + '/' + x['nama']:<34}{str(x['n_a']) + '/' + str(x['n_b']):>10}{_fmt(x['median_a']):>10}"
                     f"{_fmt(x['median_b']):>10}{str(x['median_ubah_persen']) + '%':>8}{_fmt(x['p95_a']):>9}"
                     f"{_fmt(x['p95_b']):>9}{str(x['p95_ubah_persen']) + '%':>8}")
    return "\n".join(baris) + "\n"


# ------------------------------------------------------------------ CLI
def _epoch(tanggal: str, akhir_hari: bool = False) -> float:
    d = datetime.strptime(tanggal, "%Y-%m-%d")
    return (d + timedelta(days=1) - timedelta(seconds=1) if akhir_hari else d).timestamp()


def main(argv: list[str] | None = None, folder: Path | None = None, cetak=print) -> int:
    ap = argparse.ArgumentParser(description="Analisis metrik durasi & anomali (read-only).")
    ap.add_argument("--hari", type=int, default=7, help="N hari terakhir (bawaan 7)")
    ap.add_argument("--dari", metavar="YYYY-MM-DD")
    ap.add_argument("--sampai", metavar="YYYY-MM-DD")
    ap.add_argument("--jenis", help="batasi ke satu jenis (fase, langkah, picklist, http_lambat, excel, gdrive, ...)")
    ap.add_argument("--faktor", type=float, default=FAKTOR_BAWAAN)
    ap.add_argument("--min-sampel", type=int, default=MIN_SAMPEL_BAWAAN)
    ap.add_argument("--bandingkan", nargs=4, metavar=("A_DARI", "A_SAMPAI", "B_DARI", "B_SAMPAI"))
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    folder = folder or ROOT / "logs"

    if args.bandingkan:
        ad, asm, bd, bsm = args.bandingkan
        a = metrik.baca(_epoch(ad), _epoch(asm, True), folder, args.jenis)
        b = metrik.baca(_epoch(bd), _epoch(bsm, True), folder, args.jenis)
        h = bandingkan(a, b)
        cetak(json.dumps(h, ensure_ascii=False, indent=1) if args.json
              else teks_bandingkan(h, f"{ad}..{asm}", f"{bd}..{bsm}"))
        return 0

    sejak = _epoch(args.dari) if args.dari else time.time() - args.hari * 86400
    sampai = _epoch(args.sampai, True) if args.sampai else None
    kejadian = metrik.baca(sejak, sampai, folder, args.jenis)
    if not kejadian:
        cetak("Tidak ada metrik pada rentang itu (cek folder logs/ dan rentang tanggal).")
        return 0
    pembanding = baca_gangguan(folder, sejak, sampai) + (metrik.baca(sejak, sampai, folder) if args.jenis else [])
    ring = ringkasan(kejadian)
    anomali = deteksi_anomali(kejadian, args.faktor, args.min_sampel, pembanding=pembanding)
    gagal = daftar_gagal(kejadian)
    menyusut = daftar_menyusut(kejadian)
    if args.json:
        cetak(json.dumps({"ringkasan": ring, "anomali": anomali, "gagal": gagal, "menyusut": menyusut},
                         ensure_ascii=False, indent=1))
    else:
        cetak(teks_laporan(ring, anomali, gagal, f"ANALISIS METRIK - {len(kejadian)} kejadian", menyusut))
    return 0


if __name__ == "__main__":
    # konsol Windows (cp1252) gagal mencetak "≤" di nama langkah -> paksa UTF-8, karakter tak terpetakan diganti
    for _aliran in (sys.stdout, sys.stderr):
        if hasattr(_aliran, "reconfigure"):
            _aliran.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
