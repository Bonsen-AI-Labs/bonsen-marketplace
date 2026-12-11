"""Tests for engine/tax/advance_tax.py. Every rate and number here is made up."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine" / "tax"))
import advance_tax as at  # noqa: E402

TABLE = {"as_of": "2026-01-01",
         "entity_types": {"firm": {"rate": 30, "surcharge": [{"above": 1000000, "rate": 10}], "cess_percent": 4}, "company": {"rate": None, "cess_percent": 4}},
         "advance_tax": {"min_liability": 10000, "instalments": [{"due": "06-15", "cumulative_percent": 15}, {"due": "09-15", "cumulative_percent": 45},
                                                               {"due": "12-15", "cumulative_percent": 75}, {"due": "03-15", "cumulative_percent": 100}]}}


def cli(module, command, data, *more):
    """Run a script the way a skill does: a JSON file in, the printed JSON back."""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.json"
        src.write_text(json.dumps(data))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = module.main([command, "--in", str(src), *[str(m) for m in more]])
    return code, json.loads(out.getvalue())


def estimate(**more):
    return at.estimate({"table": TABLE, "entity_type": "firm", "tax_year_start": "2026-04-01", "as_of": "2026-12-09", **more})


class Estimate(unittest.TestCase):
    def test_tax_credits_and_instalments(self):
        out = estimate(projected_profit=500000, adjustments=[{"description": "Book depreciation", "amount": 50000}, {"description": "Tax depreciation", "amount": -30000}],
                       losses_brought_forward=20000, credits=[{"description": "Withheld by customers", "amount": 16000}],
                       paid=[{"date": "2026-06-10", "amount": 21000}, {"date": "2026-09-20", "amount": 30000}])
        self.assertEqual((out["taxable_income"], out["tax"], out["surcharge"], out["cess"], out["total_tax"]), (500000, 150000, 0, 6000, 156000))
        self.assertEqual((out["net_tax"], out["paid"], out["balance_for_the_year"]), (140000, 51000, 89000))
        self.assertEqual([(r["due"], r["cumulative_due"], r["paid_by_due"], r["shortfall"], r["status"]) for r in out["instalments"]],
                         [("2026-06-15", 21000, 21000, 0, "past"), ("2026-09-15", 63000, 21000, 42000, "past"),
                          ("2026-12-15", 105000, 51000, None, "next"), ("2027-03-15", 140000, 51000, None, "later")])
        self.assertEqual(out["pay_now"], {"due": "2026-12-15", "amount": 54000})
        self.assertTrue(any("interest" in n for n in out["notes"]))

    def test_a_later_payment_does_not_change_an_earlier_estimate(self):
        table = {"entity_types": {"firm": {"rate": 10}}, "advance_tax": {"min_liability": 0, "instalments": [
            {"due": "06-15", "cumulative_percent": 15}, {"due": "12-15", "cumulative_percent": 100}]}}
        data = {"table": table, "entity_type": "firm", "tax_year_start": "2026-04-01", "as_of": "2026-06-01", "projected_profit": 1000}
        _, before = cli(at, "estimate", data)
        self.assertEqual((before["net_tax"], before["pay_now"], before["balance_for_the_year"]), (100, {"due": "2026-06-15", "amount": 15}, 100))
        # The same June estimate, run again after a December payment was recorded in the books.
        _, after = cli(at, "estimate", {**data, "paid": [{"date": "2026-12-15", "amount": 100}, {"date": "2026-03-20", "amount": 40}]})
        for k in ("pay_now", "balance_for_the_year", "paid", "instalments"):
            self.assertEqual(after[k], before[k], k)
        self.assertEqual(after["paid_not_counted"], [{"date": "2026-03-20", "amount": 40}, {"date": "2026-12-15", "amount": 100}])
        self.assertTrue(any("not counted" in n for n in after["notes"]))
        # On the day itself and after, the payment counts.
        _, later = cli(at, "estimate", {**data, "as_of": "2026-12-15", "paid": [{"date": "2026-12-15", "amount": 100}]})
        self.assertEqual((later["paid"], later["balance_for_the_year"]), (100, 0))

    def test_profit_to_date_is_scaled_to_the_year(self):
        out = estimate(profit_to_date=400000, months_to_date=8)
        self.assertEqual(out["projected_profit"], 600000)
        self.assertIn("scaled to 12", out["notes"][0])

    def test_surcharge_with_marginal_relief(self):
        out = estimate(projected_profit=1010000)
        self.assertEqual((out["tax"], out["surcharge"], out["cess"], out["total_tax"]), (303000, 7000, 12400, 322400))
        out = estimate(projected_profit=2000000)
        self.assertEqual((out["tax"], out["surcharge"], out["total_tax"]), (600000, 60000, 686400))

    def test_small_liability_needs_no_advance_tax(self):
        out = estimate(projected_profit=30000)
        self.assertFalse(out["advance_tax_needed"])
        self.assertEqual([r["cumulative_due"] for r in out["instalments"]], [0, 0, 0, 0])
        self.assertEqual(out["pay_now"]["amount"], 0)

    def test_a_loss_gives_no_tax(self):
        out = estimate(projected_profit=-50000, losses_brought_forward=10000)
        self.assertEqual((out["taxable_income"], out["total_tax"], out["losses_used"]), (0, 0, 0))

    def test_rate_from_the_company_when_the_table_has_none(self):
        with self.assertRaises(at.BadInput):
            estimate(entity_type="company", projected_profit=100000)
        self.assertEqual(estimate(entity_type="company", rate=25, projected_profit=100000)["total_tax"], 26000)
        with self.assertRaises(at.BadInput):
            estimate(entity_type="trust", projected_profit=1)
        with self.assertRaises(at.BadInput):
            estimate()

    def test_shipped_pack_runs(self):
        pack = json.loads((ROOT / "engine" / "packs" / "in" / "in_entity_tax.json").read_text())
        for kind, row in pack["entity_types"].items():
            out = at.estimate({"table": pack, "entity_type": kind, "rate": None if row["rate"] else 25, "tax_year_start": "2026-04-01", "as_of": "2026-12-09", "projected_profit": 1000000})
            self.assertGreater(out["total_tax"], 0, kind)
            self.assertEqual(len(out["instalments"]), len(pack["advance_tax"]["instalments"]))


if __name__ == "__main__":
    unittest.main()
