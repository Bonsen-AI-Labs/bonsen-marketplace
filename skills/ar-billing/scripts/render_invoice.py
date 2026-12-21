#!/usr/bin/env python3
"""Render one invoice to a PDF, for a seller whose invoices are not made in an accounting app.

Python 3.9+ and reportlab (pinned: reportlab==4.2.5). JSON in, one PDF out. The script holds no
party, bank or tax detail: everything printed comes from the spec. It does no arithmetic either:
amounts are printed as given, so build the figures with invoicing.py first.

    render_invoice.py --in spec.json --out invoice.pdf

Spec:
  {
    "title": "TAX INVOICE",
    "number": "INV26042", "date": "2026-11-30", "due_date": "2026-12-30", "date_format": "%d/%m/%Y",
    "currency_symbol": "$", "amount_decimals": 2,
    "seller": {"name": "...", "lines": ["address line", "..."], "ids": [{"label": "Tax ID", "value": "..."}]},
    "buyer":  {"name": "...", "lines": ["..."], "ids": []},
    "lines": [{"description": "first line\nsecond line", "quantity": 10, "unit": "days", "rate": 120, "amount": 1200}],
    "totals": [{"label": "Sub total", "amount": 1200}, {"label": "Tax", "amount": 0}, {"label": "Total", "amount": 1200, "bold": true}],
    "notes": ["..."],
    "payment": {"title": "Payment details", "lines": ["Account name: ...", "..."]},
    "footer": "..."
  }
A unit rate is printed as quoted (0.0125, not 0.01), so quantity times rate gives the line amount.
The spec comes from `invoicing.py spec`, saved in the approved proposal: render from that, as it is.

Exit code 0 on success, 1 on wrong input. Tests: tests/test_invoicing.py.
"""

import argparse
import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

try:
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.pdfgen import canvas
except ImportError:  # pragma: no cover
    canvas = None

INK, MUTED, RULE, BAND = "#1a1a1a", "#666666", "#cfcfcf", "#f2f2f2"
LEFT, RIGHT, TOP, BOTTOM = 18, 18, 18, 20  # page margins in mm


def money(x, symbol, places=2):
    x = float(x)
    return f"{'-' if x < 0 else ''}{symbol}{abs(x):,.{places}f}"


def rate_text(x, symbol):
    """A unit rate as quoted: two decimals, or more when the rate has more (0.0125 stays 0.0125)."""
    d = Decimal(str(x))
    places = max(2, -d.normalize().as_tuple().exponent)
    return f"{'-' if d < 0 else ''}{symbol}{abs(d):,.{places}f}"


def show_date(s, fmt):
    return date.fromisoformat(s).strftime(fmt) if s else ""


def wrap(text, font, size, width):
    """Split text into lines that fit `width`, keeping the author's own line breaks."""
    out = []
    for para in str(text).split("\n"):
        line = ""
        for word in para.split(" "):
            trial = word if not line else f"{line} {word}"
            if stringWidth(trial, font, size) <= width or not line:
                line = trial
            else:
                out.append(line)
                line = word
        out.append(line)
    return out


class Page:
    def __init__(self, path, spec):
        self.c = canvas.Canvas(path, pagesize=A4)
        self.c.setTitle(f"{spec.get('title', 'Invoice')} {spec.get('number', '')}".strip())
        self.w, self.h = A4
        self.x0, self.x1 = LEFT * mm, self.w - RIGHT * mm
        self.y = self.h - TOP * mm
        self.pages = 1

    def need(self, height):
        if self.y - height < BOTTOM * mm:
            self.c.showPage()
            self.pages += 1
            self.y = self.h - TOP * mm
            return True
        return False

    def text(self, x, s, font="Helvetica", size=9, color=INK, right=False):
        self.c.setFont(font, size)
        self.c.setFillColor(HexColor(color))
        (self.c.drawRightString if right else self.c.drawString)(x, self.y, str(s))

    def rule(self, color=RULE):
        self.c.setStrokeColor(HexColor(color))
        self.c.setLineWidth(0.6)
        self.c.line(self.x0, self.y, self.x1, self.y)


def party(p, x, heading, block, width):
    y0 = p.y
    p.text(x, heading, "Helvetica-Bold", 8, MUTED)
    p.y -= 5 * mm
    p.text(x, block.get("name", ""), "Helvetica-Bold", 10)
    for line in list(block.get("lines") or []) + [f"{i['label']}: {i['value']}" for i in block.get("ids") or []]:
        for part in wrap(line, "Helvetica", 9, width):
            p.y -= 4.4 * mm
            p.text(x, part)
    end = p.y
    p.y = y0
    return end


def render(spec, path):
    if canvas is None:
        raise RuntimeError("reportlab is not installed: python3 -m pip install reportlab==4.2.5")
    for key in ("number", "date", "seller", "buyer", "lines", "totals"):
        if key not in spec:
            raise ValueError(f"spec needs {key!r}")
    sym, fmt = spec.get("currency_symbol", ""), spec.get("date_format", "%d %b %Y")
    places = int(spec.get("amount_decimals", 2))
    p = Page(path, spec)
    mid = (p.x0 + p.x1) / 2

    p.y -= 6 * mm
    p.text(p.x0, spec.get("title", "INVOICE"), "Helvetica-Bold", 18)
    for label, value in (("Invoice no.", spec["number"]), ("Date", show_date(spec["date"], fmt)), ("Due date", show_date(spec.get("due_date"), fmt))):
        if value:
            p.text(p.x1 - 32 * mm, label, size=9, color=MUTED, right=True)
            p.text(p.x1, value, "Helvetica-Bold", 9, right=True)
            p.y -= 4.8 * mm
    p.y -= 4 * mm
    p.rule()
    p.y -= 7 * mm
    end = min(party(p, p.x0, "FROM", spec["seller"], mid - p.x0 - 6 * mm), party(p, mid, "BILL TO", spec["buyer"], p.x1 - mid))
    p.y = end - 9 * mm

    cols = {"qty": p.x1 - 62 * mm, "rate": p.x1 - 32 * mm, "amount": p.x1}
    desc_w = cols["qty"] - 22 * mm - p.x0

    def header():
        p.c.setFillColor(HexColor(BAND))
        p.c.rect(p.x0, p.y - 2.2 * mm, p.x1 - p.x0, 7 * mm, stroke=0, fill=1)
        p.text(p.x0 + 2 * mm, "Description", "Helvetica-Bold", 8.5)
        p.text(cols["qty"], "Qty", "Helvetica-Bold", 8.5, right=True)
        p.text(cols["rate"], "Rate", "Helvetica-Bold", 8.5, right=True)
        p.text(cols["amount"] - 2 * mm, "Amount", "Helvetica-Bold", 8.5, right=True)
        p.y -= 8 * mm

    header()
    for line in spec["lines"]:
        parts = wrap(line.get("description", ""), "Helvetica", 9, desc_w)
        if p.need(len(parts) * 4.4 * mm + 6 * mm):
            header()
        qty = line.get("quantity", "")
        unit = f" {line['unit']}" if line.get("unit") else ""
        p.text(cols["qty"], f"{qty:g}{unit}" if isinstance(qty, (int, float)) else f"{qty}{unit}", right=True)
        p.text(cols["rate"], rate_text(line["rate"], sym) if line.get("rate") is not None else "", right=True)
        p.text(cols["amount"] - 2 * mm, money(line["amount"], sym, places), right=True)
        for i, part in enumerate(parts):
            p.text(p.x0 + 2 * mm, part, "Helvetica-Bold" if i == 0 and len(parts) > 1 else "Helvetica")
            p.y -= 4.4 * mm
        p.y -= 1.6 * mm
        p.rule()
        p.y -= 5.5 * mm

    p.need(len(spec["totals"]) * 6 * mm + 6 * mm)
    for t in spec["totals"]:
        font = "Helvetica-Bold" if t.get("bold") else "Helvetica"
        p.text(cols["rate"], t["label"], font, 10 if t.get("bold") else 9, right=True)
        p.text(cols["amount"] - 2 * mm, money(t["amount"], sym, places), font, 10 if t.get("bold") else 9, right=True)
        p.y -= 6 * mm

    def block(title, lines):
        rows = [part for line in lines for part in wrap(line, "Helvetica", 8.5, p.x1 - p.x0)]
        p.need(len(rows) * 4.2 * mm + 12 * mm)
        p.y -= 5 * mm
        p.text(p.x0, title, "Helvetica-Bold", 8, MUTED)
        for part in rows:
            p.y -= 4.2 * mm
            p.text(p.x0, part, size=8.5)
        p.y -= 2 * mm

    if spec.get("notes"):
        block("NOTES", spec["notes"])
    if spec.get("payment"):
        block((spec["payment"].get("title") or "Payment details").upper(), spec["payment"].get("lines") or [])
    if spec.get("footer"):
        p.c.setFont("Helvetica", 7.5)
        p.c.setFillColor(HexColor(MUTED))
        p.c.drawCentredString(p.w / 2, 10 * mm, spec["footer"])
    p.c.save()
    return {"ok": True, "path": path, "pages": p.pages, "number": spec["number"]}


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("--in", dest="src", required=True)
    a.add_argument("--out", required=True)
    args = a.parse_args(argv)
    try:
        spec = json.load(sys.stdin) if args.src == "-" else json.loads(Path(args.src).read_text(encoding="utf-8"))
        out = render(spec, args.out)
    except (KeyError, ValueError, RuntimeError, OSError) as e:
        print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"}))
        return 1
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
