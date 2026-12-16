"""Catat tiap picklist ke PICKLIST.xlsx PER SESI - file kecil di folder sesi label
(`label-pengiriman/YYYY-MM-DD/N/PICKLIST.xlsx`) yang dibuat dari template
`data/template/picklist-form-kosong.xlsx` (sheet "HARI IN - FORM KOSONG" milik tim, lengkap dengan
rumus & format). Tim memverifikasinya lalu meng-copy-paste baris-barisnya MANUAL ke file
master "PICK LIST - EXCEL ... MASTER" - program TIDAK PERNAH membuka/menulis file master
(dulu salinan ~51 ribu baris: buka ~48 detik + simpan ~67 detik per proses, lihat riwayat
insiden 2026-10-06). Template dibuat ulang lewat src/buat_template_picklist.py.

SATU nomor picklist = SATU baris (update, BUKAN append): catat() selalu mencari baris nomor itu dulu; kalau
sudah ada diperbarui (lihat _perbarui_baris()), baru ditambahkan hanya kalau belum ada. Jadi picklist yang gagal
lalu diulang (`--lanjut`, coba_ulang, pemulihan) tidak pernah melahirkan baris kedua.

Warna saat picklist diulang: gagal lagi = baris kuning penuh; berhasil tapi masih ada pesanan tanpa resi (request
cancel) dan barisnya sebelumnya kuning penuh = TETAP kuning penuh; berhasil dan sesuai = warna dihapus.

Kolom P (SCAN) diisi terpisah oleh isi_scan() setelah upload IRESIS (total resi per picklist).

Kolom yang diisi (nilainya saja, rumus bawaan template dibiarkan): F=operator (operator aktif,
lihat operator_aktif.py / data/operator.json), G=tanggal, H=jam (desimal gaya "HH.MM", mis. 18.53 = jam 18:53, BUKAN pecahan jam
sungguhan), L=nomor picklist (angka saja), M=Total Pesanan, N=Resi Keluar, T=label alur
(sama seperti kolom "SKU" di riwayat_picklist.xlsx), U=daftar no pesanan yang belum dapat
resi, diawali "NON WAJIB KELUAR | " untuk langkah non wajib keluar (atur_catatan_proses(), lihat
docs/jadwal-proses.md). Kolom rumus B/E/O/Q/W di tiap baris baru disalin dari baris rumus template (rumus
relatif, jadi tetap benar kalau ditempel ke baris lain di master).

Pewarnaan kuning: sel O (MINUS = Total Pesanan - Resi Keluar) kalau hasilnya > 0, dan seluruh
baris B:U untuk picklist GAGAL/TERHENTI serta "PICKLIST CANCEL".

"PICKLIST CANCEL" = nomor yang terlompat SELAMA proses python ini berjalan (lihat
peringatan_picklist.ambil_nomor_hilang() - nomor yang sudah terlompat SEBELUM proses mulai
tidak ditulis, hanya diperingatkan di layar: bisa jadi dibuat orang lain di PC lain).

Penulisan: file sesi kecil (puluhan baris), jadi tiap catat() langsung menambah baris & menyimpan
ATOMIK (tulis ke file sementara lalu os.replace, supaya file lama utuh kalau terputus) - tanpa
antrean. Workbook disimpan di memori per proses; kalau penyimpanan gagal (PICKLIST.xlsx sedang
dibuka di Excel) isinya tetap ada di memori dan ikut tersimpan pada catat() berikutnya atau
selesai() di akhir proses; kalau tetap gagal, dicatat lewat peringatan_gagal.
"""
from __future__ import annotations

import copy
import logging
import os
import re
import threading
import time
from datetime import date, datetime
from pathlib import Path

import metrik
import nama_sesi
import operator_aktif
import peringatan_gagal

log = logging.getLogger("sku-spesial")

TEMPLATE = Path(__file__).resolve().parent.parent / "data" / "template" / "picklist-form-kosong.xlsx"
NAMA_FILE = "PICKLIST.xlsx"
NAMA_SEMENTARA = "PICKLIST.xlsx.menulis"         # lihat _simpan()
BARIS_DATA_AWAL = 6            # baris rumus contoh di template; data mulai di sini
KOLOM_F_OPR, KOLOM_G_TGL, KOLOM_H_JAM = 6, 7, 8
KOLOM_L_PICKLIST, KOLOM_M_LOLOS, KOLOM_N_PRINT, KOLOM_O_MINUS = 12, 13, 14, 15
KOLOM_P_SCAN = 16
KOLOM_T_JENIS, KOLOM_U_CATATAN = 20, 21
KOLOM_TERAKHIR = 27            # AA - kolom terjauh yang berformat di template
KOLOM_FILL_AWAL, KOLOM_FILL_AKHIR = 2, 21      # B..U - lihat baris kuning "PICKLIST CANCEL"
WARNA_KUNING = "FFFFFF00"
TEKS_TERLOMPAT = "PICKLIST CANCEL"
MAKS_COBA_GANTI_FILE = 3       # os.replace gagal (PermissionError) kalau file sedang dibuka
JEDA_COBA_GANTI_FILE_S = 0.5


_catatan_proses = ""     # awalan kolom U untuk semua picklist proses ini (mis. NON WAJIB KELUAR)


def atur_catatan_proses(teks: str) -> None:
    """Awalan kolom U (U=catatan) tiap picklist yang ditulis proses ini; "" = tanpa awalan.
    Digabung dengan daftar pesanan tanpa resi: `NON WAJIB KELUAR | 123, 456`."""
    global _catatan_proses
    _catatan_proses = teks or ""


class _Buku:
    """Workbook satu sesi yang sedang dikerjakan proses ini."""

    def __init__(self, file: Path, wb, ws):
        self.file, self.wb, self.ws = file, wb, ws
        self.baris_berikut = BARIS_DATA_AWAL
        while ws.cell(self.baris_berikut, KOLOM_L_PICKLIST).value is not None:
            self.baris_berikut += 1
        # rumus & gaya baris contoh - disalin ke tiap baris baru
        self.rumus = {c: ws.cell(BARIS_DATA_AWAL, c).value for c in range(1, KOLOM_TERAKHIR + 1)
                      if str(ws.cell(BARIS_DATA_AWAL, c).value or "").startswith("=")}
        self.gaya = [copy.copy(ws.cell(BARIS_DATA_AWAL, c)._style)
                     for c in range(1, KOLOM_TERAKHIR + 1)]
        self.isian = _isian_template(ws)     # warna asli per kolom, bebas dari kuning baris 6
        self.tinggi = ws.row_dimensions[BARIS_DATA_AWAL].height
        self.kotor = False            # ada perubahan yang belum tersimpan
        self.dicatat = 0              # picklist yang ditambahkan proses ini


def _isian_template(ws) -> list:
    """Fill asli kolom 1..KOLOM_TERAKHIR baris contoh, diambil dari TEMPLATE: baris 6 file sesi
    bisa sudah kuning (picklist pertama TERHENTI/CANCEL) dan tidak boleh ikut tersalin. Tanpa
    template, dipakai baris 6 `ws` apa adanya."""
    if TEMPLATE.exists():
        from openpyxl import load_workbook

        ws = load_workbook(TEMPLATE).worksheets[0]
    return [copy.copy(ws.cell(BARIS_DATA_AWAL, c).fill) for c in range(1, KOLOM_TERAKHIR + 1)]


_buku: dict[Path, _Buku] = {}
_lock = threading.Lock()
_sudah_peringatan_template = False
_simpan_pernah_gagal = False


def _buka(folder_sesi: Path) -> _Buku | None:
    global _sudah_peringatan_template
    file = folder_sesi / NAMA_FILE
    if file in _buku:
        return _buku[file]
    from openpyxl import load_workbook

    wb = None
    if file.exists():
        try:
            wb = load_workbook(file)
        except Exception as e:     # noqa: BLE001 - file rusak jangan menggagalkan proses utama
            rusak = file.with_name(f"PICKLIST_rusak_{datetime.now():%H%M%S}.xlsx")
            log.warning("  Gagal buka %s (%s) - dipindah ke %s, dibuat baru dari template",
                        file.name, e, rusak.name)
            try:
                os.replace(file, rusak)
            except OSError:
                pass
    if wb is None:
        if not TEMPLATE.exists():
            if not _sudah_peringatan_template:
                log.warning("  Template %s tidak ditemukan - %s tidak dibuat (jalankan "
                            "src/buat_template_picklist.py)", TEMPLATE, NAMA_FILE)
                _sudah_peringatan_template = True
            return None
        wb = load_workbook(TEMPLATE)
    ws = wb.worksheets[0]
    _buku[file] = _Buku(file, wb, ws)
    return _buku[file]


# ============================================================== catat
def catat(folder_sesi: Path, baris_riwayat: dict, nomor_terlompat: list[int] | None = None,
          perbarui: bool = False) -> None:
    """Panggil di titik yang sama dengan proses_label.catat_riwayat() - 1 baris
    riwayat_picklist.xlsx = 1 baris PICKLIST.xlsx di folder sesi `folder_sesi`. `nomor_terlompat`:
    hasil peringatan_picklist.ambil_nomor_hilang() diambil SEGERA setelah picklist ini dibuat -
    tiap nomor dapat baris kuning tersendiri sebelum baris picklist ini. `perbarui` (download
    ulang picklist gagal): baris nomor picklist yang sudah ada diperbarui; baru ditambahkan hanya
    kalau nomor itu belum ada di file."""
    nomor = _angka_picklist(baris_riwayat.get("No Picklist", ""))
    if nomor is None:
        return
    mulai = time.monotonic()
    try:
        with _lock:
            buku = _buka(Path(folder_sesi))
            if buku is None:
                return
            # SATU nomor = SATU baris: baris yang sudah ada SELALU diperbarui (juga kalau pemanggil lupa
            # perbarui=True); baru ditambahkan kalau nomor itu belum ada di file
            baris_lama = _cari_baris(buku, nomor)
            warna_sebelum = _warna_baris(buku.ws, baris_lama) if baris_lama else None
            if baris_lama is None:
                aksi = "tambah"
                _tulis_baris(buku, baris_riwayat, nomor_terlompat)
                baris_akhir = buku.baris_berikut - 1
            else:
                aksi = "perbarui"
                _perbarui_baris(buku, baris_lama, baris_riwayat)
                baris_akhir = baris_lama
            warna_sesudah = _warna_baris(buku.ws, baris_akhir)
            buku.kotor = True
            buku.dicatat += 1
            tersimpan = _simpan(buku)
            _log_catat(buku, nomor, aksi, baris_akhir, warna_sebelum, warna_sesudah, baris_riwayat,
                       perbarui, tersimpan, time.monotonic() - mulai)
    except Exception as e:     # noqa: BLE001 - jangan sampai proses picklist utama gagal
        log.warning("  Gagal catat %s ke %s: %s", baris_riwayat.get("No Picklist"), NAMA_FILE, e)
        metrik.catat("excel", "catat", time.monotonic() - mulai, ok=False, galat=e,
                     picklist=baris_riwayat.get("No Picklist"), sesi=str(folder_sesi))


def _log_catat(buku: _Buku, nomor: int, aksi: str, baris: int, sebelum: str | None, sesudah: str,
               baris_riwayat: dict, perbarui_diminta: bool, tersimpan: bool, detik: float) -> None:
    """Satu baris log + satu metrik per catat(): apa yang dilakukan ke Excel, di baris mana, warnanya
    berubah bagaimana, dan apakah tersimpan - bahan telusur kalau baris Excel terlihat janggal."""
    tanpa_resi = baris_riwayat.get("Tanpa Resi") or []
    log.info("  Excel %s: PICK-%d %s baris %d (warna %s -> %s, gagal=%s, tanpa resi=%d, %s)",
             buku.file.parent.name, nomor, aksi, baris, sebelum or "-", sesudah,
             _gagal(baris_riwayat), len(tanpa_resi), "tersimpan" if tersimpan else "BELUM tersimpan")
    metrik.catat("excel", aksi, detik, ok=tersimpan, picklist=f"PICK-{nomor}", baris=baris,
                 warna_sebelum=sebelum, warna_sesudah=sesudah, gagal=_gagal(baris_riwayat),
                 tanpa_resi=len(tanpa_resi), perbarui_diminta=perbarui_diminta,
                 sesi=str(buku.file.parent))


def selesai() -> None:
    """Dipanggil main.py di akhir tiap proses: coba simpan sekali lagi yang masih tertunda
    (PICKLIST.xlsx dibuka di Excel saat catat()), lalu info/peringatan jumlah yang ditulis."""
    with _lock:
        for buku in _buku.values():
            if buku.kotor:
                _simpan(buku, peringatan_terakhir=True)
            if buku.dicatat:
                log.info("%d picklist ditulis ke %s", buku.dicatat, buku.file)
                buku.dicatat = 0
            ganda = nomor_ganda(buku)
            if ganda:      # tidak boleh terjadi lewat program (1 nomor = 1 baris); mungkin hasil edit manual tim
                log.warning("PERHATIAN: %s berisi nomor picklist ganda (1 nomor harus 1 baris): %s",
                            buku.file, ", ".join(f"PICK-{n} ({c} baris)" for n, c in sorted(ganda.items())))
                metrik.catat("excel", "nomor_ganda", None, ok=False, sesi=str(buku.file.parent),
                             nomor={str(n): c for n, c in ganda.items()})


# ============================================================== resi susulan
def _cari_di_sesi(akar_label: Path, nomor: int, hari: int, sekarang: datetime | None = None):
    """(buku, baris) PICKLIST.xlsx yang memuat picklist `nomor`: folder sesi (`N` / `N-PEMULIHAN`) hari ini s.d.
    `hari` hari ke belakang, tanggal terbaru dulu dan sesi terbesar dulu. None kalau tidak ketemu."""
    from datetime import timedelta

    sekarang = sekarang or datetime.now()
    for mundur in range(max(hari, 1) + 1):
        folder_tgl = Path(akar_label) / (sekarang - timedelta(days=mundur)).strftime("%Y-%m-%d")
        if not folder_tgl.is_dir():
            continue
        sesi = [p for p in folder_tgl.iterdir()
                if p.is_dir() and nama_sesi.urutan_sesi(p.name) is not None and (p / NAMA_FILE).is_file()]
        for folder in sorted(sesi, key=lambda p: nama_sesi.urutan_sesi(p.name), reverse=True):
            buku = _buka(folder)
            if buku is not None and (r := _cari_baris(buku, nomor)) is not None:
                return buku, r
    return None


def perbarui_resi_susulan(akar_label: Path, picklist_no: str, ada: list[str], batal: list[str],
                          masih_kosong: list[str], hari: int = 3, sekarang: datetime | None = None) -> dict | None:
    """Resi susulan (`main.py --resi-susulan --jalankan`): perbarui baris picklist `picklist_no` di PICKLIST.xlsx sesi
    asalnya (dicari lewat _cari_di_sesi()) - TIDAK menambah baris. `ada` = pesanan yang kini punya resi DAN labelnya
    sudah diunduh (menambah kolom N / Resi Keluar, maks sebesar Total Pesanan); `batal` = pesanan yang ternyata
    dibatalkan; `masih_kosong` = yang masih tanpa resi. Kolom U: nomor pesanan yang sudah beres (ada/batal) dicoret dari
    daftar "tanpa resi"; catatan lain tim tetap. Warna: masih ada pesanan tanpa resi -> baris yang tadinya kuning penuh
    TETAP kuning penuh; sudah sesuai -> kuning dihapus (sel O tetap kuning kalau MINUS > 0 karena pesanan batal).
    Baris yang belum pernah selesai diproses (kolom N kosong = GAGAL/TERHENTI) dibiarkan: perbarui lewat --lanjut.
    Mengembalikan ringkasan (sesi, baris, resi/warna sebelum-sesudah) atau None kalau baris tidak ditemukan."""
    nomor = _angka_picklist(picklist_no)
    if nomor is None:
        return None
    mulai = time.monotonic()
    try:
        with _lock:
            lokasi = _cari_di_sesi(akar_label, nomor, hari, sekarang)
            if lokasi is None:
                log.info("  Excel: baris %s tidak ditemukan di PICKLIST.xlsx %d hari terakhir (tidak diperbarui)",
                         picklist_no, hari)
                metrik.catat("excel", "resi_susulan_tidak_ketemu", time.monotonic() - mulai, ok=False,
                             picklist=picklist_no)
                return None
            buku, r = lokasi
            ws = buku.ws
            n_lama, total = ws.cell(r, KOLOM_N_PRINT).value, ws.cell(r, KOLOM_M_LOLOS).value
            if not isinstance(n_lama, (int, float)):
                log.info("  Excel: baris %s di %s belum selesai diproses (GAGAL/TERHENTI) - tidak diubah oleh resi "
                         "susulan; selesaikan dulu lewat --lanjut", picklist_no, buku.file.parent.name)
                return {"status": "dilewati", "sesi": buku.file.parent.name, "baris": r}
            sebelum, penuh_sebelum = _warna_baris(ws, r), _kuning_penuh(ws, r)
            baru = n_lama + len(ada)
            if isinstance(total, (int, float)):
                baru = min(baru, total)
            ws.cell(r, KOLOM_N_PRINT).value = baru
            bagian = [x for x in str(ws.cell(r, KOLOM_U_CATATAN).value or "").split(" | ") if x]
            daftar_lama = [n.strip() for x in bagian if _daftar_pesanan(x) for n in x.split(",") if n.strip()]
            beres = set(ada) | set(batal)
            sisa = [n for n in daftar_lama if n not in beres] if daftar_lama else list(masih_kosong)
            lain = [x for x in bagian if not _daftar_pesanan(x)]
            ws.cell(r, KOLOM_U_CATATAN).value = " | ".join(lain + ([", ".join(sisa)] if sisa else [])) or None
            for c in range(KOLOM_FILL_AWAL, KOLOM_FILL_AKHIR + 1):
                ws.cell(r, c).fill = copy.copy(buku.isian[c - 1])
            _warnai(ws, r, False, tetap_penuh=penuh_sebelum and bool(sisa))
            sesudah = _warna_baris(ws, r)
            buku.kotor = True
            tersimpan = _simpan(buku)
            ringkas = {"status": "diperbarui", "sesi": buku.file.parent.name, "baris": r, "resi_sebelum": n_lama,
                       "resi_sesudah": baru, "sisa_tanpa_resi": sisa, "warna_sebelum": sebelum,
                       "warna_sesudah": sesudah, "tersimpan": tersimpan}
            log.info("  Excel %s: %s resi susulan baris %d (resi %s -> %s, tanpa resi tersisa %d, warna %s -> %s, %s)",
                     buku.file.parent.name, picklist_no, r, n_lama, baru, len(sisa), sebelum, sesudah,
                     "tersimpan" if tersimpan else "BELUM tersimpan")
            metrik.catat("excel", "resi_susulan", time.monotonic() - mulai, ok=tersimpan, picklist=picklist_no,
                         **{k: v for k, v in ringkas.items() if k != "status"})
            return ringkas
    except Exception as e:     # noqa: BLE001 - label susulan sudah terunduh; Excel tidak boleh menggagalkannya
        log.warning("  Gagal memperbarui Excel resi susulan %s: %s", picklist_no, e)
        metrik.catat("excel", "resi_susulan", time.monotonic() - mulai, ok=False, galat=e, picklist=picklist_no)
        return None


# ============================================================== scan IRESIS
def isi_scan(folder_sesi: Path, total_resi: dict[int, int]) -> int:
    """Isi kolom P (SCAN) tiap baris picklist di PICKLIST.xlsx `folder_sesi` dari laporan Total
    Picklist IRESIS (`total_resi`: nomor picklist -> total resi). Dicocokkan lewat kolom L.
    File yang belum ada tidak dibuat. Mengembalikan jumlah sel yang berubah (kolom Q/CTRL
    otomatis lewat rumus template)."""
    file = Path(folder_sesi) / NAMA_FILE
    if not file.exists():
        return 0
    with _lock:
        buku = _buka(Path(folder_sesi))
        if buku is None:
            return 0
        ws, berubah = buku.ws, 0
        for r in range(BARIS_DATA_AWAL, buku.baris_berikut):
            nomor = ws.cell(r, KOLOM_L_PICKLIST).value
            baru = total_resi.get(nomor) if isinstance(nomor, int) else None
            if baru is not None and ws.cell(r, KOLOM_P_SCAN).value != baru:
                ws.cell(r, KOLOM_P_SCAN, baru)
                berubah += 1
        if berubah:
            buku.kotor = True
            _simpan(buku, peringatan_terakhir=True)
        return berubah


# ============================================================== simpan
def _ganti_file(asal: Path, tujuan: Path, coba_maks: int) -> None:
    """os.replace dengan coba ulang singkat - di Windows gagal (PermissionError) selama
    tujuan sedang dibuka Excel."""
    for coba in range(1, coba_maks + 1):
        try:
            os.replace(asal, tujuan)
            return
        except PermissionError:
            if coba == coba_maks:
                raise
            time.sleep(JEDA_COBA_GANTI_FILE_S)


def _simpan(buku: _Buku, peringatan_terakhir: bool = False) -> bool:
    """Simpan ke NAMA_SEMENTARA dulu, baru os.replace ke PICKLIST.xlsx. Sesudah satu kegagalan,
    percobaan berikutnya tidak lagi menunggu (tidak memperlambat tiap picklist selagi file
    masih dibuka di Excel)."""
    global _simpan_pernah_gagal
    sementara = buku.file.with_name(NAMA_SEMENTARA)
    try:
        buku.wb.save(sementara)
        _ganti_file(sementara, buku.file, 1 if _simpan_pernah_gagal else MAKS_COBA_GANTI_FILE)
    except OSError as e:
        _simpan_pernah_gagal = True
        sementara.unlink(missing_ok=True)
        if peringatan_terakhir:
            pesan = (f"{NAMA_FILE} sesi {buku.file.parent.name} belum tersimpan ({e}); tutup "
                     f"file itu di Excel lalu jalankan ulang, atau tulis manual dari "
                     f"riwayat_picklist.xlsx")
            log.warning("  %s", pesan)
            peringatan_gagal.catat(pesan)
        return False
    buku.kotor = False
    _simpan_pernah_gagal = False
    return True


# ============================================================== baris
def _angka_picklist(no: str) -> int | None:
    m = re.fullmatch(r"PICK-0*(\d+)", str(no).strip().upper())
    return int(m.group(1)) if m else None


def _jam_desimal(waktu: datetime) -> float:
    return float(f"{waktu.hour}.{waktu.minute:02d}")


def _isian_kuning():
    from openpyxl.styles import PatternFill

    return PatternFill(fill_type="solid", fgColor=WARNA_KUNING)


def _baris_kosong(buku: _Buku, tanggal: date) -> int:
    """Ambil baris berikutnya: salin rumus & gaya baris contoh (kecuali baris contoh itu
    sendiri), lalu isi operator & tanggal."""
    from openpyxl.formula.translate import Translator

    r = buku.baris_berikut
    buku.baris_berikut += 1
    ws = buku.ws
    if r != BARIS_DATA_AWAL:
        for c in range(1, KOLOM_TERAKHIR + 1):
            sel = ws.cell(r, c)
            sel._style = copy.copy(buku.gaya[c - 1])
            sel.fill = copy.copy(buku.isian[c - 1])
            rumus = buku.rumus.get(c)
            if rumus:
                sel.value = Translator(rumus, origin=f"{ws.cell(BARIS_DATA_AWAL, c).coordinate}"
                                       ).translate_formula(sel.coordinate)
        if buku.tinggi:
            ws.row_dimensions[r].height = buku.tinggi
    ws.cell(r, KOLOM_F_OPR, operator_aktif.ambil_aktif())
    ws.cell(r, KOLOM_G_TGL, datetime.combine(tanggal, datetime.min.time()))
    return r


def _tandai_kuning(ws, baris: int, kolom_awal: int = KOLOM_FILL_AWAL,
                   kolom_akhir: int = KOLOM_FILL_AKHIR) -> None:
    isian = _isian_kuning()
    for c in range(kolom_awal, kolom_akhir + 1):
        ws.cell(baris, c).fill = isian


def _gagal(baris_riwayat: dict) -> bool:
    return str(baris_riwayat.get("Catatan", "")).startswith(("GAGAL", "TERHENTI"))


def _warnai(ws, r: int, baris_gagal: bool, tetap_penuh: bool = False) -> None:
    """Baris GAGAL/TERHENTI kuning seluruhnya (juga `tetap_penuh`: diulang berhasil tapi masih ada
    request cancel); selain itu hanya sel O kalau MINUS > 0."""
    total, resi = ws.cell(r, KOLOM_M_LOLOS).value, ws.cell(r, KOLOM_N_PRINT).value
    if baris_gagal or tetap_penuh:
        _tandai_kuning(ws, r)
    elif isinstance(total, (int, float)) and isinstance(resi, (int, float)) and total - resi > 0:
        _tandai_kuning(ws, r, KOLOM_O_MINUS, KOLOM_O_MINUS)      # MINUS > 0


def _sel_kuning(sel) -> bool:
    return sel.fill.fill_type == "solid" and str(sel.fill.fgColor.rgb or "").upper() == WARNA_KUNING


def _kuning_penuh(ws, r: int) -> bool:
    """Seluruh baris B:U kuning (picklist gagal/terhenti/cancel), bukan hanya sel O."""
    return all(_sel_kuning(ws.cell(r, c)) for c in range(KOLOM_FILL_AWAL, KOLOM_FILL_AKHIR + 1))


def _warna_baris(ws, r: int) -> str:
    """"penuh" = seluruh baris kuning, "O" = hanya sel MINUS, "sebagian" = lainnya, "tidak" = tanpa kuning."""
    if _kuning_penuh(ws, r):
        return "penuh"
    kuning = [c for c in range(1, KOLOM_TERAKHIR + 1) if _sel_kuning(ws.cell(r, c))]
    if not kuning:
        return "tidak"
    return "O" if kuning == [KOLOM_O_MINUS] else "sebagian"


def nomor_ganda(buku: _Buku) -> dict[int, int]:
    """Nomor picklist yang muncul di lebih dari satu baris kolom L -> jumlah barisnya."""
    hitung: dict[int, int] = {}
    ws = buku.ws
    for r in range(BARIS_DATA_AWAL, max(ws.max_row + 1, buku.baris_berikut)):
        v = ws.cell(r, KOLOM_L_PICKLIST).value
        try:
            n = int(str(v).strip())
        except (TypeError, ValueError):
            continue
        hitung[n] = hitung.get(n, 0) + 1
    return {n: c for n, c in hitung.items() if c > 1}


def _cari_baris(buku: _Buku, nomor: int) -> int | None:
    """Baris milik picklist `nomor` (kolom L, angka atau teks angka hasil edit tim). Baris biasa
    didahulukan dari "PICKLIST CANCEL"; kalau dobel, dipakai yang paling atas."""
    ws = buku.ws
    cocok = [r for r in range(BARIS_DATA_AWAL, max(ws.max_row + 1, buku.baris_berikut))
             if str(ws.cell(r, KOLOM_L_PICKLIST).value).strip() == str(nomor)]
    biasa = [r for r in cocok if ws.cell(r, KOLOM_T_JENIS).value != TEKS_TERLOMPAT]
    return (biasa or cocok or [None])[0]


def gabung_resi(lama, baru, total):
    """Resi Keluar sesudah download ulang. `baru` None (gagal lagi) = tetap `lama`. Kalau baris
    sudah pernah berisi resi: download ulang hanya mengambil pesanan yang labelnya belum dicetak,
    jadi dijumlahkan; jumlah yang melebihi total berarti pesanan yang sama terunduh lagi."""
    if baru is None:
        return lama
    if not isinstance(lama, (int, float)):
        return baru
    if isinstance(total, (int, float)) and lama + baru > total:
        return max(lama, baru)
    return lama + baru


# nomor pesanan: tanpa spasi & mengandung angka ("NON WAJIB KELUAR" / tulisan tim bukan)
POLA_NO_PESANAN = re.compile(r"(?=\S*\d)[A-Za-z0-9_./#-]+")


def _daftar_pesanan(teks: str) -> bool:
    return all(POLA_NO_PESANAN.fullmatch(x.strip()) for x in teks.split(","))


def _perbarui_baris(buku: _Buku, r: int, baris_riwayat: dict) -> None:
    """Perbarui baris `r` dengan hasil download ulang. Operator, tanggal, jam & jenis proses awal
    dipertahankan (juga catatan kolom U seperti NON WAJIB KELUAR / tulisan tim, dan kolom SCAN).
    Baris "PICKLIST CANCEL" yang ternyata ada picklist-nya diubah jadi baris biasa."""
    ws = buku.ws
    sebelumnya_penuh = _kuning_penuh(ws, r)       # dibaca SEBELUM warna direset di bawah
    jenis = ws.cell(r, KOLOM_T_JENIS).value
    if jenis in (None, "", TEKS_TERLOMPAT):
        ws.cell(r, KOLOM_T_JENIS).value = baris_riwayat.get("SKU")
    if ws.cell(r, KOLOM_H_JAM).value is None and baris_riwayat.get("Waktu"):
        ws.cell(r, KOLOM_H_JAM).value = _jam_desimal(
            datetime.strptime(baris_riwayat["Waktu"], "%d-%m-%Y %H:%M"))
    total = baris_riwayat.get("Total Pesanan")
    if total is not None:
        ws.cell(r, KOLOM_M_LOLOS).value = total
    resi = baris_riwayat.get("Resi Keluar")
    if resi is not None:      # None = gagal lagi: resi & catatan lama dibiarkan
        ws.cell(r, KOLOM_N_PRINT).value = gabung_resi(ws.cell(r, KOLOM_N_PRINT).value, resi, total)
        # daftar pesanan tanpa resi yang baru menggantikan yang lama; catatan lain tetap
        bagian = [x for x in str(ws.cell(r, KOLOM_U_CATATAN).value or "").split(" | ")
                  if x and not _daftar_pesanan(x)]
        if _catatan_proses and _catatan_proses not in bagian:
            bagian.insert(0, _catatan_proses)
        bagian.append(", ".join(baris_riwayat.get("Tanpa Resi") or []))
        ws.cell(r, KOLOM_U_CATATAN).value = " | ".join(x for x in bagian if x) or None
    for c in range(KOLOM_FILL_AWAL, KOLOM_FILL_AKHIR + 1):
        ws.cell(r, c).fill = copy.copy(buku.isian[c - 1])
    # berhasil diulang tapi masih ada pesanan tanpa resi (request cancel): baris yang tadinya kuning penuh
    # TETAP kuning penuh; kalau sudah sesuai (tidak ada yang tertunda) warnanya hilang
    masih_cancel = bool(baris_riwayat.get("Tanpa Resi"))
    _warnai(ws, r, _gagal(baris_riwayat), tetap_penuh=sebelumnya_penuh and masih_cancel)


def _tulis_baris(buku: _Buku, baris_riwayat: dict, nomor_terlompat: list[int] | None) -> None:
    """Tambahkan 1 picklist (+ baris "PICKLIST CANCEL" untuk tiap nomor terlompat sebelumnya)."""
    ws = buku.ws
    n = _angka_picklist(baris_riwayat["No Picklist"])
    waktu = (datetime.strptime(baris_riwayat["Waktu"], "%d-%m-%Y %H:%M")
             if baris_riwayat.get("Waktu") else datetime.now())
    for hilang in nomor_terlompat or []:
        if _cari_baris(buku, hilang) is not None:       # 1 nomor = 1 baris: jangan tambah baris CANCEL ganda
            log.info("  Excel: PICK-%d sudah punya baris, baris PICKLIST CANCEL tidak ditambah", hilang)
            continue
        r = _baris_kosong(buku, waktu.date())
        ws.cell(r, KOLOM_L_PICKLIST, hilang)
        ws.cell(r, KOLOM_T_JENIS, TEKS_TERLOMPAT)
        _tandai_kuning(ws, r)
    r = _baris_kosong(buku, waktu.date())
    ws.cell(r, KOLOM_H_JAM, _jam_desimal(waktu))
    ws.cell(r, KOLOM_L_PICKLIST, n)
    total, resi = baris_riwayat.get("Total Pesanan"), baris_riwayat.get("Resi Keluar")
    if total is not None:
        ws.cell(r, KOLOM_M_LOLOS, total)
    if resi is not None:
        ws.cell(r, KOLOM_N_PRINT, resi)
    if baris_riwayat.get("SKU") is not None:
        ws.cell(r, KOLOM_T_JENIS, baris_riwayat["SKU"])
    catatan = " | ".join(x for x in (
        _catatan_proses, baris_riwayat.get("Susut"), ", ".join(baris_riwayat.get("Tanpa Resi") or [])) if x)
    if catatan:
        ws.cell(r, KOLOM_U_CATATAN, catatan)
    _warnai(ws, r, _gagal(baris_riwayat))
