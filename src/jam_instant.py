"""Jam proses SPX Instant ("SPX Instant" & "SPX Instant Prioritas"). Instant harus disiapkan cepat begitu
diproses, jadi HANYA boleh diproses jam 08.00 sampai sebelum 15.00 WIB. Di luar itu (15.00-08.00) pesanannya
dilewati: tidak dibuatkan picklist & tidak diminta resinya, tetap di Siap Proses sampai jam 08.00."""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

JAM_MULAI = 8
JAM_SELESAI = 15
SUBFOLDER = "SPX_INSTANT"      # folder label SPX Instant di folder sesi
RENTANG = f"{JAM_MULAI:02d}.00-{JAM_SELESAI:02d}.00 WIB"


def boleh(sekarang: datetime | None = None) -> bool:
    """True kalau `sekarang` (bawaan: waktu WIB saat dipanggil) di dalam jam proses SPX Instant."""
    now = sekarang or datetime.now(ZoneInfo("Asia/Jakarta"))
    return JAM_MULAI <= now.hour < JAM_SELESAI
