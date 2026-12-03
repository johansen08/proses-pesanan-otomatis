"""Zip hasil satu sesi lalu salin ke folder Google Drive for Desktop -> terunggah otomatis oleh aplikasi Drive.

Hasil di Drive:  <My Drive>/label-pengiriman/<tanggal>/<N>/label-pengiriman-<tanggal>-sesi-<N>.zip
Isi zip = seluruh folder sesi (PDF label, detail-resi-*.xlsx, PICKLIST.xlsx, laporan-sesi-N.txt).

Tanpa API/login/token: yang mengunggah ke internet adalah Drive for Desktop (tetap login, melanjutkan
sendiri kalau internet putus-nyambung). Program ini hanya memastikan salinan ke folder Drive BERHASIL dan
UTUH (ukuran sama), lalu melapor. Konfirmasi "sudah sampai di Drive" tidak bisa diberikan program - kalau
Drive for Desktop tidak berjalan, hasilnya diberi PERINGATAN (masuk laporan sesi).

Folder Drive dicari otomatis (`<huruf>:\\My Drive`, `<huruf>:\\Drive Saya`, `%USERPROFILE%\\My Drive`,
`%USERPROFILE%\\Google Drive\\My Drive`); atau isi `GDRIVE_FOLDER` di .env dengan folder "My Drive" Anda.
`GDRIVE_UPLOAD=0` di .env mematikan upload sama sekali.

Dipanggil `rekap_waktu.py` di akhir tiap TIPE (sesudah laporan sesi). Manual:
    python src/unggah_gdrive.py --cek                       # cek konfigurasi, tanpa menulis apa pun
    python src/unggah_gdrive.py --sesi 2026-12-03/1         # unggah ulang satu sesi
    python src/unggah_gdrive.py --tanggal 2026-12-03        # semua sesi tanggal itu
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import shutil
import string
import subprocess
import sys
import time
import zipfile
from datetime import datetime
from pathlib import Path

import metrik

log = logging.getLogger("sku-spesial")

ROOT = Path(__file__).resolve().parent.parent
FOLDER_LABEL = ROOT / "label-pengiriman"
FOLDER_ZIP = ROOT / "data" / "gdrive-zip"           # zip sementara (dihapus sesudah disalin)
FILE_CATATAN = ROOT / "logs" / "gdrive_terunggah.json"

NAMA_FOLDER_DRIVE = "label-pengiriman"
ENV_FOLDER = "GDRIVE_FOLDER"
ENV_AKTIF = "GDRIVE_UPLOAD"
NAMA_MY_DRIVE = ("My Drive", "Drive Saya")          # nama folder tergantung bahasa Windows/Drive
PROSES_DRIVE = "GoogleDriveFS.exe"
MAKS_COBA_SALIN = 3
JEDA_COBA_SALIN_S = 5
# Drive for Desktop (drive virtual G:) melaporkan ukuran berkas BELUM final sesaat setelah penulisan selesai: tepat
# setelah shutil.copyfile() zip 6,3 MB terbaca 6.291.456 byte (kelipatan 6 MiB), ~0,1 dtk kemudian 6.309.438 dan
# isinya identik (insiden 2026-12-03 15.22: "ukuran hasil salinan 6291456 != 6309438" = kegagalan PALSU). Jadi
# ukuran DITUNGGU sampai sama (maks TUNGGU_UKURAN_S), lalu isi diverifikasi dengan checksum.
TUNGGU_UKURAN_S = 30.0
JEDA_CEK_UKURAN_S = 0.2
ABAIKAN_AWALAN = ("~$",)                            # file kunci Excel
ABAIKAN_AKHIRAN = (".tmp", ".part")


class GDriveError(RuntimeError):
    pass


# ------------------------------------------------------------------ konfigurasi
def _env_dari_file(kunci: str, file: Path | None = None) -> str | None:
    """Nilai `kunci` dari environment, kalau tidak ada dari .env (proses ini tidak selalu memuat .env)."""
    nilai = os.environ.get(kunci)
    if nilai:
        return nilai
    file = file or ROOT / ".env"
    try:
        for baris in file.read_text(encoding="utf-8").splitlines():
            baris = baris.strip()
            if baris and not baris.startswith("#") and "=" in baris:
                k, v = baris.split("=", 1)
                if k.strip() == kunci:
                    return v.strip().strip('"').strip("'") or None
    except OSError:
        pass
    return None


def aktif(env=_env_dari_file) -> bool:
    return (env(ENV_AKTIF) or "1").strip().lower() not in ("0", "false", "tidak", "off", "no")


def calon_folder_drive() -> list[Path]:
    rumah = Path(os.environ.get("USERPROFILE") or Path.home())
    calon = [Path(f"{h}:\\{n}") for h in string.ascii_uppercase[3:] for n in NAMA_MY_DRIVE]   # D..Z
    calon += [rumah / n for n in NAMA_MY_DRIVE] + [rumah / "Google Drive" / n for n in NAMA_MY_DRIVE]
    return calon


def cari_folder_drive(env=_env_dari_file, ada=Path.exists, calon=calon_folder_drive) -> Path | None:
    """Folder "My Drive" milik Drive for Desktop: GDRIVE_FOLDER kalau diisi (walau belum ada: pemanggil
    memeriksa), kalau tidak yang pertama ditemukan di calon_folder_drive()."""
    diisi = env(ENV_FOLDER)
    if diisi:
        return Path(diisi)
    for p in calon():
        if ada(p):
            return p
    return None


def _daftar_proses() -> str:
    return subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {PROSES_DRIVE}", "/NH"],
                          capture_output=True, text=True, timeout=15).stdout


def drive_berjalan(daftar_proses=_daftar_proses) -> bool | None:
    """True/False = aplikasi Drive for Desktop berjalan/tidak; None = tidak bisa diperiksa (bukan Windows dsb)."""
    try:
        return PROSES_DRIVE.lower() in daftar_proses().lower()
    except (OSError, subprocess.SubprocessError):
        return None


# ------------------------------------------------------------------ zip
def pecah_sesi(sesi: str) -> tuple[str, str]:
    """`2026-12-03/1` -> ("2026-12-03", "1"); `2026-12-03/3-PEMULIHAN` -> ("2026-12-03", "3-PEMULIHAN")."""
    bagian = sesi.replace("\\", "/").strip("/").split("/")
    if len(bagian) != 2 or not all(bagian):
        raise GDriveError(f"format sesi harus YYYY-MM-DD/N, bukan {sesi!r}")
    return bagian[0], bagian[1]


def nama_zip(sesi: str) -> str:
    tanggal, nomor = pecah_sesi(sesi)
    return f"label-pengiriman-{tanggal}-sesi-{nomor}.zip"


def _berkas_sesi(folder: Path) -> list[Path]:
    return sorted(p for p in folder.rglob("*")
                  if p.is_file() and not p.name.startswith(ABAIKAN_AWALAN)
                  and not p.name.endswith(ABAIKAN_AKHIRAN))


def buat_zip(folder_sesi: Path, tujuan: Path, nama_dalam: str) -> Path:
    """Zip seluruh `folder_sesi` ke `tujuan` (tulis ke file sementara lalu os.replace). Isi diberi folder
    teratas `nama_dalam`. Melempar GDriveError kalau tidak ada berkas."""
    berkas = _berkas_sesi(folder_sesi)
    if not berkas:
        raise GDriveError(f"folder sesi kosong (tidak ada berkas untuk di-zip): {folder_sesi}")
    tujuan.parent.mkdir(parents=True, exist_ok=True)
    sementara = tujuan.with_name(tujuan.name + f".{os.getpid()}.tmp")
    try:
        # PDF sudah terkompresi: tingkat 1 cukup (cepat), Excel/teks tetap mengecil
        with zipfile.ZipFile(sementara, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            for p in berkas:
                z.write(p, f"{nama_dalam}/{p.relative_to(folder_sesi).as_posix()}")
        with zipfile.ZipFile(sementara) as z:
            rusak = z.testzip()
            if rusak:
                raise GDriveError(f"zip rusak (berkas {rusak}) - tidak disalin")
        os.replace(sementara, tujuan)
    finally:
        sementara.unlink(missing_ok=True)
    return tujuan


def sidik(file: Path) -> str:
    h = hashlib.sha256()
    with open(file, "rb") as f:
        for blok in iter(lambda: f.read(1 << 20), b""):
            h.update(blok)
    return h.hexdigest()


# ------------------------------------------------------------------ catatan
def _baca_catatan(file: Path) -> dict:
    try:
        d = json.loads(file.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _simpan_catatan(file: Path, catatan: dict) -> None:
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        sementara = file.with_name(file.name + f".{os.getpid()}.tmp")
        sementara.write_text(json.dumps(catatan, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(sementara, file)
    except OSError as e:
        log.warning("Catatan unggah Drive tidak tersimpan: %s", e)


# ------------------------------------------------------------------ salin
def tunggu_ukuran(file: Path, ukuran: int, tidur=time.sleep, jam=time.monotonic,
                  batas_s: float | None = None) -> int:
    """Tunggu sampai ukuran `file` == `ukuran` (lihat TUNGGU_UKURAN_S: drive virtual menunda laporan ukuran final).
    Mengembalikan ukuran terakhir yang terbaca (sama dengan `ukuran` kalau berhasil, selain itu batas waktu habis)."""
    batas_s = TUNGGU_UKURAN_S if batas_s is None else batas_s
    mulai = jam()
    while True:
        sekarang = file.stat().st_size
        if sekarang == ukuran or jam() - mulai >= batas_s:
            return sekarang
        tidur(JEDA_CEK_UKURAN_S)


def salin_utuh(sumber: Path, tujuan: Path, tidur=time.sleep) -> dict:
    """Salin ke `tujuan` lewat nama sementara (.part), TUNGGU ukurannya sama dengan sumber (tunggu_ukuran()), cek isi
    dengan checksum SHA-256, baru ganti nama. Diulang MAKS_COBA_SALIN kali (drive virtual Drive for Desktop kadang
    menolak sesaat). Mengembalikan {"percobaan", "tunggu_ukuran_s"} untuk metrik. Melempar GDriveError."""
    sementara = tujuan.with_name(tujuan.name + ".part")
    galat: Exception | None = None
    for coba in range(1, MAKS_COBA_SALIN + 1):
        try:
            tujuan.parent.mkdir(parents=True, exist_ok=True)
            ukuran = sumber.stat().st_size
            shutil.copyfile(sumber, sementara)
            mulai_tunggu = time.monotonic()
            akhir = tunggu_ukuran(sementara, ukuran, tidur)
            tunggu = time.monotonic() - mulai_tunggu
            if akhir != ukuran:
                raise OSError(f"ukuran hasil salinan {akhir} != {ukuran} (sudah ditunggu {tunggu:.0f} dtk)")
            if tunggu > 0.05:
                log.info("  Drive virtual menunda ukuran final salinan %.1f dtk (normal untuk Drive for Desktop)", tunggu)
            if sidik(sementara) != sidik(sumber):
                raise OSError("isi hasil salinan berbeda dari sumber (checksum SHA-256 tidak cocok)")
            os.replace(sementara, tujuan)
            return {"percobaan": coba, "tunggu_ukuran_s": round(tunggu, 2)}
        except OSError as e:
            galat = e
            log.warning("  Salin ke folder Drive gagal (percobaan %d/%d): %s", coba, MAKS_COBA_SALIN, e)
            try:
                sementara.unlink(missing_ok=True)
            except OSError:
                pass
            if coba < MAKS_COBA_SALIN:
                tidur(JEDA_COBA_SALIN_S * coba)
    raise GDriveError(f"gagal menyalin zip ke {tujuan.parent}: {galat}")


# ------------------------------------------------------------------ inti
def _hasil(status: str, pesan: str, tujuan: Path | None = None, peringatan: list[str] | None = None) -> dict:
    return {"status": status, "pesan": pesan, "tujuan": str(tujuan) if tujuan else None,
            "peringatan": peringatan or []}


def nama_laporan(sesi: str) -> str:
    """`2026-12-03/1` -> `laporan-sesi-1.txt` (sama dengan laporan_sesi.nama_file())."""
    return f"laporan-sesi-{pecah_sesi(sesi)[1]}.txt"


def salin_laporan(sesi: str, folder_label: Path | None = None, folder_drive: Path | None = None,
                  env=_env_dari_file, tidur=time.sleep) -> dict:
    """Salin `laporan-sesi-N.txt` APA ADANYA (bukan di dalam zip) ke folder sesi di Drive, di samping zip, supaya
    bisa dibaca langsung dari Drive tanpa extract. Selalu menimpa dengan isi terbaru. Tidak pernah melempar error;
    {"status": "ok" | "sudah" | "tidak-ada" | "nonaktif" | "gagal", "pesan", "tujuan"}."""
    if not aktif(env):
        return _hasil("nonaktif", f"upload Drive dimatikan ({ENV_AKTIF}=0)")
    try:
        tanggal, nomor = pecah_sesi(sesi)
        sumber = (folder_label or FOLDER_LABEL) / tanggal / nomor / nama_laporan(sesi)
        if not sumber.is_file():
            return _hasil("tidak-ada", f"laporan sesi belum ada: {sumber}")
        drive = folder_drive or cari_folder_drive(env)
        if drive is None or not drive.is_dir():
            raise GDriveError("folder Google Drive tidak ditemukan/tidak ada")
        tujuan = drive / NAMA_FOLDER_DRIVE / tanggal / nomor / nama_laporan(sesi)
        if tujuan.is_file() and tujuan.read_bytes() == sumber.read_bytes():
            return _hasil("sudah", "laporan sesi identik sudah ada di folder Drive", tujuan)
        salin_utuh(sumber, tujuan, tidur)
        return _hasil("ok", "laporan sesi disalin ke folder Drive (terbaca tanpa extract)", tujuan)
    except GDriveError as e:
        return _hasil("gagal", str(e))
    except Exception as e:      # noqa: BLE001 - laporan Drive hanya pelengkap, jangan menggagalkan TIPE
        return _hasil("gagal", f"{type(e).__name__}: {e}")


def unggah_sesi(sesi: str, folder_label: Path | None = None, folder_drive: Path | None = None,
                folder_zip: Path | None = None, file_catatan: Path | None = None,
                env=_env_dari_file, proses=drive_berjalan, tidur=time.sleep) -> dict:
    """Zip sesi `sesi` ("YYYY-MM-DD/N") dan salin ke folder Drive, DITAMBAH salinan `laporan-sesi-N.txt` polos di
    sampingnya (selalu dicoba, juga kalau zip gagal, supaya sebab kegagalan terbaca dari Drive). Tidak pernah
    melempar error; mengembalikan {"status": "ok" | "sudah" | "nonaktif" | "gagal", "pesan", "tujuan",
    "peringatan": [..], "laporan": {hasil salin_laporan()}}. "peringatan" berisi hal yang perlu tindakan walau
    salinan berhasil (mis. Drive for Desktop tidak berjalan, laporan gagal disalin)."""
    mulai, mulai_epoch, tahap = time.monotonic(), time.time(), {}
    hasil = _unggah_zip(sesi, folder_label, folder_drive, folder_zip, file_catatan, env, proses, tidur, tahap)
    if hasil["status"] == "nonaktif":
        return hasil
    lap = salin_laporan(sesi, folder_label, folder_drive, env, tidur)
    log.info("Google Drive %s: zip %s (%s) | laporan %s | zip %.1f dtk, salin %.1f dtk, total %.1f dtk",
             sesi, hasil["status"], hasil["pesan"], lap["status"], tahap.get("zip_s", 0), tahap.get("salin_s", 0),
             time.monotonic() - mulai)
    metrik.catat("gdrive", "unggah", time.monotonic() - mulai, ok=hasil["status"] != "gagal", mulai=mulai_epoch,
                 galat=hasil["pesan"] if hasil["status"] == "gagal" else None, sesi_unggah=sesi,
                 status=hasil["status"], laporan=lap["status"], peringatan=hasil["peringatan"], **tahap)
    hasil["laporan"] = lap
    if lap["status"] == "gagal" and hasil["status"] != "gagal":       # kalau zip gagal, penyebabnya sama & sudah dilaporkan
        hasil["peringatan"].append(f"laporan sesi (.txt) gagal disalin ke Drive: {lap['pesan']}")
    return hasil


def _unggah_zip(sesi: str, folder_label, folder_drive, folder_zip, file_catatan, env, proses, tidur,
                tahap: dict | None = None) -> dict:
    """Bagian zip + salin dari unggah_sesi() (lihat di sana). `tahap` (opsional) diisi durasi per tahap
    (zip_s, salin_s) dan ukuran_mb untuk metrik."""
    tahap = tahap if tahap is not None else {}
    if not aktif(env):
        return _hasil("nonaktif", f"upload Drive dimatikan ({ENV_AKTIF}=0)")
    folder_zip = folder_zip or FOLDER_ZIP
    file_catatan = file_catatan or FILE_CATATAN
    zip_lokal: Path | None = None
    try:
        tanggal, nomor = pecah_sesi(sesi)
        sumber = (folder_label or FOLDER_LABEL) / tanggal / nomor
        if not sumber.is_dir():
            raise GDriveError(f"folder sesi tidak ditemukan: {sumber}")
        drive = folder_drive or cari_folder_drive(env)
        if drive is None:
            raise GDriveError("folder Google Drive tidak ditemukan - pasang & login Drive for Desktop, "
                              f"atau isi {ENV_FOLDER} di .env dengan folder 'My Drive'")
        if not drive.is_dir():
            raise GDriveError(f"folder Google Drive tidak ada: {drive} - Drive for Desktop belum aktif/"
                              f"{ENV_FOLDER} salah")
        tujuan = drive / NAMA_FOLDER_DRIVE / tanggal / nomor / nama_zip(sesi)

        t0 = time.monotonic()
        zip_lokal = buat_zip(sumber, folder_zip / nama_zip(sesi), f"{tanggal}-sesi-{nomor}")
        tahap["zip_s"] = round(time.monotonic() - t0, 2)
        tahap["ukuran_mb"] = round(zip_lokal.stat().st_size / 1e6, 3)
        sha = sidik(zip_lokal)
        catatan = _baca_catatan(file_catatan)
        peringatan = []
        if proses() is False:
            peringatan.append("Drive for Desktop tidak berjalan - zip sudah disalin ke folder Drive tapi "
                              "BELUM tersinkron ke internet; buka Drive for Desktop dan pastikan login")
        pernah = catatan.get(sesi) or {}
        if pernah.get("sha256") == sha and tujuan.exists() and tujuan.stat().st_size == zip_lokal.stat().st_size:
            return _hasil("sudah", "zip identik sudah ada di folder Drive", tujuan, peringatan)

        t0 = time.monotonic()
        stat_salin = salin_utuh(zip_lokal, tujuan, tidur)
        tahap["salin_s"] = round(time.monotonic() - t0, 2)
        tahap["percobaan_salin"], tahap["tunggu_ukuran_s"] = stat_salin["percobaan"], stat_salin["tunggu_ukuran_s"]
        catatan[sesi] = {"sha256": sha, "ukuran": zip_lokal.stat().st_size, "tujuan": str(tujuan),
                         "waktu": datetime.now().astimezone().isoformat(timespec="seconds")}
        _simpan_catatan(file_catatan, catatan)
        return _hasil("ok", f"zip disalin ke folder Drive ({zip_lokal.stat().st_size / 1e6:.1f} MB)",
                      tujuan, peringatan)
    except GDriveError as e:
        return _hasil("gagal", str(e))
    except Exception as e:      # noqa: BLE001 - upload hanya pelengkap, jangan menggagalkan TIPE
        return _hasil("gagal", f"{type(e).__name__}: {e}")
    finally:
        if zip_lokal is not None:
            zip_lokal.unlink(missing_ok=True)


def unggah_dan_perbarui_laporan(sesi: str, folder_label: Path | None = None, env=_env_dari_file, **kw) -> dict:
    """unggah_sesi() + perbaiki `laporan-sesi-N.txt` yang SUDAH ADA (dipakai CLI --sesi/--tanggal = unggah ulang
    manual): butir "zip TIDAK terunggah"/peringatan Drive dari proses lama dibuang SEBELUM zip dibuat (jadi laporan di
    dalam zip & salinan polos di Drive bersih), lalu kalau unggah ini sendiri bermasalah butir barunya ditulis dan
    salinan polos laporan diperbarui. Butir non-Drive tidak disentuh. Upload dimatikan = laporan tidak disentuh.
    Hasil unggah_sesi() ditambah kunci "laporan_sesi": {"dihapus", "ditambah", "lancar"} (None kalau laporan belum ada)."""
    import laporan_sesi

    folder_label = folder_label or FOLDER_LABEL         # JANGAN biarkan laporan_sesi memakai folder aslinya sendiri
    if not aktif(env):
        return unggah_sesi(sesi, folder_label=folder_label, env=env, **kw)
    awal = laporan_sesi.perbarui_butir_gdrive(sesi, None, folder_label)
    hasil = unggah_sesi(sesi, folder_label=folder_label, env=env, **kw)
    ditambah = 0
    if laporan_sesi.butir_gdrive(hasil, sesi):
        akhir = laporan_sesi.perbarui_butir_gdrive(sesi, hasil, folder_label)
        ditambah = akhir["ditambah"] if akhir else 0
        salin_laporan(sesi, folder_label, kw.get("folder_drive"), env, kw.get("tidur", time.sleep))
    hasil["laporan_sesi"] = None if awal is None else {"dihapus": awal["dihapus"], "ditambah": ditambah,
                                                       "lancar": awal["lancar"] and not ditambah}
    return hasil


def cek_konfigurasi(env=_env_dari_file, proses=drive_berjalan) -> list[str]:
    """Hasil pemeriksaan konfigurasi (read-only) sebagai baris teks; tidak menulis apa pun."""
    baris = []
    if not aktif(env):
        return [f"Upload Drive DIMATIKAN ({ENV_AKTIF}=0 di .env)"]
    drive = cari_folder_drive(env)
    if drive is None:
        baris.append("GAGAL  Folder Google Drive tidak ditemukan - pasang & login Drive for Desktop, atau "
                     f"isi {ENV_FOLDER} di .env")
    elif not drive.is_dir():
        baris.append(f"GAGAL  Folder Google Drive tidak ada: {drive}")
    else:
        baris.append(f"OK     Folder Google Drive: {drive}")
        baris.append(f"{'OK    ' if os.access(drive, os.W_OK) else 'GAGAL '} Boleh ditulis: "
                     f"{os.access(drive, os.W_OK)}")
        baris.append(f"       Tujuan zip: {drive / NAMA_FOLDER_DRIVE / '<tanggal>' / '<sesi>'}")
    jalan = proses()
    baris.append({True: "OK     Drive for Desktop berjalan",
                  False: "GAGAL  Drive for Desktop TIDAK berjalan (zip tidak akan tersinkron)",
                  None: "?      Status Drive for Desktop tidak bisa diperiksa"}[jalan])
    return baris


# ------------------------------------------------------------------ CLI
def _sesi_tanggal(tanggal: str, folder_label: Path | None = None) -> list[str]:
    folder = (folder_label or FOLDER_LABEL) / tanggal
    if not folder.is_dir():
        raise GDriveError(f"tidak ada folder untuk tanggal {tanggal}: {folder}")
    return [f"{tanggal}/{p.name}" for p in sorted(folder.iterdir()) if p.is_dir()]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Zip hasil sesi & salin ke folder Google Drive for Desktop.")
    ap.add_argument("--cek", action="store_true", help="cek konfigurasi saja (tidak menulis apa pun)")
    ap.add_argument("--sesi", action="append", metavar="YYYY-MM-DD/N", help="sesi yang diunggah (boleh diulang)")
    ap.add_argument("--tanggal", metavar="YYYY-MM-DD", help="semua sesi pada tanggal itu")
    args = ap.parse_args(argv)
    if args.cek:
        baris = cek_konfigurasi()
        print("\n".join(baris))
        return 1 if any(b.startswith("GAGAL") for b in baris) else 0
    try:
        sesi = list(args.sesi or [])
        if args.tanggal:
            sesi += _sesi_tanggal(args.tanggal)
    except GDriveError as e:
        print(f"GAGAL: {e}")
        return 1
    if not sesi:
        ap.error("isi --sesi, --tanggal, atau --cek")
    gagal = 0
    for s in sesi:
        h = unggah_dan_perbarui_laporan(s)
        print(f"[{h['status'].upper()}] {s}: {h['pesan']}" + (f" -> {h['tujuan']}" if h["tujuan"] else ""))
        if h.get("laporan"):
            print(f"   laporan: [{h['laporan']['status'].upper()}] {h['laporan']['pesan']}")
        ls = h.get("laporan_sesi")
        if ls and (ls["dihapus"] or ls["ditambah"]):
            print(f"   isi laporan sesi diperbarui: {ls['dihapus']} butir Drive lama dihapus, {ls['ditambah']} butir baru"
                  + (" -> kini: Proses berjalan lancar" if ls["lancar"] else ""))
        for p in h["peringatan"]:
            print(f"   PERINGATAN: {p}")
        gagal += h["status"] == "gagal"
    return 1 if gagal else 0


if __name__ == "__main__":
    metrik.atur_folder(ROOT / "logs")      # hanya saat dijalankan sebagai program (tes memanggil main() langsung)
    sys.exit(main())
