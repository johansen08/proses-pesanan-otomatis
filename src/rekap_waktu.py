"""Cetak rekap durasi tiap langkah satu TIPE proses-harian.bat/proses-harian-uji.bat.

Dipanggil dari .bat setelah semua langkah satu TIPE selesai, dengan timestamp
(epoch, dari time.time()) yang sudah dicatat .bat sebelum & sesudah tiap langkah
lewat subrutin :catat_waktu - skrip ini cuma menghitung selisih & mencetak tabelnya,
tidak mengukur waktu sendiri (supaya .bat tetap satu sumber kebenaran urutan langkah).

Pemakaian:
    python src/rekap_waktu.py "TIPE 1" "URGENT LAZADA:<mulai>:<selesai>" "...:<mulai>:<selesai>"
"""
import os
import subprocess
import sys
import time
from pathlib import Path

import jaringan
import laporan_sesi
import metrik
import unggah_gdrive
import peringatan_gagal
import peringatan_picklist
import peringatan_resi
import peringatan_sisa
import wajib_cek


def format_durasi(detik):
    detik = int(round(detik))
    menit, sisa_detik = divmod(detik, 60)
    if menit:
        return f"{menit} menit {sisa_detik} detik"
    return f"{sisa_detik} detik"


BATAS_CEK_ULANG_S = 240


def _cek_ulang_tanpa_resi(judul: str) -> None:
    """Cek ulang (READ-ONLY, tanpa --jalankan) pesanan yang tercatat 'belum dapat resi' selama TIPE ini: sebagian sudah
    beres sendiri sampai akhir TIPE (resi keluar / batal). Hasilnya (logs/resi_dicek.json) dipakai laporan sesi supaya
    hanya yang benar-benar masih bermasalah yang dilaporkan. Tidak pernah melempar error / menggagalkan rekap."""
    try:
        if laporan_sesi.uji_dari_env() or os.environ.get("PENJAGA_LAPORAN"):
            return      # mode uji / dijalankan di bawah penjaga tes (jangan sampai membuka proses Jubelio sungguhan)
        awal = _awal_dari_argumen()
        if awal is None:
            return
        peringatan_resi.atur_folder(Path(__file__).resolve().parent.parent / "logs")
        # semua pesanan tanpa resi sejak kemarin (bukan hanya TIPE ini): resi yang keluar belakangan tetap terambil
        if not peringatan_resi.baca_sejak(awal) and not peringatan_resi.baca_target(1):
            return
        # DITUNDA (2026-12-16): unduh label susulan & pembaruan Excel masih manual oleh tim (pesanan yang sudah
        # diunduh/dicetak manual dari Jubelio tidak tercatat di sini -> bisa dobel). Aktifkan lagi dengan
        # RESI_SUSULAN_OTOMATIS=1; bawaan hanya MEMBACA Jubelio (cek ulang status untuk laporan sesi).
        otomatis = os.environ.get("RESI_SUSULAN_OTOMATIS", "0") == "1"
        print("Resi susulan otomatis: cek pesanan yang belum dapat resi" +
              (" lalu unduh labelnya yang sudah keluar..." if otomatis else " (hanya membaca Jubelio)..."))
        perintah = [sys.executable, str(Path(__file__).resolve().parent / "main.py"), "--resi-susulan", "--hari", "1"]
        if otomatis:
            perintah.append("--jalankan")
        subprocess.run(perintah, timeout=BATAS_CEK_ULANG_S, check=False)
    except Exception as e:      # noqa: BLE001
        print(f"Cek ulang pesanan tanpa resi dilewati: {e}")


def _tulis_ringkasan_harian() -> None:
    """Tulis ulang label-pengiriman/<hari ini>/ringkasan-harian-<hari ini>.txt (tahap akhir; tidak pernah menggagalkan TIPE)."""
    try:
        if laporan_sesi.uji_dari_env() or os.environ.get("PENJAGA_LAPORAN"):
            return
        import ringkasan_harian
        file = ringkasan_harian.tulis(time.strftime("%Y-%m-%d"), Path(__file__).resolve().parent.parent / "logs")
        print(f"Ringkasan harian: {file}")
    except Exception as e:      # noqa: BLE001
        print(f"Ringkasan harian gagal ditulis: {e}")


def main():
    judul = sys.argv[1]
    _cek_ulang_tanpa_resi(judul)
    try:
        _cetak_rekap(judul)
    finally:
        # pop up "WAJIB CEK" PALING AKHIR (sesudah semua rekap & peringatan tercetak) - tetap
        # muncul walau pencetakan rekap/peringatan di atas error
        wajib_cek.jalankan(judul)
    _tulis_laporan(judul)
    _tulis_ringkasan_harian()


def _awal_dari_argumen() -> float | None:
    """Waktu mulai TIPE (epoch) = mulai paling awal di argumen "NAMA:mulai:selesai"."""
    awal = None
    for arg in sys.argv[2:]:
        mulai = float(arg.rsplit(":", 2)[1])
        awal = mulai if awal is None else min(awal, mulai)
    return awal


def _tulis_laporan(judul: str) -> None:
    """Laporan sesi (laporan_sesi.py) SEKALI per TIPE, sesudah pop up WAJIB CEK (hasilnya ikut dibaca).
    Tidak pernah melempar error: laporan hanya pelengkap."""
    try:
        awal = _awal_dari_argumen()
        if awal is None:
            return
        folder_log = Path(__file__).resolve().parent.parent / "logs"
        peringatan_picklist.atur_folder(folder_log)
        peringatan_resi.atur_folder(folder_log)
        peringatan_gagal.atur_folder(folder_log)
        peringatan_sisa.atur_folder(folder_log)
        wajib = wajib_cek.baca()
        if wajib and (wajib.get("judul") != judul or wajib.get("epoch", 0) < awal):
            wajib = None        # hasil lama / proses lain
        gagal, uji = laporan_sesi.langkah_gagal_dari_env(), laporan_sesi.uji_dari_env()
        if not uji:
            metrik.catat("tipe", judul, max(0.0, time.time() - awal), ok=not gagal, mulai=awal,
                         langkah=len(sys.argv) - 2, langkah_gagal=gagal)
        file = laporan_sesi.tulis(judul, awal, langkah_gagal=gagal, wajib=wajib, uji=uji)
        if file is not None:
            _unggah_gdrive(judul, awal, gagal, wajib)
    except Exception as e:      # noqa: BLE001
        print(f"Laporan sesi gagal dibuat: {e}")


def _cetak_rekap(judul: str) -> None:
    entri = []
    total = 0.0
    awal = None
    for arg in sys.argv[2:]:
        nama, mulai, selesai = arg.rsplit(":", 2)
        durasi = max(0.0, float(selesai) - float(mulai))
        awal = float(mulai) if awal is None else min(awal, float(mulai))
        entri.append((nama, durasi))
        total += durasi

    lebar_nama = max((len(nama) for nama, _ in entri), default=0)

    print()
    print("=" * 60)
    print(f"  REKAP WAKTU PROSES - {judul}")
    print("=" * 60)
    for nama, durasi in entri:
        print(f"  {nama.ljust(lebar_nama)} : {format_durasi(durasi)}")
    print("-" * 60)
    print(f"  {'TOTAL'.ljust(lebar_nama)} : {format_durasi(total)}")
    print("=" * 60)

    # peringatan picklist terlompat/batal, pesanan tanpa resi, & picklist terhenti/gagal
    # selama TIPE ini (dicatat main.py di logs/) - picklist bermasalah sudah tercetak
    # langsung saat terjadi (main.cetak_bermasalah()), tapi dicetak ULANG di sini supaya
    # tidak luput kalau itu bukan langkah terakhir TIPE ini (insiden 2026-10-06).
    if awal is not None:
        folder_log = Path(__file__).resolve().parent.parent / "logs"
        peringatan_picklist.atur_folder(folder_log)
        peringatan_picklist.cetak(peringatan_picklist.baca_sejak(awal))
        peringatan_resi.atur_folder(folder_log)
        peringatan_resi.cetak(peringatan_resi.baca_sejak(awal))
        peringatan_gagal.atur_folder(folder_log)
        peringatan_gagal.cetak(peringatan_gagal.baca_belum_pulih(awal))
        peringatan_sisa.atur_folder(folder_log)
        peringatan_sisa.cetak(peringatan_sisa.baca_sejak(awal))


def _unggah_gdrive(judul: str, awal: float, gagal: list[str], wajib: dict | None) -> None:
    """Zip sesi + salin ke folder Google Drive (unggah_gdrive.py), SESUDAH laporan sesi supaya laporan ikut
    ter-zip. Kalau gagal / ada peringatan, laporan ditulis ULANG dengan butir tambahan (zip yang sudah tersalin
    tidak diubah; kalau gagal memang tidak ada zip di Drive)."""
    sesi = os.environ.get("LABEL_SESI_DIR")
    hasil = unggah_gdrive.unggah_sesi(sesi)
    print(f"Google Drive: [{hasil['status'].upper()}] {hasil['pesan']}")
    if hasil.get("laporan"):
        print(f"Google Drive laporan: [{hasil['laporan']['status'].upper()}] {hasil['laporan']['pesan']}")
    for p in hasil["peringatan"]:
        print(f"  PERINGATAN: {p}")
    tambahan = laporan_sesi.butir_gdrive(hasil, sesi)
    if tambahan:
        laporan_sesi.tulis(judul, awal, langkah_gagal=gagal, wajib=wajib, butir_tambahan=tambahan,
                           cetak=lambda *a: None)
        # laporan berubah (butir Drive) -> perbarui juga salinan polos di Drive supaya yang terbaca di sana lengkap
        ulang = unggah_gdrive.salin_laporan(sesi)
        print(f"Google Drive laporan (diperbarui): [{ulang['status'].upper()}] {ulang['pesan']}")


if __name__ == "__main__":
    # hanya saat dijalankan sebagai program (tes memanggil main() langsung & tidak boleh menulis ke logs/ asli)
    _folder_log = Path(__file__).resolve().parent.parent / "logs"
    jaringan.atur_folder(_folder_log)
    metrik.atur_folder(_folder_log)
    main()
