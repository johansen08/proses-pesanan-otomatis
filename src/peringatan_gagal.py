"""Catat picklist/proses yang TERHENTI atau GAGAL (mis. timeout unduh label PDF - lihat
main.cetak_bermasalah()) ke file lintas-proses, supaya tetap terlihat di rekap paling akhir
tiap TIPE proses-harian.bat lewat rekap_waktu.py - bukan hanya tercetak sekali di tengah log
lalu tenggelam begitu langkah berikutnya berjalan (insiden 2026-10-06: picklist urgent
bermasalah luput kebaca karena cuma scroll ke rekap paling bawah).

main.cetak_bermasalah() sendiri sudah mencetak blok peringatan ini LANGSUNG saat terjadi -
modul ini cuma menyimpan salinannya ke file (pola sama dengan peringatan_picklist.py/
peringatan_resi.py) supaya proses python lain (rekap_waktu.py, dipanggil .bat setelah semua
langkah satu TIPE selesai) bisa membacanya kembali lewat baca_sejak().

Picklist terhenti yang PDF labelnya SUDAH ADA di folder sesi ditutup otomatis (tutup_yang_sudah_ada_pdf(),
dipanggil tiap kali daftar/peringatan dibaca) supaya notifikasinya tidak menumpuk; yang tidak bisa dideteksi
ditutup manual lewat tombol "Sudah beres" di UI (tandai_selesai(..., sebab=SEBAB_MANUAL)).

Folder log diatur main.py lewat atur_folder(); tanpa itu (mis. di test) peringatan tidak
disimpan di mana pun (hanya diteruskan ke pemanggil lewat cetak_bermasalah()).
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import jurnal_peringatan

_file_peringatan: Path | None = None

SEBAB_PDF = "pdf-ada"          # ditutup otomatis: PDF label sudah ada di folder sesi
SEBAB_MANUAL = "sudah-beres"   # ditutup tim lewat tombol "Sudah beres" di UI

# Picklist 'dibuat' tanpa catatan selesai/gagal selama ini dianggap yatim. Satu picklist normal
# selesai dalam hitungan menit; batas ini dibuat longgar supaya proses yang masih berjalan
# (mis. menunggu resi lama) tidak salah dituding.
UMUR_YATIM_S = 60 * 60
ALASAN_YATIM = "proses berhenti mendadak sebelum picklist selesai (tidak ada catatan selesai/gagal)"


def atur_folder(folder_log: Path) -> None:
    global _file_peringatan
    _file_peringatan = folder_log / "picklist_bermasalah.jsonl"


def catat(pesan: str) -> None:
    jurnal_peringatan.catat_pesan(_file_peringatan, pesan)


def baca_sejak(epoch: float) -> list[str]:
    """Peringatan yang tercatat sejak `epoch` (dari file, lintas proses python)."""
    return jurnal_peringatan.baca_sejak(_file_peringatan, epoch)


def _pdf_utuh(file: Path) -> bool:
    """Berkepala %PDF dan berakhiran %%EOF (bukan file kosong / unduhan terpotong)."""
    try:
        with open(file, "rb") as f:
            if f.read(4) != b"%PDF":
                return False
            f.seek(max(0, file.stat().st_size - 1024))
            return b"%%EOF" in f.read()
    except OSError:
        return False


def _pdf_label(d: dict) -> Path | None:
    """PDF label picklist `d` di folder sesi mana pun pada tanggalnya (termasuk N-PEMULIHAN dan subfolder).
    PDF resi SUSULAN tidak dihitung: isinya hanya sebagian pesanan."""
    tanggal = str(d.get("sesi") or "").split("/")[0]
    if not _file_peringatan or not tanggal or not d.get("picklist"):
        return None
    folder = _file_peringatan.parent.parent / "label-pengiriman" / tanggal
    for file in folder.rglob(f"{d['picklist']}_*.pdf"):
        if "SUSULAN" not in str(file.relative_to(folder)).upper() and _pdf_utuh(file):
            return file
    return None


def tutup_yang_sudah_ada_pdf(sekarang: float | None = None) -> None:
    """Catat 'selesai' (sebab PDF) untuk tiap picklist terhenti yang PDF labelnya sudah ada."""
    for d in _terhenti_tercatat(sekarang):
        if _pdf_label(d):
            tandai_selesai(d["picklist"], sebab=SEBAB_PDF, gagal_epoch=d.get("epoch", 0))


def ditutup_karena_pdf(epoch: float) -> list[str]:
    """No picklist yang gagal sejak `epoch` lalu ditutup otomatis karena PDF-nya ada - baris Excel-nya
    belum tentu diperbarui, jadi tetap disebut di laporan sesi."""
    tutup_yang_sudah_ada_pdf()
    return sorted({d["picklist"] for d in jurnal_peringatan.baca_baris(_file_terhenti())
                   if d.get("sebab") == SEBAB_PDF and d.get("gagal_epoch", 0) >= epoch})


def baca_belum_pulih(epoch: float) -> list[str]:
    """Seperti baca_sejak(), tapi peringatan picklist ("PICK-xxx: ...") yang kemudian sudah
    berhasil dilanjutkan (ada catatan 'selesai' lebih baru, mis. dari coba_ulang.py) dibuang -
    supaya rekap akhir tidak memperingatkan yang sudah beres."""
    tutup_yang_sudah_ada_pdf()
    selesai = _waktu_selesai()
    return [f"[{d.get('waktu', '')}] {d.get('pesan', '')}"
            for d in jurnal_peringatan.baca_baris(_file_peringatan)
            if d.get("epoch", 0) >= epoch and not _sudah_pulih(d, selesai)]


def semua_pulih(awal: float, akhir: float) -> bool:
    """True kalau ada kegagalan tercatat di rentang [awal, akhir] (satu langkah menu) dan SEMUANYA
    picklist yang kemudian berhasil dilanjutkan. False kalau tidak ada kegagalan sama sekali
    (langkah gagal karena sebab lain) atau masih ada yang belum beres. Hanya baris kegagalan
    ("...: GAGAL/TERHENTI ...", dari main.cetak_bermasalah()) yang dihitung: peringatan lain di jurnal
    yang sama (mis. daftar pesanan mungkin kurang, Excel sedang dibuka) tidak membuat langkah gagal."""
    tutup_yang_sudah_ada_pdf()
    selesai = _waktu_selesai()
    di_rentang = [d for d in jurnal_peringatan.baca_baris(_file_peringatan)
                  if awal <= d.get("epoch", 0) <= akhir
                  and d.get("pesan", "").partition(": ")[2].startswith(("GAGAL", "TERHENTI"))]
    return bool(di_rentang) and all(_sudah_pulih(d, selesai) for d in di_rentang)


def _waktu_selesai() -> dict[str, float]:
    """No picklist -> waktu catatan 'selesai' terakhirnya (ditutup karena PDF ada = tak terhingga: pesan
    gagal yang ditulis sesaat SESUDAH penutupan tetap dianggap beres)."""
    selesai: dict[str, float] = {}
    for d in jurnal_peringatan.baca_baris(_file_terhenti()):
        if d.get("op") == "selesai" and d.get("picklist"):
            waktu = float("inf") if d.get("sebab") == SEBAB_PDF else d.get("epoch", 0)
            selesai[d["picklist"]] = max(selesai.get(d["picklist"], 0), waktu)
    return selesai


def _sudah_pulih(d: dict, selesai: dict[str, float]) -> bool:
    no = d.get("pesan", "").split(":", 1)[0]
    return no.startswith("PICK-") and selesai.get(no, 0) > d.get("epoch", 0)


def _file_terhenti() -> Path | None:
    return _file_peringatan.with_name("picklist_terhenti.jsonl") if _file_peringatan else None


def _tulis_terhenti(op: str, picklist_no: str, nama: str, folder_label: Path, alasan: str,
                    tag: str | None, subfolder: str | None,
                    diminta: int | None = None, dipakai: int | None = None) -> None:
    """Satu baris jurnal picklist_terhenti.jsonl untuk op "tambah" (gagal) / "dibuat" (yatim).
    `diminta`/`dipakai`: jumlah pesanan yang diajukan vs yang benar-benar masuk picklist (hanya ditulis
    bila diisi) - menelusuri picklist yang menyusut (insiden PICK-000216945)."""
    sekarang = datetime.now()
    baris = {
        "op": op, "epoch": sekarang.timestamp(), "waktu": sekarang.strftime("%d-%m-%Y %H:%M"),
        "picklist": picklist_no, "nama": nama, "tag": tag, "subfolder": subfolder,
        "sesi": f"{folder_label.parent.name}/{folder_label.name}", "alasan": alasan}
    if diminta is not None:
        baris["diminta"], baris["dipakai"] = diminta, dipakai
    jurnal_peringatan.tambah_baris(_file_terhenti(), baris)


def catat_terhenti(picklist_no: str, nama: str, folder_label: Path, alasan: str,
                   tag: str | None = None, subfolder: str | None = None) -> None:
    """Simpan picklist yang TERHENTI (langkah 3-6 gagal, mis. timeout unduh label PDF) secara
    terstruktur - cukup untuk menjalankan `main.py --lanjut` lagi dari UI (tombol "Download
    ulang") tanpa menyalin perintah dari Catatan. Log append-only (aman lintas thread/proses);
    keadaan akhir dilipat di daftar_terhenti()."""
    _tulis_terhenti("tambah", picklist_no, nama, folder_label, alasan, tag, subfolder)


def catat_dibuat(picklist_no: str, nama: str, folder_label: Path,
                 tag: str | None = None, subfolder: str | None = None,
                 diminta: int | None = None, dipakai: int | None = None) -> None:
    """Jurnal tulis-dulu: panggil SEGERA setelah picklist berhasil dibuat di Jubelio (aksi yang
    tidak bisa diulang). Kalau proses mati mendadak (PC mati/sleep, konsol ditutup, dimatikan)
    sebelum langkah 3-6 selesai, tidak ada kode yang sempat mencatat apa pun - catatan ini yang
    membuat picklist yatim tetap terlihat di daftar_terhenti() setelah UMUR_YATIM_S. Dihapus
    oleh tandai_selesai() (sukses) atau diganti catat_terhenti() (gagal biasa)."""
    _tulis_terhenti("dibuat", picklist_no, nama, folder_label, ALASAN_YATIM, tag, subfolder,
                    diminta, dipakai)


def tandai_selesai(picklist_no: str, sebab: str | None = None, gagal_epoch: float | None = None) -> None:
    """Picklist sudah berhasil sampai akhir (atau berhasil dilanjutkan) -> keluar dari daftar.
    `sebab`: hanya untuk penutupan di luar proses (SEBAB_PDF / SEBAB_MANUAL), supaya bisa ditelusuri."""
    baris = {"op": "selesai", "epoch": datetime.now().timestamp(), "picklist": picklist_no}
    if sebab:
        baris["sebab"] = sebab
    if gagal_epoch is not None:
        baris["gagal_epoch"] = gagal_epoch
    jurnal_peringatan.tambah_baris(_file_terhenti(), baris)


def daftar_terhenti(sekarang: float | None = None) -> list[dict]:
    """Picklist yang masih terhenti dan PDF labelnya belum ada (lihat _terhenti_tercatat())."""
    tutup_yang_sudah_ada_pdf(sekarang)
    return _terhenti_tercatat(sekarang)


def _terhenti_tercatat(sekarang: float | None = None) -> list[dict]:
    """Picklist yang masih terhenti (belum ada catatan 'selesai' setelah catatan terakhirnya),
    terbaru di atas. Tiap item: picklist, nama, tag, subfolder, sesi, alasan, waktu. Termasuk
    picklist YATIM: tercatat 'dibuat' tapi tidak pernah selesai/gagal dan sudah lebih tua dari
    UMUR_YATIM_S (prosesnya diduga mati mendadak); yang lebih muda dianggap masih berjalan."""
    sekarang = datetime.now().timestamp() if sekarang is None else sekarang
    aktif: dict[str, dict] = {}
    dibuat: dict[str, dict] = {}
    for d in jurnal_peringatan.baca_baris(_file_terhenti()):
        no = d.get("picklist")
        if d.get("op") == "tambah" and no:
            aktif[no] = d
            dibuat.pop(no, None)
        elif d.get("op") == "dibuat" and no:
            dibuat[no] = d
        elif d.get("op") == "selesai":
            aktif.pop(no, None)
            dibuat.pop(no, None)
    for no, d in dibuat.items():
        if sekarang - d.get("epoch", 0) >= UMUR_YATIM_S:
            aktif[no] = d
    return sorted(aktif.values(), key=lambda d: d.get("epoch", 0), reverse=True)


def pesan_yatim(sekarang: float | None = None) -> list[str]:
    """Peringatan siap cetak untuk picklist yatim saja (lihat daftar_terhenti())."""
    return [f"{d['picklist']} ({d.get('nama')}, sesi {d.get('sesi')}) dibuat {d.get('waktu')} "
            f"tapi tidak pernah selesai - proses sebelumnya diduga mati mendadak. "
            f"Lanjutkan dari UI (tombol Terputus/Download ulang) atau main.py --lanjut."
            for d in daftar_terhenti(sekarang) if d.get("op") == "dibuat"]


def cetak(peringatan: list[str],
          judul: str = "PERHATIAN: PICKLIST TERHENTI/GAGAL (LANGKAH SEBELUMNYA)") -> None:
    """Cetak blok peringatan yang mencolok (dipanggil rekap_waktu.py di akhir tiap TIPE)."""
    jurnal_peringatan.cetak(peringatan, judul)
