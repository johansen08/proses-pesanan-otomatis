"""Pemulihan satu sesi (`main.py --pulihkan-sesi YYYY-MM-DD/N [--jalankan]`).

Hasilnya ditulis ke folder BARU `label-pengiriman/<tanggal>/N-PEMULIHAN` (N = nomor sesi
berikutnya hari itu; sesi asal TIDAK diubah) sehingga label pemulihan tampil & bisa dicetak
sebagai sesi tersendiri (lihat nama_sesi.py).

Untuk sesi yang SUDAH punya picklist berhasil dibuat tapi tahap sesudahnya bermasalah (PDF
kurang/rusak/ketinggalan pesanan yang resinya telat - insiden 2026-10-19 -, Excel tidak
lengkap, proses mati di tengah): program TIDAK membuat picklist baru, hanya mengulang tahap
sesudah picklist dibuat untuk SEMUA picklist sesi itu (proses_label.pulihkan_picklist():
selesaikan picking, minta resi, unduh ulang PDF, isi ulang detail-resi-*.xlsx, PICKLIST.xlsx
dan riwayat).

Daftar picklist sesi dibaca dari jurnal logs/picklist_terhenti.jsonl (tiap picklist yang dibuat
tercatat dengan nama/tag/subfolder/sesi); picklist yang tidak ada di jurnal tapi PDF-nya ada di
folder sesi ditambahkan dari nama file PDF-nya.
"""
from __future__ import annotations

import re
from pathlib import Path

import jurnal_peringatan
import nama_sesi

POLA_PDF = re.compile(r"^(PICK-\d+)_(.+)_\d{4}-\d{2}-\d{2}_\d{6}\.pdf$")
POLA_TAG = re.compile(r"^((?:[A-Z0-9]+_)?SPESIAL)_(.+)$")


def dari_jurnal(file_jurnal: Path | None, sesi: str) -> dict[str, dict]:
    """{no picklist: {nama, tag, subfolder}} dari baris op "dibuat"/"tambah" bertanda `sesi`."""
    hasil: dict[str, dict] = {}
    for d in jurnal_peringatan.baca_baris(file_jurnal):
        if d.get("op") in ("dibuat", "tambah") and d.get("sesi") == sesi and d.get("picklist"):
            hasil[d["picklist"]] = {"nama": d.get("nama"), "tag": d.get("tag"),
                                    "subfolder": d.get("subfolder")}
    return hasil


def dari_pdf(folder_sesi: Path) -> dict[str, dict]:
    """{no picklist: {nama, tag, subfolder}} dari nama file PDF di folder sesi."""
    hasil: dict[str, dict] = {}
    for f in sorted(folder_sesi.rglob("*.pdf")):
        m = POLA_PDF.match(f.name)
        if not m:
            continue
        sisa = m.group(2)
        t = POLA_TAG.match(sisa)
        tag, nama = (t.group(1), t.group(2)) if t else (None, sisa)
        rel = f.parent.relative_to(folder_sesi)
        subfolder = None if tag or str(rel) == "." else rel.parts[0]
        hasil.setdefault(m.group(1), {"nama": nama, "tag": tag, "subfolder": subfolder})
    return hasil


# Kode kurir di awal label satuan/kombinasi saat kurir dipisah (JNT-1QTY-REGULER-BLOK-A, SPXHEMAT-KOMBINASI-REGULER-
# BLOK-A, ...) = nilai KURIR_KODE_FILE_SEMUA di proses_label.py; terpanjang dulu supaya SPXHEMATPAGI tidak
# terbaca SPXHEMAT.
KODE_KURIR = ("SPXHEMATPAGI", "SPXHEMAT", "SPXKEMARIN", "SPXSTD", "JNTKEMARIN", "JNTNDD", "JNT", "SPX")
POLA_KURIR_BAGIAN = re.compile(rf"^({'|'.join(KODE_KURIR)})-(1QTY-REGULER|KOMBINASI-REGULER)")


# Kolom T PICKLIST.xlsx memakai nama TAMPILAN kurir (KURIR_LABEL di proses_label.py: "J&T-...", "SPX-HEMAT-..."),
# nama file/jurnal memakai KODE di atas ("JNT-...", "SPXHEMAT-..."). "SPX" sama di keduanya.
KODE_DARI_TAMPILAN = {"J&T-NDD": "JNTNDD", "J&T": "JNT", "SPX-HEMAT-PAGI": "SPXHEMATPAGI", "SPX-HEMAT": "SPXHEMAT",
                      "J&T-KEMARIN": "JNTKEMARIN", "SPX-KEMARIN": "SPXKEMARIN"}
POLA_KURIR_TAMPILAN = re.compile(rf"^({'|'.join(KODE_DARI_TAMPILAN)})-(?=1QTY-REGULER|KOMBINASI-REGULER)",
                                 re.IGNORECASE)


def nama_label_file(nama: str) -> str:
    """"J&T-1QTY-REGULER-BLOK-A" -> "JNT-1QTY-REGULER-BLOK-A" (bentuk nama file); selain itu apa adanya."""
    return POLA_KURIR_TAMPILAN.sub(lambda m: f"{KODE_DARI_TAMPILAN[m.group(1).upper()]}-", nama or "")


def kelas_jenis(nama: str) -> str:
    """Jenis picklist dari nama/label di kolom T PICKLIST.xlsx (= nama file PDF). Satuan/kombinasi per kurir
    dikembalikan sebagai "satuan-<KODE>"/"kombinasi-<KODE>" (folder `<KODE>_SATUAN`/`<KODE>_KOMBINASI`,
    lihat bawaan_jenis())."""
    n = nama_label_file(nama).upper()
    if (m := POLA_KURIR_BAGIAN.match(n)):
        return f"{'satuan' if m.group(2).startswith('1QTY') else 'kombinasi'}-{m.group(1)}"
    if n.startswith(("SHOPEE-PAGI-SPX-STANDARD-SPESIAL-", "SPX-STANDARD-SPESIAL-")):
        return "spx-standard-spesial"
    if n.startswith("SPX-STANDARD"):
        return "spx-standard"
    if n.startswith("1QTY-REGULER"):
        return "satuan"
    if n.startswith("KOMBINASI-REGULER"):
        return "kombinasi"
    if n.startswith("GTL-SICEPAT-SPESIAL-"):
        return "gtl-spesial"
    if n.startswith("SHOPEE-PAGI-SPESIAL-"):
        return "spx-pagi-spesial"
    if n.startswith("JNT-SIANG-SPESIAL-"):
        return "jnt-siang-spesial"
    if n.startswith("JNTSIANG-1QTY"):
        return "jnt-siang-satuan"
    if n.startswith("SPXPAGI-1QTY"):
        return "spx-pagi-satuan"
    if n.startswith("SPX-INSTANT"):
        return "spx-instant"
    if n.startswith(("GTL-SICEPAT", "LAZADA", "JNE-LEX", "URGENT")):
        return "urgent"
    if n.startswith("SHOPEE-PAGI"):
        return "spx-pagi"
    if n.startswith("JNT-SIANG"):
        return "jnt-siang"
    if n.startswith("SAMPEL"):
        return "sampel"
    return "spesial"


# (tag, subfolder) bawaan per jenis kalau tidak ada contoh lain di sesi yang sama
BAWAAN_JENIS = {"satuan": (None, "SATUAN"), "kombinasi": (None, "KOMBINASI"), "urgent": (None, "URGENT"),
                "gtl-spesial": (None, "GTL_SICEPAT_SPESIAL"), "spx-instant": (None, "SPX_INSTANT"),
                "spx-pagi-spesial": (None, "SPX-PAGI-SPESIAL"), "spx-standard-spesial": (None, "SPX-STANDARD-SPESIAL"),
                "jnt-siang-spesial": (None, "JNT-SIANG-SPESIAL"), "jnt-siang-satuan": (None, "JNTSIANG_SATUAN"),
                "spx-pagi": (None, "SPX_PAGI"), "spx-pagi-satuan": (None, "SPXPAGI_SATUAN"), "jnt-siang": (None, "JNT_SIANG"), "sampel": (None, None),
                "spx-standard": (None, "SPX_STANDARD"), "spesial": ("SPESIAL", None)}


def bawaan_jenis(kelas: str) -> tuple:
    """(tag, subfolder) bawaan untuk `kelas` dari kelas_jenis(), termasuk "satuan-<KODE>"/"kombinasi-<KODE>"."""
    if kelas in BAWAAN_JENIS:
        return BAWAAN_JENIS[kelas]
    bagian, _, kode = kelas.partition("-")
    return (None, f"{kode}_{bagian.upper()}")


def dari_excel(folder_sesi: Path, tahu: dict[str, dict]) -> dict[str, dict]:
    """{no picklist: {nama, tag, subfolder}} dari PICKLIST.xlsx sesi (kolom L nomor, T jenis/label).
    Menangkap picklist yang TIDAK punya PDF (belum ada resi sama sekali, mis. spesial yang resinya 0) dan
    tidak tercatat di jurnal (jurnal ada di PC lain / sesi lama). Baris "PICKLIST CANCEL" (nomor terlompat)
    dilewati. Tag/subfolder ditebak dari jenisnya, memakai contoh `tahu` (picklist sejenis yang sudah diketahui
    di sesi ini, mis. folder satuan per kurir) lebih dulu, baru nilai BAWAAN_JENIS.
    SKU spesial DIKECUALIKAN dari contoh: kolom T hanya berisi SKU, jadi J&T/SPX tidak bisa dibedakan. Baris itu
    diberi kunci "cek_kurir" (tag spesial yang diketahui di sesi ini) supaya pulihkan_picklist() menentukannya
    dari kurir pesanan di Jubelio. Sesi lama yang spesialnya digabung (hanya tag "SPESIAL") tetap digabung."""
    contoh: dict[str, tuple] = {}
    tag_spesial = sorted({v["tag"] for v in tahu.values()
                          if v.get("tag") and kelas_jenis(v.get("nama")) == "spesial"})
    for v in tahu.values():
        contoh.setdefault(kelas_jenis(v.get("nama")), (v.get("tag"), v.get("subfolder")))
    hasil = {}
    for angka, x in _baca_excel_sesi(folder_sesi).items():
        jenis = x.get("jenis")
        if not jenis or jenis.strip().upper() == "PICKLIST CANCEL":
            continue
        nama = nama_label_file(jenis.strip())
        kelas = kelas_jenis(nama)
        if kelas == "spesial":
            data = {"nama": nama, "tag": "SPESIAL", "subfolder": None}
            if tag_spesial != ["SPESIAL"]:
                data["cek_kurir"] = tag_spesial
        else:
            tag, subfolder = contoh.get(kelas) or bawaan_jenis(kelas)
            data = {"nama": nama, "tag": tag, "subfolder": subfolder}
        hasil[f"PICK-{angka:09d}"] = data
    return hasil


def daftar_picklist(file_jurnal: Path | None, folder_sesi: Path, sesi: str) -> dict[str, dict]:
    """SEMUA picklist sesi, urut nomor: PICKLIST.xlsx sesi (paling lengkap, termasuk picklist tanpa PDF) +
    nama PDF + jurnal; yang lebih rinci menang (jurnal > PDF > Excel)."""
    gabung = dari_pdf(folder_sesi)
    gabung.update(dari_jurnal(file_jurnal, sesi))
    for no, v in dari_excel(folder_sesi, gabung).items():
        gabung.setdefault(no, v)
    return dict(sorted(gabung.items()))


def folder_pemulihan(folder_label: Path, tanggal: str) -> Path:
    """Buat & kembalikan `<folder_label>/<tanggal>/N-PEMULIHAN`, N = nomor sesi terbesar hari itu + 1
    (sesi biasa maupun pemulihan dihitung, jadi sesi biasa berikutnya tidak bentrok nomor)."""
    folder_tanggal = folder_label / tanggal
    folder_tanggal.mkdir(parents=True, exist_ok=True)
    terbesar = max((n for d in folder_tanggal.iterdir()
                    if d.is_dir() and (n := nama_sesi.nomor_sesi(d.name)) is not None), default=0)
    folder = folder_tanggal / nama_sesi.nama_pemulihan(terbesar + 1)
    folder.mkdir()
    return folder


POLA_WAKTU = re.compile(r"_(\d{4}-\d{2}-\d{2})_(\d{2})(\d{2})\d{2}\.pdf$", re.IGNORECASE)


def _baca_excel_sesi(folder_sesi: Path) -> dict[int, dict]:
    """{nomor picklist: {total, resi, catatan}} dari PICKLIST.xlsx sesi (kolom L, M, N, U); kosong kalau
    file tidak ada/tak terbaca."""
    file = folder_sesi / "PICKLIST.xlsx"
    if not file.exists():
        return {}
    try:
        from openpyxl import load_workbook
        wb = load_workbook(file, read_only=True, data_only=False)
        hasil = {}
        for baris in wb.worksheets[0].iter_rows(min_row=6, min_col=12, max_col=21, values_only=True):
            nomor, total, resi, jenis, catatan = baris[0], baris[1], baris[2], baris[8], baris[9]
            if isinstance(nomor, int):
                hasil[nomor] = {"total": total if isinstance(total, (int, float)) else None,
                                "resi": resi if isinstance(resi, (int, float)) else None,
                                "jenis": str(jenis) if jenis else "",
                                "catatan": str(catatan) if catatan else ""}
        wb.close()
        return hasil
    except Exception:       # noqa: BLE001 - tampilan status tidak boleh gagal karena Excel rusak/terbuka
        return {}


def total_pesanan(folder_sesi: Path, no: str) -> int | None:
    """Total Pesanan picklist `no` menurut PICKLIST.xlsx sesi (None kalau tidak tercatat)."""
    total = _baca_excel_sesi(folder_sesi).get(int(no.replace("PICK-", "")), {}).get("total")
    return int(total) if total is not None else None


def status_sesi(folder_sesi: Path, sesi: str, file_jurnal: Path | None, terhenti: dict[str, str],
                tanpa_resi: set[str]) -> dict:
    """Satu sesi untuk tab Pulih: {no, jam, pl: [{no, sub, nama, total, resi, st, catatan}]}. Status dari data
    LOKAL (tanpa Jubelio): terhenti (jurnal terhenti), pdf-hilang (tak ada PDF-nya), kurang (resi < total
    di PICKLIST.xlsx / ada peringatan tanpa resi), selain itu ok."""
    daftar = daftar_picklist(file_jurnal, folder_sesi, sesi)
    excel = _baca_excel_sesi(folder_sesi)
    pdf = {m.group(1) for f in folder_sesi.rglob("*.pdf") if (m := re.match(r"^(PICK-\d+)_", f.name))}
    waktu = [m.groups() for f in folder_sesi.rglob("*.pdf") if (m := POLA_WAKTU.search(f.name))]
    jam = min((f"{h}.{mnt}" for _, h, mnt in waktu), default="--.--")
    pl = []
    for no, v in daftar.items():
        angka = int(no.replace("PICK-", ""))
        x = excel.get(angka, {})
        total, resi = x.get("total"), x.get("resi")
        st, catatan = "ok", x.get("catatan", "")[:160]
        if no in terhenti:
            st, catatan = "terhenti", terhenti[no]
        elif no not in pdf and resi == 0:
            st, catatan = "kurang", "Belum ada resi sama sekali (belum ada PDF)"
        elif no not in pdf:
            st, catatan = "pdf-hilang", "File PDF tidak ada di folder sesi"
        elif no in tanpa_resi or (total is not None and resi is not None and resi < total):
            st = "kurang"
        pl.append({"no": no, "sub": v.get("tag") or v.get("subfolder") or "(sesi)", "nama": v.get("nama") or "",
                   "total": total, "resi": resi, "st": st, "catatan": catatan})
    return {"no": folder_sesi.name, "jam": jam, "pl": pl}


# ---------------------------------------------------------------- salin picklist lengkap (tanpa Jubelio)
# Jenis yang SELALU punya detail resi (detail-resi-*.xlsx) di sesi asalnya.
KELAS_PUNYA_DETAIL = ("spesial", "gtl-spesial", "spx-pagi-spesial", "spx-standard-spesial", "jnt-siang-spesial")
BATAS_TANDA_PDF = b"%PDF"


def _pdf_sah(file: Path) -> bool:
    """PDF ada, tidak kosong, dan berkepala %PDF (bukan file rusak/terpotong sejak awal)."""
    try:
        if file.stat().st_size <= 0:
            return False
        with open(file, "rb") as f:
            return f.read(4) == BATAS_TANDA_PDF
    except OSError:
        return False


def _baca_detail_sesi(folder_sesi: Path) -> dict[str, list[tuple[Path, dict]]]:
    """{no picklist: [(path relatif file detail, baris)]} dari semua `detail-resi*.xlsx` di folder sesi
    (kolom "No Picklist", "SKU", "No Pesanan", "No Resi"). File tak terbaca dilewati."""
    hasil: dict[str, list[tuple[Path, dict]]] = {}
    for f in sorted(folder_sesi.rglob("detail-resi*.xlsx")):
        try:
            from openpyxl import load_workbook
            wb = load_workbook(f, read_only=True, data_only=True)
            semua = list(wb.worksheets[0].iter_rows(values_only=True))
            wb.close()
        except Exception:       # noqa: BLE001 - detail tak terbaca = picklist terkait dipulihkan lewat Jubelio
            continue
        if not semua:
            continue
        kepala = [str(x) if x is not None else "" for x in semua[0]]
        if "No Picklist" not in kepala:
            continue
        rel = f.relative_to(folder_sesi)
        for isi in semua[1:]:
            baris = dict(zip(kepala, isi))
            no = baris.get("No Picklist")
            if no:
                hasil.setdefault(str(no), []).append((rel, baris))
    return hasil


def siapkan_salinan(folder_sesi: Path, daftar: dict[str, dict], terhenti: dict[str, str] | set[str],
                    tanpa_resi: set[str] | dict) -> dict[str, dict]:
    """Picklist yang sudah LENGKAP di sesi asal, cukup disalin ke folder pemulihan (tanpa Jubelio):
    {no: {"pdf": Path, "total", "resi", "detail": [(rel, baris)], "waktu"}}. Lengkap = tidak terhenti, tidak
    punya peringatan tanpa resi, PICKLIST.xlsx memuat Resi Keluar == Total Pesanan (> 0), TEPAT satu PDF yang sah,
    dan (jenis spesial) detail resinya ada. Selain itu tidak masuk daftar -> dipulihkan lewat Jubelio seperti biasa."""
    excel = _baca_excel_sesi(folder_sesi)
    pdf: dict[str, list[Path]] = {}
    for f in folder_sesi.rglob("*.pdf"):
        if (m := POLA_PDF.match(f.name)):
            pdf.setdefault(m.group(1), []).append(f)
    detail = _baca_detail_sesi(folder_sesi)
    hasil: dict[str, dict] = {}
    for no, v in daftar.items():
        x = excel.get(int(no.replace("PICK-", "")), {})
        total, resi = x.get("total"), x.get("resi")
        if no in terhenti or no in tanpa_resi or not total or resi != total:
            continue
        file = pdf.get(no, [])
        if len(file) != 1 or not _pdf_sah(file[0]):
            continue
        baris_detail = detail.get(no, [])
        if (kelas_jenis(v.get("nama")) in KELAS_PUNYA_DETAIL or (v.get("tag") or "").endswith("SPESIAL")) \
                and not baris_detail:
            continue
        waktu = POLA_WAKTU.search(file[0].name)
        hasil[no] = {"pdf": file[0], "total": int(total), "resi": int(resi), "detail": baris_detail,
                     "waktu": f"{waktu.group(1)[8:10]}-{waktu.group(1)[5:7]}-{waktu.group(1)[:4]} "
                              f"{waktu.group(2)}:{waktu.group(3)}" if waktu else None}
    return hasil


def salin_picklist(folder_sesi: Path, tujuan: Path, no: str, nama: str, paket: dict) -> dict:
    """Salin PDF picklist lengkap ke folder pemulihan (path relatif & nama file SAMA dengan sesi asal) dan
    kembalikan `baris` untuk proses_label.tulis_hasil_pulihan() (Excel & detail resi; riwayat tidak ditambah:
    sudah ada dari proses asal). Hasil salinan diverifikasi ukurannya."""
    import shutil
    from datetime import datetime

    asal = paket["pdf"]
    hasil = tujuan / asal.relative_to(folder_sesi)
    hasil.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(asal, hasil)
    if hasil.stat().st_size != asal.stat().st_size:
        hasil.unlink(missing_ok=True)
        raise OSError(f"Salinan {asal.name} tidak utuh (ukuran beda)")
    baris = {"Waktu": paket["waktu"] or datetime.now().strftime("%d-%m-%Y %H:%M"), "SKU": nama,
             "No Picklist": no, "Total Pesanan": paket["total"], "Resi Keluar": paket["resi"],
             "File Label": str(hasil), "Catatan": "", "Tanpa Resi": [], "Durasi": "0 detik",
             "_salinan": True}
    if paket["detail"]:
        per_file: dict[Path, list[dict]] = {}
        for rel, b in paket["detail"]:
            per_file.setdefault(rel, []).append(b)
        baris["_detail_salin"] = list(per_file.items())
    return baris


def asal_pemulihan(folder_pemulihan: Path) -> str | None:
    """"YYYY-MM-DD/N" sesi asal folder N-PEMULIHAN dari penanda pulihan.json (None kalau tak ada/rusak)."""
    import json
    try:
        return json.loads((folder_pemulihan / nama_sesi.NAMA_PENANDA_PULIHAN).read_text(encoding="utf-8"))["asal"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
