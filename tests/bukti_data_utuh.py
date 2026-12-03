"""Bukti data Jubelio & IRESIS TIDAK tersentuh: baca keadaannya SEBELUM tes, baca lagi SESUDAH, bandingkan.

HANYA MEMBACA. Alat ini memasang pagar HTTP sendiri: yang lolos hanya GET/HEAD/OPTIONS, ditambah tiga POST yang
sifatnya baca/otentikasi (login Jubelio, login IRESIS, laporan baca IRESIS). Selain itu (membuat picklist, minta
resi, upload IRESIS, dsb) langsung diblokir dan dicatat. Semua permintaan dihitung & dilaporkan.

    python tests/bukti_data_utuh.py baca --keluar sebelum.json
    ... jalankan tes ...
    python tests/bukti_data_utuh.py baca --keluar sesudah.json
    python tests/bukti_data_utuh.py bandingkan sebelum.json sesudah.json

Yang dibaca: Jubelio = jumlah pesanan per status (Stok Kosong, Request Cancel, Siap Proses, Picklist Belum
Selesai, Gagal Proses, Sudah Diproses Belum Terkirim) + sidik 200 pesanan pertama per status; IRESIS = laporan
Total Picklist hari ini (jumlah picklist, total resi, sidik isi). Catatan: data hidup bisa berubah sendiri karena
operator/customer bekerja; perubahan kecil bukan bukti tes menyentuh data (tes sendiri diblokir dari jaringan oleh
penjaga_tes.py) - tapi perubahan di status yang HANYA diubah program (mis. picklist baru) patut dicurigai.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import socket
import sys
import time
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import requests  # noqa: E402

# POST yang boleh: otentikasi & laporan baca. Selain ini diblokir.
IZIN_POST = ("core-api/login", "/auth", "/report/get-receipt-report-data-tab1")
METODE_BACA = ("GET", "HEAD", "OPTIONS")


class BacaSajaError(RuntimeError):
    """Percobaan permintaan yang BUKAN baca (diblokir)."""


class Pagar:
    def __init__(self):
        self.hitung: dict[str, int] = {}
        self.diblokir: list[str] = []
        self._asli = requests.sessions.Session.request

    def pasang(self):
        pagar = self

        def request(sesi, method, url, *a, **kw):
            m = str(method).upper()
            boleh = m in METODE_BACA or (m == "POST" and any(str(url).rstrip("/").endswith(s) for s in IZIN_POST))
            if not boleh:
                pagar.diblokir.append(f"{m} {str(url).split('?')[0]}")
                raise BacaSajaError(f"diblokir (bukan baca): {m} {str(url).split('?')[0]}")
            pagar.hitung[m] = pagar.hitung.get(m, 0) + 1
            return pagar._asli(sesi, method, url, *a, **kw)
        requests.sessions.Session.request = request

    def lepas(self):
        requests.sessions.Session.request = self._asli


def _sidik(nilai) -> str:
    return hashlib.sha256(json.dumps(nilai, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def baca_jubelio() -> dict:
    import jubelio
    import os
    import proses_label
    import wajib_cek

    email, sandi = os.environ.get("JUBELIO_EMAIL"), os.environ.get("JUBELIO_PASSWORD")
    if not email or not sandi:
        return {"galat": "JUBELIO_EMAIL/JUBELIO_PASSWORD tidak ada di .env"}
    try:
        k = proses_label.Klien(jubelio.login(email, sandi))
    except Exception as e:      # noqa: BLE001
        return {"galat": f"login gagal: {type(e).__name__}: {e}"}
    hasil = {}
    for tab, label in (*wajib_cek.TAB_BELUM_DIPROSES, wajib_cek.TAB_BELUM_TERKIRIM):
        try:
            d = k.get(f"wms/sales/v2/orders/{tab}/", {"page": 1, "page_size": 200, "q": "",
                                                      "sort_by": "transaction_date", "sort_direction": "ASC"})
            ids = sorted(str(o.get("salesorder_id")) for o in d.get("data", []))
            hasil[label] = {"jumlah": d.get("totalCount"), "sidik_200_pertama": _sidik(ids), "contoh": len(ids)}
        except Exception as e:      # noqa: BLE001
            hasil[label] = {"galat": f"{type(e).__name__}: {e}"}
    return hasil


def _terjangkau(host: str, port: int, detik: float = 4.0) -> bool:
    try:
        with socket.create_connection((host, port), detik):
            return True
    except OSError:
        return False


def baca_iresis() -> dict:
    import os
    from urllib.parse import urlsplit

    import iresis

    user, sandi = os.environ.get("IRESIS_USERNAME"), os.environ.get("IRESIS_PASSWORD")
    if not user or not sandi:
        return {"galat": "IRESIS_USERNAME/IRESIS_PASSWORD tidak ada di .env"}
    u = urlsplit(iresis._url_dasar())
    if not _terjangkau(u.hostname or "", u.port or (443 if u.scheme == "https" else 80)):
        return {"galat": f"server IRESIS {u.hostname} tidak terjangkau dari PC ini (di luar LAN kantor?)"}
    try:
        sesi = iresis.login(user, sandi)
        sekarang = datetime.now()
        total = iresis.ambil_total_picklist(sesi, sekarang.date(), sekarang)
    except Exception as e:      # noqa: BLE001
        return {"galat": f"{type(e).__name__}: {e}"}
    isi = sorted((int(k), int(v)) for k, v in total.items())
    return {"picklist_hari_ini": len(isi), "total_resi": sum(v for _, v in isi), "sidik_isi": _sidik(isi),
            "picklist_terakhir": isi[-1][0] if isi else None}


def baca(keluar: Path) -> int:
    import main

    main.muat_env(ROOT / ".env")
    pagar = Pagar()
    pagar.pasang()
    try:
        data = {"waktu": datetime.now().isoformat(timespec="seconds"), "jubelio": baca_jubelio(),
                "iresis": baca_iresis()}
    finally:
        pagar.lepas()
    data["permintaan"] = {"jumlah_per_metode": pagar.hitung, "diblokir": pagar.diblokir}
    keluar.parent.mkdir(parents=True, exist_ok=True)
    keluar.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Tersimpan: {keluar}")
    print(f"  permintaan: {pagar.hitung}  diblokir (bukan baca): {len(pagar.diblokir)}")
    for sumber in ("jubelio", "iresis"):
        d = data[sumber]
        print(f"  {sumber}: " + (d["galat"] if "galat" in d and len(d) == 1 else "terbaca"))
    return 1 if pagar.diblokir else 0


def bandingkan(a: dict, b: dict) -> list[str]:
    """Selisih dua hasil baca(); kosong = identik."""
    selisih = []
    for sumber in ("jubelio", "iresis"):
        x, y = a.get(sumber, {}), b.get(sumber, {})
        if "galat" in x or "galat" in y:
            if x != y:
                selisih.append(f"{sumber}: salah satu tidak terbaca (A={x.get('galat', 'ok')}; B={y.get('galat', 'ok')})")
            continue
        for kunci in sorted(set(x) | set(y)):
            vx, vy = x.get(kunci), y.get(kunci)
            if vx == vy:
                continue
            if isinstance(vx, dict) and isinstance(vy, dict):          # Jubelio: per status -> per kolom
                for sub in sorted(set(vx) | set(vy)):
                    if vx.get(sub) != vy.get(sub):
                        selisih.append(f"{sumber}.{kunci}.{sub}: {vx.get(sub)}  ->  {vy.get(sub)}")
            else:
                selisih.append(f"{sumber}.{kunci}: {vx}  ->  {vy}")
    return selisih


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Baca-saja snapshot Jubelio/IRESIS untuk bukti data tidak tersentuh.")
    sub = ap.add_subparsers(dest="perintah", required=True)
    b = sub.add_parser("baca")
    b.add_argument("--keluar", required=True, type=Path)
    c = sub.add_parser("bandingkan")
    c.add_argument("sebelum", type=Path)
    c.add_argument("sesudah", type=Path)
    args = ap.parse_args(argv)
    if args.perintah == "baca":
        return baca(args.keluar)
    a, d = (json.loads(p.read_text(encoding="utf-8")) for p in (args.sebelum, args.sesudah))
    selisih = bandingkan(a, d)
    print(f"Sebelum: {a['waktu']}   Sesudah: {d['waktu']}")
    print("Permintaan sebelum:", a["permintaan"], "| sesudah:", d["permintaan"])
    if not selisih:
        print("IDENTIK: data Jubelio & IRESIS yang dibaca sama persis sebelum dan sesudah tes.")
        return 0
    print("ADA SELISIH (data hidup bisa berubah karena kerja operator; cek apakah ini status yang hanya diubah program):")
    for s in selisih:
        print("  -", s)
    return 2


if __name__ == "__main__":
    sys.exit(main())
