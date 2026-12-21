"""Tests for engine/payroll/payroll.py. Every name, rate and number here is made up."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine" / "payroll"))
import payroll  # noqa: E402

# A made-up tax table: 50,000 off, then 0% to 300,000, 10% to 600,000, 20% above, plus 4%.
TABLE = {"year_start_month": 4, "standard_deduction": 50000, "cess_percent": 4,
         "slabs": [{"up_to": 300000, "rate": 0}, {"up_to": 600000, "rate": 10}, {"up_to": None, "rate": 20}]}
COMPONENTS = [{"name": "Basic", "percent_of_gross": 50}, {"name": "HRA", "percent_of": "Basic", "percent": 40}, {"name": "Allowance", "remainder": True}]


def base(method="level_with_leave_saving", **policy):
    return {"month": "2026-10", "tax_table": TABLE,
            "policy": {"leave": {"day_rate": {"basis": "fixed", "days": 30}}, "tax": {"method": method}, **policy},
            "employees": [{"id": "E01", "name": "Asha Rao", "monthly_gross": 100000, "components": COMPONENTS}],
            "inputs": {"E01": {"unpaid_leave_days": 3}}}


class YearlyTax(unittest.TestCase):
    def test_slabs_and_cess(self):
        self.assertEqual(payroll.yearly_tax(Decimal(1200000), TABLE), Decimal("145600"))

    def test_rebate_and_marginal_relief(self):
        table = {**TABLE, "cess_percent": 0, "rebate": {"income_up_to": 700000, "marginal_relief": True}}
        self.assertEqual(payroll.yearly_tax(Decimal(750000), table), 0)             # taxable 700,000: no tax
        self.assertEqual(payroll.yearly_tax(Decimal(760000), table), 10000)         # taxable 710,000: tax is capped at the 10,000 above
        self.assertEqual(payroll.yearly_tax(Decimal(1250000), table), 150000)       # far above: the slabs apply

    def test_surcharge_marginal_relief(self):
        table = {"slabs": [{"up_to": None, "rate": 10}], "surcharge": [{"above": 1000000, "rate": 10}]}
        self.assertEqual(payroll.yearly_tax(Decimal(1000000), table), 100000)
        self.assertEqual(payroll.yearly_tax(Decimal(1005000), table), 105000)       # 100,500 + 10% would be 110,550: capped
        self.assertEqual(payroll.yearly_tax(Decimal(2000000), table), 220000)


class Run(unittest.TestCase):
    def test_level_method_takes_the_leave_saving_in_the_same_month(self):
        out = payroll.run(base())
        r = out["rows"][0]
        self.assertEqual(r["leave_cut"], 10000)
        self.assertEqual(r["earned"], 90000)
        self.assertEqual(r["tax_working"]["standard_monthly_tax"], 12133)
        self.assertEqual(r["tax_working"]["tax_saving"], 2080)
        self.assertEqual(r["tax"], 10053)
        self.assertEqual(r["net_pay"], 79947)
        self.assertEqual(r["components"], {"Basic": 50000, "HRA": 20000, "Allowance": 30000})
        self.assertEqual(r["payment_reference"], "SALARY 2026-10 E01")
        data = base(payment_reference="PAY/{MON}{YY}/{emp_id}")
        self.assertEqual(payroll.run(data)["rows"][0]["payment_reference"], "PAY/OCT26/E01")
        self.assertEqual(out["ytd"]["E01"], {"leave_cut": 10000, "tax": 10053, "earned": 90000, "months": 1})

    def test_remaining_months_method(self):
        data = base("remaining_months")
        data["ytd"] = {"E01": {"earned": 600000, "tax": 72798, "leave_cut": 0, "months": 6}}
        r = payroll.run(data)["rows"][0]
        self.assertEqual(r["tax_working"]["projected_income"], 1190000)
        self.assertEqual(r["tax_working"]["months_left"], 6)
        self.assertEqual(r["tax"], 11787)

    def test_statutory_and_professional_tax(self):
        data = base(statutory=[{"name": "PF", "base": "Basic", "employee_rate": 12, "employer_rate": 13, "base_ceiling": 15000},
                               {"name": "ESI", "base": "gross", "employee_rate": 0.75, "employer_rate": 3.25, "only_if_gross_at_most": 21000, "round": "rupee_up"}],
                    professional_tax={"min_earned": 25000, "amount": 200, "month_amounts": {"2": 300}})
        out = payroll.run(data)
        r = out["rows"][0]
        self.assertEqual(r["statutory"], [{"name": "PF", "base": 15000, "employee": 1800, "employer": 1950}])   # ESI: gross is above its limit
        self.assertEqual(r["professional_tax"], 200)
        self.assertEqual(r["net_pay"], 90000 - 10053 - 200 - 1800)
        data["month"] = "2027-02"
        self.assertEqual(payroll.run(data)["rows"][0]["professional_tax"], 300)

    def test_low_pay_gets_state_insurance_rounded_up(self):
        data = base(statutory=[{"name": "ESI", "base": "gross", "employee_rate": 0.75, "employer_rate": 3.25, "only_if_gross_at_most": 21000, "round": "rupee_up"}])
        data["employees"] = [{"id": "E02", "name": "Ben Lim", "monthly_gross": 20010}]
        data["inputs"] = {"E02": {"unpaid_leave_days": 0}}
        r = payroll.run(data)["rows"][0]
        self.assertEqual(r["statutory"], [{"name": "ESI", "base": 20010, "employee": 151, "employer": 651}])     # 150.075 and 650.325, both up
        self.assertEqual(r["tax"], 0)

    def test_journal_balances_and_uses_the_company_accounts(self):
        data = base(statutory=[{"name": "PF", "base": "Basic", "employee_rate": 12, "employer_rate": 13}],
                    accounts={"salary_expense": "Staff Cost", "statutory_payable": {"PF": "PF Dues"}})
        data["inputs"]["E01"].update(reimbursement=1500.5, advance=2000)
        j = payroll.run(data)["journal"]
        self.assertEqual(sum(Decimal(str(x["debit"])) for x in j["lines"]), sum(Decimal(str(x["credit"])) for x in j["lines"]))
        accounts = {x["account"] for x in j["lines"]}
        self.assertLessEqual({"Staff Cost", "PF Dues", "Salaries Payable", "Employee Advances", "Employee Reimbursements", "Rounding Off"}, accounts)
        self.assertEqual(j["date"], "2026-10-31")

    def test_a_posted_claim_is_settled_and_not_expensed_again(self):
        # The claim was posted earlier: Dr Travel Expense 100, Cr Claims Payable - E01 100.
        claim_journal = [{"account": "Travel Expense", "debit": 100, "credit": 0}, {"account": "Claims Payable - E01", "debit": 0, "credit": 100}]
        plain = payroll.run(base())
        data = base(accounts={"claim_payable": "Claims Payable - {emp_id}"})
        data["inputs"]["E01"]["claims"] = [{"id": "C00001", "amount": 100}]
        out = payroll.run(data)
        row = out["rows"][0]
        self.assertEqual((row["claims_settled"], row["reimbursement"], out["totals"]["claims_settled"]), (100, 0, 100))
        self.assertEqual(row["net_pay"], plain["rows"][0]["net_pay"] + 100)                 # the payout carries the claim
        self.assertEqual(out["payments"][0]["amount"], row["net_pay"])
        net = {}
        for line in claim_journal + out["journal"]["lines"]:
            net[line["account"]] = net.get(line["account"], 0) + Decimal(str(line["debit"])) - Decimal(str(line["credit"]))
        self.assertEqual(net["Claims Payable - E01"], 0)                                    # what was owed is cleared
        self.assertEqual(net["Travel Expense"], 100)                                        # one expense, from the claim
        self.assertNotIn("Employee Reimbursements", net)                                    # and no second one
        self.assertEqual(net["Salaries and Wages"], Decimal(str(plain["journal"]["lines"][0]["debit"])))
        self.assertEqual(-net["Salaries Payable"], row["net_pay"])
        self.assertEqual(sum(net.values()), 0)
        # The account a claim was posted to wins over the default.
        data["inputs"]["E01"]["claims"] = [{"id": "C00001", "amount": 60, "payable_account": "Card Claims - {name}"}, {"id": "C00002", "amount": 40}]
        accounts = {x["account"]: x["debit"] for x in payroll.run(data)["journal"]["lines"]}
        self.assertEqual((accounts["Card Claims - Asha Rao"], accounts["Claims Payable - E01"]), (60, 40))

    def test_a_claim_is_paid_once(self):
        data = base()
        data["employees"].append({"id": "E02", "name": "Ben Roy", "monthly_gross": 20000, "components": COMPONENTS})
        data["inputs"]["E01"]["claims"] = [{"id": "C00001", "amount": 100}]
        data["inputs"]["E02"] = {"unpaid_leave_days": 0, "claims": [{"id": "C00001", "amount": 100}]}
        with self.assertRaises(payroll.BadInput):
            payroll.run(data)
        data["inputs"]["E02"]["claims"] = [{"id": "", "amount": 100}]
        with self.assertRaises(payroll.BadInput):
            payroll.run(data)

    def test_one_account_per_employee(self):
        data = base(accounts={"salary_expense": "Salary Expense - {name}", "salary_payable": "Salary Payable - {emp_id}"})
        accounts = {x["account"] for x in payroll.run(data)["journal"]["lines"]}
        self.assertLessEqual({"Salary Expense - Asha Rao", "Salary Payable - E01"}, accounts)

    def test_history_adds_up_only_this_tax_year_before_the_month(self):
        data = base("remaining_months")
        month = {"E01": {"leave_cut": 0, "tax": 12133, "earned": 100000}}
        data["history"] = {"2026-03": month, "2026-04": month, "2026-05": month, "2026-06": month, "2026-07": month, "2026-08": month, "2026-09": month, "2026-10": month, "2026-11": month}
        out = payroll.run(data)
        self.assertEqual(out["ytd"]["E01"]["months"], 7)                              # April to September, then this month
        self.assertEqual(out["rows"][0]["tax_working"]["tax_withheld_before"], 72798)
        self.assertEqual(out["rows"][0]["tax"], 11787)
        self.assertEqual(out["month_entry"], {"E01": {"leave_cut": 10000, "tax": 11787, "earned": 90000}})
        data["ytd"] = {"E01": {"tax": 1}}
        with self.assertRaises(payroll.BadInput):
            payroll.run(data)

    def test_day_rate_bases(self):
        data = base()
        data["policy"]["leave"]["day_rate"] = {"basis": "calendar"}
        self.assertEqual(payroll.run(data)["rows"][0]["leave_cut"], 9677.42)        # 100,000 / 31 x 3
        data["policy"]["leave"]["day_rate"] = {"basis": "working"}
        data["inputs"]["E01"]["working_days"] = 20
        self.assertEqual(payroll.run(data)["rows"][0]["leave_cut"], 15000)

    def test_joiner_is_taxed_on_the_months_in_service(self):
        data = base()
        data["employees"][0]["joined"] = "2026-10-15"
        data["inputs"] = {"E01": {"unpaid_leave_days": 0}}
        r = payroll.run(data)["rows"][0]
        self.assertEqual(r["tax_working"]["projected_income"], 600000)              # October to March
        self.assertEqual(r["tax"], 4333)                                            # (550,000 - 300,000) x 10% x 1.04 / 6

    def test_missing_leave_input_is_a_warning(self):
        data = base()
        data["inputs"] = {}
        out = payroll.run(data)
        self.assertTrue(out["rows"][0]["leave_assumed"])
        self.assertIn("E01", out["warnings"][0])

    def test_bad_input(self):
        data = base()
        data["inputs"]["E99"] = {}
        with self.assertRaises(payroll.BadInput):
            payroll.run(data)
        data = base()
        data["employees"][0]["components"] = [{"name": "Basic", "amount": 90000}]
        with self.assertRaises(payroll.BadInput):
            payroll.run(data)
        data = base()
        data["inputs"]["E01"]["unpaid_leave_days"] = 40
        with self.assertRaises(payroll.BadInput):
            payroll.run(data)

    def test_cli_prints_json_and_fails_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            good, bad = Path(tmp) / "in.json", Path(tmp) / "bad.json"
            good.write_text(json.dumps(base()))
            bad.write_text(json.dumps({"month": "2026-10"}))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(payroll.main(["run", "--in", str(good), "--out", str(Path(tmp) / "out.json")]), 0)
            self.assertEqual(json.loads(out.getvalue()), json.loads((Path(tmp) / "out.json").read_text()))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(payroll.main(["run", "--in", str(bad)]), 1)
            self.assertFalse(json.loads(out.getvalue())["ok"])


class Pack(unittest.TestCase):
    """The country pack must stay in the shape the script reads."""

    def test_every_regime_runs(self):
        pack = json.loads((ROOT / "engine" / "packs" / "in" / "in_income_tax.json").read_text())
        self.assertTrue(pack["as_of"] and pack["sources"])
        for name, table in pack["regimes"].items():
            data = base()
            data["tax_table"] = table
            out = payroll.run(data)
            self.assertGreaterEqual(out["rows"][0]["tax"], 0, name)
            self.assertEqual(payroll.yearly_tax(Decimal(table["rebate"]["income_up_to"]) + Decimal(table["standard_deduction"]), table), 0, name)


class Record(unittest.TestCase):
    """What follows a posted journal is saved from the saved result, and can be saved again."""

    def call(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = payroll.main([str(a) for a in argv])
        return code, json.loads(out.getvalue())

    def test_history_and_payout_can_be_saved_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            src, result, posted = tmp / "in.json", tmp / "result.json", tmp / "posted.json"
            src.write_text(json.dumps(base()))
            self.assertEqual(self.call("run", "--in", src, "--out", result)[0], 0)
            self.assertEqual(self.call("record", "--in", result, "--csv", tmp / "x.csv")[0], 1)   # a result is not the approved posting
            posted.write_text(json.dumps(json.loads(result.read_text())["posting"]))
            history, payout = tmp / "payroll" / "history.json", tmp / "2026-10" / "payroll" / "payout.csv"
            code, out = self.call("record", "--in", posted, "--history", history)
            self.assertEqual((code, out["history"]), (0, "added"))
            code, out = self.call("record", "--in", posted, "--history", history, "--csv", payout)
            self.assertEqual((code, out["history"], out["payments"], out["total"]), (0, "unchanged", 1, 79947))
            self.assertEqual(json.loads(history.read_text()), {"2026-10": {"E01": {"leave_cut": 10000, "tax": 10053, "earned": 90000}}})
            self.assertEqual(payout.read_text().splitlines(), ["Employee id,Name,Amount,Reference", "E01,Asha Rao,79947.00,SALARY 2026-10 E01"])
            # Another result for the same month never replaces the saved one in silence.
            other = base()
            other["inputs"]["E01"]["unpaid_leave_days"] = 0
            src.write_text(json.dumps(other))
            self.call("run", "--in", src, "--out", result)
            posted.write_text(json.dumps(json.loads(result.read_text())["posting"]))
            code, out = self.call("record", "--in", posted, "--history", history)
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(history.read_text())["2026-10"]["E01"]["leave_cut"], 10000)
            self.assertEqual(self.call("record", "--in", posted, "--history", history, "--replace")[1]["history"], "replaced")
            self.assertEqual(self.call("record", "--in", result)[0], 1)
            self.assertEqual(self.call("run", "--in", src, "--csv", payout)[0], 1)


if __name__ == "__main__":
    unittest.main()
