"""Tests for engine/tds/tds.py. Every vendor, rate and number here is made up."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine" / "tds"))
import tds  # noqa: E402

# A made-up table, in the shape of a country pack.
TABLE = {
    "as_of": "2026-01-01", "year_start_month": 4,
    "deposit": {"day_next_month": 7, "year_end_month": 3, "year_end_due": "04-30"},
    "returns": {"due": {"Q1": "07-31", "Q2": "10-31", "Q3": "01-31", "Q4": "05-31"}},
    "kinds": {
        "service": {"code": {"individual_huf": "S1", "other": "S2"}, "rate": {"individual_huf": 1, "other": 2},
                    "threshold": {"single": 30000, "annual": 100000}, "no_pan_rate": 20},
        "advice": {"code": {"individual_huf": "A1", "other": "A1"}, "rate": {"individual_huf": 10, "other": 10}, "threshold": {"annual": 50000}, "no_pan_rate": 20},
        "rent": {"code": {"individual_huf": "R1", "other": "R1"}, "rate": {"individual_huf": 10, "other": 10}, "threshold": {"monthly": 50000}},
        "goods": {"code": {"individual_huf": "G1", "other": "G1"}, "rate": {"individual_huf": 0.1, "other": 0.1},
                  "threshold": {"annual": 5000000, "on_excess_only": True}, "no_pan_rate": 5},
        "fee": {"code": {"individual_huf": "F1", "other": "F1"}, "rate": {"individual_huf": 10, "other": 10}},
    },
}
FIRM = {"payee_type": "other", "has_tax_id": True, "resident": True}


def cli(module, command, data, *more):
    """Run a script the way a skill does: a JSON file in, the printed JSON back."""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.json"
        src.write_text(json.dumps(data))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = module.main([command, "--in", str(src), *[str(m) for m in more]])
    return code, json.loads(out.getvalue())


def bill(i, vendor, kind, amount, day="2026-11-10", tax=0):
    return {"id": i, "vendor": vendor, "date": day, "kind": kind, "amount": amount, "tax_in_amount": tax}


def run(bills, vendors, **more):
    out = tds.bills({"table": TABLE, "bills": bills, "vendors": vendors, **more})
    return out, {r["id"]: r for r in out["rows"]}


class Bills(unittest.TestCase):
    def test_base_leaves_out_the_tax_shown_on_the_invoice(self):
        out, rows = run([bill("b1", "Kite Design", "advice", 70800, tax=10800)], {"Kite Design": FIRM})
        self.assertEqual(rows["b1"]["base"], 60000)
        self.assertEqual((rows["b1"]["code"], rows["b1"]["rate"], rows["b1"]["tax"]), ("A1", 10.0, 6000))
        self.assertEqual(out["total_tax"], 6000)
        self.assertEqual(out["by_code"], [{"code": "A1", "bills": 1, "base": 60000, "tax": 6000}])

    def test_below_the_threshold_no_tax(self):
        _, rows = run([bill("b1", "Kite Design", "advice", 20000)], {"Kite Design": FIRM})
        self.assertEqual((rows["b1"]["tax"], rows["b1"]["reason"]), (0, "below the threshold"))

    def test_single_bill_threshold_and_payee_type(self):
        vendors = {"Lane Movers": {**FIRM, "payee_type": "individual_huf"}, "Port Cargo": FIRM}
        _, rows = run([bill("b1", "Lane Movers", "service", 40000), bill("b2", "Port Cargo", "service", 40000), bill("b3", "Port Cargo", "service", 10000)], vendors)
        self.assertEqual((rows["b1"]["code"], rows["b1"]["tax"]), ("S1", 400))
        self.assertEqual((rows["b2"]["code"], rows["b2"]["tax"]), ("S2", 800))
        self.assertEqual(rows["b3"]["tax"], 0)

    def test_year_threshold_passed_brings_the_earlier_bills_in(self):
        vendors = {"Kite Design": {**FIRM, "paid_this_year": {"advice": 40000}, "withheld_base_this_year": {"advice": 0}}}
        _, rows = run([bill("b1", "Kite Design", "advice", 15000), bill("b2", "Kite Design", "advice", 5000, day="2026-11-20")], vendors)
        self.assertEqual((rows["b1"]["tax"], rows["b1"]["catch_up"]), (1500, 4000))
        self.assertTrue(rows["b1"]["review"])
        self.assertEqual((rows["b2"]["tax"], rows["b2"]["catch_up"]), (500, 0))           # the earlier bills are counted once

    def test_history_of_the_year_can_be_given_as_bills(self):
        history = [{"vendor": "Kite Design", "kind": "advice", "amount": 23600, "tax_in_amount": 3600},
                   {"vendor": "Kite Design", "kind": "advice", "amount": 20000}, {"vendor": "Other", "kind": "advice", "amount": 90000}]
        _, rows = run([bill("b1", "Kite Design", "advice", 15000)], {"Kite Design": FIRM}, history=history)
        self.assertEqual((rows["b1"]["tax"], rows["b1"]["catch_up"]), (1500, 4000))
        history[1]["withheld"] = True
        _, rows = run([bill("b1", "Kite Design", "advice", 15000)], {"Kite Design": FIRM}, history=history)
        self.assertEqual(rows["b1"]["catch_up"], 2000)

    def test_monthly_threshold_adds_the_bills_of_one_month(self):
        _, rows = run([bill("b1", "Oak Estates", "rent", 30000, day="2026-11-01"), bill("b2", "Oak Estates", "rent", 30000, day="2026-11-15"),
                       bill("b3", "Oak Estates", "rent", 30000, day="2026-12-01")], {"Oak Estates": FIRM})
        self.assertEqual([rows[i]["tax"] for i in ("b1", "b2", "b3")], [0, 3000, 0])

    def test_a_split_batch_gives_the_same_tax_as_one_batch(self):
        first, second = bill("b1", "Oak Estates", "rent", 30000, day="2026-11-01"), bill("b2", "Oak Estates", "rent", 30000, day="2026-11-15")
        vendors = {"Oak Estates": FIRM}
        _, together = cli(tds, "bills", {"table": TABLE, "bills": [first, second], "vendors": vendors})
        # Posting run 2: the first bill is in the books already and comes back as history, with its date.
        history = [{"vendor": "Oak Estates", "kind": "rent", "date": "2026-11-01", "amount": 30000, "withheld": False}]
        code, split = cli(tds, "bills", {"table": TABLE, "bills": [second], "vendors": vendors, "history": history})
        one, two = together["rows"][1], split["rows"][0]
        self.assertEqual((code, two["tax"], two["reason"], two["review"]), (0, 3000, one["reason"], False))
        self.assertEqual({k: two[k] for k in ("tax", "code", "rate", "base")}, {k: one[k] for k in ("tax", "code", "rate", "base")})
        # A bill of an earlier month does not count toward this month.
        history[0]["date"] = "2026-10-28"
        _, out = cli(tds, "bills", {"table": TABLE, "bills": [second], "vendors": vendors, "history": history})
        self.assertEqual((out["rows"][0]["tax"], out["rows"][0]["reason"]), (0, "below the threshold"))
        # An earlier bill with no date: the month total is not known, so a person looks at it.
        del history[0]["date"]
        _, out = cli(tds, "bills", {"table": TABLE, "bills": [second], "vendors": vendors, "history": history})
        self.assertEqual((out["rows"][0]["tax"], out["rows"][0]["review"], out["review"]), (0, True, ["b2"]))

    def test_tax_only_on_the_part_above_the_threshold(self):
        vendors = {"Mill Supply": {**FIRM, "paid_this_year": {"goods": 4900000}}}
        _, rows = run([bill("b1", "Mill Supply", "goods", 300000)], vendors)
        self.assertEqual(rows["b1"]["tax"], 200)                                          # 0.1% of 200,000
        self.assertEqual(rows["b1"]["catch_up"], 0)

    def test_the_exact_amount_on_a_bill_that_crosses_the_threshold(self):
        vendors = {"Mill Supply": {**FIRM, "paid_this_year": {"goods": 4990000}}, "Kite Design": FIRM}
        code, out = cli(tds, "bills", {"table": TABLE, "vendors": vendors,
                                       "bills": [bill("b1", "Mill Supply", "goods", 20000), bill("b2", "Kite Design", "service", 40000)]})
        crossing, plain = out["rows"]
        # 0.1% of the 10,000 above the threshold is 10. The rate on the whole bill would be 20.
        self.assertEqual((code, crossing["tax"], crossing["taxable_base"], crossing["whole_bill"], crossing["base"]), (0, 10, 10000, False, 20000))
        self.assertNotEqual(crossing["tax"], crossing["base"] * crossing["rate"] / 100)
        self.assertTrue(any("amount to post is 10" in n for n in crossing["notes"]))
        self.assertEqual((plain["tax"], plain["taxable_base"], plain["whole_bill"]), (800, 40000, True))

    def test_an_earlier_bill_below_the_limits_stays_uncovered(self):
        vendors = {"Kite Design": FIRM}
        days = ("2026-11-03", "2026-11-10", "2026-11-17")
        b1, b2, b3 = (bill(f"b{n}", "Kite Design", "service", amount, day=day) for n, (amount, day) in enumerate(zip((20000, 40000, 50000), days), 1))
        _, together = cli(tds, "bills", {"table": TABLE, "bills": [b1, b2, b3], "vendors": vendors})
        r1, r2, r3 = together["rows"]
        # 20,000 is below every limit. 40,000 is above the single-bill limit: 800, and it covers only itself.
        # 50,000 takes the year above 100,000: 1,000, and the 20,000 that was never taxed comes in: 400.
        self.assertEqual([(r["tax"], r["catch_up"]) for r in (r1, r2, r3)], [(0, 0), (800, 0), (1000, 400)])
        self.assertEqual((together["total_tax"], together["review"]), (2200, ["b3"]))
        # The same bills, the first two already in the books with what was withheld on each.
        history = [{"vendor": "Kite Design", "kind": "service", "date": days[0], "amount": 20000, "withheld": False},
                   {"vendor": "Kite Design", "kind": "service", "date": days[1], "amount": 40000, "withheld": True}]
        code, later = cli(tds, "bills", {"table": TABLE, "bills": [b3], "vendors": vendors, "history": history})
        self.assertEqual((code, later["rows"][0]), (0, r3))
        self.assertEqual((r2["tax"] + later["total_tax"], later["review"]), (together["total_tax"], ["b3"]))

    def test_no_tax_id_takes_the_higher_rate(self):
        _, rows = run([bill("b1", "Kite Design", "advice", 60000)], {"Kite Design": {**FIRM, "has_tax_id": False}})
        self.assertEqual((rows["b1"]["rate"], rows["b1"]["tax"]), (20.0, 12000))

    def test_lower_rate_certificate(self):
        cert = {"rate": 1, "valid_from": "2026-04-01", "valid_to": "2027-03-31", "limit": 100000, "used": 0, "kinds": ["rent"]}
        vendors = {"Oak Estates": {**FIRM, "lower_certificate": cert}}
        _, rows = run([bill("b1", "Oak Estates", "rent", 60000), bill("b2", "Oak Estates", "rent", 60000, day="2026-12-01")], vendors)
        self.assertEqual((rows["b1"]["rate"], rows["b1"]["tax"]), (1.0, 600))
        self.assertEqual((rows["b2"]["rate"], rows["b2"]["tax"]), (10.0, 6000))           # the limit is used up
        self.assertTrue(rows["b2"]["review"])
        vendors = {"Oak Estates": {**FIRM, "lower_certificate": {**cert, "valid_to": "2026-10-31"}}}
        _, rows = run([bill("b1", "Oak Estates", "rent", 60000)], vendors)
        self.assertEqual(rows["b1"]["rate"], 10.0)
        self.assertIn("not valid", rows["b1"]["notes"][0])

    def test_review_when_a_person_must_decide(self):
        out, rows = run([bill("b1", "Far Labs", "advice", 60000), bill("b2", "New Vendor", "advice", 60000), bill("b3", "Shop", "none", 500)],
                        {"Far Labs": {**FIRM, "resident": False}})
        self.assertEqual(out["review"], ["b1", "b2"])
        self.assertEqual(out["total_tax"], 0)
        self.assertFalse(rows["b3"]["review"])

    def test_rounding_modes(self):
        vendors = {"Fee Co": FIRM}
        for mode, want in (("paise", 100.55), ("rupee", 101), ("rupee_up", 101)):
            _, rows = run([bill("b1", "Fee Co", "fee", 1005.5)], vendors, rounding=mode)
            self.assertEqual(rows["b1"]["tax"], want, mode)
        _, rows = run([bill("b1", "Fee Co", "fee", 1001)], vendors, rounding="rupee_up")
        self.assertEqual(rows["b1"]["tax"], 101)

    def test_unknown_kind_is_an_error(self):
        with self.assertRaises(tds.BadInput):
            run([bill("b1", "Fee Co", "lottery", 100)], {"Fee Co": FIRM})


class Deposit(unittest.TestCase):
    def test_month_total_and_due_dates(self):
        out = tds.deposit({"table": TABLE, "month": "2026-11", "lines": [{"code": "A1", "base": 60000, "tax": 6000}, {"code": "A1", "base": 10000, "tax": 1000},
                                                                         {"code": "S2", "base": 40000, "tax": 800}], "salary": {"code": "W1", "tax": 25000}})
        self.assertEqual(out["due_date"], "2026-12-07")
        self.assertEqual(out["total"], 32800)
        self.assertEqual([c["code"] for c in out["by_code"]], ["A1", "S2", "W1"])
        self.assertEqual((out["quarter"], out["return_due"]), ("Q3", "01-31"))
        self.assertNotIn("difference", out)
        out = tds.deposit({"table": TABLE, "month": "2026-11", "lines": [{"code": "A1", "tax": 6000}], "books_payable": 6500})
        self.assertEqual((out["difference"], out["agrees_with_books"]), (500, False))

    def test_checks_flag_but_never_fail(self):
        out = tds.deposit({"table": TABLE, "month": "2026-11", "lines": [
            {"code": "A1", "vendor": "Example Works", "base": 10000, "rate": 10, "tax": 800, "tax_id": ""},
            {"code": "A1", "vendor": "Other Co", "base": 10000, "rate": 10, "tax": 1000, "payee_type": "company"}]})
        self.assertEqual(sorted(c["issue"] for c in out["checks"]), ["amount_mismatch", "no_tax_id"])
        self.assertEqual([(r["code"], r.get("payee_type")) for r in out["by_code"]], [("A1", None), ("A1", "company")])
        self.assertEqual(out["total"], 1800)

    def test_year_end_month_and_december(self):
        self.assertEqual(tds.deposit({"table": TABLE, "month": "2027-03", "lines": []})["due_date"], "2027-04-30")
        self.assertEqual(tds.deposit({"table": TABLE, "month": "2026-12", "lines": []})["due_date"], "2027-01-07")


class Pack(unittest.TestCase):
    def test_pack_has_the_shape_the_script_reads(self):
        pack = json.loads((ROOT / "engine" / "packs" / "in" / "in_tds.json").read_text())
        self.assertTrue(pack["as_of"] and pack["sources"])
        for name, k in pack["kinds"].items():
            self.assertEqual(set(k["code"]), {"individual_huf", "other"}, name)
            self.assertEqual(set(k["rate"]), {"individual_huf", "other"}, name)
            out = tds.bills({"table": pack, "bills": [bill("b1", "V", name, 10000000)], "vendors": {"V": FIRM}})
            self.assertGreater(out["total_tax"], 0, name)
        self.assertEqual(tds.deposit({"table": pack, "month": "2027-03", "lines": []})["due_date"], "2027-04-30")


if __name__ == "__main__":
    unittest.main()
