"""Jendela pop up desktop "WAJIB CEK" (tkinter) - dijalankan wajib_cek.popup() di proses terpisah.

Dirancang supaya tidak bisa terlewat: selalu di atas, di tengah layar, kepala berwarna sesuai
tingkat urgensi (merah/oranye berkedip, hijau diam kalau aman), angka sangat besar, tombol
taskbar berkedip, dan bunyi alarm berulang untuk tingkat bahaya/gagal. Tombol "SUDAH SAYA CEK"
baru aktif setelah TUNGGU_TOMBOL_S detik dan tidak terikat tombol Enter (pengguna konsol yang
sedang menekan Enter tidak menutupnya tanpa membaca).
Menutup diri kalau sudah dikonfirmasi dari UI web atau ada hasil yang lebih baru.
Tanpa tkinter/gagal membuat jendela: jatuh ke MessageBox Windows.
"""
from __future__ import annotations

import logging
import threading

import wajib_cek

log = logging.getLogger("sku-spesial")

TUNGGU_TOMBOL_S = 3
JEDA_KEDIP_MS = 550
JEDA_CEK_MS = 1000
JEDA_ALARM_MS = 15000
MAKS_ALARM = 8              # 8 x 15 detik = 2 menit, sesudah itu diam (jendela tetap tampil)
LEBAR = 640
RUANG_BINGKAI = 110         # judul jendela + taskbar: sisa tinggi layar yang tidak boleh dipakai
# ukuran huruf (judul, angka), dicoba berurutan sampai jendela muat di layar
UKURAN = ((26, 54), (22, 40), (18, 28))

# (warna kepala, warna kedip)
WARNA = {"bahaya": ("#c40000", "#ff2a1f"), "gagal": ("#c40000", "#ff2a1f"),
         "waspada": ("#b45309", "#e8760c"), "aman": ("#17803d", "#17803d")}
LABEL_TOMBOL = "SUDAH SAYA CEK"


def teks_polos(data: dict) -> str:
    """Isi pop up sebagai teks (untuk MessageBox cadangan)."""
    baris = [data["pesan"], ""]
    for k in data["kartu"]:
        angka = "?" if k["angka"] is None else k["angka"]
        baris.append(f"{k['label']} ({k['tanggal']}): {angka}")
        if k["keterangan"]:
            baris.append(f"   {k['keterangan']}")
    if data["catatan"]:
        baris += ["", *data["catatan"]]
    return "\n".join(baris)


def keterangan_bawah(data: dict) -> str:
    teks = f"Proses {data.get('judul') or ''} selesai".replace("  ", " ")
    teks += f"  •  data Jubelio jam {data.get('jam', '-')}"
    if data.get("total") is not None:
        teks += f"  •  total Siap Proses: {data['total']}"
    return teks


def harus_ditutup(data: dict) -> bool:
    """True kalau sudah dikonfirmasi (mis. dari UI web) atau ada hasil yang LEBIH BARU
    (pop up lama tidak ditumpuk)."""
    if wajib_cek.sudah_dikonfirmasi(data["id"]):
        return True
    terbaru = wajib_cek.baca()
    return bool(terbaru and terbaru["id"] != data["id"] and terbaru["epoch"] > data["epoch"])


def bunyikan() -> None:
    """Bunyi alarm di thread lain (Beep memblokir)."""
    def _bunyi():
        try:
            import winsound
            for _ in range(3):
                winsound.Beep(1320, 180)
                winsound.Beep(880, 180)
        except Exception:      # noqa: BLE001 - suara hanya pelengkap
            pass
    threading.Thread(target=_bunyi, daemon=True).start()


def _kedip_taskbar(root) -> None:
    try:
        import ctypes
        from ctypes import wintypes

        class FLASHWINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("hwnd", wintypes.HWND),
                        ("dwFlags", wintypes.DWORD), ("uCount", wintypes.UINT),
                        ("dwTimeout", wintypes.DWORD)]

        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        # FLASHW_ALL | FLASHW_TIMERNOFG: berkedip sampai jendela dibawa ke depan
        info = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, 0x3 | 0xC, 0, 0)
        ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
    except Exception:          # noqa: BLE001
        pass


def buat_jendela(data: dict, bunyi=bunyikan, maks_tinggi: int | None = None):
    """Bangun jendela (belum mainloop). Atribut `tombol`, `angka`, `kepala` dipakai tes."""
    import tkinter as tk

    warna, warna_kedip = WARNA.get(data["level"], WARNA["bahaya"])
    genting = data["level"] != "aman"

    root = tk.Tk()
    root.title(wajib_cek.JUDUL_POPUP)
    root.configure(bg=warna)
    root.resizable(False, False)
    root.attributes("-topmost", True)
    hancurkan = root.destroy

    def tutup():
        # batalkan dulu timer (kedip/alarm/hitung mundur) supaya tidak menembak jendela mati
        for jadwal in root.tk.splitlist(root.tk.call("after", "info")):
            root.after_cancel(jadwal)
        hancurkan()

    root.destroy = tutup

    bingkai = tk.Frame(root, bg="#ffffff")
    bingkai.pack(padx=7, pady=7, fill="both", expand=True)

    kepala = tk.Frame(bingkai, bg=warna)
    kepala.pack(fill="x")
    judul = tk.Label(kepala, text=("⚠  " if genting else "✔  ") + wajib_cek.JUDUL_POPUP
                     + ("  ⚠" if genting else ""),
                     font=("Segoe UI", 26, "bold"), fg="#ffffff", bg=warna)
    judul.pack(pady=(8, 0))
    pesan = tk.Label(kepala, text=data["pesan"], font=("Segoe UI", 13, "bold"), fg="#ffffff",
                     bg=warna, wraplength=LEBAR - 50, justify="center")
    pesan.pack(pady=(0, 10), padx=12)

    baris = tk.Frame(bingkai, bg="#ffffff")
    baris.pack(fill="x", padx=14, pady=(12, 0))
    angka = []
    for i, k in enumerate(data["kartu"]):
        mendesak = k["angka"] is None or k["angka"] > 0
        tinta, latar = ("#c40000", "#fdecec") if mendesak else ("#17803d", "#e8f5ec")
        kotak = tk.Frame(baris, bg=latar, highlightbackground=tinta,
                         highlightcolor=tinta, highlightthickness=3)
        kotak.grid(row=0, column=i, sticky="nsew", padx=6)
        baris.columnconfigure(i, weight=1, uniform="kartu")
        tk.Label(kotak, text=f"TOTAL PESANAN\n{k['label']} ({k['tanggal']})",
                 font=("Segoe UI", 10, "bold"), fg="#151a24", bg=latar,
                 wraplength=LEBAR // 2 - 50).pack(pady=(8, 0), padx=6)
        nilai = tk.Label(kotak, text="?" if k["angka"] is None else str(k["angka"]),
                         font=("Segoe UI", 54, "bold"), fg=tinta, bg=latar)
        nilai.pack()
        angka.append(nilai)
        tk.Label(kotak, text=k["keterangan"], font=("Segoe UI", 10, "bold"), fg=tinta,
                 bg=latar, wraplength=LEBAR // 2 - 50).pack(pady=(0, 6))

    if data["catatan"]:
        tk.Label(bingkai, text="\n".join(f"• {c}" for c in data["catatan"]),
                 font=("Segoe UI", 10, "bold"), fg="#7a3d00", bg="#fff1cc", justify="left",
                 anchor="w", wraplength=LEBAR - 70, padx=10, pady=6
                 ).pack(fill="x", padx=20, pady=(10, 0))
    tk.Label(bingkai, text=keterangan_bawah(data), font=("Segoe UI", 9), fg="#667085",
             bg="#ffffff", wraplength=LEBAR - 40).pack(pady=(8, 0))

    def konfirmasi():
        wajib_cek.konfirmasi(data["id"])
        root.destroy()

    tombol = tk.Button(bingkai, font=("Segoe UI", 15, "bold"), fg="#ffffff", bg=warna,
                       activebackground=warna_kedip, activeforeground="#ffffff",
                       disabledforeground="#e6e8ec", relief="flat", cursor="hand2",
                       takefocus=False, command=konfirmasi)
    tombol.pack(fill="x", padx=20, pady=(8, 14), ipady=5)

    def hitung_mundur(sisa: int):
        if sisa > 0:
            tombol.configure(state="disabled", text=f"Baca dulu informasinya... ({sisa})")
            root.after(1000, hitung_mundur, sisa - 1)
        else:
            tombol.configure(state="normal", text=LABEL_TOMBOL)

    def tutup_x():
        # tombol X tidak melewati jeda baca
        if str(tombol["state"]) != "disabled":
            konfirmasi()

    root.protocol("WM_DELETE_WINDOW", tutup_x)

    def kedip(nyala: bool):
        w = warna_kedip if nyala else warna
        root.configure(bg=w if nyala else "#ffd400")
        for widget in (kepala, judul, pesan):
            widget.configure(bg=w)
        root.after(JEDA_KEDIP_MS, kedip, not nyala)

    def periksa():
        if harus_ditutup(data):
            root.destroy()
        else:
            root.after(JEDA_CEK_MS, periksa)

    def alarm(ke: int):
        bunyi()
        if data["level"] in ("bahaya", "gagal") and ke < MAKS_ALARM:
            root.after(JEDA_ALARM_MS, alarm, ke + 1)

    def tengah():
        tinggi_maks = (maks_tinggi or root.winfo_screenheight()) - RUANG_BINGKAI
        # layar pendek: kecilkan huruf besar supaya tombol tidak terpotong
        for ukuran_judul, ukuran_angka in UKURAN:
            judul.configure(font=("Segoe UI", ukuran_judul, "bold"))
            for nilai in angka:
                nilai.configure(font=("Segoe UI", ukuran_angka, "bold"))
            root.update_idletasks()
            if root.winfo_reqheight() <= tinggi_maks:
                break
        lebar, tinggi = max(LEBAR, root.winfo_reqwidth()), root.winfo_reqheight()
        x = max(0, (root.winfo_screenwidth() - lebar) // 2)
        y = max(0, (root.winfo_screenheight() - tinggi - RUANG_BINGKAI) // 2)
        root.geometry(f"{lebar}x{tinggi}+{x}+{y}")

    hitung_mundur(TUNGGU_TOMBOL_S)
    tengah()
    if genting:
        kedip(True)
        root.after(200, alarm, 1)
        root.after(300, _kedip_taskbar, root)
    root.after(JEDA_CEK_MS, periksa)
    root.lift()
    root.tombol, root.angka, root.kepala = tombol, angka, kepala
    return root


def _messagebox(data: dict) -> None:
    import ctypes
    # MB_OK | MB_ICONWARNING | MB_SYSTEMMODAL | MB_SETFOREGROUND | MB_TOPMOST
    ctypes.windll.user32.MessageBoxW(0, teks_polos(data), wajib_cek.JUDUL_POPUP,
                                     0x0 | 0x30 | 0x1000 | 0x10000 | 0x40000)
    wajib_cek.konfirmasi(data["id"])


def tampilkan(data: dict) -> None:
    """Tampilkan pop up; memblokir sampai ditutup."""
    try:
        try:     # teks tajam di layar dengan penskalaan Windows
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:      # noqa: BLE001
            pass
        buat_jendela(data).mainloop()
    except Exception as e:     # noqa: BLE001 - informasi wajib tetap sampai ke pengguna
        log.warning("Jendela %s gagal dibuat: %s", wajib_cek.JUDUL_POPUP, e)
        _messagebox(data)
