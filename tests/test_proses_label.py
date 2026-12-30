"""Uji proses_label.py dengan server Jubelio tiruan (tanpa akses internet).

Jalankan:  .venv\\Scripts\\python tests\\test_proses_label.py
Bagian yang memakai HTML label asli hanya jalan jika rekaman sniff 092943 masih ada.
"""
import logging
import json
import re
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import proses_label as pl  # noqa: E402
import jaringan  # noqa: E402

# tes TIDAK boleh menyentuh jaringan sungguhan: anggap koneksi selalu hidup
jaringan.probe_bawaan = lambda targets=None: True

REKAMAN = ROOT / "tests" / "fixtures" / "rekaman_report_jubelio.har"
SKU = "T01-BSBI-5"


class Resp:
    def __init__(self, status=200, data=None, content=None, headers=None):
        self.status_code = status
        self._data = data
        self.content = content if content is not None else json.dumps(data).encode()
        self.text = self.content.decode("utf-8", "ignore")
        self.headers = headers or {"content-type": "application/json"}

    def json(self):
        return self._data


class JubelioPalsu:
    """Meniru perilaku yang terlihat di rekaman 26-09-2026."""

    def __init__(self, html_label: str, tolak_sekali=True):
        self.html_label = html_label
        self.tolak_sekali = tolak_sekali
        self.log = []                                    # (method, path, body)
        self.orders = [
            {"salesorder_id": 9068214, "salesorder_no": "TT-A", "shipper": "J&T Express Hemat", "grand_total": "35900.0000", "total_qty": "1.0000"},
            {"salesorder_id": 9068180, "salesorder_no": "TT-B", "shipper": "J&T Express NEXT-DAY DELIVERY", "grand_total": "35900.0000", "total_qty": "1.0000"},
            {"salesorder_id": 9068161, "salesorder_no": "TT-C", "shipper": "J&T Express Hemat", "grand_total": "35900.0000", "total_qty": "1.0000"},
            {"salesorder_id": 9067835, "salesorder_no": "SP-D", "shipper": "SPX Hemat", "grand_total": "24042.0000", "total_qty": "1.0000"},
            {"salesorder_id": 9068999, "salesorder_no": "SP-KREATOR", "shipper": "SPX Hemat", "grand_total": "0.0000", "total_qty": "1.0000"},
            {"salesorder_id": 9067659, "salesorder_no": "TT-SUDAH-DIPAKAI", "shipper": "J&T Express Hemat", "grand_total": "35900.0000", "total_qty": "1.0000"},
            {"salesorder_id": 9060000, "salesorder_no": "TT-BUKAN-SPESIAL", "shipper": "J&T Express Hemat", "grand_total": "35900.0000", "total_qty": "1.0000"},
        ]
        self.picklist = None
        self.cek_picklist_setelah_selesai = 0
        self.cek_finish_pick = 0
        self.panggil_resi = 0
        self.info_dok = {}
        self.batal_ids = set()
        self.batal_hanya_di_detail = False      # respons resi belum ikut berubah status

    # ---------------------------------------------------------------- util
    def _catat(self, method, url, body):
        self.log.append((method, urlsplit(url).path, body))

    def get(self, url, params=None, headers=None, timeout=None, cookies=None):
        self._catat("GET", url, params)
        path = urlsplit(url).path
        if urlsplit(url).netloc.startswith("report") and path == "/":
            assert cookies == {"JB_OMNI_ACCESS_TOKEN": "TKN"}
            return Resp(content=self.html_label.encode(), headers={"content-type": "text/html"})
        if path.endswith("/info"):
            doc = path.split("/")[-2]
            self.info_dok[doc] = self.info_dok.get(doc, 0) + 1
            return Resp(202 if self.info_dok[doc] < 3 else 200, {})
        if "/documents/" in path:
            return Resp(content=b"%PDF-1.4 label palsu", headers={"content-type": "application/pdf"})
        assert headers and headers.get("authorization") == "TKN", path
        if path.endswith("ready-to-process/"):
            return Resp(data={"data": self.orders, "totalCount": len(self.orders)})
        m = re.search(r"sales/picklists/(\d+)$", path)
        if m:
            p = self.picklist
            if p["is_completed"]:
                self.cek_picklist_setelah_selesai += 1
                if self.cek_picklist_setelah_selesai >= 2:      # butuh waktu (merah -> hitam)
                    for i in p["items"]:
                        i["wms_status"], i["qty_picked"], i["bin_id"] = "FINISH_PICK", "1.0000", 14
            data = json.loads(json.dumps(p))
            data["is_completed"] = p["is_completed"] and self.cek_picklist_setelah_selesai >= 2
            return Resp(data=data)
        if "default-bin" in path:
            return Resp(data={"bin_id": 14, "location_id": -1, "bin_final_code": "LX-BX-KX-RX-1"})
        if path.endswith("finish-pick/"):
            self.cek_finish_pick += 1
            if not (self.picklist and self.picklist["is_completed"]) or self.cek_finish_pick < 2:
                return Resp(data={"data": [], "totalCount": 0})
            ids = {i["salesorder_id"] for i in self.picklist["items"]}
            data = [dict(o, picklist_no=self.picklist["picklist_no"]) for o in self.orders
                    if o["salesorder_id"] in ids]
            return Resp(data={"data": data, "totalCount": len(data)})
        if path.endswith("shipping-label/"):
            return Resp(data={"status": "ok", "url": "https://report-prod.jubelio.com/?&token=RPT",
                              "title": "Label Pengiriman"})
        m = re.search(r"sales/orders/(\d+)$", path)
        if m:
            batal = int(m.group(1)) in self.batal_ids
            return Resp(data={"salesorder_id": int(m.group(1)), "channel_status": "CANCELLED" if batal else
                              "AWAITING_SHIPMENT", "internal_status": "CANCELED" if batal else "PROCESSING"})
        raise AssertionError(f"GET tak dikenal {url}")

    def post(self, url, json=None, headers=None, timeout=None, cookies=None):
        self._catat("POST", url, json)
        path = urlsplit(url).path
        if urlsplit(url).netloc.startswith("report"):
            assert cookies == {"JB_OMNI_ACCESS_TOKEN": "TKN"}
            if path.endswith("/clients"):
                return Resp(data={"clientId": "c1"})
            if path.endswith("/parameters"):
                return Resp(data=[{"id": k, "value": v} for k, v in json["parameterValues"].items()])
            if path.endswith("/instances"):
                return Resp(201, {"instanceId": "i1"})
            if path.endswith("/documents"):
                return Resp(202, {"documentId": f"d{len(self.info_dok) + 1}"})
        assert headers.get("authorization") == "TKN", path
        if path.endswith("items-to-pick/"):
            return Resp(data=[{"salesorder_detail_id": 14500000 + i, "item_id": 9436, "location_id": -1,
                               "qty_ordered": "1.0000", "salesorder_id": i, "bundle_item_id": 0,
                               "package_detail_id": None, "package_id": None, "end_qty": "90.0000",
                               "item_full_name": f"{SKU} - Topi Baseball", "salesorder_no": "x"}
                              for i in json["ids"]])
        if path.endswith("wms/sales/picklists/"):
            if not json["is_completed"]:
                if 9067659 in json["salesorderIds"]:
                    if self.tolak_sekali:
                        # setelah ditolak, pesanan itu hilang dari Siap Proses (seperti di rekaman)
                        self.orders = [o for o in self.orders if o["salesorder_id"] != 9067659]
                    return Resp(500, {"statusCode": 500, "message": "An internal server error occurred",
                                      "code": "error: Pesanan sudah dipakai di transaksi lain. Pesanan: TT-SUDAH-DIPAKAI"})
                self.picklist = {"picklist_id": 154839, "picklist_no": "PICK-000154839", "note": None,
                                 "is_completed": False,
                                 "items": [{"picklist_detail_id": 13590000 + n, "item_id": x["item_id"],
                                            "location_id": -1, "qty_ordered": "1.0000", "qty_picked": "0.0000",
                                            "salesorder_detail_id": x["salesorder_detail_id"],
                                            "salesorder_id": x["salesorder_id"], "bundle_item_id": 0,
                                            "package_id": None, "package_detail_id": 0, "invoice_no": None,
                                            "wms_status": "PICK", "bin_id": None, "item_code": SKU}
                                           for n, x in enumerate(json["items"])]}
                self.orders = [o for o in self.orders if o["salesorder_id"] not in json["salesorderIds"]] + \
                    [o for o in self.orders if o["salesorder_id"] in json["salesorderIds"]]
            else:
                self.picklist["is_completed"] = True
            return Resp(data={"status": "ok", "data": {"picks": [
                {"picklist_id": 154839, "picklist_no": "PICK-000154839", "status": "ok"}], "invalidSO": []}})
        if path.endswith("shipper-pickup-time/"):
            return Resp(data=[{"shipper": "SPX Hemat", "timeSlots": []}])
        if path.endswith("shipments/orders/"):
            self.panggil_resi += 1
            return Resp(data=[{"salesorder_id": i, "salesorder_no": f"SO{i}",
                               "internal_status": "CANCELED" if i in self.batal_ids
                               and not self.batal_hanya_di_detail else "PROCESSING",
                               "tracking_no": f"JY{i}" if self.panggil_resi >= 3 and i not in self.batal_ids
                               else ""} for i in json["ids"]])
        raise AssertionError(f"POST tak dikenal {url}")


def _html_label() -> str:
    if REKAMAN.exists():
        har = json.loads(REKAMAN.read_text(encoding="utf-8"))
        for e in har["log"]["entries"]:
            t = e["response"]["content"].get("text") or ""
            if e["request"]["url"].startswith("https://report-prod.jubelio.com/?") and "Label Pengiriman" in t[:5000]:
                return t
    return ('<script>jQuery("#reportViewer").telerik_ReportViewer({"serviceUrl":"/api/reports/",'
            '"reportSource":{"report":"Label Pengiriman-x-3227","parameters":{"ids":["1"],'
            '"list":"[{\\"a\\":\\"});\\"}]"}},"viewMode":"PRINT_PREVIEW"});</script>')


def uji_report_source_sama_dengan_rekaman():
    if not REKAMAN.exists():
        print("  (lewati: rekaman tidak ada)")
        return
    har = json.loads(REKAMAN.read_text(encoding="utf-8"))
    E = har["log"]["entries"]
    param_req = [json.loads(e["request"]["postData"]["text"]) for e in E
                 if e["request"]["url"].endswith("/parameters") and e["request"].get("postData")]
    n = 0
    for e in E:
        if e["request"]["url"].startswith("https://report-prod.jubelio.com/?"):
            rs = pl._report_source(e["response"]["content"]["text"])
            assert {"report": rs["report"], "parameterValues": rs["parameters"]} in param_req
            n += 1
    assert n >= 2
    print(f"  {n} halaman report asli terbaca, sama persis dengan body /parameters yang dikirim web")


def uji_mode_uji_tidak_mengubah_apapun():
    j = JubelioPalsu(_html_label())
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    resi = {"TT-A", "TT-B", "TT-C", "SP-D", "SP-KREATOR", "TT-SUDAH-DIPAKAI"}
    hasil = pl.rencana(k, {SKU: sorted(resi)})
    assert all(m == "GET" for m, _, _ in j.log), j.log
    assert hasil[0]["pesanan"] == 5                     # kreator & bukan-spesial dibuang
    print("  mode uji: hanya GET, 5 pesanan akan diproses (kreator & bukan spesial dibuang)")


def uji_proses_lengkap():
    j = JubelioPalsu(_html_label())
    tidur = []
    k = pl.Klien("TKN", sesi=j, tidur=tidur.append)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        resi = sorted({"TT-A", "TT-B", "TT-C", "SP-D", "SP-KREATOR", "TT-SUDAH-DIPAKAI"})
        hasil = pl.proses(k, {SKU: resi}, d / "label", d / "riwayat.xlsx", {SKU: "A2-B2-2"})
        pl.tutup_riwayat()

        assert len(hasil) == 1 and hasil[0]["No Picklist"] == "PICK-000154839", hasil
        assert hasil[0]["Rak"] == "A2-B2-2" and hasil[0]["Durasi"].endswith("detik"), hasil
        assert hasil[0]["Total Pesanan"] == 4 and hasil[0]["Resi Keluar"] == 4, hasil
        pdf = Path(hasil[0]["File Label"])
        assert pdf.exists() and pdf.read_bytes().startswith(b"%PDF")
        assert pdf.name.startswith(f"PICK-000154839_SPESIAL_{SKU}_"), \
            f"nama file picklist SKU spesial harus memuat penanda SPESIAL: {pdf.name}"
        assert pdf.parent.name == pl.TAG_SPESIAL and pdf.parent.parent == d / "label", \
            f"label SKU spesial harus disimpan di subfolder {pl.TAG_SPESIAL}: {pdf}"

        posts = [(p, b) for m, p, b in j.log if m == "POST" and "core-api" in p]
        buat = [b for p, b in posts if p.endswith("wms/sales/picklists/") and not b["is_completed"]]
        assert len(buat) == 2 and 9067659 in buat[0]["salesorderIds"], "harus coba ulang setelah 500"
        assert sorted(buat[1]["salesorderIds"]) == [9067835, 9068161, 9068180, 9068214]
        assert set(buat[1]) == {"is_completed", "is_warehouse", "items", "merge_location", "picker_id",
                                "picklist_id", "picklist_no", "salesorderIds"}
        assert set(buat[1]["items"][0]) == {"salesorder_detail_id", "item_id", "location_id", "qty_ordered",
                                            "salesorder_id", "bundle_item_id", "package_detail_id", "package_id"}
        assert buat[1]["items"][0]["qty_ordered"] == 1 and buat[1]["items"][0]["package_id"] == 0

        selesai = [b for p, b in posts if p.endswith("wms/sales/picklists/") and b["is_completed"]]
        assert len(selesai) == 1
        assert set(selesai[0]) == {"is_completed", "is_warehouse", "items", "picklist_id", "picklist_no", "note"}
        assert set(selesai[0]["items"][0]) == {
            "bin_id", "bundle_item_id", "item_id", "location_id", "picklist_detail_id", "qty_ordered",
            "qty_picked", "salesorder_detail_id", "salesorder_id", "invoice_no", "update", "package_id",
            "package_detail_id"}
        assert selesai[0]["items"][0]["bin_id"] == 14 and selesai[0]["items"][0]["qty_picked"] == 1

        # urutan: selesaikan -> tunggu FINISH_PICK -> Picking>Selesai -> resi -> label
        urut = [p.rsplit("core-api/", 1)[-1] for m, p, _ in j.log if "core-api" in p]
        i_selesai = max(i for i, p in enumerate(urut) if p == "wms/sales/picklists/")
        assert "wms/sales/v2/orders/finish-pick/" in urut[i_selesai:]
        assert j.cek_picklist_setelah_selesai >= 2, "harus menunggu status FINISH_PICK"
        assert j.panggil_resi == 3, "harus mengulang minta resi sampai terisi"
        assert JEDA_RESI in tidur
        i_label = urut.index("reports/shipping-label/")
        assert i_label > max(i for i, p in enumerate(urut) if p == "wms/sales/shipments/orders/")

        from openpyxl import load_workbook
        ws = load_workbook(d / "riwayat.xlsx").active
        baris = list(ws.values)
        assert baris[0][:4] == ("Waktu", "SKU", "No Picklist", "Total Pesanan")
        assert baris[0][-1] == "Durasi" and baris[1][-1] == hasil[0]["Durasi"], baris
        assert baris[1][1:5] == (SKU, "PICK-000154839", 4, 4), baris[1]

        ws = load_workbook(d / "label" / pl.NAMA_DETAIL_SPESIAL).active
        detail = list(ws.values)
        assert detail[0] == tuple(pl.KOLOM_DETAIL_SPESIAL)
        assert len(detail) == 1 + 4, detail
        assert all(b[0] == "PICK-000154839" and b[1] == SKU for b in detail[1:]), detail
        assert sorted(b[2] for b in detail[1:]) == [f"SO{i}" for i in
                                                     sorted([9067835, 9068161, 9068180, 9068214])]
        assert sorted(b[3] for b in detail[1:]) == [f"JY{i}" for i in
                                                     sorted([9067835, 9068161, 9068180, 9068214])]
        assert not (d / "label" / pl.NAMA_DETAIL_BUKAN_SPESIAL).exists()
    print("  proses lengkap: 500 -> coba ulang, tunggu FINISH_PICK, 3x minta resi, PDF, riwayat & "
          "detail-resi-spesial tersimpan")


def uji_lanjutkan_picklist_terhenti():
    j = JubelioPalsu(_html_label())
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    j.picklist = {"picklist_id": 154839, "picklist_no": "PICK-000154839", "note": None, "is_completed": True,
                  "items": [{"picklist_detail_id": 1, "item_id": 9436, "location_id": -1, "qty_ordered": "1.0000",
                             "salesorder_detail_id": 5, "salesorder_id": 9068214, "bundle_item_id": 0,
                             "wms_status": "FINISH_PICK", "item_code": SKU}]}
    j.cek_picklist_setelah_selesai = 5
    with tempfile.TemporaryDirectory() as d:
        baris = pl.lanjutkan(k, "PICK-000154839", Path(d) / "label", Path(d) / "riwayat.xlsx")
    assert not any(m == "POST" and p.endswith("wms/sales/picklists/") for m, p, _ in j.log), \
        "picking yang sudah selesai tidak boleh dikirim ulang"
    assert baris["Resi Keluar"] == 1 and baris["File Label"]
    print("  lanjutkan: picklist sudah FINISH_PICK tidak diselesaikan ulang, langsung resi & label")


def _picklist_selesai(j, ids):
    j.picklist = {"picklist_id": 154839, "picklist_no": "PICK-000154839", "note": None, "is_completed": True,
                  "items": [{"picklist_detail_id": n, "item_id": 9436, "location_id": -1, "qty_ordered": "1.0000",
                             "salesorder_detail_id": n, "salesorder_id": i, "bundle_item_id": 0,
                             "wms_status": "FINISH_PICK", "item_code": SKU} for n, i in enumerate(ids)]}
    j.cek_picklist_setelah_selesai = 5


def uji_pesanan_batal_tidak_ditunggu():
    j = JubelioPalsu(_html_label())
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    _picklist_selesai(j, [9068214, 9068180])
    j.batal_ids = {9068180}
    with tempfile.TemporaryDirectory() as d:
        baris = pl.lanjutkan(k, "PICK-000154839", Path(d) / "label", Path(d) / "riwayat.xlsx")
    assert j.panggil_resi == 3, "pesanan batal tidak boleh ditunggu sampai batas waktu"
    assert baris["Resi Keluar"] == 1 and baris["File Label"], baris
    assert baris["Catatan"] == "batal, tidak dicetak: SO9068180", baris
    label = [b for m, p, b in j.log if p.endswith("shipping-label/")]
    assert label == [{"ids[0]": 9068214, "tz": "Asia/Jakarta"}], label
    print("  pesanan batal: tidak ditunggu, sisanya tetap dicetak, dihitung selesai")


def uji_picking_selesai_tidak_menunggu_item_request_cancel():
    """Insiden 2026-12-15: PICK-000217114 gagal dipulihkan karena item REQUEST_CANCEL ditunggu jadi FINISH_PICK."""
    def p(*status, selesai=True):
        return {"is_completed": selesai, "items": [{"wms_status": s} for s in status]}

    assert pl._picking_selesai(p("FINISH_PICK", "CANCELED", "REQUEST_CANCEL"))
    assert pl._picking_selesai(p("REQUEST_CANCEL", "CANCELED"))
    assert not pl._picking_selesai(p("FINISH_PICK", "PICK", "REQUEST_CANCEL"))
    assert not pl._picking_selesai(p("FINISH_PICK", "REQUEST_CANCEL", selesai=False))
    assert not pl._picking_selesai(p())
    print("  picking selesai: item REQUEST_CANCEL/CANCELED tidak ditunggu")


def uji_pesanan_batal_terlihat_di_detail():
    j = JubelioPalsu(_html_label())
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    _picklist_selesai(j, [9068214, 9068180])
    j.batal_ids, j.batal_hanya_di_detail = {9068180}, True
    j.panggil_resi = 2                                    # resi TT-A keluar di panggilan berikutnya
    lama, pl.TUNGGU_RESI_S = pl.TUNGGU_RESI_S, 0
    try:
        with tempfile.TemporaryDirectory() as d:
            baris = pl.lanjutkan(k, "PICK-000154839", Path(d) / "label", Path(d) / "riwayat.xlsx")
    finally:
        pl.TUNGGU_RESI_S = lama
    assert any(p.endswith("sales/orders/9068180") for m, p, _ in j.log), "harus cek detail pesanan"
    assert baris["Resi Keluar"] == 1 and baris["Catatan"] == "batal, tidak dicetak: SO9068180", baris
    print("  status batal hanya di detail pesanan: tetap dikenali setelah batas waktu")


def uji_pesanan_tanpa_resi_dicatat_peringatan():
    """Pesanan yang bukan batal tapi tidak kunjung dapat resi (mis. ada request cancel yang
    masih diproses) harus dicatat lewat peringatan_resi, bukan cuma masuk log biasa."""
    j = JubelioPalsu(_html_label())
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    _picklist_selesai(j, [9068214, 9068180])
    lama, pl.TUNGGU_RESI_S = pl.TUNGGU_RESI_S, 0
    pl.peringatan_resi._sesi.clear()
    try:
        with tempfile.TemporaryDirectory() as d:
            baris = pl.lanjutkan(k, "PICK-000154839", Path(d) / "label", Path(d) / "riwayat.xlsx")
    finally:
        pl.TUNGGU_RESI_S = lama
    assert baris["Catatan"] == "belum dapat resi: SO9068214, SO9068180", baris
    assert len(pl.peringatan_resi._sesi) == 1
    pesan = pl.peringatan_resi._sesi[0]
    assert "SO9068214" in pesan and "SO9068180" in pesan and "PICK-000154839" in pesan, pesan
    print("  pesanan tanpa resi (bukan batal): dicatat peringatan_resi untuk diinfokan ke CS")


def uji_lanjutkan_memperbarui_baris_excel_yang_terhenti():
    """Alur nyata: picklist TERHENTI sudah tercatat di riwayat & PICKLIST.xlsx, lalu --lanjut
    (gagal sekali, lalu berhasil) memperbarui baris itu - tidak menambah baris."""
    from openpyxl import load_workbook

    j = JubelioPalsu(_html_label())
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    _picklist_selesai(j, [9068214, 9068180])
    with tempfile.TemporaryDirectory() as d:
        sesi, riwayat = Path(d) / "label", Path(d) / "riwayat.xlsx"
        sesi.mkdir()
        for no in ("PICK-000154839", "PICK-000154840"):
            gagal = {"Waktu": "01-10-2026 08:00", "SKU": "AWAL-" + no[-2:], "No Picklist": no,
                     "Total Pesanan": 2, "Catatan": "TERHENTI: timeout"}
            pl.catat_riwayat(riwayat, gagal)
            pl.rekap_master_excel.catat(sesi, gagal)
        pl.tutup_riwayat()
        pl.rekap_master_excel._buku.clear()

        def isi():
            r = list(load_workbook(riwayat).active.values)
            p = load_workbook(sesi / "PICKLIST.xlsx").worksheets[0]
            return r, p, [p.cell(n, 12).value for n in (6, 7, 8)]

        with mock.patch.object(pl, "lanjutkan_picklist", side_effect=pl.ProsesError("410")):
            try:
                pl.lanjutkan(k, "PICK-000154839", sesi, riwayat)
            except pl.ProsesError:
                pass
            else:
                raise AssertionError("harus tetap melempar")
        pl.tutup_riwayat()
        r, p, nomor = isi()
        assert nomor == [154839, 154840, None] and len(r) == 3, (nomor, r)
        assert r[1][6] == "TERHENTI lagi: 410" and r[1][0] == "01-10-2026 08:00", r[1]

        pl.rekap_master_excel._buku.clear()
        baris = pl.lanjutkan(k, "PICK-000154839", sesi, riwayat)
        pl.tutup_riwayat()
        r, p, nomor = isi()
        assert nomor == [154839, 154840, None] and len(r) == 3, (nomor, r)
        assert r[1][:5] == ("01-10-2026 08:00", "AWAL-39", "PICK-000154839", 2, baris["Resi Keluar"]), r[1]
        assert r[1][5] == baris["File Label"] and not r[1][6] and r[2][6] == "TERHENTI: timeout", r
        assert p["N6"].value == baris["Resi Keluar"] and p["T6"].value == "AWAL-39"
        assert p["B7"].fill.fgColor.rgb == "FFFFFF00" and p["B6"].fill.fgColor.rgb != "FFFFFF00"
        pl.rekap_master_excel._buku.clear()
    print("  --lanjut: riwayat & PICKLIST.xlsx memperbarui baris picklist, tidak menambah baris")


def uji_lewati_jika_kurang_dari_3():
    j = JubelioPalsu(_html_label())
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    with tempfile.TemporaryDirectory() as d:
        hasil = pl.proses(k, {SKU: ["TT-A", "TT-B"]}, Path(d), Path(d) / "r.xlsx")
        assert not (Path(d) / "r.xlsx").exists(), "SKU dilewati tidak dicatat di riwayat"
    assert len(hasil) == 1 and hasil[0]["Catatan"].startswith("Dilewati"), hasil
    assert "No Picklist" not in hasil[0] and hasil[0]["Durasi"]
    assert not any(m == "POST" for m, _, _ in j.log)
    print("  < 3 pesanan: SKU dilewati tanpa membuat picklist")


def uji_shopee_pagi_dan_jnt_siang_disimpan_di_subfolder_sendiri():
    diterima = {}
    asli = (pl.ambil_pesanan_shopee_pagi, pl.ambil_pesanan_jnt_siang,
            pl._kelompok_per_blok, pl._proses_subkelompok)
    pl.ambil_pesanan_shopee_pagi = lambda k: []
    pl.ambil_pesanan_jnt_siang = lambda k, **kw: []
    pl._kelompok_per_blok = lambda *a, **kw: {}

    def stub(k, nama, label, sub, riwayat, folder, **kw):
        diterima[label] = kw.get("subfolder")
        return []
    pl._proses_subkelompok = stub
    try:
        pl.proses_shopee_pagi(None, Path("r.xlsx"), Path("f"))
        pl.proses_jnt_siang(None, Path("r.xlsx"), Path("f"))
    finally:
        (pl.ambil_pesanan_shopee_pagi, pl.ambil_pesanan_jnt_siang,
         pl._kelompok_per_blok, pl._proses_subkelompok) = asli
    assert diterima == {pl.LABEL_SHOPEE_PAGI: "SPX_PAGI", pl.LABEL_JNT_SIANG: "JNT_SIANG"}, diterima
    print("  Shopee Pagi -> subfolder SPX_PAGI, J&T Resi Siang -> subfolder JNT_SIANG")


def uji_nama_detail_per_kurir():
    f = pl.nama_detail_per_kurir
    assert f(pl.NAMA_DETAIL_SPESIAL, "SPESIAL") == "detail-resi-spesial.xlsx"
    assert f(pl.NAMA_DETAIL_SPESIAL, "JNT_SPESIAL") == "detail-resi-spesial-jnt.xlsx"
    assert f(pl.NAMA_DETAIL_SPESIAL, "SPX_SPESIAL") == "detail-resi-spesial-spx.xlsx"
    assert f(pl.NAMA_DETAIL_BUKAN_SPESIAL, "SPX_SPESIAL") == "detail-resi-bukan-spesial-spx.xlsx"
    assert f(pl.NAMA_DETAIL_SPESIAL, None) == "detail-resi-spesial.xlsx"
    print("  nama_detail_per_kurir: gabungan tetap polos, J&T/SPX diberi akhiran -jnt/-spx")


def uji_detail_resi_spesial_tercatat():
    j = JubelioPalsu(_html_label())
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    ids = [9068214, 9068180, 9068161, 9067835]
    _picklist_selesai(j, ids)
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d) / "label"
        pl.lanjutkan_picklist(k, 154839, "PICK-000154839", len(ids), SKU, folder, tag=pl.TAG_SPESIAL)
        pl.tutup_riwayat()
        from openpyxl import load_workbook
        ws = load_workbook(folder / pl.NAMA_DETAIL_SPESIAL).active
        baris = list(ws.values)
        assert baris[0] == tuple(pl.KOLOM_DETAIL_SPESIAL)
        assert len(baris) == 1 + len(ids), baris
        assert all(b[0] == "PICK-000154839" and b[1] == SKU for b in baris[1:]), baris
        assert sorted(b[2] for b in baris[1:]) == sorted(f"SO{i}" for i in ids)
        assert sorted(b[3] for b in baris[1:]) == sorted(f"JY{i}" for i in ids)
        assert not (folder / pl.NAMA_DETAIL_BUKAN_SPESIAL).exists()
    print("  detail-resi-spesial.xlsx: No Picklist/SKU/No Pesanan/No Resi tercatat saat resi keluar >= MIN_RESI")


def uji_detail_resi_bukan_spesial_saat_kurang_dari_min_resi():
    """4 resi awalnya diperkirakan spesial, tapi 2 di antaranya batal/request-cancel saat proses
    -> tinggal 2 yang benar-benar tercetak labelnya (< MIN_RESI) -> SKU gugur jadi tidak spesial,
    tapi baris yang tercetak tetap dicatat, ke file BEDA supaya bisa dipisah saat memilah resi fisik."""
    j = JubelioPalsu(_html_label())
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    ids = [9068214, 9068180, 9068161, 9067835]
    _picklist_selesai(j, ids)
    j.batal_ids = {9068180, 9068161}
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d) / "label"
        pl.lanjutkan_picklist(k, 154839, "PICK-000154839", len(ids), SKU, folder, tag=pl.TAG_SPESIAL)
        pl.tutup_riwayat()
        from openpyxl import load_workbook
        ws = load_workbook(folder / pl.NAMA_DETAIL_BUKAN_SPESIAL).active
        baris = list(ws.values)
        assert len(baris) == 1 + 2, baris
        assert sorted(b[2] for b in baris[1:]) == ["SO9067835", "SO9068214"]
        assert sorted(b[3] for b in baris[1:]) == ["JY9067835", "JY9068214"]
        assert not (folder / pl.NAMA_DETAIL_SPESIAL).exists()
    print("  detail-resi-bukan-spesial.xlsx: baris yang tercetak tetap dicatat walau SKU gugur (< MIN_RESI)")


def uji_pulihkan_picklist_tulis_ke_folder_pemulihan_sesi_asal_utuh():
    j = JubelioPalsu(_html_label())
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    ids = [9068214, 9068180, 9068161, 9067835]
    _picklist_selesai(j, ids)
    with tempfile.TemporaryDirectory() as d:
        asal = Path(d) / "label" / "2026-10-19" / "10"
        pl.lanjutkan_picklist(k, 154839, "PICK-000154839", len(ids), SKU, asal, tag=pl.TAG_SPESIAL)
        pl.tutup_riwayat()
        lama = list((asal / pl.TAG_SPESIAL).glob("PICK-000154839_*.pdf"))
        pulih = Path(d) / "label" / "2026-10-19" / "11-PEMULIHAN"
        pl.pulihkan_picklist(k, "PICK-000154839", pulih, Path(d) / "riwayat.xlsx",
                             nama=SKU, tag=pl.TAG_SPESIAL)
        pl.tutup_riwayat()
        assert len(lama) == 1 and lama[0].exists(), "sesi asal tidak boleh disentuh"
        baru = list((pulih / pl.TAG_SPESIAL).glob("PICK-000154839_*.pdf"))
        assert len(baru) == 1 and baru[0].exists(), baru
        from openpyxl import load_workbook
        baris = list(load_workbook(pulih / pl.NAMA_DETAIL_SPESIAL).active.values)
        assert len(baris) == 1 + len(ids), baris
        assert (pulih / "PICKLIST.xlsx").exists()
        assert len(list(load_workbook(asal / pl.NAMA_DETAIL_SPESIAL).active.values)) == 1 + len(ids)
    print("  pulihkan_picklist: PDF & Excel ke folder N-PEMULIHAN, sesi asal utuh")


class JubelioPalsuUrgent:
    """Server tiruan khusus skenario picklist urgent (lintas SKU). GTL-SiCepat juga meniru
    endpoint rak (zones-racks-combination + ready-to-process?combination[]=...) supaya
    _kelompok_per_blok() (pemecahan per BLOK, lihat SKENARIO_URGENT) ikut
    teruji, sama pola dengan JubelioPalsuReguler."""

    def __init__(self):
        self.log = []
        # 3 Lazada asli (source 4) + kebocoran channel lain yang sengaja diselipkan untuk
        # memastikan ambil_pesanan_channel menyaring ulang, bukan cuma percaya query API
        self.pesanan_lazada = [
            {"salesorder_id": 100 + i, "source": 4, "shipper": "J&T", "grand_total": "35900.0000"}
            for i in range(3)
        ] + [{"salesorder_id": 999, "source": 64, "shipper": "SPX",
              "grand_total": "35900.0000"}]     # Shopee nyelip
        # 200 Tokopedia asli (source 128, id 200-399) + 50 TikTok "Shop | Tokopedia"
        # (source 131076, id 400-449) - keduanya harus IKUT karena skenario ini tidak
        # difilter channel, cuma kurir.
        self.pesanan_gtl_sicepat = [
            {"salesorder_id": 200 + i, "salesorder_no": f"SO-GTL-{200 + i}", "source": 128,
             "shipper": "GTL", "grand_total": "35900.0000"}
            for i in range(200)
        ] + [{"salesorder_id": 400 + i, "salesorder_no": f"SO-SICEPAT-{400 + i}", "source": 131076,
              "shipper": "SiCepat", "grand_total": "35900.0000"} for i in range(50)]
        # Rak 1 pesanan 1 kombinasi unik (lintas id 200-449): BLOK-A = id 200-299 (100),
        # BLOK-B = id 300-369 (70), BLOK-C = id 370-419 (50, nyebrang Tokopedia/TikTok),
        # sisanya (id 420-449, 30) rak di luar BLOK_RAK -> harus jatuh ke LAINNYA.
        self.rak_gtl_sicepat = {}
        for i in range(200, 300):
            self.rak_gtl_sicepat[i] = f"A1-R{i}-1"
        for i in range(300, 370):
            self.rak_gtl_sicepat[i] = f"B1-R{i}-1"
        for i in range(370, 420):
            self.rak_gtl_sicepat[i] = f"C1-R{i}-1"
        for i in range(420, 450):
            self.rak_gtl_sicepat[i] = f"4C-R{i}-1"
        self.kombinasi_rak_gtl_sicepat = list(self.rak_gtl_sicepat.values())
        # JNE-LEX (kurir di luar J&T/SPX/GTL/SiCepat, lintas channel): 1 JNE Tokopedia asli
        # (source 128, seperti TP-... insiden 09/10/2026) + 1 LEX ID Shopee (source 64)
        self.pesanan_jne_lex = [
            {"salesorder_id": 500, "salesorder_no": "TP-JNE-500", "source": 128,
             "shipper": "JNE-MP JNE", "grand_total": "35900.0000"},
            {"salesorder_id": 501, "salesorder_no": "SP-LEX-501", "source": 64,
             "shipper": "LEX ID", "grand_total": "35900.0000"},
            # Lazada berkurir JNE/LEX (mis. masih ditahan jam tunda Lazada): TIDAK boleh ikut JNE-LEX
            {"salesorder_id": 502, "salesorder_no": "LZ-JNE-502", "source": 4,
             "shipper": "JNE-MP JNE", "grand_total": "35900.0000"},
            {"salesorder_id": 503, "salesorder_no": "LZ-LEX-503", "source": 4,
             "shipper": "LEX ID", "grand_total": "35900.0000"},
        ]
        self.pesanan_instant: list[dict] = []     # diisi tes SPX Instant
        self.picklist_no = 0
        self.stok_kosong_ids: set[int] = set()

    def get(self, url, params=None, headers=None, timeout=None, cookies=None):
        self.log.append(("GET", url, params))
        assert headers.get("authorization") == "TKN"
        if url.endswith("ready-to-process/") and params.get("couriers[0]") == "spx instant":
            assert "channel_ids[0]" not in params and "order_type[0]" not in params, \
                "SPX Instant: tanpa filter channel & tipe pesanan supaya tidak ada yang terbuang"
            return Resp(data={"data": self.pesanan_instant, "totalCount": len(self.pesanan_instant)})
        if url.endswith("zones-racks-combination"):
            assert params.get("status") == "PAID" and params.get("combination_type") == "racks"
            data = [{"combination": c} for c in self.kombinasi_rak_gtl_sicepat]
            return Resp(data={"data": data, "totalCount": len(data)})
        if url.endswith("ready-to-process/"):
            combos = {v for kk, v in params.items() if kk.startswith("combination[")}
            if combos:
                assert "channel_ids[0]" not in params, \
                    "GTL/SiCepat urgent lintas channel -> jangan difilter channel_ids"
                assert params.get("couriers[0]") == "gtl" and params.get("couriers[1]") == "sicepat"
                cocok = [so for so, c in self.rak_gtl_sicepat.items() if c in combos]
                return Resp(data={"data": [{"salesorder_id": so} for so in cocok],
                                  "totalCount": len(cocok)})
            assert params.get("sort_by") == "transaction_date" and params.get("sort_direction") == "ASC", \
                "resi terlama harus diambil duluan, supaya masuk picklist pertama kalau dipecah"
            assert "order_type[0]" not in params, \
                "Lazada/GTL-SiCepat urgent tidak pakai SPX atau Shopee -> jangan pakai filter tipe"
            if params.get("channel_ids[0]") == 4:
                data = self.pesanan_lazada
            elif params.get("couriers[0]") == "jne":
                assert "channel_ids[0]" not in params, "JNE-LEX lintas channel -> tanpa channel_ids"
                assert params.get("couriers[1]") == "lex" and "couriers[2]" not in params
                data = self.pesanan_jne_lex
            else:
                assert "channel_ids[0]" not in params, \
                    "GTL/SiCepat urgent lintas channel -> jangan difilter channel_ids"
                assert params.get("couriers[0]") == "gtl" and params.get("couriers[1]") == "sicepat"
                data = self.pesanan_gtl_sicepat
            return Resp(data={"data": data, "totalCount": len(data)})
        raise AssertionError(f"GET tak dikenal {url}")

    def post(self, url, json=None, headers=None, timeout=None, cookies=None):
        self.log.append(("POST", url, json))
        assert headers.get("authorization") == "TKN"
        if url.endswith("items-to-pick/"):
            return Resp(data=[{"salesorder_detail_id": 9000 + i, "item_id": 1, "location_id": -1,
                               "qty_ordered": "1.0000", "salesorder_id": i, "bundle_item_id": 0,
                               "package_detail_id": None, "package_id": None, "end_qty": "999.0000",
                               "item_full_name": "X", "salesorder_no": f"SO{i}"} for i in json["ids"]])
        if url.endswith("wms/sales/empty-stock"):
            self.stok_kosong_ids |= set(json["salesorder_ids"])
            return Resp(data={"status": "ok"})
        if url.endswith("wms/sales/picklists/"):
            self.picklist_no += 1
            no = f"PICK-{900000 + self.picklist_no}"
            return Resp(data={"status": "ok", "data": {
                "picks": [{"picklist_id": self.picklist_no, "picklist_no": no, "status": "ok"}],
                "invalidSO": []}})
        raise AssertionError(f"POST tak dikenal {url}")


def uji_ambil_pesanan_channel_resi_terlama_masuk_batch_pertama():
    # Terbukti dari sniff 29-09-2026 15:47 (sort_direction=ASC di web Jubelio -> transaction_date
    # menaik/terlama dulu): kalau totalnya > 200 dan dipecah bagi_batch(), resi terlama harus
    # selalu ada di batch pertama (picklist pertama), bukan tertahan di batch belakangan.
    class JubelioPalsuUrut:
        def get(self, url, params=None, headers=None, timeout=None, cookies=None):
            assert params.get("sort_direction") == "ASC"
            # API sudah mengurutkan ASC di server; klien tinggal percaya urutan responsnya
            data = [{"salesorder_id": i, "source": pl.CHANNEL_ID_LAZADA, "grand_total": "35900.0000",
                     "transaction_date": f"2026-09-29T{6 + i // 40:02d}:00:00Z"}
                    for i in range(250)]     # id 0 = terlama (jam 06), id 249 = terbaru
            return Resp(data={"data": data, "totalCount": len(data)})

    k = pl.Klien("TKN", sesi=JubelioPalsuUrut(), tidur=lambda s: None)
    pesanan = pl.ambil_pesanan_channel(k, [pl.CHANNEL_ID_LAZADA])
    batch = pl.bagi_batch([o["salesorder_id"] for o in pesanan])
    assert batch[0] == list(range(200)), "200 resi terlama harus di picklist pertama"
    assert batch[1] == list(range(200, 250)), "50 resi terbaru baru di picklist kedua"
    print("  250 resi (id 0 = terlama) -> batch pertama isinya id 0-199 (terlama), "
          "bukan tercampur/id terbaru duluan")


def uji_ambil_pesanan_channel_nilai_0_hanya_dibuang_untuk_tiktok_shop():
    # TT-586350230929114342-67824 (01-10-2026): pesanan TikTok Shop nilai 0 lolos sampai
    # finish-pick karena ambil_pesanan_channel() belum memfilternya. Aturan dikonfirmasi user:
    # nilai 0/kosong cuma berarti sampel/kreator utk channel TikTok Shop ("Shop | Tokopedia",
    # source 131076) - Shopee/Lazada/channel lain nilai kecil (bahkan 0) tetap pesanan
    # sungguhan, jangan ikut dibuang.
    class JubelioPalsuCampur:
        def get(self, url, params=None, headers=None, timeout=None, cookies=None):
            data = [
                {"salesorder_id": 1, "salesorder_no": "TT-SAMPEL", "source": pl.CHANNEL_ID_TIKTOK_SHOP, "grand_total": "0.0000"},
                {"salesorder_id": 2, "salesorder_no": "TT-SAMPEL-KOSONG", "source": pl.CHANNEL_ID_TIKTOK_SHOP, "grand_total": None},
                {"salesorder_id": 3, "salesorder_no": "TT-ASLI", "source": pl.CHANNEL_ID_TIKTOK_SHOP, "grand_total": "35900.0000"},
                {"salesorder_id": 4, "salesorder_no": "SP-NILAI-0", "source": pl.CHANNEL_ID_SHOPEE, "grand_total": "0.0000"},
                {"salesorder_id": 5, "salesorder_no": "LZ-NILAI-0", "source": pl.CHANNEL_ID_LAZADA, "grand_total": "0.0000"},
            ]
            return Resp(data={"data": data, "totalCount": len(data)})

    k = pl.Klien("TKN", sesi=JubelioPalsuCampur(), tidur=lambda s: None)
    pesanan = pl.ambil_pesanan_channel(k)
    assert {o["salesorder_no"] for o in pesanan} == {"TT-ASLI", "SP-NILAI-0", "LZ-NILAI-0"}, pesanan
    print("  TT-SAMPEL & TT-SAMPEL-KOSONG (TikTok Shop, nilai 0/kosong) dibuang; SP-NILAI-0 & "
          "LZ-NILAI-0 (channel lain, nilai 0) TETAP diproses - bukan sampel")


def uji_ambil_pesanan_sampel_hanya_ambil_tiktok_shop_nilai_0():
    # Kebalikan dari ambil_pesanan_channel(): ambil_pesanan_sampel() HARUS cuma mengambil
    # pesanan yang dibuang di sana (TikTok Shop nilai 0/kosong), supaya pesanan itu sekarang
    # masuk picklist sampel-nya sendiri, bukan hilang sama sekali.
    class JubelioPalsuCampur:
        def get(self, url, params=None, headers=None, timeout=None, cookies=None):
            assert params.get("channel_ids[0]") == pl.CHANNEL_ID_TIKTOK_SHOP
            data = [
                {"salesorder_id": 1, "salesorder_no": "TT-SAMPEL", "source": pl.CHANNEL_ID_TIKTOK_SHOP, "grand_total": "0.0000"},
                {"salesorder_id": 2, "salesorder_no": "TT-SAMPEL-KOSONG", "source": pl.CHANNEL_ID_TIKTOK_SHOP, "grand_total": None},
                {"salesorder_id": 3, "salesorder_no": "TT-ASLI", "source": pl.CHANNEL_ID_TIKTOK_SHOP, "grand_total": "35900.0000"},
            ]
            return Resp(data={"data": data, "totalCount": len(data)})

    k = pl.Klien("TKN", sesi=JubelioPalsuCampur(), tidur=lambda s: None)
    pesanan = pl.ambil_pesanan_sampel(k)
    assert {o["salesorder_no"] for o in pesanan} == {"TT-SAMPEL", "TT-SAMPEL-KOSONG"}, pesanan
    print("  ambil_pesanan_sampel(): hanya TT-SAMPEL & TT-SAMPEL-KOSONG, TT-ASLI (nilai asli) tidak ikut")


def uji_proses_sampel_buat_1_picklist_dan_dilewati_kalau_kosong():
    class JubelioPalsuSampel:
        def get(self, url, params=None, headers=None, timeout=None, cookies=None):
            data = [
                {"salesorder_id": 1, "salesorder_no": "TT-SAMPEL-1", "source": pl.CHANNEL_ID_TIKTOK_SHOP, "grand_total": "0.0000"},
                {"salesorder_id": 2, "salesorder_no": "TT-SAMPEL-2", "source": pl.CHANNEL_ID_TIKTOK_SHOP, "grand_total": "0.0000"},
            ]
            return Resp(data={"data": data, "totalCount": len(data)})

        def post(self, url, json=None, headers=None, timeout=None, cookies=None):
            if url.endswith("items-to-pick/"):
                return Resp(data=[{"salesorder_detail_id": 9000 + i, "item_id": 1, "location_id": -1,
                                   "qty_ordered": "1.0000", "salesorder_id": i, "bundle_item_id": 0,
                                   "package_detail_id": None, "package_id": None, "end_qty": "999.0000",
                                   "item_full_name": "X", "salesorder_no": f"SO{i}"} for i in json["ids"]])
            if url.endswith("wms/sales/picklists/"):
                return Resp(data={"status": "ok", "data": {
                    "picks": [{"picklist_id": 1, "picklist_no": "PICK-000900001", "status": "ok"}],
                    "invalidSO": []}})
            raise AssertionError(f"POST tak dikenal {url}")

    panggilan = []
    asli = pl.lanjutkan_picklist

    def stub(k, pid, pno, jumlah, sku, folder_label, nama_file=None, subfolder=None):
        panggilan.append((pid, pno, jumlah, sku))
        return {"Waktu": "-", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah,
                "Resi Keluar": jumlah, "File Label": f"{pno}_{sku}_x.pdf", "Catatan": ""}
    pl.lanjutkan_picklist = stub
    try:
        k = pl.Klien("TKN", sesi=JubelioPalsuSampel(), tidur=lambda s: None)
        with tempfile.TemporaryDirectory() as d:
            riwayat = Path(d) / "riwayat.xlsx"
            hasil = pl.proses_sampel(k, riwayat, Path(d) / "label")
    finally:
        pl.lanjutkan_picklist = asli

    assert len(hasil) == 1 and hasil[0]["SKU"] == pl.LABEL_SAMPEL, hasil
    assert panggilan and panggilan[0][3] == pl.LABEL_SAMPEL, panggilan
    print("  proses_sampel(): 2 pesanan TikTok Shop nilai 0 -> 1 picklist SAMPEL-TIKTOK")

    class JubelioPalsuKosong:
        def get(self, url, params=None, headers=None, timeout=None, cookies=None):
            return Resp(data={"data": [], "totalCount": 0})

    k = pl.Klien("TKN", sesi=JubelioPalsuKosong(), tidur=lambda s: None)
    with tempfile.TemporaryDirectory() as d:
        hasil = pl.proses_sampel(k, Path(d) / "riwayat.xlsx", Path(d) / "label")
    assert hasil == [], hasil
    print("  proses_sampel(): tidak ada pesanan sampel -> dilewati, tidak ada picklist dibuat")


def uji_urgent_menyaring_channel_bocor_dan_membagi_batch():
    j = JubelioPalsuUrgent()
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)

    lazada = pl.ambil_pesanan_channel(k, [pl.CHANNEL_ID_LAZADA])
    assert [o["salesorder_id"] for o in lazada] == [100, 101, 102], lazada
    print("  Lazada: pesanan channel lain (Shopee) ikut kefilter API tapi dibuang lagi di kita")

    gtl_sicepat = pl.ambil_pesanan_channel(k, couriers=pl.KURIR_FILTER_URGENT_GTL_SICEPAT)
    assert len(gtl_sicepat) == 250
    assert {128, 131076} == {o["source"] for o in gtl_sicepat}
    print('  GTL/SiCepat: tidak difilter channel -> Tokopedia asli DAN "Shop | Tokopedia" '
          "(TikTok) sama-sama ikut, urgent-nya ditentukan kurir")

    # lanjutkan_picklist() (selesaikan picking -> resi -> label) sudah diuji lengkap lewat
    # uji_proses_lengkap(); di sini cukup pastikan proses_urgent() memanggilnya dengan label
    # yang benar (dipakai lanjutkan_picklist utk nama file & kolom SKU riwayat).
    panggilan = []
    asli = pl.lanjutkan_picklist

    def stub(k, pid, pno, jumlah, sku, folder_label, nama_file=None, subfolder=None):
        panggilan.append((pid, pno, jumlah, sku, folder_label, subfolder))
        return {"Waktu": "-", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah,
                "Resi Keluar": jumlah, "File Label": f"{pno}_{sku}_x.pdf", "Catatan": ""}
    pl.lanjutkan_picklist = stub
    try:
        with tempfile.TemporaryDirectory() as d:
            riwayat = Path(d) / "riwayat.xlsx"
            hasil = pl.proses_urgent(k, riwayat, Path(d) / "label")
            pl.tutup_riwayat()
            from openpyxl import load_workbook
            baris = list(load_workbook(riwayat).active.values)
    finally:
        pl.lanjutkan_picklist = asli

    label_gtl_sicepat = {"GTL-SICEPAT-BLOK-A", "GTL-SICEPAT-BLOK-B", "GTL-SICEPAT-BLOK-C",
                        "GTL-SICEPAT-LAINNYA"}
    semua_label = {"LAZADA", "JNE-LEX"} | label_gtl_sicepat
    assert all(sku in semua_label for _, _, _, sku, _, _ in panggilan), panggilan
    assert all(subfolder == pl.SUBFOLDER_URGENT for *_, subfolder in panggilan), panggilan
    print("  Lazada, GTL/SiCepat (semua blok) DAN JNE-LEX sama-sama disimpan di subfolder URGENT")
    per_channel = {}
    for h in hasil:
        per_channel.setdefault(h["SKU"], []).append(h)
    assert len(per_channel["LAZADA"]) == 1
    assert per_channel["LAZADA"][0]["Total Pesanan"] == 3
    assert per_channel["LAZADA"][0]["File Label"] == f"{per_channel['LAZADA'][0]['No Picklist']}_LAZADA_x.pdf"
    assert set(per_channel) == semua_label, \
        "GTL/SiCepat dipecah per blok (1/2/3/LAINNYA), masing-masing picklist sendiri"
    assert per_channel["GTL-SICEPAT-BLOK-A"][0]["Total Pesanan"] == 100, \
        "id 200-299 (blok A) -> BLOK-A"
    assert per_channel["GTL-SICEPAT-BLOK-B"][0]["Total Pesanan"] == 70, \
        "id 300-369 (blok B) -> BLOK-B"
    assert per_channel["GTL-SICEPAT-BLOK-C"][0]["Total Pesanan"] == 50, \
        "id 370-419 (blok C, nyebrang Tokopedia/TikTok) -> BLOK-C"
    assert per_channel["GTL-SICEPAT-LAINNYA"][0]["Total Pesanan"] == 30, \
        "id 420-449 (rak 4C, di luar BLOK_RAK) -> LAINNYA"
    assert len(per_channel["JNE-LEX"]) == 1 and per_channel["JNE-LEX"][0]["Total Pesanan"] == 2,         "JNE (Tokopedia asli) + LEX (Shopee) lintas channel -> 1 picklist gabungan JNE-LEX"
    assert [s[0] for s in pl.SKENARIO_URGENT] == [
        "SPX-Instant", "Lazada", "GTL-SiCepat-Spesial", "GTL-SiCepat", "JNE-LEX"], \
        "SPX Instant paling awal, Spesial GTL-SiCepat SEBELUM GTL-SiCepat per blok, JNE-LEX paling akhir"
    assert len(baris) == 1 + 5 + 1,         "1 Lazada + 4 picklist GTL/SiCepat (per blok) + 1 JNE-LEX tercatat di riwayat"
    print("  proses_urgent: 3 pesanan Lazada -> 1 picklist, 250 GTL/SiCepat -> 4 picklist "
          "per BLOK (100+70+50+30), nama file pakai label skenario+blok (mis. "
          "PICK-..._GTL-SICEPAT-BLOK-A_...)")

    # --channel: cuma jalankan 1 skenario
    skenario_lazada = [s for s in pl.SKENARIO_URGENT if s[0] == "Lazada"]
    pl.lanjutkan_picklist = stub
    try:
        with tempfile.TemporaryDirectory() as d:
            hasil = pl.proses_urgent(k, Path(d) / "riwayat.xlsx", Path(d) / "label", skenario_lazada)
    finally:
        pl.lanjutkan_picklist = asli
    assert {h["SKU"] for h in hasil} == {"LAZADA"}, hasil
    print("  skenario bisa dibatasi 1 channel saja (dipakai --channel)")

    skenario_jne_lex = [s for s in pl.SKENARIO_URGENT if s[0] == "JNE-LEX"]
    pl.lanjutkan_picklist = stub
    try:
        with tempfile.TemporaryDirectory() as d:
            hasil = pl.proses_urgent(k, Path(d) / "riwayat.xlsx", Path(d) / "label", skenario_jne_lex)
    finally:
        pl.lanjutkan_picklist = asli
    assert [(h["SKU"], h["Total Pesanan"]) for h in hasil] == [("JNE-LEX", 2)], hasil
    assert pl._ambil_pesanan_urgent(k, "JNE-LEX", None, pl.KURIR_FILTER_URGENT_JNE_LEX)         and {o["salesorder_id"] for o in pl._ambil_pesanan_urgent(
            k, "JNE-LEX", None, pl.KURIR_FILTER_URGENT_JNE_LEX)} == {500, 501}
    assert {o["salesorder_id"] for o in pl._ambil_pesanan_urgent(
        k, "Lazada", [pl.CHANNEL_ID_LAZADA], None)} == {100, 101, 102}, "skenario lain tidak terpengaruh"
    print("  --channel jne-lex: hanya picklist JNE-LEX (JNE Tokopedia asli + LEX Shopee, 2 pesanan); "
          "pesanan Lazada berkurir JNE/LEX TIDAK ikut (tetap milik picklist Lazada)")

    # tanpa jam tunda: jam pesan di atas cutoff Lazada/GTL pun tidak ditahan, sebelum jam 16
    import datetime as dt
    for o in j.pesanan_jne_lex:
        o["transaction_date"] = "2026-10-02T09:30:00Z"      # 16:30 WIB
    pakai, ditahan = pl._saring_jam_urgent(
        pl._ambil_pesanan_urgent(k, "JNE-LEX", None, pl.KURIR_FILTER_URGENT_JNE_LEX), None,
                                           dt.datetime(2026, 10, 2, 10, 0, tzinfo=pl.WIB))
    assert ditahan == 0 and len(pakai) == 2, (pakai, ditahan)
    print("  JNE-LEX tanpa jam tunda (jam_cutoff None): tidak pernah ditahan")


def _o_instant(i, shipper, **lain):
    return {"salesorder_id": i, "salesorder_no": f"SP-{i}", "source": 64, "shipper": shipper,
            "total_qty": "1.0000", "grand_total": "35900.0000",
            "transaction_date": "2026-10-02T09:30:00Z", **lain}


def uji_spx_instant_picklist_sendiri_di_subfolder_sendiri():
    """Skenario SPX-Instant: semua "SPX Instant"/"SPX Instant Prioritas" jadi 1 picklist di folder SPX_INSTANT,
    tanpa jam tunda; SPX lain yang bocor dari filter API tidak ikut."""
    j = JubelioPalsuUrgent()
    j.pesanan_instant = [_o_instant(600, "SPX Instant"), _o_instant(601, "SPX Instant Prioritas"),
                         _o_instant(602, "SPX Hemat"), _o_instant(603, "SPX Instant", total_qty="3.0000")]
    k = pl.Klien("TKN", sesi=j)
    skenario = [s for s in pl.SKENARIO_URGENT if s[0].lower() == "spx-instant"]
    panggilan = []

    def stub(k_, pid, pno, jumlah, label, folder_label, **kw):
        panggilan.append((label, jumlah, kw.get("subfolder")))
        return {"Waktu": "x", "SKU": label, "No Picklist": pno, "Total Pesanan": jumlah,
                "Resi Keluar": jumlah, "File Label": "x.pdf"}

    asli, pl.lanjutkan_picklist = pl.lanjutkan_picklist, stub
    try:
        with tempfile.TemporaryDirectory() as d:
            pl.proses_urgent(k, Path(d) / "riwayat.xlsx", Path(d) / "label", skenario)
            pl.tutup_riwayat()
    finally:
        pl.lanjutkan_picklist = asli
    assert panggilan == [("SPX-INSTANT", 3, pl.SUBFOLDER_SPX_INSTANT)], panggilan
    print("  SPX Instant: 1 picklist (termasuk Prioritas & multi qty) di folder SPX_INSTANT, SPX Hemat tidak ikut")


class _KlienTanpaSiapKirim:
    """Klien tiruan: request apa pun yang meminta resi / slot pickup langsung menggagalkan tes."""
    def __init__(self, pesanan: list[dict]):
        self.pesanan = {o["salesorder_id"]: o for o in pesanan}
        self.minta: list[list[int]] = []      # ids yang dikirim ke "siap kirim"

    def get(self, path, params=None):
        if path.startswith("sales/picklists/"):
            return {"picklist_no": "PICK-000000777", "picklist_id": 777,
                    "items": [{**o, "item_code": "X"} for o in self.pesanan.values()]}
        return dict(self.pesanan[int(path.rsplit("/", 1)[1])])

    def post(self, path, body=None, **kw):
        assert not any(self.pesanan[i]["shipper"].startswith("SPX Instant") for i in body["ids"]), \
            f"{path}: pesanan SPX Instant tidak boleh siap kirim ({body['ids']})"
        if path == "wms/sales/shipments/orders/":
            self.minta.append(sorted(body["ids"]))
            return [{"salesorder_id": i, "salesorder_no": self.pesanan[i]["salesorder_no"],
                     "tracking_no": f"SPXID{i}"} for i in body["ids"]]
        return {}

    def tidur(self, detik):
        raise AssertionError("tidak boleh menunggu resi")


def _jalankan_instant(k, fungsi):
    """Jalankan `fungsi(folder)` dengan picking & unduh label ditiru; kembalikan (hasil, id yang dicetak)."""
    cetak = []
    def unduh(k_, ids, tujuan, lazada=False):
        cetak.append(sorted(ids))
        return tujuan
    asli = pl.selesaikan_picking, pl.pesanan_selesai_pick, pl.unduh_label
    pl.selesaikan_picking = lambda *a: None
    pl.pesanan_selesai_pick = lambda k_, pno, jumlah: list(k.pesanan.values())
    pl.unduh_label = unduh
    try:
        with tempfile.TemporaryDirectory() as d:
            return fungsi(Path(d) / "label"), cetak
    finally:
        pl.selesaikan_picking, pl.pesanan_selesai_pick, pl.unduh_label = asli


def uji_spx_instant_hanya_cetak_label_tanpa_resi():
    """SPX Instant & Prioritas: label diunduh tanpa "siap kirim" (tidak ada request resi/slot pickup, tanpa
    menunggu); yang batal tidak dicetak; tidak dicatat sebagai tanpa resi."""
    k = _KlienTanpaSiapKirim([_o_instant(1, "SPX Instant"), _o_instant(2, "SPX Instant Prioritas"),
                              _o_instant(3, "SPX Instant", internal_status="CANCELED")])
    baris, cetak = _jalankan_instant(k, lambda folder: pl.lanjutkan_picklist(
        k, 777, "PICK-000000777", 3, "SPX-INSTANT", folder, subfolder=pl.SUBFOLDER_SPX_INSTANT))
    assert cetak == [[1, 2]] and k.minta == [], (cetak, k.minta)
    assert baris["Resi Keluar"] == 2 and baris["Tanpa Resi"] == [], baris
    assert "tanpa resi (belum siap kirim)" in baris["Catatan"], baris
    print("  SPX Instant: cetak label saja, tanpa resi; pesanan batal tidak dicetak")


def uji_spx_instant_campur_hanya_yang_lain_diminta_resi():
    """Picklist campuran (mis. dibuat manual): resi hanya diminta untuk yang bukan Instant, semua dicetak."""
    k = _KlienTanpaSiapKirim([_o_instant(1, "SPX Instant"), _o_instant(2, "SPX Hemat")])
    baris, cetak = _jalankan_instant(k, lambda folder: pl.lanjutkan_picklist(
        k, 777, "PICK-000000777", 2, "X", folder))
    assert cetak == [[1, 2]] and k.minta == [[2]] and baris["Resi Keluar"] == 2, (cetak, k.minta, baris)
    print("  picklist campuran: resi hanya untuk non-Instant")


def uji_spx_instant_pemulihan_dan_susulan_tanpa_resi():
    """Pemulihan sesi & resi susulan juga tidak pernah meminta resi pesanan Instant."""
    k = _KlienTanpaSiapKirim([_o_instant(1, "SPX Instant"), _o_instant(2, "SPX Instant Prioritas")])
    baris, cetak = _jalankan_instant(k, lambda folder: pl.pulihkan_picklist(
        k, "PICK-000000777", folder, folder / "r.xlsx", nama="SPX-INSTANT",
        subfolder=pl.SUBFOLDER_SPX_INSTANT, tulis=False))
    assert cetak == [[1, 2]] and k.minta == [] and baris["Resi Keluar"] == 2, (cetak, k.minta, baris)
    asli, pl._pesanan_picklist = pl._pesanan_picklist, \
        lambda k_, pno: {o["salesorder_no"]: o for o in k.pesanan.values()}
    try:
        hasil, cetak = _jalankan_instant(k, lambda folder: pl.resi_susulan(
            k, {"PICK-000000777": [o["salesorder_no"] for o in k.pesanan.values()]}, folder, True))
    finally:
        pl._pesanan_picklist = asli
    assert cetak == [] and k.minta == [] and hasil["label"] == [], (cetak, k.minta, hasil)
    print("  pemulihan & resi susulan: tidak ada permintaan resi Instant")


def uji_spx_instant_tidak_masuk_spesial_satuan_kombinasi_shopee():
    """Pesanan SPX Instant (jumlahnya cukup untuk spesial) tidak boleh ikut alur spesial (cari_pesanan/saring),
    satuan/kombinasi reguler, maupun Shopee Pagi."""
    data = [_o_instant(1, "SPX Hemat"), _o_instant(2, "SPX Instant"), _o_instant(3, "SPX Instant Prioritas"),
            _o_instant(4, "SPX Standard"), _o_instant(5, "SPX Instant", total_qty="2.0000")]

    class Sesi:
        def get(self, url, params=None, **kw):
            assert url.endswith("ready-to-process/"), url
            return Resp(data={"data": [dict(o) for o in data], "totalCount": len(data)})

    k = pl.Klien("TKN", sesi=Sesi())
    ids = lambda xs: sorted(o["salesorder_id"] for o in xs)   # noqa: E731
    for kurir in ("spx", None):
        assert ids(pl.cari_pesanan(k, "SKU-A", kurir)) == [1, 4], kurir
        assert ids(pl.ambil_pesanan_reguler(k, kurir)) == [1, 4], kurir
    pakai, buang = pl.saring([dict(o) for o in data[:4]], {f"SP-{i}" for i in range(1, 5)}, "spx")
    assert ids(pakai) == [1, 4] and len(buang) == 2, (pakai, buang)
    import datetime as dt
    pagi = pl.ambil_pesanan_shopee_pagi(k, jam=23, sekarang=dt.datetime(2026, 10, 2, 20, 0, tzinfo=pl.WIB))
    assert ids(pagi) == [1, 4], pagi
    print("  SPX Instant dibuang dari spesial, satuan/kombinasi reguler & Shopee Pagi")


def uji_urgent_jam_tunda_ditahan_lalu_lanjut_setelah_jam_16():
    import datetime as dt

    # Unit _saring_jam_urgent(): WIB 13:30 (<=14:00) lolos, WIB 14:30 (>14:00) ditahan,
    # tanpa transaction_date tidak pernah ditahan (lebih aman diproses daripada hilang).
    pesanan = [
        {"salesorder_id": 1, "transaction_date": "2026-10-02T06:30:00Z"},   # 13:30 WIB
        {"salesorder_id": 2, "transaction_date": "2026-10-02T07:30:00Z"},   # 14:30 WIB
        {"salesorder_id": 3},
    ]
    sebelum_jam_16 = dt.datetime(2026, 10, 2, 13, 0, 0, tzinfo=pl.WIB)
    pakai, ditahan = pl._saring_jam_urgent(pesanan, pl.JAM_CUTOFF_URGENT_LAZADA, sebelum_jam_16)
    assert ditahan == 1 and {o["salesorder_id"] for o in pakai} == {1, 3}, (pakai, ditahan)
    print("  Lazada jam 13:00: pesanan WIB 14:30 (di atas cutoff 14:00) ditahan, WIB 13:30 & "
          "tanpa transaction_date tetap diproses")

    # Setelah JAM_LANJUT_URGENT (16:00), cutoff diabaikan - semua pesanan (termasuk yang
    # tadinya ditahan) langsung diproses.
    setelah_jam_16 = dt.datetime(2026, 10, 2, 16, 0, 0, tzinfo=pl.WIB)
    pakai2, ditahan2 = pl._saring_jam_urgent(pesanan, pl.JAM_CUTOFF_URGENT_LAZADA, setelah_jam_16)
    assert ditahan2 == 0 and len(pakai2) == 3, (pakai2, ditahan2)
    print("  setelah jam 16:00: batas jam diabaikan, semua pesanan (termasuk yang tadinya "
          "ditahan) diproses")

    # Integrasi: proses_urgent() dengan JubelioPalsuUrgent, salah satu pesanan Lazada &
    # GTL/SiCepat diberi jam pesan di atas cutoff masing-masing.
    j = JubelioPalsuUrgent()
    j.pesanan_lazada[0]["transaction_date"] = "2026-10-02T07:30:00Z"   # 14:30 WIB -> ditahan
    j.pesanan_gtl_sicepat[0]["transaction_date"] = "2026-10-02T08:30:00Z"   # 15:30 WIB -> ditahan
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)

    panggilan = []
    asli = pl.lanjutkan_picklist

    def stub(k, pid, pno, jumlah, sku, folder_label, nama_file=None, subfolder=None):
        panggilan.append((pid, pno, jumlah, sku, folder_label))
        return {"Waktu": "-", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah,
                "Resi Keluar": jumlah, "File Label": f"{pno}_{sku}_x.pdf", "Catatan": ""}
    pl.lanjutkan_picklist = stub
    try:
        with tempfile.TemporaryDirectory() as d:
            hasil = pl.proses_urgent(k, Path(d) / "riwayat.xlsx", Path(d) / "label",
                                     sekarang=sebelum_jam_16)
    finally:
        pl.lanjutkan_picklist = asli
    per_sku = {h["SKU"]: h for h in hasil if h.get("No Picklist")}
    assert per_sku["LAZADA"]["Total Pesanan"] == 2, per_sku      # 3 - 1 ditahan
    assert sum(h["Total Pesanan"] for h in hasil
              if h["SKU"].startswith("GTL-SICEPAT")) == 249, hasil
    print("  proses_urgent() jam 13:00: 1 Lazada & 1 GTL/SiCepat ditahan, sisanya tetap jadi picklist")

    # Dipanggil lagi setelah jam 16:00 (mis. siklus TIPE 1 berikutnya) -> yang tadinya
    # ditahan ikut diproses, tanpa batas jam lagi.
    j2 = JubelioPalsuUrgent()
    j2.pesanan_lazada[0]["transaction_date"] = "2026-10-02T07:30:00Z"
    j2.pesanan_gtl_sicepat[0]["transaction_date"] = "2026-10-02T08:30:00Z"
    k2 = pl.Klien("TKN", sesi=j2, tidur=lambda s: None)
    pl.lanjutkan_picklist = stub
    try:
        with tempfile.TemporaryDirectory() as d:
            hasil2 = pl.proses_urgent(k2, Path(d) / "riwayat.xlsx", Path(d) / "label",
                                      sekarang=setelah_jam_16)
    finally:
        pl.lanjutkan_picklist = asli
    assert sum(h["Total Pesanan"] for h in hasil2 if h["SKU"] == "LAZADA") == 3, hasil2
    assert sum(h["Total Pesanan"] for h in hasil2
              if h["SKU"].startswith("GTL-SICEPAT")) == 250, hasil2
    print("  proses_urgent() jam 16:00: semua pesanan diproses, termasuk yang tadinya ditahan")


class JubelioPalsuReguler:
    """Server tiruan khusus skenario picklist sisa reguler (TikTok Shop & Shopee)."""

    def __init__(self):
        self.log = []
        # TikTok Shop (source 131076): SO-1..SO-5 total_qty 1 (calon 1 qty reguler),
        # SO-6 total_qty 2 (calon kombinasi). SO-1 & SO-2 "sudah" SKU spesial -> dikeluarkan.
        # + Shopee (source 64): SO-7 total_qty 3 (kombinasi), SO-8 total_qty 1 (1 qty reguler).
        # + kebocoran channel lain (source 4, Lazada) utk pastikan disaring ulang.
        # + SO-10 nilai 0 (sampel/kreator, mis. TT-586350230929114342-67824) -> harus
        # dikeluarkan ambil_pesanan_channel() sebelum sempat masuk pisah_reguler().
        self.pesanan = [
            {"salesorder_id": 1, "salesorder_no": "SO-1", "source": 131076, "total_qty": "1.0000", "grand_total": "35900.0000"},
            {"salesorder_id": 2, "salesorder_no": "SO-2", "source": 131076, "total_qty": "1.0000", "grand_total": "35900.0000"},
            {"salesorder_id": 3, "salesorder_no": "SO-3", "source": 131076, "total_qty": "1.0000", "grand_total": "35900.0000"},
            {"salesorder_id": 4, "salesorder_no": "SO-4", "source": 131076, "total_qty": "1.0000", "grand_total": "35900.0000"},
            {"salesorder_id": 5, "salesorder_no": "SO-5", "source": 131076, "total_qty": "1.0000", "grand_total": "35900.0000"},
            {"salesorder_id": 6, "salesorder_no": "SO-6", "source": 131076, "total_qty": "2.0000", "grand_total": "35900.0000"},
            {"salesorder_id": 7, "salesorder_no": "SO-7", "source": 64, "total_qty": "3.0000", "grand_total": "35900.0000"},
            {"salesorder_id": 8, "salesorder_no": "SO-8", "source": 64, "total_qty": "1.0000", "grand_total": "35900.0000"},
            {"salesorder_id": 9, "salesorder_no": "SO-9", "source": 4, "total_qty": "1.0000", "grand_total": "35900.0000"},
            {"salesorder_id": 10, "salesorder_no": "SO-10", "source": 131076, "total_qty": "1.0000", "grand_total": "0.0000"},
        ]
        # Rak per pesanan 1qty (SO-3/4/5/8): SO-3 blok A, SO-4 blok B, SO-8 blok C, SO-5 rak format
        # lama (bukan blok A-D) -> LAINNYA. Blok D sengaja tanpa pesanan -> tanpa picklist.
        self.rak = {3: "A1-1-1 /1", 4: "B1-2-2 /1", 5: "4C-D3-3", 8: "C2-4-4 /2",
                    # SO-6 (kombinasi): 2 rak beda tapi SAMA blok A -> BLOK-A. SO-7: blok A & B -> BLOK-AB.
                    6: "A1-1-1 /2 - A2-2-2 /1", 7: "A1-3-3 /1 - B1-4-4 /1"}
        self.kombinasi_rak = list(self.rak.values()) + ["A2-5-5 /1", "D1-6-6 /1"]
        self.picklist_no = 0

    def get(self, url, params=None, headers=None, timeout=None, cookies=None):
        self.log.append(("GET", url, params))
        assert headers.get("authorization") == "TKN"
        if url.endswith("zones-racks-combination"):
            assert params.get("status") == "PAID" and params.get("combination_type") == "racks"
            data = [{"combination": c} for c in self.kombinasi_rak]
            return Resp(data={"data": data, "totalCount": len(data)})
        if url.endswith("ready-to-process/"):
            combos = {v for kk, v in params.items() if kk.startswith("combination[")}
            if combos:
                data = [{"salesorder_id": so} for so, c in self.rak.items() if c in combos]
                return Resp(data={"data": data, "totalCount": len(data)})
            assert params.get("sort_by") == "transaction_date" and params.get("sort_direction") == "ASC", \
                "resi terlama harus diambil duluan, supaya masuk picklist pertama kalau dipecah"
            assert params.get("channel_ids[0]") == pl.CHANNEL_ID_TIKTOK_SHOP
            assert params.get("channel_ids[1]") == pl.CHANNEL_ID_TOKOPEDIA,                 "TP-... (Tokopedia asli, source 128) ikut reguler - insiden 09/10/2026"
            assert params.get("channel_ids[2]") == pl.CHANNEL_ID_SHOPEE
            assert params.get("couriers[0]") == "j&t" and params.get("couriers[1]") == "spx"
            assert [params[f"order_type[{i}]"] for i in range(len(pl.TIPE_PESANAN_FILTER))] \
                == pl.TIPE_PESANAN_FILTER, \
                "channel Shopee & kurir SPX -> pesanan kilat harus difilter"
            return Resp(data={"data": self.pesanan, "totalCount": len(self.pesanan)})
        raise AssertionError(f"GET tak dikenal {url}")

    def post(self, url, json=None, headers=None, timeout=None, cookies=None):
        self.log.append(("POST", url, json))
        assert headers.get("authorization") == "TKN"
        if url.endswith("items-to-pick/"):
            return Resp(data=[{"salesorder_detail_id": 9000 + i, "item_id": 1, "location_id": -1,
                               "qty_ordered": "1.0000", "salesorder_id": i, "bundle_item_id": 0,
                               "package_detail_id": None, "package_id": None, "end_qty": "999.0000",
                               "item_full_name": "X", "salesorder_no": f"SO{i}"} for i in json["ids"]])
        if url.endswith("wms/sales/picklists/"):
            self.picklist_no += 1
            no = f"PICK-{910000 + self.picklist_no}"
            return Resp(data={"status": "ok", "data": {
                "picks": [{"picklist_id": self.picklist_no, "picklist_no": no, "status": "ok"}],
                "invalidSO": []}})
        raise AssertionError(f"POST tak dikenal {url}")


class JubelioPalsuKombinasiRak:
    """Server tiruan endpoint zones-racks-combination, 2 halaman (page_size kecil) supaya
    paging ikut teruji."""

    def __init__(self, kombinasi: list[str], page_size: int = 2):
        self.kombinasi = kombinasi
        self.page_size = page_size
        self.log = []

    def get(self, url, params=None, headers=None, timeout=None, cookies=None):
        self.log.append(("GET", url, params))
        assert headers.get("authorization") == "TKN"
        assert url.endswith("zones-racks-combination")
        assert params.get("status") == "PAID"
        assert params.get("combination_type") == "racks"
        page = params["page"]
        awal = (page - 1) * self.page_size
        potongan = self.kombinasi[awal:awal + self.page_size]
        data = [{"combination": c} for c in potongan]
        return Resp(data={"data": data, "totalCount": len(self.kombinasi)})


def uji_ambil_kombinasi_rak_simpan_gabungan_buang_kosong():
    j = JubelioPalsuKombinasiRak(["A1-1-1 /1", "", "A1-2-1 /3 - A2-1-1 /4", "C2-5-2 /5", "B1-4-2 /1"])
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    assert pl.ambil_kombinasi_rak(k) == ["A1-1-1 /1", "A1-2-1 /3 - A2-1-1 /4", "C2-5-2 /5", "B1-4-2 /1"]
    assert len(j.log) == 3, "paging sampai habis"
    print("  ambil_kombinasi_rak: string kosong dibuang, gabungan (\" - \") disimpan, paging jalan")


def uji_blok_dari_kombinasi_format_rak_baru():
    # bentuk nomor rak asli dari Jubelio (09-12-2026)
    for rak, blok in [("A1-1-1 /1", "A"), ("A1-1-4 /2&3", "A"), ("A1-12-4 /1&2", "A"), ("B3-8-5 /6", "B"),
                      ("C9-9-9/9", "C"), ("D1-2-3 /4", "D"), ("A1-1-1 /1-2", "A"), ("a2-1-1 /1", "A")]:
        assert pl.blok_dari_kombinasi(rak) == blok, rak
    assert pl.blok_dari_kombinasi("A1-1-1 /1 - A2-4-1 /5") == "A", "gabungan 1 blok"
    assert pl.blok_dari_kombinasi("C2-4-1 /5 - A1-1-1 /1") == "AC", "campur blok -> gabungan urut abjad"
    assert pl.blok_dari_kombinasi("D1-1-1 /1 - B1-1-1 /1 - A1-1-1 /1 - C1-1-1 /1") == "ABCD"
    for rak in ("", "-", "2A-B1-1", "E1-1-1 /1", "AKSESORIS", "A1-1-1 /1 - 2A-B1-1"):
        assert pl.blok_dari_kombinasi(rak) is None, rak
    print("  blok_dari_kombinasi: huruf pertama = blok A-D; campur blok -> gabungan; format lama / tak dikenal -> None")


def uji_kelompokkan_kombinasi_per_blok():
    kombinasi = ["A1-1-1 /1", "A2-1-1 /3 - A1-2-1 /3", "A1-1-1 /1 - B1-4-2 /1", "B3-8-2 /1", "C2-4-3 /6",
                 "D1-1-1 /1", "2A-B1-1"]
    hasil = pl.kelompokkan_kombinasi_per_blok(kombinasi)
    assert list(hasil) == pl.BLOK_RAK == ["A", "B", "C", "D"], hasil
    assert hasil == {"A": ["A1-1-1 /1", "A2-1-1 /3 - A1-2-1 /3"], "B": ["B3-8-2 /1"], "C": ["C2-4-3 /6"],
                     "D": ["D1-1-1 /1"]}, hasil
    gabung = pl.kelompokkan_kombinasi_per_blok(kombinasi, gabungan=True)
    assert list(gabung) == ["A", "B", "C", "D", "AB", "AC", "AD", "BC", "BD", "CD",
                            "ABC", "ABD", "ACD", "BCD", "ABCD"], gabung
    assert gabung["AB"] == ["A1-1-1 /1 - B1-4-2 /1"] and gabung["A"] == hasil["A"], gabung
    print("  kelompokkan_kombinasi_per_blok: urutan A-D (+ gabungan blok kalau diminta), tak dikenal diabaikan")


class JubelioPalsuGrupRak:
    """Server tiruan ready-to-process khusus filter combination[] - tiap pesanan dipetakan ke
    1 kombinasi rak lewat `rak`, dicocokkan terhadap nilai combination[] yang dikirim."""

    def __init__(self, rak: dict[int, str]):
        self.rak = rak           # {salesorder_id: kombinasi}
        self.log = []

    def get(self, url, params=None, headers=None, timeout=None, cookies=None):
        self.log.append(("GET", url, dict(params)))
        assert headers.get("authorization") == "TKN"
        assert url.endswith("ready-to-process/")
        combos = {v for kk, v in params.items() if kk.startswith("combination[")}
        assert combos, "harus selalu ada combination[] saat dipanggil ambil_id_per_blok"
        cocok = [so for so, c in self.rak.items() if c in combos]
        return Resp(data={"data": [{"salesorder_id": so} for so in cocok],
                          "totalCount": len(cocok)})


def uji_metrik_buat_picklist_mencatat_nomor_picklist():
    import tempfile
    import metrik

    class Resp:
        status_code = 200
        text = "{}"

        def json(self):
            return {"data": {"picks": [{"picklist_id": 7, "picklist_no": "PICK-000999001"}]}}

    class KlienBuat:
        def post_mentah(self, *a, **kw):
            return Resp()

        def ada_picklist(self, *a, **kw):
            return False

    peringatan = pl.peringatan_picklist.periksa_nomor
    pl.peringatan_picklist.periksa_nomor = lambda *a, **kw: None   # tidak menyentuh logs/ asli
    folder = Path(tempfile.mkdtemp())
    metrik.atur_folder(folder)
    try:
        items = [{"salesorder_detail_id": 1, "item_id": 2, "location_id": 3, "qty_ordered": 1,
                  "salesorder_id": 10, "bundle_item_id": 0}]
        hasil = pl._kirim_picklist(KlienBuat(), items, [10], 1, "ulangi", diminta=1)
        assert hasil[1] == "PICK-000999001"
        buat = [x for x in metrik.baca(folder=folder) if x["jenis"] == "picklist" and x["nama"] == "buat"]
        assert len(buat) == 1 and buat[0]["ok"], buat
        assert buat[0]["ctx"].get("picklist") == "PICK-000999001", buat[0]
    finally:
        metrik.atur_folder(None)
        pl.peringatan_picklist.periksa_nomor = peringatan
    print("  metrik buat picklist: nomor PICK ikut tercatat (untuk analisis antrean)")


def uji_kombinasi_rak_diambil_sekali_per_klien():
    panggilan = []
    asli = pl.ambil_kombinasi_rak
    pl.ambil_kombinasi_rak = lambda k: (panggilan.append(1), ["A1-1-1 /1"])[1]
    try:
        k = pl.Klien("token")
        assert pl._kombinasi_rak_cache(k) == ["A1-1-1 /1"]
        assert pl._kombinasi_rak_cache(k) == ["A1-1-1 /1"]
        assert len(panggilan) == 1, "pengambilan kedua harus dari cache"
        assert len(pl._kombinasi_rak_cache(pl.Klien("token"))) == 1 and len(panggilan) == 2
    finally:
        pl.ambil_kombinasi_rak = asli
    print("  kombinasi rak: diambil sekali per Klien (satuan & kombinasi berbagi)")


def uji_ambil_id_per_blok_filter_dan_batching():
    # blok "A" sengaja punya 45 kombinasi (> MAKS_KOMBINASI_PER_PANGGILAN=40) supaya
    # batching ikut teruji - cuma 1 pesanan sungguhan nyangkut di kombinasi ke-45.
    kombinasi_a = [f"A1-{i}-1 /1" for i in range(45)]
    rak = {1: kombinasi_a[44], 2: "B1-2-2 /1", 3: "E1-1-1 /1"}
    kombinasi_per_blok = {"A": kombinasi_a, "B": ["B1-2-2 /1"], "C": [], "D": []}
    j = JubelioPalsuGrupRak(rak)
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)

    hasil = pl.ambil_id_per_blok(k, kombinasi_per_blok, pl.CHANNEL_IDS_REGULER, pl.KURIR_FILTER_REGULER)
    assert hasil == {"A": {1}, "B": {2}, "C": set(), "D": set()}, hasil
    panggilan_a = [p for p in j.log if {v for kk, v in p[2].items()
                                        if kk.startswith("combination[")} & set(kombinasi_a)]
    assert len(panggilan_a) == 2, "45 kombinasi / 40 per panggilan -> 2 panggilan utk blok A"
    assert any(params.get("channel_ids[0]") == pl.CHANNEL_ID_TIKTOK_SHOP
               and params.get("couriers[1]") == "spx" for _, _, params in j.log)
    assert any({kk for kk in params if kk.startswith("order_type[")} for _, _, params in j.log), \
        "kurir SPX ikut -> filter order_type (buang pengiriman kilat) harus ikut ditambahkan"
    print("  ambil_id_per_blok: filter combination[] cocok per blok, dibatch 40/panggilan, "
          "channel/kurir/tipe pesanan ikut diteruskan")


def uji_pisah_per_blok():
    # SO-1: live API (prioritas, walau Excel bilang lain); SO-2: hanya Excel (khas SKU bundling,
    # location_id API -1/virtual); SO-3: tidak ketemu -> LAINNYA
    pesanan = [{"salesorder_id": i, "salesorder_no": f"SO-{i}"} for i in (1, 2, 3)]
    hasil = pl.pisah_per_blok(pesanan, {"A": {1}}, {"SO-1": "C", "SO-2": "D"})
    assert list(hasil) == pl.BLOK_RAK + [pl.LABEL_RAK_LAINNYA], hasil
    assert {b: [o["salesorder_no"] for o in v] for b, v in hasil.items()} == {
        "A": ["SO-1"], "B": [], "C": [], "D": ["SO-2"], "LAINNYA": ["SO-3"]}, hasil
    # "LAINNYA" dari Excel = terbukti campur blok -> mengalahkan kecocokan live
    campur = pl.pisah_per_blok([{"salesorder_id": 1, "salesorder_no": "SO-1"}], {"C": {1}}, {"SO-1": "LAINNYA"})
    assert [o["salesorder_no"] for o in campur["LAINNYA"]] == ["SO-1"] and not campur["C"], campur
    print("  pisah_per_blok: live API prioritas, Excel fallback, sisa LAINNYA, urutan A-D + LAINNYA")


def uji_pisah_per_blok_gabungan_kombinasi():
    # SO-1: gabungan dari live; SO-2: Excel gabungan mengalahkan live 1 blok; SO-3: hanya Excel;
    # SO-4: Excel LAINNYA mengalahkan live gabungan
    pesanan = [{"salesorder_id": i, "salesorder_no": f"SO-{i}"} for i in (1, 2, 3, 4)]
    live = {"AB": {1, 4}, "A": {2}}
    excel = {"SO-2": "AC", "SO-3": "BCD", "SO-4": "LAINNYA"}
    hasil = pl.pisah_per_blok(pesanan, live, excel, gabungan=True)
    assert {b: [o["salesorder_no"] for o in v] for b, v in hasil.items() if v} == {
        "AB": ["SO-1"], "AC": ["SO-2"], "BCD": ["SO-3"], "LAINNYA": ["SO-4"]}, hasil
    # tanpa gabungan (satuan, Shopee Pagi, dst) campur blok tetap ke LAINNYA
    biasa = pl.pisah_per_blok(pesanan, {"A": {2}}, excel)
    assert [o["salesorder_no"] for o in biasa["LAINNYA"]] == ["SO-1", "SO-2", "SO-3", "SO-4"], biasa

    k = pl.Klien("TKN", sesi=JubelioPalsuGagalRak(), tidur=lambda s: None)  # rak gagal -> pakai Excel
    kelompok = pl._kelompok_per_blok(k, pesanan, excel, gabungan=True)
    assert list(kelompok) == ["BLOK-A", "BLOK-B", "BLOK-C", "BLOK-D", "BLOK-AC", "BLOK-BCD", "LAINNYA"], kelompok
    print("  pisah_per_blok gabungan: BLOK-AB..BLOK-ABCD di bagian Kombinasi, yang kosong tidak dibuat")


def uji_kelompokkan_kombinasi_per_sub_blok():
    kombinasi = ["A2-1-1 /1", "A1-1-1 /1", "A10-1-1 /1", "A2-1-1 /3 - A1-2-1 /3", "A1-1-1 /1 - B1-4-2 /1",
                 "B3-8-2 /1", "2A-B1-1"]
    hasil = pl.kelompokkan_kombinasi_per_blok(kombinasi, sub_blok=True, tingkat="sub-blok")
    assert hasil == {"A2": ["A2-1-1 /1"], "A1": ["A1-1-1 /1"], "A10": ["A10-1-1 /1"],
                     "A": ["A2-1-1 /3 - A1-2-1 /3"], "B3": ["B3-8-2 /1"]}, hasil
    print("  kelompokkan sub-blok: per A1/A2/..; lintas sub-blok -> blok; lintas blok/tak dikenal diabaikan")


def uji_pisah_per_blok_sub_blok():
    pesanan = [{"salesorder_id": i, "salesorder_no": f"SO-{i}"} for i in range(1, 9)]
    live = {"A10": {1}, "A2": {2, 6}, "A": {3}, "B1": {7}}
    excel = {"SO-4": "A1",      # hanya Excel (bundle) -> sub-blok baru
             "SO-5": "AB",      # lintas blok -> LAINNYA
             "SO-6": "A",       # Excel membuktikan tersebar di blok A -> mengalahkan live A2
             "SO-7": "LAINNYA", "SO-2": "A1"}   # SO-2: live diutamakan
    hasil = pl.pisah_per_blok(pesanan, live, excel, sub_blok=True, tingkat="sub-blok")
    assert [(b, [o["salesorder_id"] for o in v]) for b, v in hasil.items()] == [
        ("A1", [4]), ("A2", [2]), ("A10", [1]), ("A", [3, 6]), ("LAINNYA", [5, 7, 8])], hasil
    # alur per blok (kombinasi, urgent, dst) tidak terpengaruh walau Excel memberi sub-blok
    biasa = pl.pisah_per_blok(pesanan[3:4], {}, {"SO-4": "A1"})
    assert [o["salesorder_id"] for o in biasa["A"]] == [4], biasa
    print("  pisah_per_blok sub-blok: urut angka, blok induk utk tersebar, kosong tidak dibuat")


def uji_kelompok_per_blok_sakelar_sub_blok_mati():
    pesanan = [{"salesorder_id": 1, "salesorder_no": "SO-1"}]
    k = pl.Klien("TKN", sesi=JubelioPalsuGagalRak(), tidur=lambda s: None)
    assert list(pl._kelompok_per_blok(k, pesanan, {"SO-1": "A2"}, sub_blok=True)) == ["BLOK-A2"]
    asli = pl.PECAH_SATUAN_PER_SUB_BLOK
    pl.PECAH_SATUAN_PER_SUB_BLOK = False
    try:
        hasil = pl._kelompok_per_blok(k, pesanan, {"SO-1": "A2"}, sub_blok=True)
    finally:
        pl.PECAH_SATUAN_PER_SUB_BLOK = asli
    assert hasil["BLOK-A"] == pesanan and "BLOK-A2" not in hasil, hasil
    print("  sakelar PECAH_SATUAN_PER_SUB_BLOK False -> kembali per blok")


def uji_kelompokkan_kombinasi_per_lorong():
    kombinasi = ["A1-3-1 /1", "A1-12-4 /1&2", "A1-3-1 /1 - A1-5-2 /1", "A1-1-1 /1 - A2-1-1 /1",
                 "A2-1-1 /3 - B1-4-2 /1", "B3-8-2 /1", "2A-B1-1"]
    hasil = pl.kelompokkan_kombinasi_per_blok(kombinasi, sub_blok=True, tingkat="lorong")
    assert hasil == {"A1-3": ["A1-3-1 /1"], "A1-12": ["A1-12-4 /1&2"], "A1": ["A1-3-1 /1 - A1-5-2 /1"],
                     "A": ["A1-1-1 /1 - A2-1-1 /1"], "B3-8": ["B3-8-2 /1"]}, hasil
    # tingkat sakelar dibaca dari sku_spesial; tanpa sub_blok tetap per blok

    import sku_spesial as ss
    lama = ss.TINGKAT_PECAH_SATUAN
    ss.TINGKAT_PECAH_SATUAN = "sub-blok"
    try:
        assert pl.blok_dari_kombinasi("A1-3-1 /1", sub_blok=True) == "A1"
        assert pl.blok_dari_kombinasi("A1-3-1 /1", sub_blok=False) == "A"
    finally:
        ss.TINGKAT_PECAH_SATUAN = lama
    assert pl.blok_dari_kombinasi("A1-3-1 /1", sub_blok=True) == "A1-3", "default produksi sejak tahap 6 = lorong"
    assert pl.blok_dari_kombinasi("A1-3-1 /1", sub_blok=True, tingkat="sub-blok") == "A1"
    print("  kelompokkan per lorong: A1-3 / A1-12; lintas lorong -> A1; lintas sub-blok -> A; default tetap sub-blok")


def uji_pisah_per_blok_lorong():
    pesanan = [{"salesorder_id": i, "salesorder_no": f"SO-{i}"} for i in range(1, 10)]
    live = {"A1-10": {1}, "A1-2": {2, 6}, "A1": {3}, "A": {9}, "B1-1": {7}}
    excel = {"SO-4": "A1-3",     # hanya Excel (bundle) -> lorong baru
             "SO-5": "AB",       # lintas blok -> LAINNYA
             "SO-6": "A1",       # Excel membuktikan tersebar di beberapa lorong A1 -> mengalahkan live A1-2
             "SO-7": "LAINNYA", "SO-2": "A1-5",   # SO-2: live diutamakan
             "SO-9": "A1-4"}     # Excel daun, live bilang A (tersebar): live diutamakan seperti tingkat sub-blok
    hasil = pl.pisah_per_blok(pesanan, live, excel, sub_blok=True, tingkat="lorong")
    assert [(b, [o["salesorder_id"] for o in v]) for b, v in hasil.items()] == [
        ("A1-2", [2]), ("A1-3", [4]), ("A1-10", [1]), ("A1", [3, 6]), ("A", [9]),
        ("LAINNYA", [5, 7, 8])], hasil
    # label Excel lorong pada tingkat sub-blok dinaikkan ke sub-blok; tingkat blok/non-satuan ke blok
    sub = pl.pisah_per_blok(pesanan[3:4], {}, {"SO-4": "A1-3"}, sub_blok=True, tingkat="sub-blok")
    assert [o["salesorder_id"] for o in sub["A1"]] == [4], sub
    biasa = pl.pisah_per_blok(pesanan[3:4], {}, {"SO-4": "A1-3"})
    assert [o["salesorder_id"] for o in biasa["A"]] == [4], biasa
    # rak gagal diambil -> Excel/LAINNYA; label BLOK-A1-3
    k = pl.Klien("TKN", sesi=JubelioPalsuGagalRak(), tidur=lambda s: None)
    kel = pl._kelompok_per_blok(k, pesanan[3:5], {"SO-4": "A1-3"}, sub_blok=True, tingkat="lorong")
    assert list(kel) == ["BLOK-A1-3", "LAINNYA"], kel
    asli = pl.PECAH_SATUAN_PER_SUB_BLOK
    pl.PECAH_SATUAN_PER_SUB_BLOK = False        # sakelar lama mematikan semua pemecahan satuan
    try:
        mati = pl._kelompok_per_blok(k, pesanan[3:4], {"SO-4": "A1-3"}, sub_blok=True, tingkat="lorong")
        assert mati["BLOK-A"] == pesanan[3:4] and "BLOK-A1-3" not in mati, mati
    finally:
        pl.PECAH_SATUAN_PER_SUB_BLOK = asli
    print("  pisah_per_blok lorong: A1-2<A1-10<A1; tersebar -> induk; Excel lebih rinci dinaikkan; sakelar lama mematikan")


class JubelioPalsuBundleLive:
    """Server tiruan variations/v2/ (cari item, field "rack_no" = rak master statis) &
    v2/inventory/items/{id} (bundles_variants[].compositions[] = komponen asli bundle) -
    dipakai uji rak_bundle_live() (lihat sniff 03-10-2026)."""

    def __init__(self, items: dict[str, dict], komposisi: dict[int, list[dict]]):
        self.items = items            # item_code -> {"item_id", "item_code", "is_bundle", "rack_no"}
        self.komposisi = komposisi    # item_id (bundle) -> compositions
        self.log = []

    def get(self, url, params=None, headers=None, timeout=None, cookies=None):
        self.log.append((urlsplit(url).path, dict(params or {})))
        assert headers.get("authorization") == "TKN"
        if url.endswith("variations/v2/"):
            q = (params or {}).get("q", "").upper()
            data = [v for k, v in self.items.items() if q in k.upper()]
            return Resp(data={"data": data, "totalCount": len(data)})
        m = re.search(r"v2/inventory/items/(\d+)$", url)
        if m:
            return Resp(data={"bundles_variants": [{"compositions": self.komposisi.get(int(m.group(1)), [])}]})
        raise AssertionError(f"url tak dikenal: {url}")


_ITEM_PTAA77 = {"item_id": 1, "item_code": "T01-PTAA-77", "is_bundle": True, "rack_no": None}
_ITEM_PTAA47 = {"item_id": 2, "item_code": "T01-PTAA-47", "is_bundle": False, "rack_no": "A2-4-2 /1"}
_ITEM_TL003 = {"item_id": 3, "item_code": "TL003", "is_bundle": False, "rack_no": "C2-5-2 /5"}
_KOMPOSISI_PTAA77 = [{"item_id": 2, "item_code": "T01-PTAA-47"}, {"item_id": 3, "item_code": "TL003"}]


def uji_item_variasi_cocok_exact_bukan_substring():
    items = {"T01-PTAA-47": _ITEM_PTAA47, "T01-PTAA-4": {**_ITEM_PTAA47, "item_id": 9}}
    j = JubelioPalsuBundleLive(items, {})
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    hasil = pl._item_variasi(k, "T01-PTAA-47")
    assert hasil["item_id"] == 2, hasil
    assert pl._item_variasi(k, "TIDAK-ADA") is None
    print("  _item_variasi: exact match item_code (bukan substring pertama yang kebetulan cocok)")


def uji_komposisi_bundle_dari_bundles_variants():
    j = JubelioPalsuBundleLive({}, {1: _KOMPOSISI_PTAA77})
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    hasil = pl._komposisi_bundle(k, 1)
    assert hasil == _KOMPOSISI_PTAA77, hasil
    print("  _komposisi_bundle: compositions diambil dari bundles_variants[]")


def uji_rak_bundle_abaikan_komponen_tl():
    # T01-PTAA-77 -> komponen T01-PTAA-47 (blok A) + TL003 (blok C, diabaikan)
    items = {"T01-PTAA-77": _ITEM_PTAA77, "T01-PTAA-47": _ITEM_PTAA47, "TL003": _ITEM_TL003}
    j = JubelioPalsuBundleLive(items, {1: _KOMPOSISI_PTAA77})
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    assert pl.rak_bundle_live(k, ["T01-PTAA-77"]) == {"T01-PTAA-77": ["A2-4-2 /1"]}
    print("  rak_bundle_live: SKU bundle -> rak komponen non-TL (rak TL diabaikan)")


def uji_rak_bundle_bukan_bundle_dilewati():
    items = {"X": {"item_id": 9, "item_code": "X", "is_bundle": False, "rack_no": "B1-1-1 /1"}}
    k = pl.Klien("TKN", sesi=JubelioPalsuBundleLive(items, {}), tidur=lambda s: None)
    assert pl.rak_bundle_live(k, ["X"]) == {}
    print("  rak_bundle_live: SKU bukan bundle -> tidak ada di hasil (biar fallback lain)")


def uji_rak_bundle_gagal_api_tidak_melempar():
    class JubelioPalsuError:
        def get(self, url, params=None, headers=None, timeout=None, cookies=None):
            raise ConnectionError("putus")
    k = pl.Klien("TKN", sesi=JubelioPalsuError(), tidur=lambda s: None)
    assert pl.rak_bundle_live(k, ["APA-SAJA"]) == {}
    print("  rak_bundle_live: API gagal -> dilewati, tidak menggagalkan proses reguler")


def uji_rak_bundle_live_cache_per_sku():
    items = {"T01-PTAA-77": _ITEM_PTAA77, "T01-PTAA-47": _ITEM_PTAA47, "TL003": _ITEM_TL003}
    j = JubelioPalsuBundleLive(items, {1: _KOMPOSISI_PTAA77})
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    skus = ["T01-PTAA-77", "T01-PTAA-77"]
    assert pl.rak_bundle_live(k, skus) == {"T01-PTAA-77": ["A2-4-2 /1"]}
    assert len([p for p in j.log if p[0].endswith("v2/inventory/items/1")]) == 1
    sesudah = len(j.log)
    assert pl.rak_bundle_live(k, skus) == {"T01-PTAA-77": ["A2-4-2 /1"]}
    assert len(j.log) == sesudah, "panggilan kedua memakai cache, tanpa GET baru"
    print("  rak_bundle_live: 1 pencarian per SKU (cache)")


def uji_reguler_maksimal_200_per_picklist():
    # pisah_reguler() murni fungsi data (tanpa API); bagi_batch() dipakai proses_reguler()
    # lewat _proses_channel_batch() yang sama persis dengan proses_urgent() -> cukup buktikan
    # hasil pisah_reguler() dibagi bagi_batch() dengan aturan 200 yang sama.
    pesanan = [{"salesorder_id": i, "salesorder_no": f"SO-{i}", "total_qty": "1.0000"}
              for i in range(250)] + [{"salesorder_id": 900 + i, "salesorder_no": f"KB-{i}",
                                       "total_qty": "2.0000"} for i in range(210)]
    satu_qty, kombinasi = pl.pisah_reguler(pesanan, resi_spesial_semua=set())
    assert len(satu_qty) == 250 and len(kombinasi) == 210

    batch_1qty = pl.bagi_batch([o["salesorder_id"] for o in satu_qty])
    batch_kombinasi = pl.bagi_batch([o["salesorder_id"] for o in kombinasi])
    assert [len(b) for b in batch_1qty] == [200, 50], batch_1qty
    assert [len(b) for b in batch_kombinasi] == [200, 10], batch_kombinasi
    print("  1QTY-REGULER 250 pesanan -> 200+50, KOMBINASI-REGULER 210 pesanan -> 200+10 "
          "(maks 200/picklist, sisanya dipecah otomatis)")


def uji_reguler_keluarkan_spesial_dan_pisah_1qty_kombinasi():
    j = JubelioPalsuReguler()
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    resi_spesial_semua = {"SO-1", "SO-2"}

    pesanan = pl.ambil_pesanan_reguler(k)
    assert {o["salesorder_no"] for o in pesanan} == {f"SO-{i}" for i in range(1, 9)}, pesanan
    print("  ambil_pesanan_reguler: SO-9 (channel Lazada, bocor dari filter API) dan SO-10 "
          "(nilai 0, sampel/kreator) sama-sama dibuang lagi di kita")
    satu_qty, kombinasi = pl.pisah_reguler(pesanan, resi_spesial_semua)
    assert {o["salesorder_no"] for o in satu_qty} == {"SO-3", "SO-4", "SO-5", "SO-8"}, satu_qty
    assert {o["salesorder_no"] for o in kombinasi} == {"SO-6", "SO-7"}, kombinasi
    print("  pisah_reguler: SO-1/SO-2 (spesial) dikeluarkan, sisanya kepisah 1 qty vs "
          "kombinasi (qty>1) dengan benar")

    panggilan = []
    asli = pl.lanjutkan_picklist

    def stub(k, pid, pno, jumlah, sku, folder_label, nama_file=None, subfolder=None):
        panggilan.append((pid, pno, jumlah, sku, folder_label, subfolder))
        return {"Waktu": "-", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah,
                "Resi Keluar": jumlah, "File Label": f"{pno}_{sku}_x.pdf", "Catatan": ""}
    pl.lanjutkan_picklist = stub
    try:
        with tempfile.TemporaryDirectory() as d:
            riwayat = Path(d) / "riwayat.xlsx"
            hasil = pl.proses_reguler(k, resi_spesial_semua, riwayat, Path(d) / "label")
            pl.tutup_riwayat()
            from openpyxl import load_workbook
            baris = list(load_workbook(riwayat).active.values)
    finally:
        pl.lanjutkan_picklist = asli

    subfolder_per_sku = {sku: subfolder for *_, sku, _, subfolder in panggilan}
    assert all(subfolder_per_sku[sku] == pl.SUBFOLDER_SATUAN
              for sku in subfolder_per_sku if sku.startswith("1QTY-REGULER")), panggilan
    assert all(subfolder_per_sku[sku] == pl.SUBFOLDER_KOMBINASI
              for sku in subfolder_per_sku if sku.startswith("KOMBINASI-REGULER")), panggilan
    print("  bagian 1qty disimpan di subfolder SATUAN, bagian kombinasi di subfolder KOMBINASI")

    per_label = {h["SKU"]: h for h in hasil}
    assert per_label["1QTY-REGULER-BLOK-A1-1"]["Total Pesanan"] == 1, per_label
    assert per_label["1QTY-REGULER-BLOK-B1-2"]["Total Pesanan"] == 1, per_label
    assert per_label["1QTY-REGULER-BLOK-C2-4"]["Total Pesanan"] == 1, per_label
    assert per_label["1QTY-REGULER-LAINNYA"]["Total Pesanan"] == 1, per_label
    assert "1QTY-REGULER-BLOK-D" not in per_label, "blok tanpa pesanan tidak boleh bikin picklist"
    assert per_label["KOMBINASI-REGULER-BLOK-A"]["Total Pesanan"] == 1, per_label
    assert per_label["KOMBINASI-REGULER-BLOK-AB"]["Total Pesanan"] == 1, per_label
    assert not {f"KOMBINASI-REGULER-BLOK-{x}" for x in ("B", "C", "D", "AC")} & set(per_label), per_label
    assert list(per_label.keys()) == ["1QTY-REGULER-BLOK-A1-1", "1QTY-REGULER-BLOK-B1-2",
                                      "1QTY-REGULER-BLOK-C2-4", "1QTY-REGULER-LAINNYA",
                                      "KOMBINASI-REGULER-BLOK-A",
                                      "KOMBINASI-REGULER-BLOK-AB"], \
        "urutan harus blok A-D lalu LAINNYA (1qty), baru kombinasi (blok lalu gabungan blok)"
    assert len(baris) == 1 + 6, "6 picklist reguler tercatat di riwayat"
    print("  proses_reguler: 1qty dipecah per sub-blok rak (A1/B1/C2/LAINNYA), kombinasi dipecah "
          "per blok (BLOK-A dari SO-6 gabungan 1 blok, BLOK-AB dari SO-7 campur blok)")

    # bagian="1qty": cuma proses bagian itu
    pl.lanjutkan_picklist = stub
    try:
        with tempfile.TemporaryDirectory() as d:
            hasil = pl.proses_reguler(k, resi_spesial_semua, Path(d) / "r.xlsx",
                                      Path(d) / "label", bagian="1qty")
    finally:
        pl.lanjutkan_picklist = asli
    assert {h["SKU"] for h in hasil} == {"1QTY-REGULER-BLOK-A1-1", "1QTY-REGULER-BLOK-B1-2",
                                         "1QTY-REGULER-BLOK-C2-4", "1QTY-REGULER-LAINNYA"}, hasil
    print("  bagian bisa dibatasi 1qty (dipecah per sub-blok rak)")

    # bagian="kombinasi": cuma proses bagian itu
    pl.lanjutkan_picklist = stub
    try:
        with tempfile.TemporaryDirectory() as d:
            hasil = pl.proses_reguler(k, resi_spesial_semua, Path(d) / "r2.xlsx",
                                      Path(d) / "label", bagian="kombinasi")
    finally:
        pl.lanjutkan_picklist = asli
    assert {h["SKU"] for h in hasil} == {"KOMBINASI-REGULER-BLOK-A",
                                         "KOMBINASI-REGULER-BLOK-AB"}, hasil
    print("  bagian bisa dibatasi kombinasi saja (dipecah per blok)")


class JubelioPalsuGagalRak:
    def get(self, url, params=None, headers=None, timeout=None, cookies=None):
        if url.endswith("zones-racks-combination"):
            raise pl.requests.exceptions.ConnectionError("simulasi Jubelio down")
        raise AssertionError(f"GET tak dikenal {url}")


def uji_kelompok_per_blok_fallback_saat_gagal_ambil_kombinasi():
    k = pl.Klien("TKN", sesi=JubelioPalsuGagalRak(), tidur=lambda s: None)
    pesanan = [{"salesorder_id": i, "salesorder_no": f"SO-{i}"} for i in (1, 2)]
    hasil = pl._kelompok_per_blok(k, pesanan)
    assert list(hasil) == ["BLOK-A", "BLOK-B", "BLOK-C", "BLOK-D", pl.LABEL_RAK_LAINNYA], hasil
    assert [o["salesorder_no"] for o in hasil[pl.LABEL_RAK_LAINNYA]] == ["SO-1", "SO-2"], hasil
    assert pl._kelompok_per_blok(k, pesanan, {"SO-2": "D"})["BLOK-D"] == pesanan[1:], "fallback Excel tetap jalan"
    print("  _kelompok_per_blok: gagal ambil kombinasi rak -> Excel/LAINNYA, tidak melempar exception")


def uji_rencana_reguler_mode_uji_tidak_mengubah_apapun():
    j = JubelioPalsuReguler()
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    pl.rencana_reguler(k, resi_spesial_semua={"SO-1", "SO-2"})
    assert all(m == "GET" for m, _, _ in j.log), j.log
    print("  rencana_reguler (mode uji, termasuk pembagian per blok rak): hanya GET")


class JubelioPalsuShopeePagi:
    """Server tiruan khusus skenario picklist Shopee Pagi (filter channel + jam pesan), juga
    meniru endpoint rak (zones-racks-combination + ready-to-process?combination[]=...) supaya
    pemecahan per BLOK (_kelompok_per_blok(), lihat proses_shopee_pagi()) ikut
    teruji."""

    def __init__(self):
        self.log = []
        # source 64 = Shopee (izin); source 4 = Lazada nyelip (harus dibuang lagi di kita)
        self.pesanan = [
            {"salesorder_id": 1, "salesorder_no": "SO-SP-1", "source": 64, "grand_total": "35900.0000", "transaction_date": "2026-09-29T02:00:00.000Z"},  # 09:00 WIB
            {"salesorder_id": 2, "salesorder_no": "SO-SP-2", "source": 64, "grand_total": "35900.0000", "transaction_date": "2026-09-29T04:59:59.000Z"},  # 11:59:59 WIB
            {"salesorder_id": 3, "salesorder_no": "SO-SP-3", "source": 64, "grand_total": "35900.0000", "transaction_date": "2026-09-29T05:00:00.000Z"},  # 12:00:00 WIB, pas batas -> ikut
            {"salesorder_id": 4, "salesorder_no": "SO-SP-4", "source": 64, "grand_total": "35900.0000", "transaction_date": "2026-09-29T05:00:01.000Z"},  # 12:00:01 WIB -> tidak ikut
            {"salesorder_id": 5, "salesorder_no": "SO-SP-5", "source": 64, "grand_total": "35900.0000", "transaction_date": "2026-09-29T06:00:00.000Z"},  # 13:00 WIB -> tidak ikut
            {"salesorder_id": 6, "salesorder_no": "SO-SP-6", "source": 4, "grand_total": "35900.0000", "transaction_date": "2026-09-29T02:00:00.000Z"},   # Lazada nyelip
        ]
        # Rak pesanan yang ikut (id 1-3): id 1 & 2 di BLOK-A, id 3 rak di luar BLOK_RAK -> LAINNYA.
        self.rak = {1: "A1-X1-1", 2: "A1-X2-2", 3: "9Z-X3-3"}
        self.kombinasi_rak = list(self.rak.values())
        self.picklist_no = 0

    def get(self, url, params=None, headers=None, timeout=None, cookies=None):
        self.log.append(("GET", url, params))
        assert headers.get("authorization") == "TKN"
        if url.endswith("zones-racks-combination"):
            assert params.get("status") == "PAID" and params.get("combination_type") == "racks"
            data = [{"combination": c} for c in self.kombinasi_rak]
            return Resp(data={"data": data, "totalCount": len(data)})
        if url.endswith("ready-to-process/"):
            combos = {v for kk, v in params.items() if kk.startswith("combination[")}
            if combos:
                assert params.get("channel_ids[0]") == pl.CHANNEL_ID_SHOPEE
                assert [params[f"order_type[{i}]"] for i in range(len(pl.TIPE_PESANAN_FILTER))] \
                    == pl.TIPE_PESANAN_FILTER, "channel Shopee -> pesanan kilat harus difilter"
                cocok = [so for so, c in self.rak.items() if c in combos]
                return Resp(data={"data": [{"salesorder_id": so} for so in cocok],
                                  "totalCount": len(cocok)})
            assert params.get("channel_ids[0]") == pl.CHANNEL_ID_SHOPEE
            assert "channel_ids[1]" not in params, "Shopee Pagi cuma channel Shopee"
            assert [params[f"order_type[{i}]"] for i in range(len(pl.TIPE_PESANAN_FILTER))] \
                == pl.TIPE_PESANAN_FILTER, "channel Shopee -> pesanan kilat harus difilter"
            return Resp(data={"data": self.pesanan, "totalCount": len(self.pesanan)})
        raise AssertionError(f"GET tak dikenal {url}")

    def post(self, url, json=None, headers=None, timeout=None, cookies=None):
        self.log.append(("POST", url, json))
        assert headers.get("authorization") == "TKN"
        if url.endswith("items-to-pick/"):
            return Resp(data=[{"salesorder_detail_id": 9000 + i, "item_id": 1, "location_id": -1,
                               "qty_ordered": "1.0000", "salesorder_id": i, "bundle_item_id": 0,
                               "package_detail_id": None, "package_id": None, "end_qty": "999.0000",
                               "item_full_name": "X", "salesorder_no": f"SO{i}"} for i in json["ids"]])
        if url.endswith("wms/sales/picklists/"):
            self.picklist_no += 1
            no = f"PICK-{920000 + self.picklist_no}"
            return Resp(data={"status": "ok", "data": {
                "picks": [{"picklist_id": self.picklist_no, "picklist_no": no, "status": "ok"}],
                "invalidSO": []}})
        raise AssertionError(f"POST tak dikenal {url}")


def uji_shopee_pagi_filter_channel_dan_jam_cutoff():
    import datetime as dt

    j = JubelioPalsuShopeePagi()
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    # "sekarang" = jam 13:00 WIB 29-09-2026 -> batas = 12:00 WIB hari yang sama
    sekarang = dt.datetime(2026, 9, 29, 13, 0, 0, tzinfo=pl.WIB)

    pesanan = pl.ambil_pesanan_shopee_pagi(k, sekarang=sekarang)
    assert {o["salesorder_id"] for o in pesanan} == {1, 2, 3}, pesanan
    print("  Shopee Pagi: hanya channel Shopee (Lazada dibuang), hanya jam pesan <= 12:00:00 "
          "WIB (12:00:00 pas ikut, 12:00:01 tidak)")

    panggilan = []
    asli = pl.lanjutkan_picklist

    def stub(k, pid, pno, jumlah, sku, folder_label, nama_file=None, subfolder=None):
        panggilan.append((pid, pno, jumlah, sku, folder_label))
        return {"Waktu": "-", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah,
                "Resi Keluar": jumlah, "File Label": f"{pno}_{sku}_x.pdf", "Catatan": ""}
    pl.lanjutkan_picklist = stub
    try:
        with tempfile.TemporaryDirectory() as d:
            riwayat = Path(d) / "riwayat.xlsx"
            # proses_shopee_pagi() sendiri pakai waktu sungguhan (dipanggil manual jam 13:00,
            # bukan lewat parameter) -> di sini panggil langsung tahapan yang sama persis
            # dengan isi proses_shopee_pagi() (ambil_pesanan_shopee_pagi() dengan sekarang=
            # supaya deterministik, lalu _kelompok_per_blok()+_proses_subkelompok())
            # supaya pemecahan per BLOK ikut teruji tanpa tergantung tanggal sungguhan.
            pesanan = pl.ambil_pesanan_shopee_pagi(k, sekarang=sekarang)
            per_lt = pl._kelompok_per_blok(k, pesanan,
                                                       channel_ids=[pl.CHANNEL_ID_SHOPEE],
                                                       couriers=pl.KURIR_FILTER_SHOPEE_PAGI)
            subkelompok = per_lt
            hasil = pl._proses_subkelompok(k, "Shopee Pagi", pl.LABEL_SHOPEE_PAGI, subkelompok,
                                           riwayat, Path(d) / "label", kurir=None, prefix="")
    finally:
        pl.lanjutkan_picklist = asli

    per_label = {h["SKU"]: h for h in hasil}
    assert set(per_label) == {"SHOPEE-PAGI-BLOK-A", "SHOPEE-PAGI-LAINNYA"}, per_label
    assert per_label["SHOPEE-PAGI-BLOK-A"]["Total Pesanan"] == 2, "id 1 & 2 (blok A) -> BLOK-A"
    assert per_label["SHOPEE-PAGI-LAINNYA"]["Total Pesanan"] == 1, \
        "id 3 (rak di luar BLOK_RAK) -> LAINNYA"
    assert {p[3] for p in panggilan} == {"SHOPEE-PAGI-BLOK-A", "SHOPEE-PAGI-LAINNYA"}
    print("  proses_shopee_pagi: 3 pesanan -> 2 picklist per blok "
          "(SHOPEE-PAGI-BLOK-A/SHOPEE-PAGI-LAINNYA)")


def uji_shopee_pagi_spesial_dulu_folder_dan_detail_sendiri_lalu_per_blok():
    import datetime as dt

    class JubelioPalsuPagiSpesial(JubelioPalsuShopeePagi):
        """6 pesanan Shopee <= 12:00 (id 1-6): SKU-A x4 (spesial), SKU-B x2 (di bawah ambang)."""

        def __init__(self):
            super().__init__()
            self.pesanan = [dict(o, salesorder_id=i, salesorder_no=f"SO-SP-{i}", total_qty="1.0000",
                                 transaction_date="2026-09-29T02:00:00.000Z") for i, o in
                            enumerate([self.pesanan[0]] * 6, 1)]
            self.rak = {i: "A1-X%d-1" % i for i in range(1, 7)}
            self.kombinasi_rak = list(self.rak.values())

        def post(self, url, json=None, headers=None, timeout=None, cookies=None):
            if url.endswith("items-to-pick/"):
                return Resp(data=[{"salesorder_detail_id": 9000 + i, "item_id": 1, "location_id": -1,
                                   "qty_ordered": "1.0000", "salesorder_id": i, "bundle_item_id": 0,
                                   "package_detail_id": None, "package_id": None, "end_qty": "999.0000",
                                   "item_full_name": ("SKU-A" if i <= 4 else "SKU-B") + " - Baju",
                                   "salesorder_no": f"SO{i}"} for i in json["ids"]])
            return super().post(url, json, headers, timeout, cookies)

    j = JubelioPalsuPagiSpesial()
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    sekarang = dt.datetime(2026, 9, 29, 13, 0, 0, tzinfo=pl.WIB)
    asli_ambil, asli_lanjut = pl.ambil_pesanan_shopee_pagi, pl.lanjutkan_picklist
    panggilan = []

    def stub(k, pid, pno, jumlah, sku, folder_label, nama_file=None, subfolder=None):
        panggilan.append((pno, jumlah, sku, nama_file, subfolder))
        return {"Waktu": "-", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah,
                "Resi Keluar": jumlah, "File Label": "", "Catatan": ""}
    pl.ambil_pesanan_shopee_pagi = lambda k: asli_ambil(k, sekarang=sekarang)
    pl.lanjutkan_picklist = stub
    try:
        with tempfile.TemporaryDirectory() as d:
            # langkah 1: hanya spesial; langkah 2 (pesanan SKU-A sudah keluar dari Siap Proses): per blok
            hasil = pl.proses_shopee_pagi(k, Path(d) / "riwayat.xlsx", Path(d) / "label", spesial_saja=True)
            assert [h["SKU"] for h in hasil] == ["SHOPEE-PAGI-SPESIAL-SKU-A"], hasil
            j.pesanan = [o for o in j.pesanan if o["salesorder_id"] > 4]
            hasil += pl.proses_shopee_pagi(k, Path(d) / "riwayat.xlsx", Path(d) / "label")
    finally:
        pl.ambil_pesanan_shopee_pagi, pl.lanjutkan_picklist = asli_ambil, asli_lanjut
    assert pl.SUBFOLDER_SPX_PAGI_SPESIAL == "SPX-PAGI-SPESIAL"
    assert [h["SKU"] for h in hasil][0] == "SHOPEE-PAGI-SPESIAL-SKU-A", hasil
    assert {h["SKU"]: h["Total Pesanan"] for h in hasil} == {
        "SHOPEE-PAGI-SPESIAL-SKU-A": 4, "SHOPEE-PAGI-BLOK-A": 2}, hasil
    for p_ in panggilan:
        assert p_[4] == ("SPX-PAGI-SPESIAL" if p_[2].startswith("SHOPEE-PAGI-SPESIAL-") else "SPX_PAGI"), p_
    print("  Shopee Pagi: SKU-A (4 pesanan) spesial dulu -> subfolder SPX-PAGI-SPESIAL; SKU-B (2) "
          "ikut BLOK-A di SPX_PAGI")

    # detail resi: lanjutkan_picklist ASLI menulis detail-resi-spesial-spx-pagi.xlsx
    baris_resi = [{"salesorder_id": i, "salesorder_no": f"SO{i}", "tracking_no": f"SPX{i}"} for i in range(1, 5)]
    tiruan = {n: getattr(pl, n) for n in ("selesaikan_picking", "pesanan_selesai_pick", "info_slot_pickup",
                                          "minta_resi", "unduh_label")}
    pl.selesaikan_picking = lambda k, pid: None
    pl.pesanan_selesai_pick = lambda k, no, n: [{"salesorder_id": r["salesorder_id"], "source": 64}
                                                for r in baris_resi]
    pl.info_slot_pickup = lambda k, p: None
    pl.minta_resi = lambda k, ids: baris_resi
    pl.unduh_label = lambda k, ids, tujuan, lazada=False: tujuan
    try:
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "label"
            folder.mkdir()
            pl.lanjutkan_picklist(k, 1, "PICK-000920001", 4, "SHOPEE-PAGI-SPESIAL-SKU-A", folder,
                                  nama_file="SHOPEE-PAGI-SPESIAL-SKU-A", subfolder="SPX-PAGI-SPESIAL")
            pl.lanjutkan_picklist(k, 2, "PICK-000920002", 4, "SHOPEE-PAGI-BLOK-A", folder,
                                  nama_file="SHOPEE-PAGI-BLOK-A", subfolder="SPX_PAGI")
            pl.tutup_riwayat()
            from openpyxl import load_workbook
            detail = list(load_workbook(folder / "SPX-PAGI-SPESIAL" / "detail-resi-spesial-spx-pagi.xlsx").active.values)
            assert not (folder / "detail-resi-spesial-spx-pagi.xlsx").exists(), "detail harus di dalam folder SPX-PAGI-SPESIAL"
            assert len(detail) == 1 + 4 and all(b[:2] == ("PICK-000920001", "SKU-A") for b in detail[1:]), detail
            assert not (folder / "detail-resi-spesial-gtl-sicepat.xlsx").exists()
    finally:
        for n, f in tiruan.items():
            setattr(pl, n, f)
    print("  detail-resi-spesial-spx-pagi.xlsx hanya untuk picklist SHOPEE-PAGI-SPESIAL-*")


class JubelioPalsuJntSiang:
    """Server tiruan khusus skenario picklist J&T Resi Siang (filter channel + kurir +
    jam pesan), juga meniru endpoint rak (zones-racks-combination +
    ready-to-process?combination[]=...) supaya pemecahan per BLOK
    (_kelompok_per_blok(), lihat proses_jnt_siang()) ikut teruji."""

    def __init__(self):
        self.log = []
        # channel 131076 = TikTok Shop (izin); channel 64 = Shopee nyelip (harus dibuang lagi)
        self.pesanan = [
            {"salesorder_id": 1, "salesorder_no": "SO-JS-1", "source": 131076, "grand_total": "35900.0000", "transaction_date": "2026-09-29T02:00:00.000Z"},  # 09:00 WIB
            {"salesorder_id": 2, "salesorder_no": "SO-JS-2", "source": 131076, "grand_total": "35900.0000", "transaction_date": "2026-09-29T07:59:59.000Z"},  # 14:59:59 WIB
            {"salesorder_id": 3, "salesorder_no": "SO-JS-3", "source": 131076, "grand_total": "35900.0000", "transaction_date": "2026-09-29T08:00:00.000Z"},  # 15:00:00 WIB, pas batas -> ikut
            {"salesorder_id": 4, "salesorder_no": "SO-JS-4", "source": 131076, "grand_total": "35900.0000", "transaction_date": "2026-09-29T08:00:01.000Z"},  # 15:00:01 WIB -> tidak ikut
            {"salesorder_id": 5, "salesorder_no": "SO-JS-5", "source": 131076, "grand_total": "35900.0000", "transaction_date": "2026-09-29T09:00:00.000Z"},  # 16:00 WIB -> tidak ikut
            {"salesorder_id": 6, "salesorder_no": "SO-JS-6", "source": 64, "grand_total": "35900.0000", "transaction_date": "2026-09-29T02:00:00.000Z"},      # Shopee nyelip
        ]
        # Rak pesanan yang ikut (id 1-3): id 1 & 2 di BLOK-B, id 3 rak di luar BLOK_RAK -> LAINNYA.
        self.rak = {1: "B1-Y1-1", 2: "B1-Y2-2", 3: "9Z-Y3-3"}
        self.kombinasi_rak = list(self.rak.values())
        self.picklist_no = 0

    def get(self, url, params=None, headers=None, timeout=None, cookies=None):
        self.log.append(("GET", url, params))
        assert headers.get("authorization") == "TKN"
        if url.endswith("zones-racks-combination"):
            assert params.get("status") == "PAID" and params.get("combination_type") == "racks"
            data = [{"combination": c} for c in self.kombinasi_rak]
            return Resp(data={"data": data, "totalCount": len(data)})
        if url.endswith("ready-to-process/"):
            combos = {v for kk, v in params.items() if kk.startswith("combination[")}
            if combos:
                assert params.get("channel_ids[0]") == pl.CHANNEL_ID_TIKTOK_SHOP
                assert params.get("couriers[0]") == "j&t"
                cocok = [so for so, c in self.rak.items() if c in combos]
                return Resp(data={"data": [{"salesorder_id": so} for so in cocok],
                                  "totalCount": len(cocok)})
            assert params.get("channel_ids[0]") == pl.CHANNEL_ID_TIKTOK_SHOP
            assert params.get("channel_ids[1]") == pl.CHANNEL_ID_TOKOPEDIA
            assert "channel_ids[2]" not in params, "J&T Resi Siang cuma TikTok Shop + Tokopedia"
            assert params.get("couriers[0]") == "j&t" and "couriers[1]" not in params, \
                "J&T Resi Siang cuma kurir J&T"
            return Resp(data={"data": self.pesanan, "totalCount": len(self.pesanan)})
        raise AssertionError(f"GET tak dikenal {url}")

    def post(self, url, json=None, headers=None, timeout=None, cookies=None):
        self.log.append(("POST", url, json))
        assert headers.get("authorization") == "TKN"
        if url.endswith("items-to-pick/"):
            return Resp(data=[{"salesorder_detail_id": 9000 + i, "item_id": 1, "location_id": -1,
                               "qty_ordered": "1.0000", "salesorder_id": i, "bundle_item_id": 0,
                               "package_detail_id": None, "package_id": None, "end_qty": "999.0000",
                               "item_full_name": "X", "salesorder_no": f"SO{i}"} for i in json["ids"]])
        if url.endswith("wms/sales/picklists/"):
            self.picklist_no += 1
            no = f"PICK-{930000 + self.picklist_no}"
            return Resp(data={"status": "ok", "data": {
                "picks": [{"picklist_id": self.picklist_no, "picklist_no": no, "status": "ok"}],
                "invalidSO": []}})
        raise AssertionError(f"POST tak dikenal {url}")


def uji_shopee_pagi_satuan_dipisah_dari_kombinasi():
    import datetime as dt

    class JubelioPalsuPagiSatuan(JubelioPalsuShopeePagi):
        """Shopee <= 12:00: id 1 & 2 satuan (blok B, D), id 3 qty 2 (kombinasi, blok A)."""

        def __init__(self):
            super().__init__()
            self.pesanan = [dict(self.pesanan[0], salesorder_id=i, salesorder_no=f"SO-ST-{i}",
                                 total_qty="2.0000" if i == 3 else "1.0000",
                                 transaction_date="2026-09-29T02:00:00.000Z") for i in (1, 2, 3)]
            self.rak = {1: "B1-Y1-1", 2: "D1-Y2-1", 3: "A1-Y3-1"}
            self.kombinasi_rak = list(self.rak.values())

        def get(self, url, params=None, headers=None, timeout=None, cookies=None):
            if url.endswith("ready-to-process/") and any(kk.startswith("combination[") for kk in params):
                combos = {v for kk, v in params.items() if kk.startswith("combination[")}
                cocok = [so for so, c in self.rak.items() if c in combos]
                return Resp(data={"data": [{"salesorder_id": so} for so in cocok], "totalCount": len(cocok)})
            return super().get(url, params, headers, timeout, cookies)

    j = JubelioPalsuPagiSatuan()
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    sekarang = dt.datetime(2026, 9, 29, 13, 0, 0, tzinfo=pl.WIB)
    asli_ambil, asli_lanjut = pl.ambil_pesanan_shopee_pagi, pl.lanjutkan_picklist
    panggilan = []

    def stub(k, pid, pno, jumlah, sku, folder_label, nama_file=None, subfolder=None):
        panggilan.append((sku, subfolder))
        return {"Waktu": "-", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah,
                "Resi Keluar": jumlah, "File Label": "", "Catatan": ""}
    pl.ambil_pesanan_shopee_pagi = lambda k: asli_ambil(k, sekarang=sekarang)
    pl.lanjutkan_picklist = stub
    try:
        with tempfile.TemporaryDirectory() as d:
            riwayat, label = Path(d) / "riwayat.xlsx", Path(d) / "label"
            h1 = pl.proses_shopee_pagi(k, riwayat, label, satuan_saja=True)
            assert {h["SKU"]: h["Total Pesanan"] for h in h1} == {
                "SPXPAGI-1QTY-REGULER-BLOK-B1": 1, "SPXPAGI-1QTY-REGULER-BLOK-D1": 1}, h1
            j.pesanan = [o for o in j.pesanan if o["salesorder_id"] == 3]
            h2 = pl.proses_shopee_pagi(k, riwayat, label)
            assert [(h["SKU"], h["Total Pesanan"]) for h in h2] == [("SHOPEE-PAGI-BLOK-A", 1)], h2
    finally:
        pl.ambil_pesanan_shopee_pagi, pl.lanjutkan_picklist = asli_ambil, asli_lanjut
    folder = dict(panggilan)
    assert folder["SPXPAGI-1QTY-REGULER-BLOK-B1"] == folder["SPXPAGI-1QTY-REGULER-BLOK-D1"] == "SPXPAGI_SATUAN"
    assert folder["SHOPEE-PAGI-BLOK-A"] == "SPX_PAGI"
    import pulihkan_sesi as ps
    kelas = ps.kelas_jenis("SPXPAGI-1QTY-REGULER-BLOK-B1")
    assert kelas == "spx-pagi-satuan" and ps.bawaan_jenis(kelas) == (None, "SPXPAGI_SATUAN"), kelas
    print("  Shopee Pagi: satuan per rak (SPXPAGI_SATUAN) terpisah, sisanya (kombinasi) per blok di SPX_PAGI; "
          "pemulihan mengenali labelnya")


def uji_jnt_siang_tiga_langkah_spesial_satuan_lalu_per_blok():
    import datetime as dt

    class JubelioPalsuSiangTiga(JubelioPalsuJntSiang):
        """7 pesanan TikTok J&T <= 15:00: id 1-3 SKU-A (spesial), id 4 & 5 satuan (blok B, D),
        id 6 qty 2 (kombinasi, blok A), id 7 SKU-B qty 1 tapi sendirian (jadi satuan, blok B)."""

        def __init__(self):
            super().__init__()
            tgl = "2026-09-29T02:00:00.000Z"
            self.pesanan = [{"salesorder_id": i, "salesorder_no": f"SO-JS-{i}", "source": 131076,
                             "grand_total": "35900.0000", "transaction_date": tgl,
                             "total_qty": "2.0000" if i == 6 else "1.0000"} for i in range(1, 8)]
            self.rak = {4: "B1-Y4-1", 5: "D1-Y5-1", 6: "A1-Y6-1", 7: "B1-Y7-1"}
            self.kombinasi_rak = list(self.rak.values())

        def get(self, url, params=None, headers=None, timeout=None, cookies=None):
            if url.endswith("ready-to-process/") and any(kk.startswith("combination[") for kk in params):
                combos = {v for kk, v in params.items() if kk.startswith("combination[")}
                cocok = [so for so, c in self.rak.items() if c in combos]
                return Resp(data={"data": [{"salesorder_id": so} for so in cocok], "totalCount": len(cocok)})
            return super().get(url, params, headers, timeout, cookies)

        def post(self, url, json=None, headers=None, timeout=None, cookies=None):
            if url.endswith("items-to-pick/"):
                return Resp(data=[{"salesorder_detail_id": 9000 + i, "item_id": 1, "location_id": -1,
                                   "qty_ordered": "1.0000", "salesorder_id": i, "bundle_item_id": 0,
                                   "package_detail_id": None, "package_id": None, "end_qty": "999.0000",
                                   "item_full_name": ("SKU-A" if i <= 3 else f"SKU-{i}") + " - Baju",
                                   "salesorder_no": f"SO{i}"} for i in json["ids"]])
            return super().post(url, json, headers, timeout, cookies)

    j = JubelioPalsuSiangTiga()
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    sekarang = dt.datetime(2026, 9, 29, 16, 0, 0, tzinfo=pl.WIB)
    asli_ambil, asli_lanjut = pl.ambil_pesanan_jnt_siang, pl.lanjutkan_picklist
    panggilan = []

    def stub(k, pid, pno, jumlah, sku, folder_label, nama_file=None, subfolder=None):
        panggilan.append((pno, jumlah, sku, subfolder))
        return {"Waktu": "-", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah,
                "Resi Keluar": jumlah, "File Label": "", "Catatan": ""}
    pl.ambil_pesanan_jnt_siang = lambda k, **kw: asli_ambil(k, sekarang=sekarang, **kw)
    pl.lanjutkan_picklist = stub
    try:
        with tempfile.TemporaryDirectory() as d:
            riwayat, label = Path(d) / "riwayat.xlsx", Path(d) / "label"
            # langkah 1: spesial
            h1 = pl.proses_jnt_siang(k, riwayat, label, "spesial")
            assert [(h["SKU"], h["Total Pesanan"]) for h in h1] == [("JNT-SIANG-SPESIAL-SKU-A", 3)], h1
            j.pesanan = [o for o in j.pesanan if o["salesorder_id"] > 3]        # sudah keluar dari Siap Proses
            # langkah 2: satuan per blok rak (id 4 & 7 di blok B, id 5 di blok D; id 6 qty 2 bukan satuan)
            h2 = pl.proses_jnt_siang(k, riwayat, label, "satuan")
            assert {h["SKU"]: h["Total Pesanan"] for h in h2} == {
                "JNTSIANG-1QTY-REGULER-BLOK-B1": 2, "JNTSIANG-1QTY-REGULER-BLOK-D1": 1}, h2
            j.pesanan = [o for o in j.pesanan if o["salesorder_id"] == 6]
            # langkah 3: sisanya per blok
            h3 = pl.proses_jnt_siang(k, riwayat, label)
            assert [(h["SKU"], h["Total Pesanan"]) for h in h3] == [("JNT-SIANG-BLOK-A", 1)], h3
    finally:
        pl.ambil_pesanan_jnt_siang, pl.lanjutkan_picklist = asli_ambil, asli_lanjut
    folder = {p[2]: p[3] for p in panggilan}
    assert folder["JNT-SIANG-SPESIAL-SKU-A"] == "JNT-SIANG-SPESIAL"
    assert folder["JNTSIANG-1QTY-REGULER-BLOK-B1"] == folder["JNTSIANG-1QTY-REGULER-BLOK-D1"] == "JNTSIANG_SATUAN"
    assert folder["JNT-SIANG-BLOK-A"] == "JNT_SIANG"
    # detail resi spesial: file & folder sendiri
    detail = pl.detail_spesial_terpisah("JNT-SIANG-SPESIAL-SKU-A", "PICK-1", [{"salesorder_no": f"SO{i}", "tracking_no": f"R{i}"} for i in (1, 2, 3)])
    assert detail[0] == "JNT-SIANG-SPESIAL/detail-resi-spesial-jnt-siang.xlsx" and detail[1][0]["SKU"] == "SKU-A", detail
    assert pl.detail_spesial_terpisah("JNT-SIANG-BLOK-A", "PICK-1", [{"salesorder_no": "SO1"}]) is None
    assert pl.detail_spesial_terpisah("JNTSIANG-1QTY-REGULER-BLOK-B1", "PICK-1", [{"salesorder_no": "SO1"}]) is None
    print("  J&T Resi Siang: spesial (JNT-SIANG-SPESIAL) -> satuan per rak (JNTSIANG_SATUAN, label JNTSIANG-1QTY-REGULER-<rak>) "
          "-> sisa per blok (JNT_SIANG); detail-resi-spesial-jnt-siang.xlsx di folder spesial")


def uji_jnt_siang_mode_event_membuang_ndd_harian_tetap_menyertakan():
    import datetime as dt

    class JubelioPalsuNdd(JubelioPalsuJntSiang):
        def __init__(self):
            super().__init__()
            shipper = ["J&T Express Standard", "J&T EXPRESS NEXT-DAY DELIVERY", "J&T Express Hemat"]
            for o, s in zip(self.pesanan[:3], shipper):
                o["shipper"] = s

    k = pl.Klien("TKN", sesi=JubelioPalsuNdd(), tidur=lambda s: None)
    sekarang = dt.datetime(2026, 9, 29, 16, 0, 0, tzinfo=pl.WIB)
    assert {o["salesorder_id"] for o in pl.ambil_pesanan_jnt_siang(k, sekarang=sekarang)} == {1, 2, 3}
    event = pl.ambil_pesanan_jnt_siang(k, sekarang=sekarang, event=True)
    assert {o["salesorder_id"] for o in event} == {1, 3}, event
    print("  J&T Resi Siang: mode event membuang J&T NEXT-DAY DELIVERY (punya langkah sendiri), harian tetap menyertakan")


def uji_jumlah_siap_proses_satu_request_ringan():
    class KlienPalsu:
        def get(self, path, params=None):
            assert path.endswith("ready-to-process/") and params["page_size"] == 1 and params["page"] == 1
            assert params["couriers[0]"] == "spx hemat" and "order_type[0]" in params
            return {"totalCount": "7", "data": [{"salesorder_id": 1}]}
    assert pl.jumlah_siap_proses(KlienPalsu(), "spx-hemat") == 7

    class KlienRusak:
        def get(self, path, params=None):
            raise RuntimeError("504")
    assert pl.jumlah_siap_proses(KlienRusak(), "jnt") is None
    print("  jumlah_siap_proses: 1 request page_size 1 -> totalCount; gagal -> None (langkah tidak dilewati)")


def uji_jnt_siang_filter_channel_kurir_dan_jam_cutoff():
    import datetime as dt

    j = JubelioPalsuJntSiang()
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    # "sekarang" = jam 16:00 WIB 29-09-2026 -> batas = 15:00 WIB hari yang sama
    sekarang = dt.datetime(2026, 9, 29, 16, 0, 0, tzinfo=pl.WIB)

    pesanan = pl.ambil_pesanan_jnt_siang(k, sekarang=sekarang)
    assert {o["salesorder_id"] for o in pesanan} == {1, 2, 3}, pesanan
    print("  J&T Resi Siang: hanya channel TikTok Shop + kurir J&T (Shopee dibuang), hanya "
          "jam pesan <= 15:00:00 WIB (15:00:00 pas ikut, 15:00:01 tidak)")

    panggilan = []
    asli = pl.lanjutkan_picklist

    def stub(k, pid, pno, jumlah, sku, folder_label, nama_file=None, subfolder=None):
        panggilan.append((pid, pno, jumlah, sku, folder_label))
        return {"Waktu": "-", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah,
                "Resi Keluar": jumlah, "File Label": f"{pno}_{sku}_x.pdf", "Catatan": ""}
    pl.lanjutkan_picklist = stub
    try:
        with tempfile.TemporaryDirectory() as d:
            riwayat = Path(d) / "riwayat.xlsx"
            # proses_jnt_siang() sendiri pakai waktu sungguhan (dipanggil manual jam 15:00,
            # bukan lewat parameter) -> di sini panggil langsung tahapan yang sama persis
            # dengan isi proses_jnt_siang() (ambil_pesanan_jnt_siang() dengan sekarang= supaya
            # deterministik, lalu _kelompok_per_blok()+_proses_subkelompok())
            # supaya pemecahan per BLOK ikut teruji tanpa tergantung tanggal sungguhan.
            pesanan = pl.ambil_pesanan_jnt_siang(k, sekarang=sekarang)
            per_lt = pl._kelompok_per_blok(k, pesanan,
                                                       channel_ids=[pl.CHANNEL_ID_TIKTOK_SHOP],
                                                       couriers=["j&t"])
            subkelompok = per_lt
            hasil = pl._proses_subkelompok(k, "J&T Resi Siang", pl.LABEL_JNT_SIANG, subkelompok,
                                           riwayat, Path(d) / "label", kurir=None, prefix="")
    finally:
        pl.lanjutkan_picklist = asli

    per_label = {h["SKU"]: h for h in hasil}
    assert set(per_label) == {"JNT-SIANG-BLOK-B", "JNT-SIANG-LAINNYA"}, per_label
    assert per_label["JNT-SIANG-BLOK-B"]["Total Pesanan"] == 2, "id 1 & 2 (blok B) -> BLOK-B"
    assert per_label["JNT-SIANG-LAINNYA"]["Total Pesanan"] == 1, \
        "id 3 (rak di luar BLOK_RAK) -> LAINNYA"
    assert {p[3] for p in panggilan} == {"JNT-SIANG-BLOK-B", "JNT-SIANG-LAINNYA"}
    print("  proses_jnt_siang: 3 pesanan -> 2 picklist per blok "
          "(JNT-SIANG-BLOK-B/JNT-SIANG-LAINNYA)")


def uji_cek_item_bundle_hanya_ptaa_boleh_spesial():
    item = lambda so, bundle: {"salesorder_id": so, "salesorder_detail_id": so, "qty_ordered": "1.0000",
                               "bundle_item_id": bundle, "item_full_name": "komponen tidak terkait",
                               "location_id": -1}
    # bundle (bundle_item_id != 0) + SKU mengandung PTAA -> lolos, tidak ada exception
    pl._cek_item("T01-PTAA-5", [1], [item(1, 77)])
    pl._cek_item("t01-ptaa-20", [1], [item(1, 77)])   # tidak peka huruf besar/kecil
    print("  bundle SKU mengandung PTAA: lolos _cek_item()")

    # bundle tapi SKU BUKAN PTAA (mis. PTAE, PTAD, BKAG) -> Lewati, tidak boleh jadi spesial
    for sku in ("T01-PTAE-2", "T01-PTAD-3", "T01-BKAG-2"):
        try:
            pl._cek_item(sku, [1], [item(1, 77)])
        except pl.Lewati:
            pass
        else:
            raise AssertionError(f"{sku}: bundle non-PTAA seharusnya Lewati")
    print("  bundle SKU bukan PTAA (PTAE/PTAD/BKAG): Lewati, tidak boleh jadi spesial")

    # non-bundle (bundle_item_id 0) tidak terpengaruh aturan PTAA sama sekali
    pl._cek_item("C227-BRS3-2", [1], [{"salesorder_id": 1, "salesorder_detail_id": 1,
                                       "qty_ordered": "1.0000", "bundle_item_id": 0,
                                       "item_full_name": "C227-BRS3-2 - Baju", "location_id": -1}])
    print("  SKU non-bundle: aturan PTAA tidak berlaku, tetap lolos seperti biasa")


def uji_tag_spesial_dibedakan_per_kurir():
    assert pl._tag_spesial(None) == pl.TAG_SPESIAL
    assert pl._tag_spesial("jnt") == f"JNT_{pl.TAG_SPESIAL}"
    assert pl._tag_spesial("spx") == f"SPX_{pl.TAG_SPESIAL}"
    print("  tag SPESIAL disisipi awalan kurir (JNT_SPESIAL/SPX_SPESIAL) kalau --kurir dipakai")


def uji_subfolder_satuan_kombinasi_dibedakan_per_kurir():
    assert pl._gabung_kurir(pl.SUBFOLDER_SATUAN, None) == pl.SUBFOLDER_SATUAN
    assert pl._gabung_kurir(pl.SUBFOLDER_SATUAN, "jnt") == f"JNT_{pl.SUBFOLDER_SATUAN}"
    assert pl._gabung_kurir(pl.SUBFOLDER_KOMBINASI, "spx") == f"SPX_{pl.SUBFOLDER_KOMBINASI}"
    print("  subfolder SATUAN/KOMBINASI (Alur 3) disisipi awalan kurir sama pola dgn "
          "TAG_SPESIAL kalau --kurir dipakai")


class _SesiRefererParalel:
    """Sesi tiruan utk uji regresi insiden 2026-10-06: 2 unduh_label() dijalankan BERSAMAAN
    lewat 1 Klien (k)/1 sesi yang dibagi (seperti proses() lewat ThreadPoolExecutor) - Referer
    report-prod (penentu node load balancer, lihat Klien.__init__) harus TETAP konsisten milik
    masing-masing panggilan sepanjang alur clients->parameters->instances->documents->info->
    download-nya sendiri, walau 2 thread tumpang-tindih PERSIS di titik paling rawan (barrier
    di bawah, meniru detik saat k.halaman_report DULU ditimpa SKU lain yang jalan bersamaan)."""

    def __init__(self):
        self._lock = threading.Lock()
        self.catatan: list[tuple[str, str | None]] = []   # (path, Referer) tiap panggilan report-prod
        self._client_berikutnya = 0
        self._dok_berikutnya = 0
        self._barrier = threading.Barrier(2, timeout=5)

    def _catat(self, path, headers):
        with self._lock:
            self.catatan.append((path, (headers or {}).get("Referer")))

    def get(self, url, params=None, headers=None, timeout=None, cookies=None):
        path = urlsplit(url).path
        if path.endswith("shipping-label/"):
            ids = params["ids[0]"]
            self._barrier.wait()      # paksa 2 thread overlap persis di titik paling rawan
            return Resp(data={"status": "ok",
                              "url": f"https://report-prod.jubelio.com/?&token=T{ids}",
                              "title": "Label Pengiriman"})
        self._catat(path, headers)
        if path == "/":
            html = ('<script>jQuery("#reportViewer").telerik_ReportViewer({"serviceUrl":'
                    '"/api/reports/","reportSource":{"report":"Label-x","parameters":'
                    '{"ids":["1"]}},"viewMode":"PRINT_PREVIEW"});</script>')
            return Resp(content=html.encode(), headers={"content-type": "text/html"})
        if path.endswith("/info"):
            return Resp(200, {})
        if "/documents/" in path:
            return Resp(content=b"%PDF-1.4 x", headers={"content-type": "application/pdf"})
        raise AssertionError(f"GET tak dikenal {url}")

    def post(self, url, json=None, headers=None, timeout=None, cookies=None):
        path = urlsplit(url).path
        self._catat(path, headers)
        if path.endswith("/clients"):
            with self._lock:
                self._client_berikutnya += 1
                cid = f"c{self._client_berikutnya}"
            return Resp(data={"clientId": cid})
        if path.endswith("/parameters"):
            return Resp(data=[{"id": k, "value": v} for k, v in json["parameterValues"].items()])
        if path.endswith("/instances"):
            return Resp(201, {"instanceId": "i1"})
        if path.endswith("/documents"):
            with self._lock:
                self._dok_berikutnya += 1
                did = f"d{self._dok_berikutnya}"
            return Resp(202, {"documentId": did})
        raise AssertionError(f"POST tak dikenal {url}")


def uji_unduh_label_referer_tidak_bocor_antar_thread_paralel():
    sesi = _SesiRefererParalel()
    k = pl.Klien("TKN", sesi=sesi, tidur=lambda s: None)
    hasil, galat = {}, []

    def _jalankan(ids, tujuan):
        try:
            hasil[ids[0]] = pl.unduh_label(k, ids, tujuan)
        except Exception as e:     # noqa: BLE001
            galat.append(e)

    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        t1 = threading.Thread(target=_jalankan, args=([100], d / "a.pdf"))
        t2 = threading.Thread(target=_jalankan, args=([200], d / "b.pdf"))
        t1.start()
        t2.start()
        t1.join(timeout=10)
        t2.join(timeout=10)

    assert not galat, galat
    assert len(hasil) == 2

    per_client: dict[str, set] = {}
    for path, referer in sesi.catatan:
        m = re.search(r"/clients/(c\d+)", path)
        if m:
            per_client.setdefault(m.group(1), set()).add(referer)
    assert len(per_client) == 2, per_client
    for cid, referer_set in per_client.items():
        assert len(referer_set) == 1, \
            f"client {cid}: Referer ketukar antar panggilan dalam 1 alur -> {referer_set}"
    nilai = [next(iter(s)) for s in per_client.values()]
    assert nilai[0] != nilai[1], "2 SKU seharusnya tetap memakai Referer (url label) masing-masing"
    print("  unduh_label: Referer report-prod TIDAK ketukar antar SKU walau 2 thread paralel "
          "tumpang tindih persis di titik paling rawan (regresi insiden 2026-10-06)")


class _SesiReportGangguan:
    """Sesi tiruan alur unduh_label() dengan gangguan report-prod seperti insiden 2026-10-06:
    `gangguan` = {langkah: [kode HTTP yang dibalas berurutan sebelum normal]}, langkah salah
    satu: halaman, clients, documents, info, unduh. 410 dibalas dengan isi JSON asli dari log
    produksi ("Client with ID ... not found. Expired.")."""

    EXPIRED = {"message": "", "exceptionMessage": "Client with ID 'b2f4b52dc79' not found. Expired.",
               "exceptionType": None, "stackTrace": None}
    HTML = ('<script>jQuery("#reportViewer").telerik_ReportViewer({"serviceUrl":"/api/reports/",'
            '"reportSource":{"report":"Label-x","parameters":{"ids":["1"]}},'
            '"viewMode":"PRINT_PREVIEW"});</script>')

    def __init__(self, gangguan: dict[str, list[int]]):
        self.gangguan = {k: list(v) for k, v in gangguan.items()}
        self.langkah: list[str] = []
        self.client = 0
        self.timeout_info: set = set()
        self.host_halaman: list[str] = []

    def _ganggu(self, langkah):
        self.langkah.append(langkah)
        antre = self.gangguan.get(langkah)
        if antre:
            kode = antre.pop(0)
            return Resp(kode, self.EXPIRED if kode == 410 else {"message": "Gateway Time-out"})
        return None

    def get(self, url, params=None, headers=None, timeout=None, cookies=None):
        path = urlsplit(url).path
        if path.endswith("shipping-label/"):
            return Resp(data={"status": "ok", "url": "https://report-prod.jubelio.com/?&token=T",
                              "title": "Label Pengiriman"})
        if path == "/":
            self.host_halaman.append(urlsplit(url).netloc)
            return self._ganggu("halaman") or Resp(content=self.HTML.encode(),
                                                   headers={"content-type": "text/html"})
        if path.endswith("/info"):
            self.timeout_info.add(timeout)
            return self._ganggu("info") or Resp(200, {})
        if "/documents/" in path:
            return self._ganggu("unduh") or Resp(content=b"%PDF-1.4 x",
                                                 headers={"content-type": "application/pdf"})
        raise AssertionError(f"GET tak dikenal {url}")

    def post(self, url, json=None, headers=None, timeout=None, cookies=None):
        path = urlsplit(url).path
        if path.endswith("/clients"):
            self.client += 1
            return self._ganggu("clients") or Resp(data={"clientId": f"c{self.client}"})
        if path.endswith("/parameters"):
            return Resp(data=[{"id": k, "value": v} for k, v in json["parameterValues"].items()])
        if path.endswith("/instances"):
            return Resp(201, {"instanceId": "i1"})
        if path.endswith("/documents"):
            self.langkah.append("documents")
            antre = self.gangguan.get("documents")
            if antre:
                kode = antre.pop(0)
                return Resp(kode, self.EXPIRED if kode == 410 else {"message": "x"})
            return Resp(202, {"documentId": "d1"})
        raise AssertionError(f"POST tak dikenal {url}")


def _unduh_dengan_gangguan(gangguan: dict[str, list[int]]) -> tuple[_SesiReportGangguan, Path | Exception]:
    sesi = _SesiReportGangguan(gangguan)
    k = pl.Klien("TKN", sesi=sesi, tidur=lambda s: None)
    with tempfile.TemporaryDirectory() as d:
        try:
            hasil = pl.unduh_label(k, [1], Path(d) / "x.pdf")
            assert hasil.read_bytes().startswith(b"%PDF")
        except pl.ProsesError as e:
            hasil = e
    return sesi, hasil


def uji_unduh_label_410_di_documents_diulang_dengan_client_baru():
    sesi, hasil = _unduh_dengan_gangguan({"documents": [410]})
    assert isinstance(hasil, Path), hasil
    assert sesi.client == 2, f"harus buat client baru setelah 410 di documents: {sesi.client}"
    assert sesi.langkah.count("documents") == 2, \
        f"410 = client hilang -> jangan coba HTML5 di client yang sama: {sesi.langkah}"
    print("  410 Expired di langkah documents (20 dari 26 picklist insiden 2026-10-06): diulang "
          "dari awal dengan client baru, tidak buang waktu coba HTML5 di client yang sudah hilang")


def uji_unduh_label_410_saat_unduh_pdf_diulang_dengan_client_baru():
    # 410 di domain utama DAN cadangan report.jubelio.com (PICK-000157363 di insiden)
    sesi, hasil = _unduh_dengan_gangguan({"unduh": [410, 410]})
    assert isinstance(hasil, Path), hasil
    assert sesi.client == 2, sesi.client
    print("  410 Expired saat unduh PDF: dikenali sebagai client kedaluwarsa & diulang dari awal")


def uji_unduh_label_410_terus_menerus_berhenti_setelah_batas_waktu():
    lama, pl.TUNGGU_LABEL_S = pl.TUNGGU_LABEL_S, 0
    try:
        sesi, hasil = _unduh_dengan_gangguan({"documents": [410] * 10})
    finally:
        pl.TUNGGU_LABEL_S = lama
    assert isinstance(hasil, pl.ProsesError) and pl._expired(hasil), hasil
    assert sesi.client == 1, "batas waktu habis -> tidak diulang lagi"
    print("  410 Expired terus-menerus: berhenti setelah TUNGGU_LABEL_S (tidak loop selamanya)")


def uji_unduh_label_dokumen_macet_diulang_dengan_client_baru_bukan_html5():
    # info terus 202 (dokumen tidak kunjung jadi) - PICK-000157341/157346/157438 insiden
    # 2026-10-06: dulu ditunggu 180 detik + HTML5 180 detik di client/node yang SAMA
    lama, pl.TUNGGU_PDF_S = pl.TUNGGU_PDF_S, 0
    try:
        sesi, hasil = _unduh_dengan_gangguan({"info": [202]})
    finally:
        pl.TUNGGU_PDF_S = lama
    assert isinstance(hasil, Path), hasil
    assert sesi.client == 2, f"dokumen macet -> ulangi dengan client baru: {sesi.client}"
    assert sesi.langkah.count("documents") == 2, \
        f"jangan coba HTML5 di client/node yang macet (1 dokumen per percobaan): {sesi.langkah}"
    assert sesi.timeout_info == {pl.TUNGGU_INFO_DOKUMEN_S}, sesi.timeout_info
    print("  dokumen macet (> TUNGGU_PDF_S): diulang dari awal dengan client baru, tidak HTML5 "
          "di client yang sama; cek status pakai timeout request pendek")


def uji_unduh_label_dokumen_macet_terus_berhenti_setelah_batas_waktu():
    lama = pl.TUNGGU_PDF_S, pl.TUNGGU_LABEL_S
    pl.TUNGGU_PDF_S, pl.TUNGGU_LABEL_S = 0, 0
    try:
        sesi, hasil = _unduh_dengan_gangguan({"info": [202] * 10})
    finally:
        pl.TUNGGU_PDF_S, pl.TUNGGU_LABEL_S = lama
    assert isinstance(hasil, pl.DokumenMacet), hasil
    assert "1 percobaan" in str(hasil), hasil
    assert sesi.client == 1, "batas waktu habis -> tidak diulang lagi"
    print("  dokumen macet terus-menerus: berhenti setelah TUNGGU_LABEL_S, jumlah percobaan "
          "tercantum di pesan TERHENTI")


def uji_unduh_label_pdf_gagal_lain_tetap_lewat_html5():
    sesi, hasil = _unduh_dengan_gangguan({"documents": [500]})
    assert isinstance(hasil, Path), hasil
    assert sesi.client == 1 and sesi.langkah.count("documents") == 3, (sesi.client, sesi.langkah)
    print("  PDF langsung gagal selain 410/macet (mis. HTTP 500): tetap fallback HTML5 -> PDF "
          "di client yang sama seperti cara web")


def uji_unduh_label_host_utama_report_lalu_cadangan_report_prod():
    sesi, hasil = _unduh_dengan_gangguan({})
    assert isinstance(hasil, Path) and sesi.host_halaman == ["report.jubelio.com"], sesi.host_halaman
    print("  unduh_label: dicoba di report.jubelio.com dulu (report-prod tidak disentuh kalau lancar)")

    sesi, hasil = _unduh_dengan_gangguan({"clients": [500]})
    assert isinstance(hasil, Path), hasil
    assert sesi.host_halaman == ["report.jubelio.com", "report-prod.jubelio.com"], sesi.host_halaman
    print("  gagal di report.jubelio.com -> langsung ulang dari awal di report-prod.jubelio.com")


def uji_unduh_label_gagal_di_kedua_host_tidak_diulang_lagi():
    sesi, hasil = _unduh_dengan_gangguan({"clients": [500, 500]})
    assert isinstance(hasil, pl.ProsesError) and "500" in str(hasil), hasil
    assert sesi.client == 2, sesi.client
    print("  error selain 410/macet di KEDUA host: TERHENTI, tidak diulang lagi")


def uji_report_504_diulang_tapi_api_utama_tidak():
    sesi, hasil = _unduh_dengan_gangguan({"halaman": [504, 502]})
    assert isinstance(hasil, Path), hasil
    assert sesi.langkah.count("halaman") == 3, sesi.langkah
    print("  HTTP 504/502 dari report-prod (halaman label, retry insiden 2026-10-06): diulang")

    sesi, hasil = _unduh_dengan_gangguan({"halaman": [504] * (2 * pl.MAKS_COBA_KONEKSI)})
    assert isinstance(hasil, pl.ProsesError) and "504" in str(hasil), hasil
    assert sesi.langkah.count("halaman") == 2 * pl.MAKS_COBA_KONEKSI, sesi.langkah
    print(f"  504 terus-menerus: {pl.MAKS_COBA_KONEKSI}x percobaan per host (2 host), lalu berhenti")

    class ApiUtama504:
        panggil = 0

        def post(self, url, json=None, headers=None, timeout=None, cookies=None):
            ApiUtama504.panggil += 1
            return Resp(504, {"message": "Gateway Time-out"})

    k = pl.Klien("TKN", sesi=ApiUtama504(), tidur=lambda s: None)
    try:
        k.post("wms/sales/picklists/", {})
    except pl.ProsesError:
        pass
    assert ApiUtama504.panggil == 1, \
        "POST API utama (mis. buat picklist) TIDAK boleh diulang saat 504 - bisa picklist ganda"
    print("  504 di API utama (buat picklist dll) TIDAK diulang - mencegah picklist ganda")


def uji_perintah_lanjut_di_catatan_terhenti():
    folder = Path("label-pengiriman") / "2026-10-06" / "12"
    p = pl.perintah_lanjut("PICK-000157269", folder, "KOMBINASI-REGULER-BLOK-B",
                           subfolder="KOMBINASI")
    assert p == (r".\bat\jalankan.bat --lanjut PICK-000157269 --nama KOMBINASI-REGULER-BLOK-B "
                 "--subfolder KOMBINASI --sesi 2026-10-06/12 --jalankan"), p
    p = pl.perintah_lanjut("PICK-000157391", folder, "TRC1", tag="SPX_SPESIAL")
    assert "--nama TRC1 --tag SPX_SPESIAL --sesi 2026-10-06/12" in p and "--subfolder" not in p, p

    class JubelioPalsuTerhenti:
        def get(self, url, params=None, headers=None, timeout=None, cookies=None):
            raise AssertionError(f"GET tak dikenal {url}")

        def post(self, url, json=None, headers=None, timeout=None, cookies=None):
            if url.endswith("items-to-pick/"):
                return Resp(data=[{"salesorder_detail_id": 9000 + i, "item_id": 1, "location_id": -1,
                                   "qty_ordered": "1.0000", "salesorder_id": i, "bundle_item_id": 0,
                                   "package_detail_id": None, "package_id": None, "end_qty": "999.0000",
                                   "item_full_name": "X", "salesorder_no": f"SO{i}"} for i in json["ids"]])
            if url.endswith("wms/sales/picklists/"):
                return Resp(data={"status": "ok", "data": {
                    "picks": [{"picklist_id": 1, "picklist_no": "PICK-000157269", "status": "ok"}],
                    "invalidSO": []}})
            raise AssertionError(f"POST tak dikenal {url}")

    asli = pl.lanjutkan_picklist

    def stub(*a, **kw):
        raise pl.ProsesError("report documents gagal (HTTP 410)")
    pl.lanjutkan_picklist = stub
    try:
        k = pl.Klien("TKN", sesi=JubelioPalsuTerhenti(), tidur=lambda s: None)
        with tempfile.TemporaryDirectory() as d:
            sesi = Path(d) / "2026-10-06" / "12"
            hasil = pl._proses_channel_batch(
                k, "Reguler kombinasi", "KOMBINASI-REGULER-BLOK-B", [{"salesorder_id": 5}],
                Path(d) / "riwayat.xlsx", sesi, subfolder=pl.SUBFOLDER_KOMBINASI)
            pl.tutup_riwayat()
    finally:
        pl.lanjutkan_picklist = asli
    catatan = hasil[0]["Catatan"]
    assert catatan.startswith("TERHENTI: report documents gagal (HTTP 410)"), catatan
    assert catatan.endswith(r"Lanjutkan: .\bat\jalankan.bat --lanjut PICK-000157269 --nama "
                            "KOMBINASI-REGULER-BLOK-B --subfolder KOMBINASI --sesi 2026-10-06/12 "
                            "--jalankan"), catatan
    assert "run.bat" not in catatan, "run.bat sudah lama diganti jalankan.bat"
    print("  Catatan TERHENTI berisi perintah --lanjut LENGKAP (nama, subfolder, sesi asal) "
          "pakai jalankan.bat - tinggal disalin, PDF-nya otomatis ke subfolder yang benar")


def uji_lanjutkan_nama_subfolder_dan_sesi_sama_dengan_alur_asal():
    j = JubelioPalsu(_html_label())
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    _picklist_selesai(j, [9068214])
    with tempfile.TemporaryDirectory() as d:
        sesi = Path(d) / "2026-10-06" / "11"
        baris = pl.lanjutkan(k, "PICK-000154839", sesi, Path(d) / "riwayat.xlsx",
                             nama="KOMBINASI-REGULER-BLOK-B", subfolder=pl.SUBFOLDER_KOMBINASI)
        pl.tutup_riwayat()
    pdf = Path(baris["File Label"])
    assert pdf.parent == sesi / pl.SUBFOLDER_KOMBINASI, pdf
    assert re.fullmatch(r"PICK-000154839_KOMBINASI-REGULER-BLOK-B_\d{4}-\d\d-\d\d_\d{6}\.pdf",
                        pdf.name), pdf.name
    assert baris["SKU"] == "KOMBINASI-REGULER-BLOK-B", baris
    print("  --lanjut --nama/--subfolder: PDF bernama & di subfolder sama dengan alur asalnya "
          "(terbaca print_spesial.py --jenis kombinasi)")

    j = JubelioPalsu(_html_label())
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    _picklist_selesai(j, [9068214])
    j.picklist["items"][0]["item_code"] = "MX-5054-3"
    with tempfile.TemporaryDirectory() as d:
        baris = pl.lanjutkan(k, "PICK-000154839", Path(d), Path(d) / "riwayat.xlsx",
                             nama="MX-5054-3", tag="SPX_SPESIAL")
        pl.tutup_riwayat()
        pdf = Path(baris["File Label"])
        assert pdf.parent.name == "SPX_SPESIAL", pdf
        assert pdf.name.startswith("PICK-000154839_SPX_SPESIAL_MX-5054-3_"), pdf.name
        assert (Path(d) / "detail-resi-bukan-spesial-spx.xlsx").exists(), \
            "SKU spesial yang dilanjutkan tetap dicatat ke detail resi seperti alur aslinya"
    print("  --lanjut --tag SPX_SPESIAL: format nama & subfolder SKU spesial sama dgn Alur 1")


def uji_lanjutkan_tanpa_nama_tidak_pakai_gabungan_puluhan_sku():
    j = JubelioPalsu(_html_label())
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    _picklist_selesai(j, [9068214] * 70)                # 70 SKU seperti PICK-000157269
    for n, item in enumerate(j.picklist["items"]):
        item["item_code"] = f"C222-AK394-{n:03d}"
    with tempfile.TemporaryDirectory() as d:
        baris = pl.lanjutkan(k, "PICK-000154839", Path(d), Path(d) / "riwayat.xlsx")
        pl.tutup_riwayat()
    nama = Path(baris["File Label"]).name
    assert nama.startswith("PICK-000154839_LANJUTAN_") and len(nama) < 60, nama
    print("  --lanjut tanpa --nama utk picklist 70 SKU: nama file PICK-..._LANJUTAN_... (dulu "
          "gabungan 70 SKU, >255 karakter -> gagal disimpan di Windows)")


def uji_label_lazada_pakai_isfromlz():
    # sniff 2026-10-07: web memanggil shipping-label/ dengan isFromLz=true untuk Lazada (template
    # "Label Pengiriman Lazada"); tanpa itu Jubelio memberi template umum -> PDF beda dari manual
    def _jalankan(source):
        j = JubelioPalsu(_html_label())
        k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
        _picklist_selesai(j, [9068214, 9068180])
        for o in j.orders:
            o["source"] = source
        with tempfile.TemporaryDirectory() as d:
            pl.lanjutkan(k, "PICK-000154839", Path(d) / "label", Path(d) / "riwayat.xlsx")
        return [b for m, p, b in j.log if p.endswith("shipping-label/")]

    assert _jalankan(pl.CHANNEL_ID_LAZADA) == [
        {"ids[0]": 9068214, "ids[1]": 9068180, "tz": "Asia/Jakarta", "isFromLz": "true"}]
    assert "isFromLz" not in _jalankan(pl.CHANNEL_ID_SHOPEE)[0]
    print("  label Lazada: shipping-label/ diminta dengan isFromLz=true, channel lain tidak")



# ----------------------------------------------------------------------------------------
# Mode event (SPX Hemat / SPX Standard dipisah) - lihat proses_label.KURIR_PILIHAN
# ----------------------------------------------------------------------------------------
def uji_kurir_event_penamaan_tidak_bentrok_dengan_spx_biasa():
    assert pl.KURIR_PILIHAN["spx-hemat"] == "spx hemat"
    assert pl.KURIR_PILIHAN["spx-standard"] == "spx standard"
    assert pl._tag_spesial("spx-hemat") == "SPXHEMAT_SPESIAL"
    assert pl._gabung_kurir(pl.SUBFOLDER_SATUAN, "spx-hemat") == "SPXHEMAT_SATUAN"
    assert pl._gabung_kurir(pl.SUBFOLDER_KOMBINASI, "spx-hemat") == "SPXHEMAT_KOMBINASI"
    assert pl._label_kurir_file("1QTY-REGULER-BLOK-B1", "spx-hemat") == "SPXHEMAT-1QTY-REGULER-BLOK-B1"
    assert pl._nama_kurir("1 Qty Reguler BLOK-A", "spx-hemat") == "SPX-HEMAT 1 Qty Reguler BLOK-A"
    # awalan SPX_ biasa tidak boleh tertukar dengan SPXHEMAT_ (dan sebaliknya)
    assert pl.nama_detail_per_kurir("detail-resi-spesial.xlsx", "SPX_SPESIAL") \
        == "detail-resi-spesial-spx.xlsx"
    assert pl.nama_detail_per_kurir("detail-resi-spesial.xlsx", "SPXHEMAT_SPESIAL") \
        == "detail-resi-spesial-spxhemat.xlsx"
    assert pl.nama_detail_per_kurir("detail-resi-spesial.xlsx", "JNT_SPESIAL") \
        == "detail-resi-spesial-jnt.xlsx"
    assert pl.nama_detail_per_kurir("detail-resi-spesial.xlsx", pl.TAG_SPESIAL) \
        == "detail-resi-spesial.xlsx"
    # print_spesial.py menurunkan jenis cetak harian dari KURIR_LABEL_FILE: varian event
    # SENGAJA tidak masuk ke sana (cetak harian tidak boleh berubah)
    assert set(pl.KURIR_LABEL_FILE) == {"jnt", "spx"}
    print("  kurir event: tag/subfolder/label SPXHEMAT_*, tidak bentrok dengan SPX_*, "
          "KURIR_LABEL_FILE harian tidak berubah")


class _SesiRekam:
    """Sesi tiruan minimal: catat params GET, kembalikan data tetap."""

    def __init__(self, data):
        self.data = data
        self.params = []

    def get(self, url, params=None, headers=None, timeout=None, cookies=None):
        self.params.append(params)
        return Resp(data={"data": self.data, "totalCount": len(self.data)})


def uji_cari_pesanan_dan_saring_untuk_spx_hemat_dan_standard():
    data = [{"salesorder_no": "A", "shipper": "SPX Hemat", "grand_total": "1000", "total_qty": "1"},
            {"salesorder_no": "B", "shipper": "SPX Standard", "grand_total": "1000", "total_qty": "1"},
            {"salesorder_no": "C", "shipper": "J&T Express Hemat", "grand_total": "1000", "total_qty": "1"}]
    for kurir, nilai, lolos in (("spx-hemat", "spx hemat", {"A"}),
                                ("spx-standard", "spx standard", {"B"})):
        sesi = _SesiRekam(data)
        k = pl.Klien("TKN", sesi=sesi, tidur=lambda s: None)
        hasil = pl.cari_pesanan(k, "X", kurir)
        assert sesi.params[0]["couriers[0]"] == nilai and "couriers[1]" not in sesi.params[0]
        pakai, buang = pl.saring(hasil, {"A", "B", "C"}, kurir)
        assert {o["salesorder_no"] for o in pakai} == lolos, (kurir, pakai)
        assert len(buang) == 2 and all(a.startswith("kurir ") for _, a in buang), buang
    print("  cari_pesanan/saring: spx-hemat -> couriers[0]='spx hemat' & hanya SPX Hemat lolos "
          "(SPX Standard & J&T Hemat dibuang); spx-standard sebaliknya")


def uji_filter_tipe_pesanan_juga_untuk_varian_spx():
    # pesanan SPX "pengiriman kilat" tidak boleh ikut: filter order_type dulu hanya aktif untuk
    # couriers == "spx" persis -> "spx hemat"/"spx standard" harus ikut kena filter itu
    for nilai in ("spx", "spx hemat", "spx standard"):
        sesi = _SesiRekam([])
        k = pl.Klien("TKN", sesi=sesi, tidur=lambda s: None)
        pl._ambil_pesanan_channel_mentah(k, None, [nilai])
        assert [sesi.params[0][f"order_type[{i}]"] for i in range(len(pl.TIPE_PESANAN_FILTER))] \
            == pl.TIPE_PESANAN_FILTER, nilai
    sesi = _SesiRekam([])
    k = pl.Klien("TKN", sesi=sesi, tidur=lambda s: None)
    pl._ambil_pesanan_channel_mentah(k, None, ["j&t"])
    assert "order_type[0]" not in sesi.params[0], "J&T tanpa channel Shopee: tidak difilter"
    print("  filter order_type (tanpa pesanan kilat) berlaku untuk spx, spx hemat, spx standard")


def uji_saring_sampai_batas_jam():
    import datetime as dt

    batas = pl.batas_jam_hari_ini(12, dt.datetime(2026, 9, 29, 13, 0, tzinfo=pl.WIB))
    assert batas == dt.datetime(2026, 9, 29, 12, 0, tzinfo=pl.WIB)
    data = [{"id": 1, "transaction_date": "2026-09-29T05:00:00.000Z"},    # 12:00:00 WIB -> ikut
            {"id": 2, "transaction_date": "2026-09-29T05:00:01.000Z"},    # 12:00:01 -> tidak
            {"id": 3, "transaction_date": None},                          # tanpa tanggal -> buang
            {"id": 4, "transaction_date": "2026-09-29T02:00:00.000Z"}]
    assert [o["id"] for o in pl.saring_sampai_batas(data, batas)] == [1, 4]
    assert pl.saring_sampai_batas(data, None) is data, "batas None = tidak menyaring sama sekali"
    k = pl.Klien("TKN", sesi=_SesiRekam([
        {"salesorder_no": f"A{d['id']}", "shipper": "SPX Hemat", **d} for d in data]),
        tidur=lambda s: None)
    assert [o["id"] for o in pl.cari_pesanan(k, "X", "spx-hemat", batas)] == [1, 4]
    assert len(pl.cari_pesanan(k, "X", "spx-hemat")) == 4, "tanpa batas: perilaku lama"
    print("  saring_sampai_batas: <= batas ikut (12:00:00 pas ikut), tanpa tanggal dibuang, "
          "batas None = lama; cari_pesanan meneruskan batas")


class JubelioPalsuSpxStandard(JubelioPalsuShopeePagi):
    """Seperti JubelioPalsuShopeePagi, tapi TANPA mengunci channel (SPX Standard seharian pakai
    CHANNEL_IDS_REGULER) dan mengharuskan couriers[0]='spx standard' di semua query."""

    def get(self, url, params=None, headers=None, timeout=None, cookies=None):
        if url.endswith("ready-to-process/"):
            self.log.append(("GET", url, params))
            assert params.get("couriers[0]") == "spx standard", params
            assert "couriers[1]" not in params
            assert [params[f"order_type[{i}]"] for i in range(len(pl.TIPE_PESANAN_FILTER))] \
                == pl.TIPE_PESANAN_FILTER
            combos = {v for kk, v in params.items() if kk.startswith("combination[")}
            if combos:
                cocok = [so for so, c in self.rak.items() if c in combos]
                return Resp(data={"data": [{"salesorder_id": so} for so in cocok],
                                  "totalCount": len(cocok)})
            return Resp(data={"data": self.pesanan, "totalCount": len(self.pesanan)})
        return super().get(url, params, headers, timeout, cookies)


def _jalankan_spx_standard(pagi: bool):
    import datetime as dt

    j = JubelioPalsuSpxStandard()
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    sekarang = dt.datetime(2026, 9, 29, 13, 0, 0, tzinfo=pl.WIB)
    panggilan = []
    asli = pl.lanjutkan_picklist

    def stub(k, pid, pno, jumlah, sku, folder_label, nama_file=None, subfolder=None):
        panggilan.append((sku, jumlah, subfolder))
        return {"Waktu": "-", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah,
                "Resi Keluar": jumlah, "File Label": f"{pno}_{sku}_x.pdf", "Catatan": ""}
    pl.lanjutkan_picklist = stub
    try:
        with tempfile.TemporaryDirectory() as d:
            pl.rencana_spx_standard(k, pagi, sekarang)       # mode uji: tidak boleh POST
            assert not [x for x in j.log if x[0] == "POST"], "mode uji tidak boleh POST"
            pl.proses_spx_standard(k, Path(d) / "riwayat.xlsx", Path(d) / "label", pagi, sekarang)
    finally:
        pl.lanjutkan_picklist = asli
    return {sku: (jumlah, sub) for sku, jumlah, sub in panggilan}


def uji_spx_standard_seharian_hanya_per_blok():
    hasil = _jalankan_spx_standard(pagi=False)
    # id 1-5 Shopee (Lazada id 6 dibuang), semua jam ikut; id 1,2 -> blok A; id 3,4,5 -> LAINNYA
    assert hasil == {"SPX-STANDARD-BLOK-A": (2, pl.SUBFOLDER_SPX_STANDARD),
                     "SPX-STANDARD-LAINNYA": (3, pl.SUBFOLDER_SPX_STANDARD)}, hasil
    print("  SPX Standard seharian: tanpa batas jam, hanya per blok (BLOK-A/LAINNYA), "
          "subfolder SPX_STANDARD, tidak ada pecahan spesial/satuan/kombinasi")


def uji_spx_standard_spesial_dulu_lalu_sisanya_per_blok():
    import datetime as dt

    class JubelioPalsuStdSpesial(JubelioPalsuSpxStandard):
        """5 pesanan SPX Standard Shopee (id 1-5): SKU-A x3 (= MIN_RESI, spesial), SKU-B x2 (ikut blok)."""

        def __init__(self):
            super().__init__()
            self.pesanan = [dict(o, total_qty="1.0000") for o in self.pesanan]

        def post(self, url, json=None, headers=None, timeout=None, cookies=None):
            if url.endswith("items-to-pick/"):
                return Resp(data=[{"salesorder_detail_id": 9000 + i, "item_id": 1, "location_id": -1,
                                   "qty_ordered": "1.0000", "salesorder_id": i, "bundle_item_id": 0,
                                   "package_detail_id": None, "package_id": None, "end_qty": "999.0000",
                                   "item_full_name": ("SKU-A" if i <= 3 else "SKU-B") + " - Baju",
                                   "salesorder_no": f"SO{i}"} for i in json["ids"]])
            return super().post(url, json, headers, timeout, cookies)

    sekarang = dt.datetime(2026, 9, 29, 13, 0, 0, tzinfo=pl.WIB)
    asli = pl.lanjutkan_picklist
    for pagi, label_spesial, sub_spesial, label_blok, sub_blok in (
            (False, "SPX-STANDARD-SPESIAL-SKU-A", pl.SUBFOLDER_SPX_STANDARD_SPESIAL,
             "SPX-STANDARD-BLOK", pl.SUBFOLDER_SPX_STANDARD),
            (True, "SHOPEE-PAGI-SPX-STANDARD-SPESIAL-SKU-A", pl.SUBFOLDER_SPX_STANDARD_SPESIAL,
             "SHOPEE-PAGI-SPX-STANDARD-BLOK", pl.SUBFOLDER_SPX_PAGI)):
        j = JubelioPalsuStdSpesial()
        if pagi:     # hanya id 1-3 yang jam pesannya <= 12:00; SKU-A x3 tetap spesial
            j.pesanan = [o for o in j.pesanan if o["salesorder_id"] <= 3]
        k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
        panggilan = []

        def stub(k, pid, pno, jumlah, sku, folder_label, nama_file=None, subfolder=None):
            panggilan.append((sku, jumlah, subfolder))
            return {"Waktu": "-", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah,
                    "Resi Keluar": jumlah, "File Label": "", "Catatan": ""}
        pl.lanjutkan_picklist = stub
        try:
            with tempfile.TemporaryDirectory() as d:
                pl.rencana_spx_standard(k, pagi, sekarang, spesial_saja=True)    # mode uji: tidak boleh POST
                assert not [x for x in j.log if x[0] == "POST"], "mode uji tidak boleh POST"
                pl.proses_spx_standard(k, Path(d) / "riwayat.xlsx", Path(d) / "label", pagi, sekarang,
                                       spesial_saja=True)
        finally:
            pl.lanjutkan_picklist = asli
        assert [(s, n, f) for s, n, f in panggilan] == [(label_spesial, 3, sub_spesial)], (pagi, panggilan)
        info = pl._spesial_terpisah(label_spesial)
        assert info and info[1] == sub_spesial, info
        assert info[2] == f"SPX-STANDARD-SPESIAL/{pl.NAMA_DETAIL_SPESIAL_SPX_STANDARD}", info
    assert pl.SUBFOLDER_SPX_STANDARD == "SPX_STANDARD" and pl.SUBFOLDER_SPX_STANDARD_SPESIAL == "SPX-STANDARD-SPESIAL"
    assert pl.SUBFOLDER_SPX_STANDARD_SPESIAL not in (pl.SUBFOLDER_SPX_STANDARD, pl.SUBFOLDER_SPX_PAGI_SPESIAL)
    print("  SPX Standard spesial (seharian & pagi): SKU >= MIN_RESI jadi picklist SPESIAL-<SKU> "
          "(folder SPX-STANDARD-SPESIAL, terpisah dari SPX_STANDARD), detail resi terpetakan lewat SPESIAL_TERPISAH")


def uji_spx_standard_shopee_pagi_dibatasi_jam_12():
    hasil = _jalankan_spx_standard(pagi=True)
    assert hasil == {
        "SHOPEE-PAGI-SPX-STANDARD-BLOK-A": (2, pl.SUBFOLDER_SPX_PAGI),
        "SHOPEE-PAGI-SPX-STANDARD-LAINNYA": (1, pl.SUBFOLDER_SPX_PAGI)}, hasil
    print("  Shopee Pagi SPX Standard: hanya jam pesan <= 12:00 (id 1-3), per blok, "
          "subfolder SPX_PAGI")



class JubelioPalsuRegulerHemat(JubelioPalsuReguler):
    """Seperti JubelioPalsuReguler tapi untuk kurir="spx-hemat": filter kurir harus tepat
    couriers[0]='spx hemat'. SO-4 dipesan 13:00 WIB (lewat batas 12:00), sisanya 09:00 WIB."""

    def __init__(self):
        super().__init__()
        for o in self.pesanan:
            o["transaction_date"] = ("2026-09-29T06:00:00.000Z" if o["salesorder_id"] == 4
                                     else "2026-09-29T02:00:00.000Z")

    def get(self, url, params=None, headers=None, timeout=None, cookies=None):
        if url.endswith("ready-to-process/") and not any(
                kk.startswith("combination[") for kk in params):
            self.log.append(("GET", url, params))
            assert params.get("couriers[0]") == "spx hemat" and "couriers[1]" not in params, params
            assert [params[f"order_type[{i}]"] for i in range(len(pl.TIPE_PESANAN_FILTER))] \
                == pl.TIPE_PESANAN_FILTER, "SPX hemat -> pesanan kilat harus difilter"
            return Resp(data={"data": self.pesanan, "totalCount": len(self.pesanan)})
        return super().get(url, params, headers, timeout, cookies)


def uji_reguler_spx_hemat_nama_label_subfolder_dan_batas_jam():
    import datetime as dt

    j = JubelioPalsuRegulerHemat()
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    spesial = {"SO-1", "SO-2"}
    panggilan = []
    asli = pl.lanjutkan_picklist

    def stub(k, pid, pno, jumlah, sku, folder_label, nama_file=None, subfolder=None):
        panggilan.append((sku, nama_file, subfolder))
        return {"Waktu": "-", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah,
                "Resi Keluar": jumlah, "File Label": f"{pno}_{sku}_x.pdf", "Catatan": ""}
    pl.lanjutkan_picklist = stub
    try:
        with tempfile.TemporaryDirectory() as d:
            pl.rencana_reguler(k, spesial, kurir="spx-hemat")      # mode uji tidak boleh POST
            assert not [x for x in j.log if x[0] == "POST"]
            pl.proses_reguler(k, spesial, Path(d) / "r.xlsx", Path(d) / "label", kurir="spx-hemat")
            penuh = list(panggilan)
            panggilan.clear()
            batas = pl.batas_jam_hari_ini(12, dt.datetime(2026, 9, 29, 13, 0, tzinfo=pl.WIB))
            pl.proses_reguler(k, spesial, Path(d) / "r2.xlsx", Path(d) / "label2",
                              kurir="spx-hemat", batas=batas)
            dibatasi = list(panggilan)
    finally:
        pl.lanjutkan_picklist = asli

    assert [s for s, _, _ in penuh] == [
        "SPX-HEMAT-1QTY-REGULER-BLOK-A1-1", "SPX-HEMAT-1QTY-REGULER-BLOK-B1-2", "SPX-HEMAT-1QTY-REGULER-BLOK-C2-4",
        "SPX-HEMAT-1QTY-REGULER-LAINNYA", "SPX-HEMAT-KOMBINASI-REGULER-BLOK-A",
        "SPX-HEMAT-KOMBINASI-REGULER-BLOK-AB"], penuh
    for sku, nama_file, subfolder in penuh:
        assert nama_file == sku.replace("SPX-HEMAT-", "SPXHEMAT-"), (sku, nama_file)
        assert subfolder == ("SPXHEMAT_SATUAN" if "1QTY" in sku else "SPXHEMAT_KOMBINASI"), sku
    print("  reguler spx-hemat: label SPX-HEMAT-*, nama file SPXHEMAT-*, subfolder "
          "SPXHEMAT_SATUAN/SPXHEMAT_KOMBINASI, filter couriers[0]='spx hemat'")

    # SO-4 (satu-satunya 1qty blok B) dipesan 13:00 WIB -> lewat batas 12:00 -> blok B hilang
    assert "SPX-HEMAT-1QTY-REGULER-BLOK-B1-2" not in [s for s, _, _ in dibatasi], dibatasi
    assert len(dibatasi) == len(penuh) - 1, dibatasi
    print("  reguler spx-hemat dengan batas jam 12:00: pesanan 13:00 tidak ikut, sisanya sama")



def uji_spx_hemat_pagi_folder_terpisah_dan_batas_jam_otomatis():
    import datetime as dt

    # folder/tag/label SPX Hemat Shopee Pagi TERPISAH dari SPX Hemat sisa hari
    assert pl._tag_spesial("spx-hemat-pagi") == "SPXHEMATPAGI_SPESIAL"
    assert pl._gabung_kurir(pl.SUBFOLDER_SATUAN, "spx-hemat-pagi") == "SPXHEMATPAGI_SATUAN"
    assert pl._gabung_kurir(pl.SUBFOLDER_KOMBINASI, "spx-hemat-pagi") == "SPXHEMATPAGI_KOMBINASI"
    assert pl._label_kurir("1QTY-REGULER-BLOK-B1", "spx-hemat-pagi") == "SPX-HEMAT-PAGI-1QTY-REGULER-BLOK-B1"
    assert pl._label_kurir_file("1QTY-REGULER-BLOK-B1", "spx-hemat-pagi") \
        == "SPXHEMATPAGI-1QTY-REGULER-BLOK-B1"
    assert len({pl._tag_spesial(k) for k in ("spx", "spx-hemat", "spx-hemat-pagi")}) == 3
    # filter kurir ke Jubelio SAMA dengan spx-hemat (hanya folder/label yang dipisah)
    assert pl.KURIR_PILIHAN["spx-hemat-pagi"] == pl.KURIR_PILIHAN["spx-hemat"] == "spx hemat"
    # file detail resi juga terpisah, dan awalan SPXHEMAT_ tidak menangkap SPXHEMATPAGI_
    assert pl.nama_detail_per_kurir("detail-resi-spesial.xlsx", "SPXHEMATPAGI_SPESIAL") \
        == "detail-resi-spesial-spxhematpagi.xlsx"
    assert pl.nama_detail_per_kurir("detail-resi-spesial.xlsx", "SPXHEMAT_SPESIAL") \
        == "detail-resi-spesial-spxhemat.xlsx"
    # batas jam otomatis hanya untuk spx-hemat-pagi
    sekarang = dt.datetime(2026, 10, 10, 13, 0, tzinfo=pl.WIB)
    assert pl.batas_untuk_kurir("spx-hemat-pagi", sekarang) == dt.datetime(
        2026, 10, 10, 12, 0, tzinfo=pl.WIB)
    for kurir in (None, "jnt", "spx", "spx-hemat", "spx-standard"):
        assert pl.batas_untuk_kurir(kurir, sekarang) is None, kurir
    print("  spx-hemat-pagi: tag/subfolder/label/detail resi SPXHEMATPAGI_* terpisah; filter "
          "kurir sama dgn spx-hemat; batas jam 12:00 otomatis hanya untuknya")


def uji_proses_channel_batch_picklist_serial_tunggu_paralel():
    import time

    asli = (pl.buat_picklist_channel, pl.lanjutkan_picklist, pl.catat_riwayat,
            pl.rekap_master_excel.catat, pl.peringatan_picklist.ambil_nomor_hilang,
            pl.peringatan_gagal.catat_terhenti)
    urutan_buat, aktif, puncak, dicatat = [], [0], [0], []
    kunci = threading.Lock()

    def buat(k, ids):
        urutan_buat.append(ids[0])
        return ids[0], f"PICK-{ids[0]}", ids

    def lanjut(k, pid, pno, jumlah, sku, folder, nama_file=None, tag=None, subfolder=None):
        with kunci:
            aktif[0] += 1
            puncak[0] = max(puncak[0], aktif[0])
        time.sleep(0.3)
        with kunci:
            aktif[0] -= 1
        if pid == 2:
            raise pl.ProsesError("macet")
        return {"Waktu": "x", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah,
                "Resi Keluar": jumlah, "File Label": "f.pdf", "Catatan": ""}

    pl.buat_picklist_channel, pl.lanjutkan_picklist = buat, lanjut
    pl.catat_riwayat = lambda f, b: dicatat.append(b["No Picklist"])
    pl.rekap_master_excel.catat = lambda *a, **kw: None
    pl.peringatan_picklist.ambil_nomor_hilang = lambda: []
    pl.peringatan_gagal.catat_terhenti = lambda *a, **kw: None
    try:
        sub = {"A": [{"salesorder_id": 1}], "B": [{"salesorder_id": 2}],
               "C": [{"salesorder_id": 3}]}
        t0 = time.monotonic()
        hasil = pl._proses_subkelompok(None, "X", "LBL", sub, Path("riwayat.xlsx"),
                                       Path("sesi"), kurir=None)
        lama = time.monotonic() - t0
    finally:
        (pl.buat_picklist_channel, pl.lanjutkan_picklist, pl.catat_riwayat,
         pl.rekap_master_excel.catat, pl.peringatan_picklist.ambil_nomor_hilang,
         pl.peringatan_gagal.catat_terhenti) = asli
    assert urutan_buat == [1, 2, 3], urutan_buat               # picklist dibuat berurutan
    assert puncak[0] == 3 and lama < 0.8, (puncak, lama)       # 3 picklist menunggu BERSAMAAN
    assert dicatat == ["PICK-1", "PICK-2", "PICK-3"], dicatat  # pencatatan urut, di thread utama
    assert "TERHENTI: macet" in hasil[1]["Catatan"]
    assert not hasil[0]["Catatan"] and not hasil[2]["Catatan"]  # kegagalan 1 tidak menular
    print("  _proses_subkelompok: picklist dibuat serial, langkah 3-6 semua batch/sub-kelompok "
          "paralel; 1 TERHENTI tidak menghentikan yang lain")


def uji_gelombang_bersama_reguler_dibuat_selagi_spesial_menunggu():
    import time

    asli = (pl.buat_picklist_channel, pl.lanjutkan_picklist, pl.catat_riwayat,
            pl.rekap_master_excel.catat, pl.peringatan_picklist.ambil_nomor_hilang)
    peristiwa, dicatat = [], []

    def buat(k, ids):
        peristiwa.append(f"buat{ids[0]}")
        return ids[0], f"PICK-{ids[0]}", ids

    def lanjut(k, pid, pno, jumlah, sku, folder, nama_file=None, tag=None, subfolder=None):
        time.sleep(0.4)
        peristiwa.append(f"selesai{pid}")
        return {"Waktu": "x", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah,
                "Resi Keluar": jumlah, "File Label": "f.pdf", "Catatan": ""}

    pl.buat_picklist_channel, pl.lanjutkan_picklist = buat, lanjut
    pl.catat_riwayat = lambda f, b: dicatat.append(b["No Picklist"])
    pl.rekap_master_excel.catat = lambda *a, **kw: None
    pl.peringatan_picklist.ambil_nomor_hilang = lambda: []
    try:
        g = pl.Gelombang()
        h1 = pl._proses_subkelompok(None, "A", "A", {"x": [{"salesorder_id": 1}]},
                                    Path("r.xlsx"), Path("sesi"), None, gelombang=g)
        h2 = pl._proses_subkelompok(None, "B", "B", {"x": [{"salesorder_id": 2}]},
                                    Path("r.xlsx"), Path("sesi"), None, gelombang=g)
        assert peristiwa[:2] == ["buat1", "buat2"], peristiwa   # picklist ke-2 dibuat sebelum ke-1 selesai
        assert h1 == [] and h2 == [] and dicatat == []          # belum dicatat sebelum tunggu()
        g.tunggu()
        g.tunggu()                                              # aman dipanggil ulang
    finally:
        (pl.buat_picklist_channel, pl.lanjutkan_picklist, pl.catat_riwayat,
         pl.rekap_master_excel.catat, pl.peringatan_picklist.ambil_nomor_hilang) = asli
    assert [b["No Picklist"] for b in h1 + h2] == ["PICK-1", "PICK-2"]
    assert dicatat == ["PICK-1", "PICK-2"], dicatat
    print("  Gelombang bersama: picklist alur berikutnya dibuat selagi alur sebelumnya masih "
          "menunggu; pencatatan baru saat tunggu(); tunggu() ganda aman")


def uji_saring_item_hanya_gugurkan_pesanan_bermasalah_bukan_seluruh_sku():
    def item(so, nama="SKU-A - Baju", qty="1.0000", lokasi=-1, bundle=0, detail=None):
        return {"salesorder_id": so, "salesorder_detail_id": detail or 9000 + so, "item_full_name": nama,
                "qty_ordered": qty, "location_id": lokasi, "bundle_item_id": bundle, "salesorder_no": f"SO{so}"}

    # 5 pesanan: 1-3 bersih, 4 qty 2, 5 berisi item lain -> 3 lolos (= MIN_RESI)
    items = [item(1), item(2), item(3), item(4, qty="2.0000"), item(5, nama="LAIN - Topi")]
    lolos = pl._saring_item("SKU-A", [1, 2, 3, 4, 5], items)
    assert sorted({x["salesorder_id"] for x in lolos}) == [1, 2, 3], lolos
    # versi KETAT lama tetap menolak seluruh SKU (dipakai tes/alur lama)
    try:
        pl._cek_item("SKU-A", [1, 2, 3, 4, 5], items)
        assert False, "_cek_item harus melempar Lewati"
    except pl.Lewati:
        pass
    # kurang dari MIN_RESI setelah penyaringan -> Lewati (SKU gugur, pesanannya dilepas ke reguler oleh proses())
    try:
        pl._saring_item("SKU-A", [1, 2, 4], [item(1), item(2), item(4, qty="2.0000")])
        assert False, "harus Lewati: valid tersisa 2"
    except pl.Lewati as e:
        assert "2 < 3" in str(e), e
    # pesanan hilang dari items-to-pick (mis. batal) tidak menggugurkan SKU kalau sisanya cukup
    assert len(pl._saring_item("SKU-A", [1, 2, 3, 99], [item(1), item(2), item(3)])) == 3
    # lokasi: yang di luar lokasi terbanyak dikeluarkan
    items = [item(1, lokasi=7), item(2, lokasi=7), item(3, lokasi=7), item(4, lokasi=8)]
    assert sorted({x["salesorder_id"] for x in pl._saring_item("SKU-A", [1, 2, 3, 4], items)}) == [1, 2, 3]
    # bundle bukan PTAA: semua pesanan gugur -> Lewati
    try:
        pl._saring_item("T01-PTAE-2", [1, 2, 3], [item(s, nama="komponen", bundle=5, detail=1) for s in (1, 2, 3)])
        assert False
    except pl.Lewati:
        pass
    print("  _saring_item: pesanan janggal (qty 2, item lain, hilang, lokasi lain) dikeluarkan, SKU tetap jadi selama >= 3; "
          "_cek_item ketat tetap melempar Lewati")


def uji_proses_melaporkan_pesanan_spesial_yang_dilepas_ke_reguler():
    asli = (pl.buat_picklist, pl.lanjutkan_picklist, pl.catat_riwayat, pl.rekap_master_excel.catat,
            pl.peringatan_picklist.ambil_nomor_hilang, pl.peringatan_gagal.catat_dibuat)

    def buat(k, sku, resi, kurir=None, batas=None):
        if sku == "B":
            raise pl.Lewati("pesanan tersisa 2 (< 3)")
        if sku == "C":
            raise RuntimeError("API mati")
        dipakai = [{"salesorder_id": i, "salesorder_no": no} for i, no in enumerate(("a1", "a2", "a3"), 1)]
        return 1, "PICK-1", [1, 2, 3], dipakai          # a4 tidak ikut (dikeluarkan _saring_item)

    pl.buat_picklist = buat
    pl.lanjutkan_picklist = lambda k, pid, pno, jumlah, sku, folder, **kw: {
        "Waktu": "x", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah, "Resi Keluar": jumlah,
        "File Label": "", "Catatan": ""}
    pl.catat_riwayat = lambda f, b: None
    pl.rekap_master_excel.catat = lambda *a, **kw: None
    pl.peringatan_picklist.ambil_nomor_hilang = lambda: []
    pl.peringatan_gagal.catat_dibuat = lambda *a, **kw: None
    try:
        dilepas = set()
        hasil = pl.proses(None, {"A": ["a1", "a2", "a3", "a4"], "B": ["b1", "b2", "b3"], "C": ["c1", "c2", "c3"]},
                          Path("sesi"), Path("r.xlsx"), dilepas=dilepas)
        assert dilepas == {"a4", "b1", "b2", "b3", "c1", "c2", "c3"}, dilepas
        assert [h["SKU"] for h in hasil] == ["A", "B", "C"]
        # tanpa `dilepas` perilaku lama (tidak error)
        pl.proses(None, {"B": ["b1", "b2", "b3"]}, Path("sesi"), Path("r.xlsx"))
    finally:
        (pl.buat_picklist, pl.lanjutkan_picklist, pl.catat_riwayat, pl.rekap_master_excel.catat,
         pl.peringatan_picklist.ambil_nomor_hilang, pl.peringatan_gagal.catat_dibuat) = asli
    print("  proses(dilepas=): SKU dilewati/gagal + pesanan yang dikeluarkan dilaporkan supaya kembali ke reguler")


def uji_spesial_berbasis_items_to_pick_diurutkan_menurut_rak():
    class KlienPalsu:
        def __init__(self):
            self.rak = {"SKU-A": "C1-1-1 /1", "SKU-B": "A1-2-1 /1", "SKU-C": None, "SKU-D": "A1-10-1 /1"}

        def post(self, path, body, idempoten=False):
            assert path.endswith("items-to-pick/")
            return [{"salesorder_id": i, "salesorder_detail_id": 1, "item_id": 1, "location_id": -1,
                     "qty_ordered": "1.0000", "bundle_item_id": 0,
                     "item_full_name": f"{'ABCD'[(i - 1) // 3]} - x".replace("A -", "SKU-A -").replace("B -", "SKU-B -")
                     .replace("C -", "SKU-C -").replace("D -", "SKU-D -"), "salesorder_no": f"SO{i}"}
                    for i in body["ids"]]

        def get(self, path, params=None):
            assert path.startswith("variations/v2")
            kode = params["q"]
            return {"data": [{"item_code": kode, "rack_no": self.rak[kode]}]}

    pesanan = [{"salesorder_id": i, "salesorder_no": f"SO{i}", "total_qty": "1.0000", "grand_total": "100"}
               for i in range(1, 13)]                      # 4 SKU x 3 pesanan
    spesial, sisa = pl.pisah_spesial_per_sku(KlienPalsu(), pesanan)
    assert list(spesial) == ["SKU-B", "SKU-D", "SKU-A", "SKU-C"], list(spesial)   # A1-2, A1-10, C1, tanpa rak di akhir
    assert sisa == []
    print("  spesial berbasis items-to-pick diurutkan menurut rak master (A1-2, A1-10, C1), SKU tanpa rak di akhir")


def uji_log_durasi_per_fase_picklist():
    import logging

    class Tangkap(logging.Handler):
        def __init__(self):
            super().__init__()
            self.baris = []

        def emit(self, record):
            self.baris.append(record.getMessage())
    h = Tangkap()
    pl.log.addHandler(h)
    pl.log.setLevel(logging.INFO)
    try:
        pl._log_fase("PICK-1", {"mulai": 100.0, "picking": 112.0, "resi": 172.0, "pdf": 197.0})
        pl._log_fase("PICK-2", {"mulai": 100.0})      # fase belum ada -> tidak ada baris
    finally:
        pl.log.removeHandler(h)
    assert h.baris == ["  Durasi fase PICK-1: picking 12 detik | resi 1 menit 0 detik | pdf 25 detik"], h.baris
    print("  _log_fase: durasi picking | resi | pdf per picklist tercatat di log")


def uji_proses_prefetch_pencarian_pesanan_picklist_tetap_serial_berurutan():
    import threading

    asli = (pl.cari_pesanan, pl.buat_picklist, pl.lanjutkan_picklist, pl.catat_riwayat, pl.rekap_master_excel.catat,
            pl.peringatan_picklist.ambil_nomor_hilang, pl.peringatan_gagal.catat_dibuat)
    dicari, dibuat, thread_cari = [], [], set()

    def cari(k, sku, kurir=None, batas=None):
        dicari.append(sku)
        thread_cari.add(threading.current_thread().name)
        if sku == "C":
            raise RuntimeError("API sesaat mati")          # prefetch gagal -> buat_picklist mencari sendiri
        return [{"salesorder_no": f"{sku}{i}", "salesorder_id": i} for i in range(1, 4)]

    def buat(k, sku, resi, kurir=None, batas=None, pesanan_awal=None):
        dibuat.append((sku, None if pesanan_awal is None else [o["salesorder_no"] for o in pesanan_awal]))
        pakai = pesanan_awal if pesanan_awal is not None else [
            {"salesorder_no": f"{sku}{i}", "salesorder_id": i} for i in range(1, 4)]
        return len(dibuat), f"PICK-{len(dibuat)}", [o["salesorder_id"] for o in pakai], pakai

    pl.cari_pesanan, pl.buat_picklist = cari, buat
    pl.lanjutkan_picklist = lambda k, pid, pno, jumlah, sku, folder, **kw: {
        "Waktu": "x", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah, "Resi Keluar": jumlah,
        "File Label": "", "Catatan": ""}
    pl.catat_riwayat = lambda f, b: None
    pl.rekap_master_excel.catat = lambda *a, **kw: None
    pl.peringatan_picklist.ambil_nomor_hilang = lambda: []
    pl.peringatan_gagal.catat_dibuat = lambda *a, **kw: None
    try:
        skus = {s: [f"{s}1", f"{s}2", f"{s}3"] for s in "ABCDEF"}
        hasil = pl.proses(None, skus, Path("sesi"), Path("r.xlsx"))
    finally:
        (pl.cari_pesanan, pl.buat_picklist, pl.lanjutkan_picklist, pl.catat_riwayat, pl.rekap_master_excel.catat,
         pl.peringatan_picklist.ambil_nomor_hilang, pl.peringatan_gagal.catat_dibuat) = asli
    assert [s for s, _ in dibuat] == list("ABCDEF"), "pembuatan picklist HARUS tetap serial berurutan"
    assert [h["No Picklist"] for h in hasil] == [f"PICK-{i}" for i in range(1, 7)]
    awal = dict(dibuat)
    assert awal["A"] == ["A1", "A2", "A3"] and awal["F"] == ["F1", "F2", "F3"], awal    # hasil prefetch dipakai
    assert awal["C"] is None, "prefetch C gagal -> tidak ada pesanan_awal, buat_picklist mencari sendiri"
    assert sorted(dicari) == list("ABCDEF"), dicari                                      # tiap SKU dicari sekali
    assert thread_cari and not any(n == threading.current_thread().name for n in thread_cari), thread_cari
    print("  proses: pencarian pesanan SKU berikutnya di-prefetch (thread lain, 1x per SKU); picklist tetap serial "
          "berurutan; prefetch gagal -> pencarian normal")


def uji_proses_langkah_3_6_mulai_begitu_picklist_dibuat_bukan_setelah_semua_dibuat():
    # insiden 2026-11-11: tugas baru dikirim ke Gelombang SETELAH semua picklist dibuat -> tunggu resi/PDF
    # tidak tumpang tindih dengan pembuatan. Sekarang picklist ke-1 sudah dilanjutkan sebelum ke-3 dibuat.
    import time

    asli = (pl.buat_picklist, pl.lanjutkan_picklist, pl.catat_riwayat, pl.rekap_master_excel.catat,
            pl.peringatan_picklist.ambil_nomor_hilang, pl.peringatan_gagal.catat_dibuat)
    peristiwa = []

    def buat(k, sku, resi, kurir=None, batas=None, pesanan_awal=None):
        time.sleep(0.3)
        peristiwa.append(f"buat{sku}")
        pakai = [{"salesorder_no": f"{sku}{i}", "salesorder_id": i} for i in range(1, 4)]
        return len(peristiwa), f"PICK-{sku}", [1, 2, 3], pakai

    def lanjut(k, pid, pno, jumlah, sku, folder, **kw):
        peristiwa.append(f"lanjut{sku}")
        return {"Waktu": "x", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah, "Resi Keluar": jumlah,
                "File Label": "", "Catatan": ""}

    pl.buat_picklist, pl.lanjutkan_picklist = buat, lanjut
    pl.catat_riwayat = lambda f, b: None
    pl.rekap_master_excel.catat = lambda *a, **kw: None
    pl.peringatan_picklist.ambil_nomor_hilang = lambda: []
    pl.peringatan_gagal.catat_dibuat = lambda *a, **kw: None
    try:
        hasil = pl.proses(None, {s: [f"{s}1", f"{s}2", f"{s}3"] for s in "ABC"}, Path("sesi"), Path("r.xlsx"))
    finally:
        (pl.buat_picklist, pl.lanjutkan_picklist, pl.catat_riwayat, pl.rekap_master_excel.catat,
         pl.peringatan_picklist.ambil_nomor_hilang, pl.peringatan_gagal.catat_dibuat) = asli
    assert peristiwa.index("lanjutA") < peristiwa.index("buatC"), peristiwa
    assert [h["SKU"] for h in hasil] == list("ABC") and all(h["No Picklist"] for h in hasil), hasil
    print("  proses: langkah 3-6 picklist ke-1 jalan selagi picklist berikutnya masih dibuat (tumpang tindih)")


def uji_klien_http_401_login_ulang_lalu_ulangi_request_dengan_token_baru():
    class Sesi:
        def __init__(self):
            self.token_dipakai = []

        def get(self, url, params=None, headers=None, timeout=None, cookies=None):
            self.token_dipakai.append((headers or {}).get("authorization"))
            if headers["authorization"] == "LAMA":
                return Resp(401, {"message": "Invalid credentials"})
            return Resp(data={"ok": 1})

    asli, panggilan = pl.Klien.login_ulang, []
    pl.Klien.login_ulang = staticmethod(lambda: panggilan.append(1) or "BARU")
    try:
        sesi = Sesi()
        k = pl.Klien("LAMA", sesi=sesi, tidur=lambda s: None)
        assert k.get("x") == {"ok": 1}
        assert sesi.token_dipakai == ["LAMA", "BARU"] and k.token == "BARU" and k.cookie["JB_OMNI_ACCESS_TOKEN"] == "BARU"
        assert k.get("y") == {"ok": 1} and panggilan == [1], "request berikutnya langsung pakai token baru"
        # login ulang gagal / tidak dipasang -> 401 dilaporkan seperti dulu
        pl.Klien.login_ulang = staticmethod(lambda: (_ for _ in ()).throw(RuntimeError("503")))
        k2 = pl.Klien("LAMA", sesi=Sesi(), tidur=lambda s: None)
        try:
            k2.get("x")
        except pl.ProsesError as e:
            assert "401" in str(e), e
        else:
            raise AssertionError("seharusnya ProsesError 401")
        pl.Klien.login_ulang = None
        k3 = pl.Klien("LAMA", sesi=Sesi(), tidur=lambda s: None)
        try:
            k3.get("x")
        except pl.ProsesError as e:
            assert "401" in str(e), e
        else:
            raise AssertionError("seharusnya ProsesError 401")
    finally:
        pl.Klien.login_ulang = asli
    print("  Klien: HTTP 401 -> login ulang sekali, request diulang dengan token baru; gagal/tanpa login ulang -> 401 apa adanya")


def uji_bundle_live_banyak_sku_paralel_hasil_benar_dan_cache_file():
    import tempfile

    sku = {f"T01-PTAA-{n}": n for n in (77, 78, 79)}
    items = {"T01-PTAA-47": _ITEM_PTAA47, "TL003": _ITEM_TL003}
    komposisi = {}
    for kode, n in sku.items():
        items[kode] = {"item_id": 100 + n, "item_code": kode, "is_bundle": True, "rack_no": None}
        komposisi[100 + n] = _KOMPOSISI_PTAA77
    j = JubelioPalsuBundleLive(items, komposisi)
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    asli = pl.FILE_CACHE_RAK_BUNDLE
    with tempfile.TemporaryDirectory() as d:
        pl.FILE_CACHE_RAK_BUNDLE = Path(d) / "cache.json"
        try:
            hasil = pl.rak_bundle_live(k, list(sku))
            assert hasil == {kode: ["A2-4-2 /1"] for kode in sku}, hasil
            assert pl.FILE_CACHE_RAK_BUNDLE.is_file()
            # proses baru (Klien baru) membaca cache file -> tanpa GET sama sekali
            j2 = JubelioPalsuBundleLive(items, komposisi)
            k2 = pl.Klien("TKN", sesi=j2, tidur=lambda s: None)
            assert pl.rak_bundle_live(k2, list(sku)) == hasil
            assert j2.log == [], j2.log
        finally:
            pl.FILE_CACHE_RAK_BUNDLE = asli
    print("  bundle live: banyak SKU diresolusi paralel, hasil benar; cache file dipakai proses berikutnya")


JEDA_RESI = pl.JEDA_RESI_S

def uji_jnt_ndd_event_dipisah_dari_jnt_lain():
    # nama file/subfolder/label: NDD sendiri (JNTNDD_*), jnt-event sama dgn jnt (JNT_*)
    assert pl._tag_spesial("jnt-ndd") == "JNTNDD_SPESIAL"
    assert pl._gabung_kurir(pl.SUBFOLDER_SATUAN, "jnt-ndd") == "JNTNDD_SATUAN"
    assert pl._label_kurir("1QTY-REGULER-BLOK-B1", "jnt-ndd") == "J&T-NDD-1QTY-REGULER-BLOK-B1"
    assert pl._tag_spesial("jnt-event") == pl._tag_spesial("jnt") == "JNT_SPESIAL"
    assert pl.nama_detail_per_kurir("detail-resi-spesial.xlsx", "JNTNDD_SPESIAL")         == "detail-resi-spesial-jntndd.xlsx"
    assert pl.nama_detail_per_kurir("detail-resi-spesial.xlsx", "JNT_SPESIAL")         == "detail-resi-spesial-jnt.xlsx"
    assert pl.KURIR_PILIHAN["jnt-ndd"] == "j&t express next-day delivery"
    assert pl.KURIR_PILIHAN["jnt-event"] == pl.KURIR_PILIHAN["jnt"] == "j&t"
    # buang NDD hanya untuk jnt-event
    ndd = {"salesorder_no": "A", "shipper": "J&T Express NEXT-DAY DELIVERY"}
    std = {"salesorder_no": "B", "shipper": "J&T Express Standard"}
    hemat = {"salesorder_no": "C", "shipper": "J&T Express Hemat"}
    semua = [ndd, std, hemat]
    assert pl._buang_kurir_kecuali(semua, "jnt-event") == [std, hemat]
    for kurir in (None, "jnt", "jnt-ndd", "spx"):
        assert pl._buang_kurir_kecuali(semua, kurir) == semua, kurir
    # saring() (alur spesial): jnt-event menolak NDD, jnt-ndd hanya menerima NDD
    spesial = {"A", "B", "C"}
    for o in semua:
        o.update(grand_total="1000", total_qty="1")
    pakai, buang = pl.saring(semua, spesial, "jnt-event")
    assert [o["salesorder_no"] for o in pakai] == ["B", "C"] and [n for n, _ in buang] == ["A"]
    pakai, buang = pl.saring(semua, spesial, "jnt-ndd")
    assert [o["salesorder_no"] for o in pakai] == ["A"] and len(buang) == 2
    pakai, _ = pl.saring(semua, spesial, "jnt")
    assert len(pakai) == 3
    print("  jnt-ndd: tag/subfolder/label JNTNDD_* sendiri; jnt-event membuang NDD, jnt harian tetap semua")


class JubelioPalsuKemarin(JubelioPalsuReguler):
    """Pesanan lintas tanggal: SO-1/3/6/7 kemarin atau lebih lama, SO-4/5 hari ini (WIB), SO-8 tanpa jam pesan."""

    def __init__(self):
        super().__init__()
        jam = {1: "2026-10-09T16:59:00.000Z",   # 09/10 23.59 WIB -> kemarin
               3: "2026-10-07T02:00:00.000Z",   # lebih lama -> ikut
               4: "2026-10-09T17:00:00.000Z",   # 10/10 00.00 WIB -> hari ini
               5: "2026-10-10T02:00:00.000Z", 6: "2026-10-09T03:00:00.000Z", 7: "2026-10-09T03:00:00.000Z"}
        for o in self.pesanan:
            o["transaction_date"] = jam.get(o["salesorder_id"])
            o["shipper"] = "SPX Hemat"

    def get(self, url, params=None, headers=None, timeout=None, cookies=None):
        if url.endswith("ready-to-process/") and not any(kk.startswith("combination[") for kk in params):
            self.log.append(("GET", url, params))
            assert params.get("couriers[0]") == "spx" and "couriers[1]" not in params, params
            assert "is_total_qty" not in params, "is_total_qty menyembunyikan pesanan kombinasi"
            return Resp(data={"data": self.pesanan, "totalCount": len(self.pesanan)})
        return super().get(url, params, headers, timeout, cookies)


def uji_kemarin_hanya_pesanan_sebelum_hari_ini_kurir_digabung():
    import datetime as dt

    sekarang = dt.datetime(2026, 10, 10, 8, 0, tzinfo=pl.WIB)
    for kurir, kode, tampil in (("jnt-kemarin", "JNTKEMARIN", "J&T-KEMARIN"),
                                ("spx-kemarin", "SPXKEMARIN", "SPX-KEMARIN")):
        assert pl.batas_untuk_kurir(kurir, sekarang) == dt.datetime(2026, 10, 9, 23, 59, 59, 999999, tzinfo=pl.WIB)
        assert pl._tag_spesial(kurir) == f"{kode}_SPESIAL"
        assert pl._gabung_kurir(pl.SUBFOLDER_SATUAN, kurir) == f"{kode}_SATUAN"
        assert pl._label_kurir_file("1QTY-REGULER-BLOK-B1", kurir) == f"{kode}-1QTY-REGULER-BLOK-B1"
        assert pl._label_kurir("KOMBINASI-REGULER-BLOK-A", kurir) == f"{tampil}-KOMBINASI-REGULER-BLOK-A"
    # kurir digabung: NDD ikut J&T, Hemat/Standard ikut SPX, Instant tidak pernah
    campur = [{"shipper": s} for s in ("J&T Express NEXT-DAY DELIVERY", "SPX Hemat", "SPX Standard", "SPX Instant")]
    assert pl._buang_kurir_kecuali(campur, "jnt-kemarin") == campur[:3]
    assert pl.KURIR_PILIHAN["jnt-kemarin"] == "j&t" and pl.KURIR_PILIHAN["spx-kemarin"] == "spx"

    j = JubelioPalsuKemarin()
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    nomor = pl.nomor_pesanan_kemarin(k, "spx-kemarin", sekarang)
    assert {"SO-1", "SO-3", "SO-6", "SO-7"} <= nomor, nomor
    assert not nomor & {"SO-4", "SO-5", "SO-8"}, nomor

    panggilan = []
    asli = pl.lanjutkan_picklist

    def stub(k, pid, pno, jumlah, sku, folder_label, nama_file=None, subfolder=None):
        panggilan.append((sku, nama_file, subfolder, jumlah))
        return {"Waktu": "-", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah,
                "Resi Keluar": jumlah, "File Label": "x.pdf", "Catatan": ""}
    pl.lanjutkan_picklist = stub
    try:
        with tempfile.TemporaryDirectory() as d:
            batas = pl.batas_untuk_kurir("spx-kemarin", sekarang)
            pl.rencana_reguler(k, set(), kurir="spx-kemarin", batas=batas)
            assert not [x for x in j.log if x[0] == "POST"], "mode uji tidak boleh POST"
            pl.proses_reguler(k, set(), Path(d) / "r.xlsx", Path(d) / "label", kurir="spx-kemarin", batas=batas)
    finally:
        pl.lanjutkan_picklist = asli
    assert sum(n for *_, n in panggilan) == 4, panggilan           # SO-1, 3, 6, 7 saja
    for sku, nama_file, subfolder, _ in panggilan:
        assert sku.startswith("SPX-KEMARIN-") and nama_file.startswith("SPXKEMARIN-"), (sku, nama_file)
        assert subfolder in ("SPXKEMARIN_SATUAN", "SPXKEMARIN_KOMBINASI"), subfolder
    # spesial di Excel tanpa PDF: folder Kemarin hanya kalau itu satu-satunya tag spesial kurir itu di sesi
    assert pl.tag_spesial_dari_kurir(["SPX Hemat"], ["SPXKEMARIN_SPESIAL", "JNT_SPESIAL"]) == "SPXKEMARIN_SPESIAL"
    assert pl.tag_spesial_dari_kurir(["SPX Hemat"], ["SPXKEMARIN_SPESIAL", "SPXHEMAT_SPESIAL"]) == "SPXHEMAT_SPESIAL"
    assert pl.tag_spesial_dari_kurir(["J&T Express"], ["JNTKEMARIN_SPESIAL"]) == "JNTKEMARIN_SPESIAL"
    print("  kemarin: hanya pesanan sebelum 00.00 hari ini, kurir digabung, folder JNT/SPXKEMARIN_*")


def uji_jurnal_picklist_dibuat_terlihat_sebagai_yatim_kalau_proses_mati():
    import time

    asli_buat, asli_hilang = pl.buat_picklist_channel, pl.peringatan_picklist.ambil_nomor_hilang
    pl.buat_picklist_channel = lambda k, ids: (ids[0], f"PICK-{ids[0]}", ids)
    pl.peringatan_picklist.ambil_nomor_hilang = lambda: []
    pg = pl.peringatan_gagal
    try:
        with tempfile.TemporaryDirectory() as d:
            pg.atur_folder(Path(d))
            sesi = Path(d) / "2026-10-12" / "1"
            pl._antre_channel_batch(None, "X", "LBL", [{"salesorder_id": 1}, ], subfolder="URGENT",
                                    folder_label=sesi)
            pl._antre_channel_batch(None, "X", "LBL", [{"salesorder_id": 2}], folder_label=sesi)
            pl._antre_channel_batch(None, "X", "LBL", [{"salesorder_id": 3}], folder_label=sesi)
            sekarang = time.time()
            assert pg.daftar_terhenti(sekarang) == [], "masih baru = dianggap berjalan"
            nanti = sekarang + pg.UMUR_YATIM_S + 5
            assert {x["picklist"] for x in pg.daftar_terhenti(nanti)} == {"PICK-1", "PICK-2", "PICK-3"}
            pg.tandai_selesai("PICK-1")                        # sukses sampai akhir
            pg.catat_terhenti("PICK-2", "LBL", sesi, "timeout")  # gagal biasa: alasan asli menang
            sisa = {x["picklist"]: x for x in pg.daftar_terhenti(nanti)}
            assert set(sisa) == {"PICK-2", "PICK-3"}, sisa
            assert sisa["PICK-2"]["alasan"] == "timeout"
            assert sisa["PICK-3"]["sesi"] == "2026-10-12/1" and sisa["PICK-3"]["op"] == "dibuat"
            assert len(pg.pesan_yatim(nanti)) == 1 and "PICK-3" in pg.pesan_yatim(nanti)[0]
    finally:
        pl.buat_picklist_channel, pl.peringatan_picklist.ambil_nomor_hilang = asli_buat, asli_hilang
        pg._file_peringatan = None
    print("  jurnal 'dibuat': picklist yatim muncul setelah UMUR_YATIM_S; selesai/gagal menggantikan")


def uji_urgent_gtl_sicepat_spesial_minimal_3_sku_lalu_sisa_per_blok():
    class JubelioPalsuGtlSpesial(JubelioPalsuUrgent):
        """250 pesanan GTL/SiCepat (id 200-449), semuanya total_qty 1; SKU diatur lewat items-to-pick."""

        def __init__(self):
            super().__init__()
            for o in self.pesanan_gtl_sicepat:
                o["total_qty"] = "1.0000"
            self.sku = {}
            for i in range(200, 205):                       # 5 pesanan SKU-A -> spesial
                self.sku[i] = ("SKU-A", 0, "1.0000")
            for i in range(205, 208):                       # 3 pesanan SKU-B -> pas MIN_RESI, spesial
                self.sku[i] = ("SKU-B", 0, "1.0000")
            for i in range(208, 210):                       # 2 pesanan SKU-C -> di bawah ambang
                self.sku[i] = ("SKU-C", 0, "1.0000")
            for i in range(210, 214):                       # SKU dikecualikan (C225-UB)
                self.sku[i] = ("C225-UB11-1", 0, "1.0000")
            for i in range(214, 218):                       # bundle
                self.sku[i] = ("SKU-D", 77, "1.0000")
            for i in range(218, 222):                       # qty item 2
                self.sku[i] = ("SKU-E", 0, "2.0000")
            self.items_dipanggil = []

        def post(self, url, json=None, headers=None, timeout=None, cookies=None):
            if url.endswith("items-to-pick/"):
                self.items_dipanggil.append(list(json["ids"]))
                return Resp(data=[{"salesorder_detail_id": 9000 + i, "item_id": 1, "location_id": -1,
                                   "qty_ordered": self.sku.get(i, ("X", 0, "1.0000"))[2],
                                   "salesorder_id": i, "end_qty": "999.0000",
                                   "bundle_item_id": self.sku.get(i, ("X", 0, ""))[1],
                                   "package_detail_id": None, "package_id": None,
                                   "item_full_name": f"{self.sku.get(i, (f'UNIK-{i}',))[0]} - Baju",
                                   "salesorder_no": f"SO{i}"} for i in json["ids"]])
            return super().post(url, json, headers, timeout, cookies)

    j = JubelioPalsuGtlSpesial()
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    pesanan = pl.ambil_pesanan_channel(k, couriers=pl.KURIR_FILTER_URGENT_GTL_SICEPAT)

    spesial, sisa = pl.pisah_spesial_per_sku(k, pesanan)
    assert {s: len(v) for s, v in spesial.items()} == {"SKU-A": 5, "SKU-B": 3}, spesial
    assert len(sisa) == 250 - 8 and not {o["salesorder_id"] for o in sisa} & set(range(200, 208))
    print("  pisah_spesial_per_sku: SKU-A (5) & SKU-B (3 = MIN_RESI) spesial; SKU-C (2), C225-UB, bundle, "
          "qty item 2 tetap di sisa")

    # pesanan dengan total_qty != 1 atau nilai 0 tidak pernah jadi kandidat; items-to-pick gagal -> semua sisa
    kecil = [dict(o, total_qty="2.0000") for o in pesanan[:5]]
    assert pl.pisah_spesial_per_sku(k, kecil) == ({}, kecil)
    asli_post = k.post
    k.post = lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("API mati"))
    try:
        assert pl.pisah_spesial_per_sku(k, pesanan) == ({}, pesanan)
    finally:
        k.post = asli_post
    print("  total_qty != 1 bukan kandidat; items-to-pick gagal -> tidak ada spesial, semua dipecah per blok")

    panggilan = []
    asli = pl.lanjutkan_picklist

    def stub(k, pid, pno, jumlah, sku, folder_label, nama_file=None, subfolder=None):
        panggilan.append((pno, jumlah, sku, nama_file, subfolder))
        return {"Waktu": "-", "SKU": sku, "No Picklist": pno, "Total Pesanan": jumlah,
                "Resi Keluar": jumlah, "File Label": "", "Catatan": ""}
    pl.lanjutkan_picklist = stub
    try:
        with tempfile.TemporaryDirectory() as d:
            # langkah 1: hanya spesial (tidak ada picklist blok)
            skenario = [s for s in pl.SKENARIO_URGENT if s[0] == "GTL-SiCepat-Spesial"]
            hasil_spesial = pl.proses_urgent(k, Path(d) / "riwayat.xlsx", Path(d) / "label", skenario)
            assert [h["SKU"] for h in hasil_spesial] == ["GTL-SICEPAT-SPESIAL-SKU-A",
                                                         "GTL-SICEPAT-SPESIAL-SKU-B"], hasil_spesial
            # langkah 2 (pesanan spesial sudah keluar dari Siap Proses): hanya per blok, tanpa spesial
            j.pesanan_gtl_sicepat = [o for o in j.pesanan_gtl_sicepat if o["salesorder_id"] >= 208]
            skenario = [s for s in pl.SKENARIO_URGENT if s[0] == "GTL-SiCepat"]
            hasil = hasil_spesial + pl.proses_urgent(k, Path(d) / "riwayat.xlsx", Path(d) / "label", skenario)
    finally:
        pl.lanjutkan_picklist = asli
    label = [h["SKU"] for h in hasil]
    assert label[:2] == ["GTL-SICEPAT-SPESIAL-SKU-A", "GTL-SICEPAT-SPESIAL-SKU-B"], label
    assert {h["SKU"]: h["Total Pesanan"] for h in hasil} == {
        "GTL-SICEPAT-SPESIAL-SKU-A": 5, "GTL-SICEPAT-SPESIAL-SKU-B": 3, "GTL-SICEPAT-BLOK-A": 100 - 8,
        "GTL-SICEPAT-BLOK-B": 70, "GTL-SICEPAT-BLOK-C": 50, "GTL-SICEPAT-LAINNYA": 30}, hasil
    assert pl.SUBFOLDER_GTL_SPESIAL != pl.SUBFOLDER_URGENT
    for p in panggilan:
        assert p[4] == (pl.SUBFOLDER_GTL_SPESIAL if p[3].startswith(pl.AWALAN_LABEL_GTL_SPESIAL)
                        else pl.SUBFOLDER_URGENT), p
    assert panggilan[0][3] == "GTL-SICEPAT-SPESIAL-SKU-A"
    print("  proses_urgent GTL-SiCepat: picklist SPESIAL-<SKU> dibuat dulu (subfolder GTL_SICEPAT_SPESIAL), sisanya per blok (URGENT)")

    # lanjutkan_picklist ASLI: picklist spesial GTL menulis detail-resi-spesial-gtl-sicepat.xlsx
    baris_resi = [{"salesorder_id": 200 + i, "salesorder_no": f"SO{200 + i}", "tracking_no": f"JY{i}"}
                  for i in range(5)]
    tiruan = {n: getattr(pl, n) for n in ("selesaikan_picking", "pesanan_selesai_pick", "info_slot_pickup",
                                          "minta_resi", "unduh_label")}
    pl.selesaikan_picking = lambda k, pid: None
    pl.pesanan_selesai_pick = lambda k, no, n: [{"salesorder_id": r["salesorder_id"], "source": 128}
                                                for r in baris_resi]
    pl.info_slot_pickup = lambda k, p: None
    pl.minta_resi = lambda k, ids: baris_resi
    pl.unduh_label = lambda k, ids, tujuan, lazada=False: tujuan
    try:
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "label"
            folder.mkdir()
            pl.lanjutkan_picklist(k, 1, "PICK-000900001", 5, "GTL-SICEPAT-SPESIAL-SKU-A", folder,
                                  nama_file="GTL-SICEPAT-SPESIAL-SKU-A", subfolder=pl.SUBFOLDER_URGENT)
            # picklist blok biasa TIDAK menulis detail
            pl.lanjutkan_picklist(k, 2, "PICK-000900002", 5, "GTL-SICEPAT-BLOK-A", folder,
                                  nama_file="GTL-SICEPAT-BLOK-A", subfolder=pl.SUBFOLDER_URGENT)
            pl.tutup_riwayat()
            from openpyxl import load_workbook
            detail = list(load_workbook(folder / "detail-resi-spesial-gtl-sicepat.xlsx").active.values)
            assert detail[0] == tuple(pl.KOLOM_DETAIL_SPESIAL), detail
            assert len(detail) == 1 + 5 and all(b[:2] == ("PICK-000900001", "SKU-A") for b in detail[1:]), detail
            assert sorted(b[3] for b in detail[1:]) == [f"JY{i}" for i in range(5)]
            assert not (folder / pl.NAMA_DETAIL_SPESIAL).exists()
    finally:
        for n, f in tiruan.items():
            setattr(pl, n, f)
    print("  lanjutkan_picklist: detail-resi-spesial-gtl-sicepat.xlsx (No Picklist, SKU asli, No Pesanan, "
          "No Resi) hanya untuk picklist spesial GTL; picklist blok tidak menulis detail")


class _SesiSeriBatasHalaman:
    """Meniru Jubelio saat dua pesanan berjam pesan sama persis ada di batas halaman (nyata di
    ready-to-ship 27/11/2026): pada ASC page_size 200, baris pertama halaman 2 mengulang baris
    terakhir halaman 1 sehingga satu pesanan TERSEMBUNYI SECARA TETAP (diulang pun sama); urutan /
    ukuran halaman lain memunculkannya. `selalu_sembunyi`: tersembunyi di semua urutan."""

    HILANG = 201            # salesorder_id yang tersembunyi

    def __init__(self, jumlah=250, selalu_sembunyi=False):
        self.pesanan = [{"salesorder_id": i, "salesorder_no": f"SO{i}", "source": pl.CHANNEL_ID_LAZADA,
                         "grand_total": "1000", "picklist_no": "PICK-1",
                         # id 200 & 201 (posisi ke-200 dan 201) berjam sama persis
                         "transaction_date": f"2026-11-27T00:{min(i, 200) if i <= 201 else i:05d}Z"}
                        for i in range(1, jumlah + 1)]
        self.selalu_sembunyi = selalu_sembunyi
        self.params = []

    def get(self, url, params=None, headers=None, timeout=None, cookies=None):
        self.params.append(dict(params))
        page, n = params["page"], params["page_size"]
        turun = params["sort_direction"] == "DESC"
        urut = sorted(self.pesanan, key=lambda o: o["transaction_date"], reverse=turun)
        if self.selalu_sembunyi or (not turun and n == 200):
            posisi = next(i for i, o in enumerate(urut) if o["salesorder_id"] == self.HILANG)
            urut[posisi] = urut[posisi - 1]
        if params.get("is_printed") == 1:
            urut = []
        return Resp(data={"data": [dict(o) for o in urut[(page - 1) * n:page * n]],
                          "totalCount": len(urut)})


def _klien_seri(**kw):
    sesi = _SesiSeriBatasHalaman(**kw)
    return pl.Klien("TKN", sesi=sesi, tidur=lambda s: None), sesi


def uji_seri_di_batas_halaman_tidak_menghilangkan_pesanan():
    semua = set(range(1, 251))
    # tiruannya sungguh menyembunyikan: ASC 200 hanya 249 unik, berapa kali pun diulang
    k, sesi = _klien_seri()
    for _ in range(2):
        unik = {o["salesorder_id"] for h in (1, 2) for o in k.get(
            "x", {"page": h, "page_size": 200, "sort_direction": "ASC"})["data"]}
        assert unik == semua - {sesi.HILANG}

    k, sesi = _klien_seri()
    hasil = [o["salesorder_id"] for o in pl.ambil_pesanan_channel(k, [pl.CHANNEL_ID_LAZADA])]
    assert set(hasil) == semua and len(hasil) == 250, len(hasil)
    waktu = [o["transaction_date"] for o in sorted(sesi.pesanan, key=lambda o: o["salesorder_id"])]
    assert [waktu[i - 1] for i in hasil] == sorted(waktu), "tetap TERLAMA dulu untuk bagi_batch()"
    assert pl.bagi_batch(hasil)[1] == list(range(201, 251)), "50 terbaru di picklist kedua"
    assert [(p["sort_direction"], p["page_size"], p["page"]) for p in sesi.params] == [
        ("ASC", 200, 1), ("ASC", 200, 2), ("ASC", 200, 1),      # halaman terakhir dulu
        ("DESC", 200, 1), ("DESC", 200, 2), ("DESC", 200, 1)], sesi.params
    assert all(p["channel_ids[0]"] == pl.CHANNEL_ID_LAZADA and p["sku_filter"] == "false"
               for p in sesi.params), "filter sama di semua putaran"

    k, sesi = _klien_seri()
    pl.cari_pesanan(k, "X")
    assert all(p["q"] == "X" and "couriers[0]" in p and "order_type[0]" in p for p in sesi.params)

    k, _ = _klien_seri()
    assert pl.ambil_id_per_blok(k, {"A": ["A1-1"]}) == {"A": semua}
    k, _ = _klien_seri()
    hasil = pl.pesanan_selesai_pick(k, "PICK-1", 250)
    assert sorted(o["salesorder_id"] for o in hasil) == sorted(semua), "dobel tidak menutupi yang hilang"
    k, _ = _klien_seri()
    assert set(pl._pesanan_picklist(k, "PICK-1")) == {f"SO{i}" for i in semua}
    print("  seri di batas halaman: pesanan tersembunyi di ASC ditemukan lewat DESC (channel/urgent, "
          "blok rak, Picking Selesai, resi susulan); urutan terlama dulu & filter tetap")


def uji_cari_pesanan_terbaru_dulu_sesudah_gabungan():
    k, _ = _klien_seri()
    hasil = pl.cari_pesanan(k, "X")
    waktu = [o["transaction_date"] for o in hasil]
    assert len(hasil) == 250 and waktu == sorted(waktu, reverse=True), "urutan lama: terbaru dulu"
    print("  cari_pesanan: hasil gabungan tetap terbaru dulu")


def uji_daftar_masih_kurang_diperingatkan_dan_masuk_rekap():
    import peringatan_gagal
    pesan = []
    asli = peringatan_gagal.catat
    peringatan_gagal.catat = pesan.append
    try:
        k, sesi = _klien_seri(selalu_sembunyi=True)
        hasil = pl._ambil_pesanan_channel_mentah(k)
    finally:
        peringatan_gagal.catat = asli
    assert len(hasil) == 249, "pesanan lain tetap diproses (bukan error)"
    assert {(p["sort_direction"], p["page_size"]) for p in sesi.params} == set(pl.jubelio.PUTARAN_HALAMAN)
    assert len(pesan) == 1 and "KURANG 1 pesanan" in pesan[0], pesan
    print("  tetap kurang sesudah semua putaran: 1 peringatan ke rekap akhir, sisanya tetap diproses")


def uji_pesanan_baru_di_tengah_pengambilan_tidak_menutupi_yang_tersembunyi():
    k, sesi = _klien_seri()
    asli = sesi.get

    def get(url, params=None, **kw):
        r = asli(url, params=params, **kw)
        if len(sesi.params) == 1:       # pesanan baru masuk tepat sesudah request pertama
            sesi.pesanan.append({"salesorder_id": 251, "salesorder_no": "SO251",
                                 "transaction_date": "2026-11-27T00:00999Z"})
        return r

    sesi.get = get
    hasil = {o["salesorder_id"] for o in pl._ambil_pesanan_channel_mentah(k)}
    assert hasil == set(range(1, 252)), set(range(1, 252)) - hasil
    print("  pesanan baru di tengah pengambilan tidak menutupi hitungan pesanan tersembunyi")


def uji_tag_spesial_dari_kurir_pesanan():
    t = pl.tag_spesial_dari_kurir
    assert t(["J&T Express", "J&T EZ"], []) == "JNT_SPESIAL"
    assert t(["SPX Standard", "SPX Hemat"], ["JNT_SPESIAL"]) == "SPX_SPESIAL"
    assert t(["J&T Express Next-Day Delivery"], []) == "JNT_SPESIAL"            # harian: NDD ikut J&T
    assert t(["J&T Express Next-Day Delivery"], ["SPXHEMAT_SPESIAL"]) == "JNTNDD_SPESIAL"
    assert t(["SPX Hemat"], ["JNTNDD_SPESIAL"]) == "SPXHEMAT_SPESIAL"
    assert t(["SPX Hemat"], ["SPXHEMATPAGI_SPESIAL"]) == "SPXHEMATPAGI_SPESIAL"
    for tak_pasti in ([], [None, ""], ["J&T Express", "SPX Hemat"], ["JNE Reguler"]):
        assert t(tak_pasti, ["JNT_SPESIAL"]) == "SPESIAL", tak_pasti
    print("  tag_spesial_dari_kurir: J&T/SPX/varian event; tak pasti -> SPESIAL polos")


def uji_pulihkan_spesial_cek_kurir_masuk_folder_kurirnya():
    j = JubelioPalsu(_html_label())
    k = pl.Klien("TKN", sesi=j, tidur=lambda s: None)
    ids = [9068214, 9068180, 9068161, 9067835]
    _picklist_selesai(j, ids)
    for i in j.picklist["items"]:
        i["shipper"] = "SPX Standard"
    with tempfile.TemporaryDirectory() as d:
        pulih = Path(d) / "label" / "2026-10-19" / "11-PEMULIHAN"
        pl.pulihkan_picklist(k, "PICK-000154839", pulih, Path(d) / "riwayat.xlsx",
                             nama=SKU, tag="SPESIAL", cek_kurir=["JNT_SPESIAL"])
        pl.tutup_riwayat()
        assert len(list((pulih / "SPX_SPESIAL").glob("PICK-000154839_SPX_SPESIAL_*.pdf"))) == 1
        assert not (pulih / "JNT_SPESIAL").exists() and not (pulih / "SPESIAL").exists()
        assert (pulih / "detail-resi-spesial-spx.xlsx").exists()
    print("  pulihkan_picklist cek_kurir: label & detail resi spesial SPX tidak masuk folder J&T")


def uji_picklist_spesial_channel_batal_kalau_pesanan_tersisa_kurang_dari_min_resi():
    """Insiden PICK-000216945: items-to-pick hanya mengembalikan 2 dari 3 pesanan -> picklist SPESIAL tidak
    boleh dibuat (Lewati, sisanya per blok), dan pesanan yang hilang diperingatkan."""
    class KlienItem:
        def post(self, jalur, body, idempoten=False):
            assert jalur == "sales/picklists/items-to-pick/"
            return [{"salesorder_id": i, "salesorder_no": f"SP-{i}", "location_id": 1, "item_id": 7,
                     "end_qty": "100", "qty_ordered": "1"} for i in body["ids"] if i != 3]

    pesan = []

    class Tangkap(logging.Handler):
        def emit(self, rec):
            pesan.append(rec.getMessage())

    h = Tangkap()
    pl.log.addHandler(h)
    try:
        try:
            pl.buat_picklist_channel(KlienItem(), [1, 2, 3], min_pesanan=pl.MIN_RESI)
        except pl.Lewati as e:
            assert "tersisa 2 dari 3" in str(e), e
        else:
            raise AssertionError("harus Lewati: picklist spesial tinggal 2 pesanan")
    finally:
        pl.log.removeHandler(h)
    assert any("tidak muncul di items-to-pick" in m for m in pesan), pesan
    print("  picklist spesial channel: pesanan tersisa < MIN_RESI = Lewati + peringatan pesanan hilang")



def uji_detail_spesial_terpisah_bukan_spesial_kalau_resi_kurang_dari_min_resi():
    baris = [{"salesorder_no": f"SP-{i}", "tracking_no": f"R{i}"} for i in range(3)]
    nama3, _ = pl.detail_spesial_terpisah("SHOPEE-PAGI-SPESIAL-X", "PICK-1", baris)
    nama2, isi2 = pl.detail_spesial_terpisah("SHOPEE-PAGI-SPESIAL-X", "PICK-1", baris[:2])
    assert nama3.endswith("/detail-resi-spesial-spx-pagi.xlsx"), nama3
    assert nama2.endswith("/detail-resi-bukan-spesial-spx-pagi.xlsx") and len(isi2) == 2, nama2
    print("  detail resi spesial terpisah: < MIN_RESI masuk file 'bukan-spesial'")


def uji_picklist_menyusut_meninggalkan_jejak_di_jurnal_dan_catatan():
    import time
    asli = pl.buat_picklist_channel, pl.peringatan_picklist.ambil_nomor_hilang
    pl.buat_picklist_channel = lambda k, ids, **kw: (7, "PICK-7", ids[:2])
    pl.peringatan_picklist.ambil_nomor_hilang = lambda: []
    pg = pl.peringatan_gagal
    try:
        with tempfile.TemporaryDirectory() as d:
            pg.atur_folder(Path(d))
            sesi = Path(d) / "2026-12-15" / "1"
            tugas = pl._antre_channel_batch(None, "X", "LBL", [{"salesorder_id": i} for i in (1, 2, 3)],
                                            folder_label=sesi)
            assert tugas[0]["diminta"] == 3 and tugas[0]["jumlah"] == 2, tugas
            baris = [json.loads(l) for l in pg._file_terhenti().read_text(encoding="utf-8").splitlines()]
            assert baris[-1]["diminta"] == 3 and baris[-1]["dipakai"] == 2, baris[-1]
    finally:
        pl.buat_picklist_channel, pl.peringatan_picklist.ambil_nomor_hilang = asli
        pg._file_peringatan = None
    print("  picklist menyusut: jurnal 'dibuat' mencatat diminta/dipakai, tugas membawa 'diminta'")


def uji_timeout_request_idempoten_pendek_request_ubah_data_tetap_panjang():
    class Sesi:
        def __init__(self):
            self.timeouts = []

        def get(self, url, **kw):
            self.timeouts.append(("get", kw["timeout"]))
            return Resp(data={})

        def post(self, url, **kw):
            self.timeouts.append(("post", kw["timeout"]))
            return Resp(data={})
    s = Sesi()
    k = pl.Klien("T", sesi=s, tidur=lambda d: None)
    k.get("x")
    k.post("a", {}, idempoten=True)      # aman diulang -> pendek
    k.post("b", {})                      # mengubah data -> tetap panjang
    assert s.timeouts == [("get", pl.TIMEOUT_GET_S), ("post", pl.TIMEOUT_POST_IDEMPOTEN_S),
                          ("post", pl.TIMEOUT_POST_UBAH_S)], s.timeouts
    assert pl.TIMEOUT_POST_IDEMPOTEN_S < pl.TIMEOUT_POST_UBAH_S and pl.TIMEOUT_GET_S < 60
    print("  timeout: GET/POST idempoten pendek, POST yang mengubah data tetap 120 dtk")


def uji_menunggu_resi_melepas_slot_pekerja_gelombang():
    """12 picklist menunggu resi bersamaan padahal hanya 5 pekerja: menunggu TIDAK menahan slot,
    jadi semuanya sedang 'menunggu' sekaligus dan yang bekerja tidak pernah melebihi 5."""
    lock = threading.Lock()
    kini = {"kerja": 0, "tunggu": 0}
    puncak = {"kerja": 0, "tunggu": 0}
    semua_menunggu = threading.Event()
    jumlah = 12

    def ubah(kunci, d):
        with lock:
            kini[kunci] += d
            puncak[kunci] = max(puncak[kunci], kini[kunci])
            if kini["tunggu"] == jumlah:
                semua_menunggu.set()

    def tugas():
        ubah("kerja", 1)
        time.sleep(0.01)
        ubah("kerja", -1)
        with pl.lepas_slot():
            ubah("tunggu", 1)
            assert semua_menunggu.wait(10), "slot tidak dilepas: pekerja lain tidak sempat mulai"
        ubah("kerja", 1)
        time.sleep(0.01)
        ubah("kerja", -1)
        return {"ok": True}

    g = pl.Gelombang()
    hasil = []
    for _ in range(jumlah):
        g.kirim(tugas, hasil.append)
    g.tunggu()
    assert len(hasil) == jumlah, hasil
    assert puncak["tunggu"] == jumlah and puncak["kerja"] <= pl.MAKS_WORKER_PARALEL, puncak
    # slot kembali utuh: gelombang berikutnya tetap jalan
    g.kirim(lambda: 1, hasil.append)
    g.tunggu()
    assert hasil[-1] == 1
    # di luar Gelombang lepas_slot() tidak berbuat apa-apa
    with pl.lepas_slot():
        pass
    print("  menunggu resi melepas slot: 12 picklist menunggu bersamaan, pekerja aktif maks 5")


def uji_minta_resi_polling_dibatasi_gerbang_dan_melambat_setelah_lama():
    class SesiResi:
        def __init__(self):
            self.panggilan = 0
            self.aktif = 0
            self.puncak = 0
            self.lock = threading.Lock()

        def post(self, url, json=None, **kw):
            with self.lock:
                self.aktif += 1
                self.puncak = max(self.puncak, self.aktif)
            time.sleep(0.02)
            with self.lock:
                self.aktif -= 1
                self.panggilan += 1
            return Resp(data=[{"salesorder_id": i, "salesorder_no": f"S{i}", "tracking_no": ""} for i in json["ids"]])

        def get(self, url, **kw):
            return Resp(data={"internal_status": "PAID", "wms_status": "", "channel_status": ""})

    sesi = SesiResi()
    jeda = []
    k = pl.Klien("T", sesi=sesi, tidur=lambda d: jeda.append(d))
    awal = pl.TUNGGU_RESI_S
    # jam tiruan: tiap tidur memajukan waktu 20 dtk -> melewati AMBANG_RESI_LAMA_S lalu batas habis
    jam = {"t": 0.0}
    asli_mono = pl.time.monotonic
    pl.time.monotonic = lambda: jam["t"]
    k.tidur = lambda d: (jeda.append(d), jam.__setitem__("t", jam["t"] + 20))
    try:
        rows = pl.minta_resi(k, [1], tunggu_s=awal)
    finally:
        pl.time.monotonic = asli_mono
    assert rows and not pl._ada_resi(rows[0])
    assert jeda[0] == pl.JEDA_RESI_S and jeda[-1] == pl.JEDA_RESI_LAMA_S, jeda
    # request bersamaan dibatasi gerbang
    sesi2 = SesiResi()
    k3 = pl.Klien("T", sesi=sesi2, tidur=lambda d: None)
    selesai = []
    def satu():
        pl.minta_resi(k3, [1], tunggu_s=-1)       # satu putaran saja (batas sudah lewat)
        selesai.append(1)
    ts = [threading.Thread(target=satu) for _ in range(20)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(selesai) == 20 and sesi2.puncak <= pl.MAKS_POLLING_RESI, sesi2.puncak
    print("  minta_resi: jeda polling melambat setelah lama menunggu; request dibatasi gerbang")


def uji_minta_resi_berhenti_menunggu_kalau_sebagian_sudah_dan_sisanya_macet():
    """3 pesanan: 2 dapat resi cepat, 1 tidak pernah -> berhenti setelah TUNGGU_RESI_MACET_S (bukan 180 dtk)."""
    jam = {"t": 1000.0}

    class SesiMacet:
        def __init__(self):
            self.panggilan = 0

        def post(self, url, json=None, **kw):
            self.panggilan += 1
            ada = jam["t"] >= 1010
            return Resp(data=[{"salesorder_id": 1, "salesorder_no": "A", "tracking_no": "R1" if ada else ""},
                              {"salesorder_id": 2, "salesorder_no": "B", "tracking_no": "R2" if ada else ""},
                              {"salesorder_id": 3, "salesorder_no": "C", "tracking_no": ""}])

        def get(self, url, **kw):
            return Resp(data={"internal_status": "PAID", "wms_status": "", "channel_status": ""})

    sesi = SesiMacet()
    k = pl.Klien("T", sesi=sesi, tidur=lambda d: None)
    k.tidur = lambda d: jam.__setitem__("t", jam["t"] + 5)
    asli = pl.time.monotonic
    pl.time.monotonic = lambda: jam["t"]
    try:
        rows = pl.minta_resi(k, [1, 2, 3])
    finally:
        pl.time.monotonic = asli
    assert [pl._ada_resi(r) for r in rows] == [True, True, False], rows
    lama = jam["t"] - 1000
    assert lama < 10 + pl.TUNGGU_RESI_MACET_S + 10 and lama < pl.TUNGGU_RESI_S, lama
    # tanpa satu pun resi: tetap menunggu penuh (bisa jadi Jubelio lambat)
    jam["t"] = 1000.0

    class SesiKosong(SesiMacet):
        def post(self, url, json=None, **kw):
            return Resp(data=[{"salesorder_id": 1, "salesorder_no": "A", "tracking_no": ""}])
    k2 = pl.Klien("T", sesi=SesiKosong(), tidur=lambda d: None)
    k2.tidur = lambda d: jam["t"].__class__ and jam.__setitem__("t", jam["t"] + 5)
    pl.time.monotonic = lambda: jam["t"]
    try:
        pl.minta_resi(k2, [1])
    finally:
        pl.time.monotonic = asli
    assert jam["t"] - 1000 >= pl.TUNGGU_RESI_S, jam["t"] - 1000
    print("  minta_resi: sebagian sudah dapat resi & sisanya macet -> berhenti cepat; tanpa resi sama sekali tetap menunggu penuh")


if __name__ == "__main__":
    import logging
    logging.basicConfig(level=logging.WARNING)
    for nama, f in list(globals().items()):
        if nama.startswith("uji_"):
            print(nama)
            f()
    print("SEMUA UJI LULUS")
