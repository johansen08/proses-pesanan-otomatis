"""Laporan ringkas satu sesi: `label-pengiriman/<tanggal>/<N>/laporan-sesi-<N>.txt`, ditulis SEKALI di
akhir tiap TIPE (dipanggil `rekap_waktu.py`, jadi sama untuk menu konsol & job UI).

Isi file:
  - proses lancar     -> satu baris: `PERLU TINDAKAN: Proses berjalan lancar.`
  - ada masalah       -> `PERLU TINDAKAN:` lalu daftar bernomor, tiap butir = apa yang terjadi + apa yang
                         harus dilakukan (langkah error, picklist terhenti/terlompat, pesanan tanpa resi,
                         pesanan tak tersentuh, hasil WAJIB CEK, koneksi putus yang tidak pulih).
Baris pertama SELALU `PERLU TINDAKAN:` (mudah dibaca orang maupun program). Metadata sesi ada di bawah.

Sumber = jurnal peringatan yang SUDAH ada (`logs/*.jsonl`) sejak TIPE mulai, jadi laporan tidak
mengukur apa pun sendiri. Mode uji tidak menulis file. Kegagalan menulis laporan tidak boleh menggagalkan TIPE.
"""
from __future__ import annotations

import os
import re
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
MAKS_PER_JENIS = 15                     # sisanya diringkas "dan N lainnya" (lengkap ada di logs/)


def nama_file(sesi: str) -> str:
    """`2026-12-03/1` -> `laporan-sesi-1.txt`; `2026-12-03/3-PEMULIHAN` -> `laporan-sesi-3-PEMULIHAN.txt`."""
    return f"laporan-sesi-{Path(sesi.replace(chr(92), '/')).name}.txt"


def _potong(daftar: list[str]) -> list[str]:
    if len(daftar) <= MAKS_PER_JENIS:
        return daftar
    return daftar[:MAKS_PER_JENIS] + [f"... dan {len(daftar) - MAKS_PER_JENIS} lainnya (lengkapnya di folder logs/)."]


def _butir(masalah: str, tindakan: str) -> str:
    return f"{masalah}\n   Yang perlu dilakukan: {tindakan}"


def kumpulkan(awal: float, langkah_gagal: list[str] | None = None, wajib: dict | None = None,
              jaringan_gangguan: list[dict] | None = None) -> list[str]:
    """Daftar butir tindakan (teks, belum bernomor) untuk TIPE yang mulai pada `awal` (epoch). Kosong =
    proses lancar. `wajib` = hasil WAJIB CEK terbaru (dict dari wajib_cek.susun()) atau None."""
    butir: list[str] = []

    for nama in langkah_gagal or []:
        butir.append(_butir(
            f"Langkah \"{nama}\" berhenti dengan error.",
            "buka log di layar/konsol untuk sebabnya, perbaiki, lalu jalankan ulang langkah itu "
            "(pesanan yang belum diproses akan tetap di Siap Proses)."))

    for pesan in _potong(peringatan_gagal.baca_belum_pulih(awal)):
        butir.append(_butir(f"Picklist terhenti/gagal: {pesan}",
                            "lanjutkan lewat UI (tombol Terputus / Download ulang, atau tab Pulih); "
                            "kalau tetap gagal, cek picklist itu di Jubelio."))

    for pesan in _potong(peringatan_picklist.baca_sejak(awal)):
        butir.append(_butir(f"Nomor picklist terlompat/batal: {pesan}",
                            "cek di Jubelio apakah picklist itu memang dibatalkan; catat sebagai "
                            "PICKLIST CANCEL kalau benar, atau pulihkan kalau pesanannya masih ada."))

    for pesan in _potong(peringatan_resi.baca_sejak(awal)):
        butir.append(_butir(f"Pesanan belum dapat resi: {pesan}",
                            "informasikan nomor pesanan ke tim admin/CS (kemungkinan request cancel); "
                            "kalau resi sudah keluar jalankan resi susulan "
                            "(bat\\jalankan.bat --resi-susulan --jalankan)."))

    for pesan in _potong(peringatan_sisa.baca_sejak(awal)):
        butir.append(_butir(f"Pesanan tidak tersentuh proses mana pun: {pesan}",
                            "periksa di Jubelio dan proses manual (kurir/channel di luar alur otomatis)."))

    butir += _butir_jaringan(jaringan_gangguan if jaringan_gangguan is not None
                             else jaringan.baca_sejak(awal))
    butir += _butir_wajib_cek(wajib)
    return butir


def _butir_jaringan(gangguan: list[dict]) -> list[str]:
    """Hanya gangguan yang TIDAK pulih sendiri yang perlu tindakan; yang pulih tidak dilaporkan."""
    hasil = []
    for g in gangguan:
        if g.get("hasil") == "menyerah":
            hasil.append(_butir(
                f"Koneksi ke {g.get('nama')} putus dan tidak pulih dalam {g.get('lama_s')} detik "
                f"({g.get('waktu')}).",
                "periksa internet/wifi, lalu cek apakah langkah yang berjalan saat itu gagal "
                "(lihat butir lain) dan jalankan ulang bila perlu."))
        elif g.get("hasil") == "tidak-pasti":
            hasil.append(_butir(
                f"Koneksi ke {g.get('nama')} putus tepat saat mengirim data ({g.get('waktu')}); hasilnya "
                "tidak pasti dan tidak diulang otomatis.",
                "cek di Jubelio apakah picklist/perubahan itu sudah terbentuk sebelum menjalankan ulang "
                "(agar tidak ganda)."))
    return _potong(hasil)


def _butir_wajib_cek(wajib: dict | None) -> list[str]:
    """Butir dari pop up WAJIB CEK (pesanan yang belum diproses di Jubelio) bila levelnya bukan aman."""
    if not wajib:
        return []
    if wajib.get("level") == "aman":
        return []
    angka = [f"{k.get('label')} ({k.get('tanggal')}): {'?' if k.get('angka') is None else k.get('angka')}"
             for k in wajib.get("kartu", [])]
    rincian = "; ".join(angka)
    teks = f"WAJIB CEK: {wajib.get('pesan')}" + (f" [{rincian}]" if rincian else "")
    return [_butir(teks, "buka Jubelio, periksa dan proses pesanan yang belum diproses "
                         "(detail lengkap ada di pop up WAJIB CEK).")]


def butir_gdrive(hasil: dict | None, sesi: str) -> list[str]:
    """Butir tindakan dari hasil unggah_gdrive.unggah_sesi(): gagal = zip TIDAK ada di Drive; peringatan =
    zip tersalin tapi belum tentu tersinkron (mis. Drive for Desktop mati). nonaktif/ok/sudah = tidak ada butir."""
    if not hasil:
        return []
    if hasil.get("status") == "gagal":
        return [_butir(f"Zip sesi TIDAK terunggah ke Google Drive: {hasil.get('pesan')}",
                       "perbaiki penyebabnya (pastikan Drive for Desktop terpasang, login, dan berjalan), "
                       f"lalu jalankan: .venv\\Scripts\\python src\\unggah_gdrive.py --sesi {sesi}")]
    return [_butir(f"Google Drive: {p}", "buka Drive for Desktop, pastikan login & tidak ada pesan error; "
                   "zip akan tersinkron sendiri setelah aplikasi berjalan.")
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
        butir = kumpulkan(awal, langkah_gagal, wajib, jaringan_gangguan) + list(butir_tambahan or [])
        sesi = sesi.replace("\\", "/").strip("/")
        file = (folder_label or FOLDER_LABEL) / sesi / nama_file(sesi)
        tulis_atomik(file, susun_teks(butir, judul, sesi))
        metrik.catat("laporan", "tulis", None, judul=judul, sesi=sesi, butir=len(butir),
                     lancar=not butir, file=str(file))
    except Exception as e:      # noqa: BLE001 - laporan hanya pelengkap, jangan menggagalkan TIPE
        cetak(f"Laporan sesi gagal ditulis: {e}")
        return None
    cetak(f"Laporan sesi: {file}")
    cetak(f"  {KALIMAT_MASALAH if butir else KALIMAT_LANCAR}"
          + (f" {len(butir)} hal (lihat file)." if butir else ""))
    return file


def langkah_gagal_dari_env() -> list[str]:
    return [x for x in os.environ.get(ENV_GAGAL, "").split("|") if x]


def uji_dari_env() -> bool:
    return os.environ.get(ENV_UJI) == "1"
