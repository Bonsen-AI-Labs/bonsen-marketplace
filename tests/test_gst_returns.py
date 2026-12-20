"""Tests for engine/gst/returns.py on made-up sales and purchases.

Run: python3 -m unittest discover -s tests
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine" / "gst"))
import returns as gr  # noqa: E402

HOME = "29"


def sale(number, taxable, igst=0, cgst=0, sgst=0, gstin="", pos="29", export=False, lut=False):
    return {"number": number, "date": "2030-05-10", "customer_gstin": gstin, "place_of_supply": pos, "taxable": taxable,
            "igst": igst, "cgst": cgst, "sgst": sgst, "export": export, "lut": lut}


def buy(number, taxable, igst=0, cgst=0, sgst=0, gstin="29AAAAA0000A1Z5", rcm=False, eligible=True):
    return {"number": number, "date": "2030-05-10", "vendor_gstin": gstin, "taxable": taxable, "igst": igst, "cgst": cgst, "sgst": sgst,
            "itc_eligible": eligible, "reverse_charge": rcm}


def run(sales=(), purchases=()):
    return gr.returns({"month": "2030-05", "company_state": HOME, "sales": list(sales), "purchases": list(purchases)})


class GstReturnsTests(unittest.TestCase):
    def test_outward_supplies_land_in_their_3b_rows_and_gstr1_sections(self):
        out = run(sales=[
            sale("S1", 1000, cgst=90, sgst=90, gstin="29BBBBB0000B1Z5"),
            sale("S2", 2000, cgst=180, sgst=180, gstin="29BBBBB0000B1Z5"),
            sale("S3", 500, igst=90, pos="Maharashtra (27)"),
            sale("S4", 200000, igst=36000, pos="27"),
            sale("S5", 5000, pos="96", export=True, lut=True),
            sale("S6", 3000, igst=540, pos="96", export=True),
            sale("S7", 100)])
        r = out["gstr3b"]
        self.assertEqual(r["3.1(a)"], {"taxable": "203500.00", "igst": "36090.00", "cgst": "270.00", "sgst": "270.00"})
        self.assertEqual(r["3.1(b)"], {"taxable": "8000.00", "igst": "540.00", "cgst": "0.00", "sgst": "0.00"})
        self.assertEqual(r["3.1(c)"]["taxable"], "100.00")
        g = out["gstr1"]
        self.assertEqual([(b["gstin"], b["count"], b["taxable"]) for b in g["b2b"]], [("29BBBBB0000B1Z5", 2, "3000.00")])
        self.assertEqual([b["number"] for b in g["b2cl"]], ["S4"])
        self.assertEqual([(b["place_of_supply"], b["taxable"]) for b in g["b2cs"]], [("27", "500.00")])
        self.assertEqual((g["expwop"]["count"], g["expwop"]["taxable"], g["expwp"]["igst"]), (1, "5000.00", "540.00"))
        self.assertEqual(out["checks"], [])
        self.assertEqual(out["due"], {"gstr1": "2030-06-11", "gstr3b": "2030-06-20"})

    def test_inward_credit_reverse_charge_overseas_and_reversals(self):
        out = run(purchases=[
            buy("P1", 1000, cgst=90, sgst=90),
            buy("P2", 1000, igst=180, gstin="27CCCCC0000C1Z5", eligible=False),
            buy("P3", 1000, igst=180, gstin="", rcm=True),
            buy("P4", 1000, cgst=25, sgst=25, gstin="29DDDDD0000D1Z5", rcm=True),
            buy("P5", 1000, igst=180, gstin="9917USA00000OSD")])
        r = out["gstr3b"]
        self.assertEqual(r["3.1(d)"], {"taxable": "2000.00", "igst": "180.00", "cgst": "25.00", "sgst": "25.00"})
        self.assertEqual((r["4(A)(2)"]["igst"], r["4(A)(3)"]["cgst"], r["4(A)(5)"]["igst"], r["4(A)(5)"]["cgst"]), ("180.00", "25.00", "180.00", "90.00"))
        self.assertEqual(r["4(B)(1)"]["igst"], "180.00")
        self.assertEqual(r["4(C)"], {"igst": "180.00", "cgst": "115.00", "sgst": "115.00"})
        self.assertEqual(out["no_itc"], [{"number": "P5", "reason": "overseas supplier without reverse charge"}])

    def test_set_off_order_and_cash_never_uses_cgst_for_sgst(self):
        # liability IGST 100, CGST 300, SGST 300; credit IGST 250, CGST 400, SGST 0
        out = run(sales=[sale("S1", 1, igst=100, pos="27"), sale("S2", 1, cgst=300, sgst=300)],
                  purchases=[buy("P1", 1, igst=250, gstin="27CCCCC0000C1Z5"), buy("P2", 1, cgst=400)])
        pay = out["payment"]
        self.assertEqual(pay["set_off"], [{"credit": "igst", "against": "igst", "amount": "100.00"},
                                          {"credit": "igst", "against": "cgst", "amount": "150.00"},
                                          {"credit": "cgst", "against": "cgst", "amount": "150.00"}])
        self.assertEqual(pay["cash"], {"igst": "0.00", "cgst": "0.00", "sgst": "300.00", "total": "300.00"})
        self.assertEqual(pay["carry_forward"], {"igst": "0.00", "cgst": "250.00", "sgst": "0.00"})

    def test_cgst_and_sgst_credit_spill_to_igst_and_reverse_charge_is_paid_in_cash(self):
        out = run(sales=[sale("S1", 1, igst=500, pos="27")],
                  purchases=[buy("P1", 1, cgst=200, sgst=200), buy("P2", 1, igst=50, gstin="", rcm=True)])
        pay = out["payment"]
        self.assertEqual(pay["set_off"], [{"credit": "igst", "against": "igst", "amount": "50.00"},
                                          {"credit": "cgst", "against": "igst", "amount": "200.00"},
                                          {"credit": "sgst", "against": "igst", "amount": "200.00"}])
        self.assertEqual(pay["cash"], {"igst": "100.00", "cgst": "0.00", "sgst": "0.00", "total": "100.00"})
        self.assertEqual(pay["rcm_cash"]["igst"], "50.00")

    def test_tax_kind_against_place_of_supply_is_flagged(self):
        out = run(sales=[sale("S1", 100, igst=18), sale("S2", 100, cgst=9, sgst=9, pos="27"), sale("S3", 100, igst=18, export=True, lut=True)])
        self.assertEqual([c["number"] for c in out["checks"]], ["S1", "S2", "S3"])

    def test_due_dates_roll_over_the_year(self):
        out = gr.returns({"month": "2030-12", "company_state": HOME})
        self.assertEqual(out["due"], {"gstr1": "2031-01-11", "gstr3b": "2031-01-20"})
        self.assertEqual(out["gstr3b"]["3.1(b)"], {"taxable": "0.00", "igst": "0.00", "cgst": "0.00", "sgst": "0.00"})
        self.assertEqual(out["payment"]["cash"]["total"], "0.00")

    def test_bad_input_exits_2(self):
        for bad in ({"month": "2030-05", "company_state": "KA"}, {"month": "2030-05", "company_state": HOME, "sales": [sale("S1", -100)]},
                    {"month": "2030-05", "company_state": HOME, "sales": [sale("S1", 100, pos="")]}, {"company_state": HOME}):
            with self.assertRaises(ValueError):
                gr.returns(bad)
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            f = Path(d) / "g.json"
            f.write_text("{}", encoding="utf-8")
            self.assertEqual(gr.main([str(f)]), 2)


if __name__ == "__main__":
    unittest.main()
