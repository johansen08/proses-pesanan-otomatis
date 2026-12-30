"""Laporan ringkas satu sesi: `label-pengiriman/<tanggal>/<N>/laporan-sesi-<N>.txt`, ditulis SEKALI di
akhir tiap TIPE (dipanggil `rekap_waktu.py`, jadi sama untuk menu konsol & job UI).

Isi file:
  - proses lancar     -> satu baris: `PERLU TINDAKAN: Proses berjalan lancar.`
  - ada masalah       -> `PERLU TINDAKAN:` lalu daftar bernomor, tiap butir = apa yang terjadi + apa yang
                         harus dilakukan (langkah error, picklist terhenti/terlompat, pesanan tanpa resi,
                         pesanan tak tersentuh, hasil WAJIB CEK, koneksi putus yang tidak pulih).
Baris pertama SELALU `PERLU TINDAKAN:` (mudah dibaca orang maupun program). Metadata sesi ada di bawah.

Gaya tulisan: dibaca operasional non-teknis & siap ditempel ke WhatsApp -> bahasa awam (tanpa nama berkas/perintah),
tiap baris maks ~`LEBAR` karakter, peringatan sejenis digabung jadi SATU butir (nomor dipotong "dan N lainnya").
Bentuk butir: judul (maks 2-3 baris) + rincian + `Tindakan:`; baris lanjutan diawali 3 spasi (dibaca `baca_laporan()`).

Sumber = jurnal peringatan yang SUDAH ada (`logs/*.jsonl`) sejak TIPE mulai, jadi laporan tidak
mengukur apa pun sendiri. Mode uji tidak menulis file. Kegagalan menulis laporan tidak boleh menggagalkan TIPE.
"""
from __future__ import annotations

import os
import re
import textwrap
from datetime import datetime
from pathlib import Path

import jaringan
import metrik
import nama_sesi
import peringatan_gagal
import peringatan_picklist
import peringatan_resi
import peringatan_sisa

ROOT = Path(__file__).resolve().parent.parent
FOLDER_LABEL = ROOT / "label-pengiriman"

# Diisi menu konsol / job UI sebelum memanggil rekap_waktu.py
ENV_GAGAL = "LAPORAN_SESI_GAGAL"        # nama langkah yang berhenti dengan error, dipisah "|"
ENV_UJI = "LAPORAN_SESI_UJI"            # "1" = mode uji: laporan tidak ditulis

# Awalan butir yang BERASAL dari unggah Google Drive. Dipakai butir_gdrive() (membuat) dan perbarui_butir_gdrive()
# (mengenali & membuangnya saat unggah ulang) - satu sumber supaya keduanya tidak pernah tidak sinkron.
AWALAN_BUTIR_GDRIVE = ("Zip sesi TIDAK terunggah ke Google Drive", "Google Drive: ")
KALIMAT_LANCAR = "PERLU TINDAKAN: Proses berjalan lancar."
KALIMAT_MASALAH = "PERLU TINDAKAN:"
MAKS_PER_JENIS = 15                     # batas butir gangguan jaringan (lengkap ada di logs/)


def nama_file(sesi: str) -> str:
    """`2026-12-03/1` -> `laporan-sesi-1.txt`; `2026-12-03/3-PEMULIHAN` -> `laporan-sesi-3-PEMULIHAN.txt`."""
    return f"laporan-sesi-{Path(sesi.replace(chr(92), '/')).name}.txt"


LEBAR = 46                              # lebar teks per baris (tanpa awalan "1. ")
MAKS_NOMOR = 10                         # nomor/pesanan yang disebut per butir
INDENT = "   "


def _pendek(teks: str, maks: int = 110) -> str:
    teks = " ".join(str(teks).split())
    return teks if len(teks) <= maks else teks[:maks - 1].rstrip() + "…"


def _bungkus(teks: str, awal: str = "", lanjut: str = INDENT) -> list[str]:
    return textwrap.wrap(teks, LEBAR, initial_indent=awal, subsequent_indent=lanjut,
                         break_long_words=False, break_on_hyphens=False) or [awal.rstrip()]


def _bullets(item: list[str], maks: int = MAKS_NOMOR) -> list[str]:
    """Daftar menurun, satu nomor per baris: '   - nomor' (sisanya '   - dan N lainnya')."""
    uniq = list(dict.fromkeys(item))
    baris = [f"{INDENT}- {x}" for x in uniq[:maks]]
    if len(uniq) > maks:
        baris.append(f"{INDENT}- dan {len(uniq) - maks} lainnya")
    return baris


def _butir(judul: str, rincian: str | list[str] | None, tindakan: str, daftar: list[str] | None = None) -> str:
    """Satu butir: judul, rincian (opsional, satu paragraf per elemen), lalu 'Tindakan:'. Baris pertama tanpa indent
    (diberi nomor oleh susun_teks), sisanya diawali INDENT."""
    baris = _bungkus(judul, "", INDENT)
    baris += _bullets(daftar or [])
    for r in ([rincian] if isinstance(rincian, str) else rincian or []):
        baris += _bungkus(r, INDENT, INDENT)
    baris += _bungkus("Tindakan: " + tindakan, INDENT, INDENT + "  ")
    return "\n".join(baris)


def _jam(waktu) -> str:
    """'2026-12-03T10:05:00' -> '10.05'; format lain dikembalikan apa adanya."""
    m = re.search(r"(\d{2}):(\d{2})", str(waktu or ""))
    return f"{m.group(1)}.{m.group(2)}" if m else str(waktu or "-")


def _butir_picklist_gagal(pesan_list: list[str]) -> list[str]:
    """Pesan jurnal '[waktu] PICK-xxx: alasan' -> SATU butir (alasan dari yang pertama)."""
    nomor, alasan = [], ""
    for p in pesan_list:
        m = re.search(r"(PICK-\d+)\s*:?\s*(.*)", p)
        if m:
            nomor.append(m.group(1))
            alasan = alasan or m.group(2)
        else:
            nomor.append(_pendek(p, 60))
    ket = [f"Penyebab: {_pendek(alasan, 100)}"] if alasan else []
    return [_butir(f"{len(set(nomor))} picklist belum selesai diproses:", ket,
                   "klik Download ulang / Pulih di aplikasi. Kalau tetap gagal, cek picklist itu di Jubelio.",
                   daftar=nomor)]


def _butir_picklist_hilang(pesan_list: list[str]) -> list[str]:
    nomor = []
    for p in pesan_list:
        ada = re.findall(r"PICK-\d+", p)
        nomor += ada[2:] if "langsung" in p else ada
    if not nomor:
        return [_butir("Ada nomor picklist yang terlompat.", _pendek(pesan_list[0]),
                       "cek di Jubelio dan kabari tim resi.")]
    return [_butir(f"{len(set(nomor))} nomor picklist hilang (tidak terbentuk atau dibatalkan):", None,
                   "cek nomor itu di Jubelio, lalu kabari tim resi.", daftar=nomor)]


def _butir_tanpa_resi(pesan_list: list[str], hasil_cek: dict[str, str] | None = None) -> list[str]:
    """`hasil_cek` = cek ulang otomatis di akhir TIPE (peringatan_resi.baca_hasil_cek()): pesanan yang kini sudah beres
    (batal / sudah lanjut / label susulan sudah dibuat) tidak disebut lagi; yang resinya sudah keluar tapi labelnya belum
    diunduh jadi butir TERSENDIRI (tindakan: resi susulan); sisanya (masih kosong / belum dicek) tetap di butir lama.
    Nomor pesanan dihitung UNIK (peringatan yang sama bisa tercatat berkali-kali)."""
    hasil_cek = hasil_cek or {}
    nomor, gagal_baca = [], []
    for p in pesan_list:
        m = re.search(r"(\d+) pesanan picklist .*?belum dapat resi: (.*?)(?:\. Kemungkinan|$)", p)
        if m:
            nomor += [x.strip() for x in m.group(2).split(",") if x.strip()]
        else:
            gagal_baca.append(_pendek(p))
    nomor = list(dict.fromkeys(nomor))
    ada = [n for n in nomor if hasil_cek.get(n) == "ada"]
    batal = sum(1 for n in nomor if hasil_cek.get(n) == "batal")
    lanjut = sum(1 for n in nomor if hasil_cek.get(n) in ("lanjut", "selesai"))
    tetap = [n for n in nomor if hasil_cek.get(n) not in ("ada", "batal", "lanjut", "selesai")]
    hasil = []
    if tetap:
        ket = [k for k in (f"{batal} batal" if batal else "",
                           f"{lanjut} sudah lanjut/ada label susulan" if lanjut else "",
                           f"{len(ada)} resi sudah keluar, lihat butir berikutnya" if ada else "") if k]
        beres = [f"Dicek ulang otomatis: {batal + lanjut + len(ada)} pesanan lain sudah beres ({', '.join(ket)})."] if ket else None
        hasil.append(_butir(f"{len(tetap)} pesanan belum dapat resi (kemungkinan ada request cancel):",
                            beres, "kabari tim admin/CS. Kalau resi sudah keluar, jalankan resi susulan.",
                            daftar=tetap))
    if ada:
        hasil.append(_butir(f"{len(ada)} pesanan kini SUDAH punya resi, tetapi labelnya belum diunduh:", None,
                            "jalankan resi susulan (label tambahan), lalu cetak labelnya.", daftar=ada))
    if gagal_baca:
        hasil.append(_butir(f"{len(gagal_baca)} peringatan pesanan belum dapat resi:", None,
                            "kabari tim admin/CS.", daftar=gagal_baca))
    return hasil


CATATAN_SESI_PARSIAL = ("Sesi KUSTOM hanya menjalankan sebagian langkah, jadi sebagian pesanan ini memang belum "
                        "sempat diproses oleh sesi ini.")


def _butir_tak_tersentuh(pesan_list: list[str], parsial: bool = False) -> list[str]:
    hasil = []
    for p in pesan_list:
        m = re.search(r"(\d+) pesanan Siap Proses dipesan SEBELUM hari ini tapi belum masuk picklist - "
                      r"(.*?): (.*?)(?:\.\s+Proses manual|$)", p)
        if not m:
            hasil.append(_butir("Ada pesanan yang tidak ikut proses mana pun.", _pendek(p),
                                "cek di Jubelio dan proses manual."))
            continue
        nomor = re.findall(r"([A-Za-z]{2,}-[\w-]+) \(", m.group(3))
        sisa = re.search(r"\+(\d+) lainnya", m.group(3))
        n = int(m.group(1))
        dalam = re.search(r"\((.*)\)", m.group(2))
        sebab = "Kemungkinan " + _pendek(re.sub(r"^cek ", "", dalam.group(1)), 90) if dalam else f"Alasan: {_pendek(m.group(2), 90)}"
        hasil.append(_butir(f"{n} pesanan lama belum masuk picklist:",
                            [f"{sebab}."] + ([CATATAN_SESI_PARSIAL] if parsial else []),
                            "cek di Jubelio, proses manual sebelum batas kirim.",
                            daftar=nomor + [f"dan {n - len(nomor)} lainnya"] * (n > len(nomor))))
    return hasil


def nama_file_wa(sesi: str) -> str:
    """`2026-12-03/1` -> `laporan-sesi-1-wa.txt` (versi ringkas untuk dikirim lewat WhatsApp)."""
    return f"laporan-sesi-{Path(sesi.replace(chr(92), '/')).name}-wa.txt"


MAKS_WA = 3                             # nomor per butir di versi WhatsApp


def _urai_butir(butir: str) -> tuple[str, list[str], str]:
    """Butir teks lengkap -> (judul 1 baris, daftar nomor, tindakan). Judul = baris sampai yang berakhir . : !"""
    judul, nomor, tindakan, mode = [], [], [], "judul"
    for baris in butir.split("\n"):
        isi = baris.strip()
        if isi.startswith("Tindakan:"):
            mode = "tindakan"
            tindakan.append(isi[len("Tindakan:"):].strip())
        elif mode == "tindakan":
            tindakan.append(isi)
        elif isi.startswith("- "):
            mode = "daftar"
            nomor.append(isi[2:])      # "dan N lainnya" ikut sebagai elemen terakhir
        elif mode == "judul":
            judul.append(isi)
            if isi[-1:] in ".:!":
                mode = "rincian"
    return " ".join(judul).rstrip(":").rstrip("."), nomor, " ".join(tindakan)


def susun_wa(butir: list[str], judul: str, sesi: str, waktu: datetime | None = None,
             dibuat: str | None = None) -> str:
    """Versi ringkas untuk WhatsApp (tanpa penyebab/rincian, nomor maks MAKS_WA, tindakan 1 kalimat).
    Isi lengkap tetap di laporan-sesi-N.txt."""
    waktu = waktu or datetime.now()
    nama = Path(sesi.replace("\\", "/")).name
    isi = [f"*LAPORAN SESI {nama}* ({judul})", dibuat or format(waktu, "%d-%m-%Y %H.%M")]
    if not butir:
        return "\n".join(isi + ["", "✅ Proses berjalan lancar."]) + "\n"
    isi += ["", f"⚠️ *PERLU TINDAKAN ({len(butir)})*"]
    for i, b in enumerate(butir, 1):
        ju, nomor, tin = _urai_butir(b)
        isi.append(f"{i}. *{ju}*")
        sisa = [x for x in nomor if x.startswith("dan ") and x.endswith("lainnya")]
        nomor = [x for x in nomor if x not in sisa]
        isi += [f"   - {x}" for x in nomor[:MAKS_WA]]
        angka = len(nomor) - MAKS_WA if len(nomor) > MAKS_WA else 0
        angka += sum(int(re.search(r"\d+", x).group()) for x in sisa if re.search(r"\d+", x))
        if angka:
            isi.append(f"   - dan {angka} lainnya (lihat laporan lengkap)")
        if tin:
            isi.append("   ➜ " + re.split(r"\. |; | \(", tin, maxsplit=1)[0].rstrip("."))
    return "\n".join(isi) + "\n"


def kumpulkan(awal: float, langkah_gagal: list[str] | None = None, wajib: dict | None = None,
              jaringan_gangguan: list[dict] | None = None, judul: str | None = None) -> list[str]:
    """Daftar butir tindakan (teks, belum bernomor) untuk TIPE yang mulai pada `awal` (epoch). Kosong =
    proses lancar. `wajib` = hasil WAJIB CEK terbaru (dict dari wajib_cek.susun()) atau None."""
    butir: list[str] = []

    gagal = peringatan_gagal.baca_belum_pulih(awal)
    ada_pdf = peringatan_gagal.ditutup_karena_pdf(awal)
    butir += _butir_langkah_gagal(list(dict.fromkeys(langkah_gagal or [])), bool(gagal))
    if gagal:
        butir += _butir_picklist_gagal(gagal)
    if ada_pdf:
        butir.append(_butir(f"{len(ada_pdf)} picklist sempat gagal tapi PDF labelnya sudah ada:", None,
                            "cek baris Excel-nya (PICKLIST.xlsx), bisa jadi masih kuning / Resi Keluar kosong.",
                            daftar=ada_pdf))
    hilang = peringatan_picklist.baca_sejak(awal)
    if hilang:
        butir += _butir_picklist_hilang(hilang)
    tanpa_resi = peringatan_resi.baca_sejak(awal)
    if tanpa_resi:
        butir += _butir_tanpa_resi(tanpa_resi, peringatan_resi.baca_hasil_cek(awal))
    tak_tersentuh = peringatan_sisa.baca_sejak(awal)
    if tak_tersentuh:
        butir += _butir_tak_tersentuh(tak_tersentuh, parsial="KUSTOM" in (judul or "").upper())

    butir += _butir_jaringan(jaringan_gangguan if jaringan_gangguan is not None
                             else jaringan.baca_sejak(awal))
    # yang paling mendesak (batas kirim hari ini belum diproses) di paling atas
    return _butir_wajib_cek(wajib) + butir


def _butir_langkah_gagal(langkah: list[str], ada_picklist_tertunda: bool) -> list[str]:
    """SATU butir untuk semua langkah yang exit code-nya != 0. Kalau ada picklist yang belum selesai, kemungkinan besar
    langkahnya cuma selesai SEBAGIAN (satu-dua picklist gagal, sisanya beres) - jangan menyuruh menjalankan ulang
    semuanya (insiden 2026-12-15: 6 butir "berhenti karena error" padahal hanya 13 picklist yang tertunda)."""
    if not langkah:
        return []
    if ada_picklist_tertunda:
        return [_butir(f"{len(langkah)} langkah tidak selesai penuh:",
                       "Kemungkinan hanya sebagian picklist yang gagal (lihat butir picklist belum selesai).",
                       "selesaikan dulu picklist yang tertunda lewat Download ulang / Pulih. Jalankan ulang langkah "
                       "hanya kalau masih ada pesanan tersisa di Siap Proses.", daftar=langkah)]
    if len(langkah) == 1:
        return [_butir(f"Langkah \"{langkah[0]}\" berhenti karena error.", None,
                       "jalankan ulang langkah ini (pesanan yang belum diproses tetap aman di Siap Proses). "
                       "Kalau berulang, hubungi tim IT.")]
    return [_butir(f"{len(langkah)} langkah berhenti karena error:", None,
                   "jalankan ulang langkah-langkah ini (pesanan yang belum diproses tetap aman di Siap Proses). "
                   "Kalau berulang, hubungi tim IT.", daftar=langkah)]


def _butir_jaringan(gangguan: list[dict]) -> list[str]:
    """Hanya gangguan yang TIDAK pulih sendiri yang perlu tindakan; yang pulih tidak dilaporkan. Gangguan sejenis
    (hasil + layanan sama) digabung jadi SATU butir dengan jumlah & rentang jam - satu insiden bisa mencatat
    puluhan baris (5 pekerja paralel masing-masing menyerah)."""
    kelompok: dict[tuple, list[dict]] = {}
    for g in gangguan:
        if g.get("hasil") in ("menyerah", "tidak-pasti"):
            kelompok.setdefault((g["hasil"], g.get("nama")), []).append(g)
    hasil = []
    for (jenis, nama), gs in kelompok.items():
        jam = sorted(_jam(g.get("waktu")) for g in gs)
        n, rentang = len(gs), (jam[0] if jam[0] == jam[-1] else f"{jam[0]} sampai {jam[-1]}")
        if jenis == "menyerah":
            lama = round(max(float(g.get("lama_s") or 0) for g in gs))
            judul = (f"Internet ke {nama} putus jam {jam[0]} dan tidak pulih (menunggu {lama} detik)." if n == 1 else
                     f"Internet ke {nama} putus dan tidak pulih {n} kali, jam {rentang} "
                     f"(paling lama menunggu {lama} detik).")
            tindakan = ("cek internet/wifi, lalu pastikan langkah saat itu tidak gagal (lihat butir lain); "
                        "jalankan ulang bila perlu.")
        else:
            judul = (f"Internet ke {nama} putus jam {jam[0]} saat mengirim data; hasilnya tidak pasti." if n == 1 else
                     f"Internet ke {nama} putus {n} kali saat mengirim data, jam {rentang}; hasilnya tidak pasti.")
            tindakan = ("cek di Jubelio apakah picklist/perubahan itu sudah terbentuk sebelum menjalankan ulang "
                        "(supaya tidak ganda).")
        hasil.append(_butir(judul, None, tindakan))
    return hasil[:MAKS_PER_JENIS]


def _butir_wajib_cek(wajib: dict | None) -> list[str]:
    """Butir dari pop up WAJIB CEK (pesanan yang belum diproses di Jubelio) bila levelnya bukan aman."""
    if not wajib:
        return []
    if wajib.get("level") == "aman":
        return []
    rincian = [f"{str(k.get('label') or '').capitalize()} ({k.get('tanggal')}): "
               f"{'?' if k.get('angka') is None else k.get('angka')} pesanan"
               for k in wajib.get("kartu", [])]
    return [_butir(f"WAJIB CEK: {wajib.get('pesan')}", rincian,
                   "buka Jubelio, periksa dan proses pesanan yang belum diproses.")]


def butir_gdrive(hasil: dict | None, sesi: str) -> list[str]:
    """Butir tindakan dari hasil unggah_gdrive.unggah_sesi(): gagal = zip TIDAK ada di Drive; peringatan =
    zip tersalin tapi belum tentu tersinkron (mis. Drive for Desktop mati). nonaktif/ok/sudah = tidak ada butir."""
    if not hasil:
        return []
    if hasil.get("status") == "gagal":
        return [_butir("Zip sesi TIDAK terunggah ke Google Drive.", f"Penyebab: {_pendek(hasil.get('pesan'), 100)}",
                       "pastikan Google Drive for Desktop terpasang, login, dan menyala, lalu minta tim IT "
                       f"mengunggah ulang sesi {sesi}.")]
    return [_butir(f"Google Drive: {_pendek(p, 100)}", None,
                   "buka Google Drive for Desktop, pastikan login & tidak ada error; zip tersinkron sendiri "
                   "setelah aplikasi menyala.")
            for p in hasil.get("peringatan") or []]


def susun_teks(butir: list[str], judul: str, sesi: str, waktu: datetime | None = None,
               dibuat: str | None = None, diperbarui: str | None = None) -> str:
    """`dibuat`: teks waktu pembuatan asli (dipertahankan saat laporan ditulis ulang); `diperbarui`: baris tambahan."""
    waktu = waktu or datetime.now()
    if butir:
        isi = [KALIMAT_MASALAH]
        for i, b in enumerate(butir, 1):
            baris = b.split("\n")
            isi.append(f"{i}. {baris[0]}")
            isi += baris[1:]
    else:
        isi = [KALIMAT_LANCAR]
    isi += ["", f"Proses: {judul}", f"Sesi: {sesi}", f"Dibuat: {dibuat or format(waktu, '%d-%m-%Y %H.%M')}"]
    if diperbarui:
        isi.append(f"Diperbarui: {diperbarui}")
    return "\n".join(isi) + "\n"


def baca_laporan(file: Path) -> dict:
    """Urai laporan-sesi-N.txt buatan susun_teks() -> {"butir": [teks...], "judul", "sesi", "dibuat", "diperbarui"}.
    Butir = baris bernomor + baris lanjutannya (yang berawalan spasi), persis bentuk masukan susun_teks()."""
    hasil: dict = {"butir": [], "judul": None, "sesi": None, "dibuat": None, "diperbarui": None}
    saat: list[str] | None = None
    for baris in file.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\d+\. (.*)$", baris)
        if m:
            saat = [m.group(1)]
            hasil["butir"].append(saat)
        elif baris[:1].isspace() and saat is not None:
            saat.append(baris)
        else:
            saat = None
            for kunci, awalan in (("judul", "Proses: "), ("sesi", "Sesi: "), ("dibuat", "Dibuat: "),
                                  ("diperbarui", "Diperbarui: ")):
                if baris.startswith(awalan):
                    hasil[kunci] = baris[len(awalan):]
    hasil["butir"] = ["\n".join(b) for b in hasil["butir"]]
    return hasil


def perbarui_butir_gdrive(sesi: str, hasil: dict | None = None, folder_label: Path | None = None,
                          waktu: datetime | None = None) -> dict | None:
    """Tulis ulang laporan sesi YANG SUDAH ADA setelah unggah (ulang) ke Drive: buang butir Drive lama
    (AWALAN_BUTIR_GDRIVE) lalu tambahkan butir dari `hasil` unggah_sesi() kalau masih bermasalah (gagal/peringatan).
    Butir lain TIDAK disentuh (hanya dinomori ulang); "Dibuat" asli dipertahankan, baris "Diperbarui" ditambahkan;
    tanpa butir tersisa jadi "Proses berjalan lancar.". Tidak menulis kalau isinya tidak berubah (idempoten).
    Mengembalikan {"berubah", "dihapus", "ditambah", "lancar", "file"}, atau None kalau laporannya belum ada/gagal
    dibaca/ditulis (tidak pernah melempar error)."""
    waktu = waktu or datetime.now()
    try:
        sesi = sesi.replace("\\", "/").strip("/")
        file = (folder_label or FOLDER_LABEL) / sesi / nama_file(sesi)
        if not file.is_file():
            return None
        isi = baca_laporan(file)
        lama = isi["butir"]
        sisa = [b for b in lama if not b.startswith(AWALAN_BUTIR_GDRIVE)]
        baru = sisa + butir_gdrive(hasil, sesi)
        ringkas = {"berubah": baru != lama, "dihapus": len(lama) - len(sisa), "ditambah": len(baru) - len(sisa),
                   "lancar": not baru, "file": file}
        if not ringkas["berubah"]:
            return ringkas
        teks = susun_teks(baru, isi["judul"] or "-", sesi, waktu, dibuat=isi["dibuat"],
                          diperbarui=f"{waktu:%d-%m-%Y %H.%M} (status Google Drive setelah unggah ulang)")
        tulis_atomik(file, teks)
        tulis_atomik(file.with_name(nama_file_wa(sesi)),
                     susun_wa(baru, isi["judul"] or "-", sesi, waktu, dibuat=isi["dibuat"]))
        metrik.catat("laporan", "perbarui_gdrive", None, sesi=sesi, dihapus=ringkas["dihapus"],
                     ditambah=ringkas["ditambah"], butir=len(baru), lancar=not baru)
        return ringkas
    except Exception:       # noqa: BLE001 - memperbarui laporan hanya pelengkap
        return None


def tulis_atomik(file: Path, teks: str) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    sementara = file.with_name(file.name + f".{os.getpid()}.tmp")
    sementara.write_text(teks, encoding="utf-8")
    os.replace(sementara, file)


def tulis(judul: str, awal: float, sesi: str | None = None, langkah_gagal: list[str] | None = None,
          wajib: dict | None = None, uji: bool = False, folder_label: Path | None = None,
          jaringan_gangguan: list[dict] | None = None, butir_tambahan: list[str] | None = None,
          cetak=print) -> Path | None:
    """Tulis laporan sesi. Mengembalikan path file, atau None kalau tidak ditulis (mode uji / sesi tidak
    diketahui / gagal menulis - tidak pernah melempar error)."""
    if uji:
        cetak("Laporan sesi tidak ditulis (mode uji).")
        return None
    sesi = sesi or os.environ.get("LABEL_SESI_DIR")
    if not sesi:
        cetak("Laporan sesi tidak ditulis (folder sesi tidak diketahui).")
        return None
    try:
        butir = kumpulkan(awal, langkah_gagal, wajib, jaringan_gangguan, judul) + list(butir_tambahan or [])
        sesi = sesi.replace("\\", "/").strip("/")
        file = (folder_label or FOLDER_LABEL) / sesi / nama_file(sesi)
        tulis_atomik(file, susun_teks(butir, judul, sesi))
        tulis_atomik(file.with_name(nama_file_wa(sesi)), susun_wa(butir, judul, sesi))
        metrik.catat("laporan", "tulis", None, judul=judul, sesi=sesi, butir=len(butir),
                     lancar=not butir, file=str(file))
    except Exception as e:      # noqa: BLE001 - laporan hanya pelengkap, jangan menggagalkan TIPE
        cetak(f"Laporan sesi gagal ditulis: {e}")
        return None
    cetak(f"Laporan sesi: {file}")
    cetak(f"Versi WhatsApp: {file.with_name(nama_file_wa(sesi))}")
    cetak(f"  {KALIMAT_MASALAH if butir else KALIMAT_LANCAR}"
          + (f" {len(butir)} hal (lihat file)." if butir else ""))
    return file


def langkah_gagal_dari_env() -> list[str]:
    return [x for x in os.environ.get(ENV_GAGAL, "").split("|") if x]


def uji_dari_env() -> bool:
    return os.environ.get(ENV_UJI) == "1"
