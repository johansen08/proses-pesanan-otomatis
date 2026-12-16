"""Pemutus arus (circuit breaker) untuk request ke Jubelio.

Latar belakang (insiden 2026-12-15 10.00-10.40): Jubelio membalas HTTP 500/503 dan timeout 120 detik
beruntun, sementara 5 pekerja paralel + pembuat picklist terus mengirim request -> 13 picklist
terhenti di tengah jalan dan TIPE 1 molor menjadi 70 menit.

Cara kerja (satu instance per `proses_label.Klien`, aman dipakai banyak thread):
- TUTUP  : normal. Setiap hasil dicatat di jendela geser `JENDELA_S` detik. Kalau galat server
           (HTTP 5xx / koneksi timeout) >= `AMBANG` DAN >= separuh request di jendela itu -> BUKA.
- BUKA   : semua request menunggu `jeda` detik (20, 40, 80, maks 120 - berlipat tiap kali dibuka lagi
           tanpa sempat pulih). Tidak ada request baru yang dikirim selama jeda.
- SETENGAH: sesudah jeda hanya `MAKS_SAAT_SAKIT` request bersamaan (bukan 5+) sebagai uji coba, dan
           request baca (idempoten) memakai timeout pendek `TIMEOUT_SAAT_SAKIT_S`. Satu sukses -> TUTUP,
           satu galat -> BUKA lagi dengan jeda lebih panjang.

Galat data (HTTP 500 berisi kode 23505 = data ganda) bukan tanda server sakit, jadi tidak dihitung.
Pemutus hanya memperlambat/membatasi request; tidak pernah menggagalkan request sendiri."""
from __future__ import annotations

import logging
import threading
import time
from collections import deque

import jaringan
import metrik

log = logging.getLogger("sku-spesial")

AMBANG = 5                  # jumlah galat server dalam jendela untuk membuka pemutus
RASIO_MIN = 0.5             # ...dan minimal separuh request di jendela itu galat
JENDELA_S = 60
JEDA_AWAL_S = 20
JEDA_MAKS_S = 120
MAKS_SAAT_SAKIT = 2         # request bersamaan selagi uji coba pemulihan
TIMEOUT_SAAT_SAKIT_S = 30   # timeout request baca selagi server sakit (bawaan 60-180 dtk)

TUTUP, BUKA, SETENGAH = "tutup", "buka", "setengah"

# Kode galat data/aplikasi (bukan tanda server sakit): unique violation.
KODE_BUKAN_SERVER_SAKIT = ("23505",)


def galat_server(r) -> bool:
    """True kalau respons `r` menandakan server Jubelio bermasalah (HTTP >= 500, kecuali galat data)."""
    status = getattr(r, "status_code", 0) or 0
    if status < 500:
        return False
    try:
        teks = r.text or ""
    except Exception:       # noqa: BLE001 - tiruan/respons tanpa body
        teks = ""
    return not any(kode in teks for kode in KODE_BUKAN_SERVER_SAKIT)


class PemutusArus:
    def __init__(self, *, nama: str = "Jubelio", ambang: int = AMBANG, rasio_min: float = RASIO_MIN,
                 jendela_s: float = JENDELA_S, jeda_awal_s: float = JEDA_AWAL_S,
                 jeda_maks_s: float = JEDA_MAKS_S, maks_saat_sakit: int = MAKS_SAAT_SAKIT,
                 jam=time.monotonic, tidur=time.sleep):
        self.nama = nama
        self.ambang, self.rasio_min, self.jendela_s = ambang, rasio_min, jendela_s
        self.jeda_awal_s, self.jeda_maks_s = jeda_awal_s, jeda_maks_s
        self.jam, self.tidur = jam, tidur
        self.state = TUTUP
        self.jumlah_buka = 0            # berapa kali dibuka berturut-turut tanpa sempat pulih
        self.total_buka = 0             # statistik seluruh umur instance
        self._buka_hingga = 0.0
        self._mulai_sakit = 0.0
        self._peristiwa: deque[tuple[float, bool]] = deque()    # (waktu, galat?)
        self._lock = threading.Lock()
        self._maks_sakit = max(1, maks_saat_sakit)
        self._slot = threading.BoundedSemaphore(self._maks_sakit)

    @property
    def sakit(self) -> bool:
        return self.state != TUTUP

    # ---------------------------------------------------------------- pencatatan
    def _pangkas(self, sekarang: float) -> None:
        while self._peristiwa and sekarang - self._peristiwa[0][0] > self.jendela_s:
            self._peristiwa.popleft()

    def _buka(self, sekarang: float, alasan: str) -> None:
        self.jumlah_buka += 1
        self.total_buka += 1
        jeda = min(self.jeda_awal_s * (2 ** (self.jumlah_buka - 1)), self.jeda_maks_s)
        if self.state == TUTUP:
            self._mulai_sakit = sekarang
        self.state = BUKA
        self._buka_hingga = sekarang + jeda
        log.warning("  PEMUTUS ARUS %s: %s -> semua request ditahan %.0f detik, sesudahnya dibatasi "
                    "maks %d bersamaan (pembukaan ke-%d)", self.nama, alasan, jeda,
                    self._maks_sakit, self.jumlah_buka)
        metrik.catat("pemutus", "buka", jeda, ok=False, layanan=self.nama, pembukaan_ke=self.jumlah_buka,
                     alasan=alasan[:120])

    def _catat(self, galat: bool) -> None:
        with self._lock:
            sekarang = self.jam()
            if self.state == BUKA:
                return                  # sisa request yang sudah terbang sebelum dibuka
            if self.state == SETENGAH:
                if galat:
                    self._buka(sekarang, "uji coba pemulihan masih gagal")
                else:
                    lama = sekarang - self._mulai_sakit
                    self.state = TUTUP
                    self.jumlah_buka = 0
                    self._peristiwa.clear()
                    log.info("  PEMUTUS ARUS %s: server pulih setelah %.0f detik - kembali normal",
                             self.nama, lama)
                    metrik.catat("pemutus", "pulih", lama, layanan=self.nama)
                return
            self._peristiwa.append((sekarang, galat))
            self._pangkas(sekarang)
            n_galat = sum(1 for _, g in self._peristiwa if g)
            if galat and n_galat >= self.ambang and n_galat >= self.rasio_min * len(self._peristiwa):
                self._buka(sekarang, f"{n_galat} dari {len(self._peristiwa)} request terakhir "
                                     f"({self.jendela_s:.0f} dtk) galat server/timeout")

    # ------------------------------------------------------------------ gerbang
    def _masuk(self) -> bool:
        """True kalau mengambil slot uji coba (harus dilepas lewat _keluar)."""
        with self._lock:
            if self.state == TUTUP:
                return False
            sisa = self._buka_hingga - self.jam() if self.state == BUKA else 0.0
        if sisa > 0:
            self.tidur(sisa)
        with self._lock:
            if self.state == BUKA:
                self.state = SETENGAH
        self._slot.acquire()
        return True

    def jalankan(self, panggil, galat_bila=galat_server):
        """Jalankan `panggil()` (1 request) lewat pemutus. `galat_bila(hasil)` menentukan apakah hasil
        yang dikembalikan termasuk galat server. Exception jaringan (timeout/koneksi) dihitung galat dan
        dilempar ulang apa adanya."""
        ambil = self._masuk()
        try:
            try:
                hasil = panggil()
            except jaringan.GALAT_JARINGAN:
                self._catat(True)
                raise
            self._catat(bool(galat_bila(hasil)))
            return hasil
        finally:
            if ambil:
                self._slot.release()
