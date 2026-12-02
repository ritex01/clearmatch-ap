import io
import random
from pathlib import Path
from typing import List, Tuple

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

ROOT_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT_DIR / "sample_invoices"


def _draw_modern_header(
    c: canvas.Canvas,
    vendor_name: str,
    vendor_addr: str,
    tax_id: str,
    accent: colors.Color,
    doc_label: str = "TAX INVOICE",
) -> None:
    w, h = LETTER
    c.setFillColor(accent)
    c.rect(0, h - 18, w, 18, fill=1, stroke=0)

    c.setFillColor(colors.HexColor("#111113"))
    c.setFont("Helvetica-Bold", 18)
    c.drawString(48, h - 56, vendor_name)

    c.setFillColor(colors.HexColor("#52525B"))
    c.setFont("Helvetica", 9)
    c.drawString(48, h - 72, vendor_addr)
    c.drawString(48, h - 85, f"Tax ID: {tax_id}")

    c.setFillColor(colors.HexColor("#111113"))
    c.setFont("Helvetica-Bold", 16)
    c.drawRightString(w - 48, h - 56, doc_label)


def _draw_meta_box(
    c: canvas.Canvas,
    meta_rows: List[Tuple[str, str]],
    bill_to: List[str],
    y_top: float,
) -> float:
    w, _ = LETTER
    c.setFillColor(colors.HexColor("#F4F4F5"))
    c.roundRect(48, y_top - 78, 250, 78, 4, fill=1, stroke=0)
    c.roundRect(w - 270, y_top - 78, 222, 78, 4, fill=1, stroke=0)

    c.setFillColor(colors.HexColor("#71717A"))
    c.setFont("Helvetica-Bold", 8)
    c.drawString(60, y_top - 16, "BILL TO")
    c.setFillColor(colors.HexColor("#18181B"))
    c.setFont("Helvetica", 9.5)
    for idx, line in enumerate(bill_to):
        c.drawString(60, y_top - 32 - idx * 14, line)

    for idx, (k, v) in enumerate(meta_rows):
        y = y_top - 18 - idx * 15
        c.setFillColor(colors.HexColor("#71717A"))
        c.setFont("Helvetica-Bold", 8.5)
        c.drawString(w - 258, y, k)
        c.setFillColor(colors.HexColor("#111113"))
        c.setFont("Helvetica-Bold", 9)
        c.drawRightString(w - 58, y, v)

    return y_top - 102


def _draw_line_table(
    c: canvas.Canvas,
    items: List[Tuple[str, str, str, str]],
    y_start: float,
) -> float:
    w, _ = LETTER
    c.setFillColor(colors.HexColor("#18181B"))
    c.rect(48, y_start - 22, w - 96, 22, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(58, y_start - 14, "DESCRIPTION")
    c.drawRightString(360, y_start - 14, "QTY")
    c.drawRightString(455, y_start - 14, "UNIT PRICE")
    c.drawRightString(w - 58, y_start - 14, "LINE TOTAL")

    y = y_start - 40
    for desc, qty, unit, total in items:
        c.setFillColor(colors.HexColor("#18181B"))
        c.setFont("Helvetica", 9.5)
        c.drawString(58, y, desc[:62])
        c.drawRightString(360, y, qty)
        c.drawRightString(455, y, unit)
        c.setFont("Helvetica-Bold", 9.5)
        c.drawRightString(w - 58, y, total)
        c.setStrokeColor(colors.HexColor("#E4E4E7"))
        c.line(48, y - 8, w - 48, y - 8)
        y -= 24

    return y - 10


def _draw_totals(
    c: canvas.Canvas,
    rows: List[Tuple[str, str, bool]],
    y_start: float,
) -> None:
    w, _ = LETTER
    y = y_start
    for label, val, is_grand in rows:
        if is_grand:
            c.setFillColor(colors.HexColor("#18181B"))
            c.rect(w - 270, y - 8, 222, 26, fill=1, stroke=0)
            c.setFillColor(colors.HexColor("#D4AF37"))
            c.setFont("Helvetica-Bold", 10)
            c.drawString(w - 258, y + 1, label)
            c.setFillColor(colors.white)
            c.drawRightString(w - 58, y + 1, val)
            y -= 32
        else:
            c.setFillColor(colors.HexColor("#52525B"))
            c.setFont("Helvetica", 9.5)
            c.drawString(w - 258, y, label)
            c.setFillColor(colors.HexColor("#18181B"))
            c.setFont("Helvetica-Bold", 9.5)
            c.drawRightString(w - 58, y, val)
            y -= 18


def gen_01_happy_path() -> None:
    path = OUT_DIR / "01_happy_path_apex_cloud.pdf"
    c = canvas.Canvas(str(path), pagesize=LETTER)
    w, h = LETTER
    _draw_modern_header(
        c,
        "Apex Cloud Services Inc.",
        "440 Market Street, Suite 1900, San Francisco, CA 94105",
        "TAX-US-8841201",
        colors.HexColor("#18181B"),
    )
    y = _draw_meta_box(
        c,
        [
            ("INVOICE #:", "INV-AC-2026-0101"),
            ("INVOICE DATE:", "2026-11-18"),
            ("DUE DATE:", "2026-12-18"),
            ("PO NUMBER:", "PO-2026-101"),
        ],
        ["ClearMatch Enterprise Holdings", "Accounts Payable Dept.", "100 Congress Ave, Austin, TX 78701"],
        h - 110,
    )
    y = _draw_line_table(
        c,
        [
            ("Dedicated GPU Compute Nodes (4x H100 Cluster)", "4", "$700.00", "$2,800.00"),
            ("Enterprise Managed Kubernetes Control Plane", "1", "$1,400.00", "$1,400.00"),
            ("High-Throughput Egress & Snapshot Backup", "1", "$600.00", "$600.00"),
        ],
        y,
    )
    _draw_totals(
        c,
        [
            ("Subtotal", "$4,800.00", False),
            ("Tax (0% Cloud SaaS Exempt)", "$0.00", False),
            ("Shipping / Other", "$0.00", False),
            ("TOTAL DUE (USD)", "$4,800.00", True),
        ],
        y - 10,
    )
    c.setFillColor(colors.HexColor("#71717A"))
    c.setFont("Helvetica", 8)
    c.drawString(48, 60, "Remittance: ACH Routing 121000358 · Acct 884019221 · Net 30 Terms")
    c.save()


def gen_02_tolerance_pass() -> None:
    path = OUT_DIR / "02_tolerance_pass_freight.pdf"
    c = canvas.Canvas(str(path), pagesize=LETTER)
    w, h = LETTER
    _draw_modern_header(
        c,
        "Meridian Freight & Logistics",
        "2180 Harbor Blvd, Newark, NJ 07114",
        "TAX-US-4419082",
        colors.HexColor("#27272A"),
        "FREIGHT INVOICE",
    )
    y = _draw_meta_box(
        c,
        [
            ("INVOICE #:", "MFL-88241"),
            ("INVOICE DATE:", "2026-11-19"),
            ("DUE DATE:", "2026-12-19"),
            ("PO NUMBER:", "PO-2026-102"),
        ],
        ["ClearMatch Enterprise Holdings", "Logistics & Receiving", "100 Congress Ave, Austin, TX 78701"],
        h - 110,
    )
    y = _draw_line_table(
        c,
        [
            ("Dedicated LTL Freight Corridor - Route B", "1", "$4,200.00", "$4,200.00"),
            ("Climate-Controlled Pallet Handling", "1", "$800.00", "$800.00"),
        ],
        y,
    )
    _draw_totals(
        c,
        [
            ("Base Freight Subtotal", "$5,000.00", False),
            ("Fuel & Port Surcharge (+1.4%)", "$70.00", False),
            ("Tax", "$0.00", False),
            ("TOTAL DUE (USD)", "$5,070.00", True),
        ],
        y - 10,
    )
    c.setFillColor(colors.HexColor("#71717A"))
    c.setFont("Helvetica", 8)
    c.drawString(48, 60, "Note: Carrier fuel adjustment surcharge (+1.40%) applied per Tariff Schedule B.")
    c.save()


def gen_03_overcharge_breach() -> None:
    path = OUT_DIR / "03_overcharge_variance_breach.pdf"
    c = canvas.Canvas(str(path), pagesize=LETTER)
    w, h = LETTER
    # Slightly messy asymmetric layout with bundled line + separated tax
    c.setFillColor(colors.HexColor("#111113"))
    c.rect(36, h - 92, w - 72, 62, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#D4AF37"))
    c.setFont("Helvetica-Bold", 15)
    c.drawString(50, h - 55, "VANGUARD PRECISION HARDWARE")
    c.setFillColor(colors.white)
    c.setFont("Helvetica", 8.5)
    c.drawString(50, h - 72, "990 Silicon Way, San Jose, CA 95131 · Tax ID: TAX-US-7731904")
    c.setFont("Helvetica-Bold", 12)
    c.drawRightString(w - 50, h - 60, "COMMERCIAL INVOICE # VPH-2026-904")

    c.setFillColor(colors.HexColor("#18181B"))
    c.setFont("Helvetica", 9.5)
    c.drawString(48, h - 120, "Bill To: ClearMatch Enterprise Holdings (Austin HQ)")
    c.drawString(48, h - 135, "Reference PO: PO-2026-103")
    c.drawRightString(w - 48, h - 120, "Issue Date: 2026-11-20")
    c.drawRightString(w - 48, h - 135, "Payment Terms: Net 45 (Due 2027-01-04)")

    y = _draw_line_table(
        c,
        [
            ("BUNDLED PKG: 48-Port 25GbE Rack Switch + QSFP28 Optics + Config", "1", "$8,256.88", "$8,256.88"),
        ],
        h - 165,
    )
    c.setFillColor(colors.HexColor("#52525B"))
    c.setFont("Helvetica-Oblique", 8.5)
    c.drawString(58, y + 6, "* Bundled hardware & expedited rack-staging package; tax itemized separately below.")

    _draw_totals(
        c,
        [
            ("Bundled Subtotal", "$8,256.88", False),
            ("California Sales Tax (9.0% Separated)", "$743.12", False),
            ("Shipping", "$0.00", False),
            ("INVOICE TOTAL (USD)", "$9,000.00", True),
        ],
        y - 24,
    )
    c.save()


def gen_04_split_po_milestone1() -> None:
    path = OUT_DIR / "04_split_po_milestone1.pdf"
    c = canvas.Canvas(str(path), pagesize=LETTER)
    w, h = LETTER
    _draw_modern_header(
        c,
        "Stratos Enterprise Consulting",
        "1200 Avenue of the Americas, New York, NY 10036",
        "TAX-US-5520193",
        colors.HexColor("#18181B"),
        "MILESTONE INVOICE 1/2",
    )
    y = _draw_meta_box(
        c,
        [
            ("INVOICE #:", "SEC-MS1-401"),
            ("INVOICE DATE:", "2026-11-12"),
            ("DUE DATE:", "2026-12-12"),
            ("PO NUMBER:", "PO-2026-104"),
        ],
        ["ClearMatch Enterprise Holdings", "Finance Transformation Office", "100 Congress Ave, Austin, TX 78701"],
        h - 110,
    )
    y = _draw_line_table(
        c,
        [
            ("Milestone 1: ERP Discovery & Six Sigma Value Stream Map (60%)", "1", "$6,000.00", "$6,000.00"),
        ],
        y,
    )
    _draw_totals(
        c,
        [
            ("Subtotal", "$6,000.00", False),
            ("Tax (Professional Services Exempt)", "$0.00", False),
            ("MILESTONE 1 TOTAL (USD)", "$6,000.00", True),
        ],
        y - 10,
    )
    c.setFillColor(colors.HexColor("#52525B"))
    c.setFont("Helvetica", 8.5)
    c.drawString(48, 65, "Partial Billing Notice: Milestone 1 of 2 against Master PO-2026-104 ($10,000.00 total authorization).")
    c.save()


def gen_05_split_po_milestone2_overcap() -> None:
    path = OUT_DIR / "05_split_po_milestone2_overcap.pdf"
    c = canvas.Canvas(str(path), pagesize=LETTER)
    w, h = LETTER
    _draw_modern_header(
        c,
        "Stratos Enterprise Consulting",
        "1200 Avenue of the Americas, New York, NY 10036",
        "TAX-US-5520193",
        colors.HexColor("#3F3F46"),
        "MILESTONE INVOICE 2/2",
    )
    y = _draw_meta_box(
        c,
        [
            ("INVOICE #:", "SEC-MS2-409"),
            ("INVOICE DATE:", "2026-11-25"),
            ("DUE DATE:", "2026-12-25"),
            ("PO NUMBER:", "PO-2026-104"),
        ],
        ["ClearMatch Enterprise Holdings", "Finance Transformation Office", "100 Congress Ave, Austin, TX 78701"],
        h - 110,
    )
    y = _draw_line_table(
        c,
        [
            ("Milestone 2: ERP Integration & UAT Sign-off", "1", "$4,000.00", "$4,000.00"),
            ("Unapproved Out-of-Scope Workshop Hours (10 hrs @ $120)", "10", "$120.00", "$1,200.00"),
        ],
        y,
    )
    _draw_totals(
        c,
        [
            ("Subtotal", "$5,200.00", False),
            ("Tax", "$0.00", False),
            ("MILESTONE 2 TOTAL (USD)", "$5,200.00", True),
        ],
        y - 10,
    )
    c.setFillColor(colors.HexColor("#52525B"))
    c.setFont("Helvetica", 8.5)
    c.drawString(48, 65, "Final Milestone Invoice against PO-2026-104 including supplementary workshop hours.")
    c.save()


def gen_06_duplicate_apex_cloud() -> None:
    # Different layout, banner, footer, and PDF structure -> different SHA-256 hash, same business invoice #!
    path = OUT_DIR / "06_duplicate_apex_cloud.pdf"
    c = canvas.Canvas(str(path), pagesize=LETTER)
    w, h = LETTER
    c.setFillColor(colors.HexColor("#27272A"))
    c.rect(0, h - 75, w, 75, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#D4AF37"))
    c.setFont("Helvetica-Bold", 17)
    c.drawString(48, h - 42, "APEX CLOUD SERVICES INC. — REVISED REMITTANCE COPY")
    c.setFillColor(colors.HexColor("#E4E4E7"))
    c.setFont("Helvetica", 8.5)
    c.drawString(48, h - 60, "440 Market Street, Suite 1900, San Francisco, CA · TAX-US-8841201 · Second Submission Notice")

    c.setFillColor(colors.HexColor("#18181B"))
    c.setFont("Helvetica-Bold", 10)
    c.drawString(48, h - 108, "Invoice Number: INV-AC-2026-0101")
    c.drawString(48, h - 124, "Invoice Date: 2026-11-18")
    c.drawString(48, h - 140, "Purchase Order: PO-2026-101")
    c.drawRightString(w - 48, h - 108, "Bill To: ClearMatch Enterprise Holdings")
    c.drawRightString(w - 48, h - 124, "Terms: Net 30 (Due 2026-12-18)")

    y = _draw_line_table(
        c,
        [
            ("GPU Compute Nodes (4x H100 Cluster) + K8s Control Plane + Egress", "1", "$4,800.00", "$4,800.00"),
        ],
        h - 170,
    )
    _draw_totals(
        c,
        [
            ("Subtotal", "$4,800.00", False),
            ("Tax", "$0.00", False),
            ("AMOUNT DUE (USD)", "$4,800.00", True),
        ],
        y - 10,
    )
    c.setFillColor(colors.HexColor("#71717A"))
    c.setFont("Helvetica", 8)
    c.drawString(48, 52, "DUPLICATE SUBMISSION TEST: Rendered with alternate layout & metadata so SHA-256 differs from file 01.")
    c.save()


def gen_07_scanned_messy_missing_po() -> None:
    # Genuine rasterized scanned image PDF with 0 extractable text characters, 1.5 deg tilt, noise, missing PO & Date
    path = OUT_DIR / "07_scanned_messy_missing_po.pdf"
    width, height = 1275, 1650  # 150 DPI US Letter
    img = Image.new("RGB", (width, height), (242, 240, 235))
    draw = ImageDraw.Draw(img)

    try:
        font_lg = ImageFont.truetype("arialbd.ttf", 34)
        font_md = ImageFont.truetype("arial.ttf", 22)
        font_sm = ImageFont.truetype("arial.ttf", 18)
        font_bd = ImageFont.truetype("arialbd.ttf", 22)
    except Exception:
        try:
            font_lg = ImageFont.truetype("DejaVuSans-Bold.ttf", 34)
            font_md = ImageFont.truetype("DejaVuSans.ttf", 22)
            font_sm = ImageFont.truetype("DejaVuSans.ttf", 18)
            font_bd = ImageFont.truetype("DejaVuSans-Bold.ttf", 22)
        except Exception:
            font_lg = ImageFont.load_default(size=34)
            font_md = ImageFont.load_default(size=22)
            font_sm = ImageFont.load_default(size=18)
            font_bd = ImageFont.load_default(size=22)

    # Header block
    draw.rectangle([70, 70, width - 70, 175], fill=(28, 28, 30))
    draw.text((100, 95), "SUMMIT OFFICE & FACILITIES SUPPLY", fill=(245, 245, 245), font=font_lg)
    draw.text((100, 140), "780 Oakridge Industrial Pkwy, Dallas, TX 75201  |  Tax ID: TAX-US-3391045", fill=(200, 200, 200), font=font_sm)

    draw.text((100, 220), "INVOICE NO: SOF-7712", fill=(20, 20, 20), font=font_bd)
    draw.text((100, 255), "INVOICE DATE:   [ ____________ ]", fill=(60, 60, 60), font=font_md)
    draw.text((100, 290), "P.O. NUMBER:    [ NOT PROVIDED ]", fill=(60, 60, 60), font=font_md)

    draw.text((740, 220), "BILL TO:", fill=(20, 20, 20), font=font_bd)
    draw.text((740, 252), "ClearMatch Enterprise Holdings", fill=(30, 30, 30), font=font_md)
    draw.text((740, 282), "100 Congress Ave, Austin, TX", fill=(30, 30, 30), font=font_sm)

    # Table header
    draw.rectangle([70, 370, width - 70, 420], fill=(45, 45, 48))
    draw.text((95, 383), "ITEM DESCRIPTION", fill=(250, 250, 250), font=font_bd)
    draw.text((820, 383), "QTY", fill=(250, 250, 250), font=font_bd)
    draw.text((1040, 383), "AMOUNT", fill=(250, 250, 250), font=font_bd)

    rows = [
        ("Ergonomic Task Chairs (Model Pro-Mesh)", "5", "$2,150.00"),
        ("Acoustic Desk Partition Panels (60x24)", "10", "$750.00"),
        ("LED Task Lamp Units (Anodized Matte Black)", "7", "$350.00"),
    ]
    y = 450
    for desc, qty, amt in rows:
        draw.text((95, y), desc, fill=(25, 25, 25), font=font_md)
        draw.text((830, y), qty, fill=(25, 25, 25), font=font_md)
        draw.text((1040, y), amt, fill=(25, 25, 25), font=font_bd)
        draw.line([70, y + 42, width - 70, y + 42], fill=(180, 180, 180), width=2)
        y += 68

    draw.text((780, 720), "SUBTOTAL:", fill=(40, 40, 40), font=font_md)
    draw.text((1040, 720), "$3,250.00", fill=(20, 20, 20), font=font_bd)
    draw.text((780, 760), "SALES TAX:", fill=(40, 40, 40), font=font_md)
    draw.text((1040, 760), "$0.00", fill=(20, 20, 20), font=font_bd)
    draw.rectangle([760, 805, width - 70, 865], fill=(30, 30, 32))
    draw.text((780, 822), "TOTAL DUE:", fill=(212, 175, 55), font=font_bd)
    draw.text((1035, 822), "$3,250.00", fill=(250, 250, 250), font=font_bd)

    # Stamp mark
    draw.rectangle([100, 750, 390, 830], outline=(90, 90, 90), width=4)
    draw.text((120, 777), "RECEIVED - MAILROOM", fill=(90, 90, 90), font=font_bd)

    # Convert to grayscale scan, add speckle noise, rotate 1.5 degrees, slight fade
    gray = img.convert("L")
    px = gray.load()
    rng = random.Random(42)
    for _ in range(18000):
        rx = rng.randint(0, width - 1)
        ry = rng.randint(0, height - 1)
        px[rx, ry] = rng.randint(120, 215)

    rotated = gray.rotate(1.5, fillcolor=236, resample=Image.Resampling.BICUBIC)
    faded = ImageEnhance.Contrast(rotated).enhance(0.86)
    blurred = faded.filter(ImageFilter.GaussianBlur(radius=0.5))

    img_buf = io.BytesIO()
    blurred.save(img_buf, format="PNG")
    img_buf.seek(0)

    c = canvas.Canvas(str(path), pagesize=LETTER)
    pw, ph = LETTER
    c.drawImage(ImageReader(img_buf), 0, 0, width=pw, height=ph)
    c.save()


def gen_08_unapproved_vendor() -> None:
    path = OUT_DIR / "08_unapproved_vendor_fraud.pdf"
    c = canvas.Canvas(str(path), pagesize=LETTER)
    w, h = LETTER
    _draw_modern_header(
        c,
        "Phantom Logistics LLC",
        "1400 Brickell Bay Dr, Suite 88, Miami, FL 33131",
        "TAX-US-0099412",
        colors.HexColor("#7F1D1D"),
        "URGENT WIRE INVOICE",
    )
    y = _draw_meta_box(
        c,
        [
            ("INVOICE #:", "PHL-2026-667"),
            ("INVOICE DATE:", "2026-11-26"),
            ("DUE DATE:", "2026-12-03"),
            ("PO NUMBER:", "PO-2026-999"),
        ],
        ["ClearMatch Enterprise Holdings", "Executive Operations", "100 Congress Ave, Austin, TX 78701"],
        h - 110,
    )
    y = _draw_line_table(
        c,
        [
            ("Expedited Cross-Border Customs & Air Freight Charter", "1", "$7,450.00", "$7,450.00"),
        ],
        y,
    )
    _draw_totals(
        c,
        [
            ("Subtotal", "$7,450.00", False),
            ("Tax", "$0.00", False),
            ("IMMEDIATE WIRE TOTAL (USD)", "$7,450.00", True),
        ],
        y - 10,
    )
    c.setFillColor(colors.HexColor("#52525B"))
    c.setFont("Helvetica", 8.5)
    c.drawString(48, 60, "IMPORTANT: Remit via instant wire to Offshore Clearing Account #99012-X within 7 days.")
    c.save()


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    gen_01_happy_path()
    gen_02_tolerance_pass()
    gen_03_overcharge_breach()
    gen_04_split_po_milestone1()
    gen_05_split_po_milestone2_overcap()
    gen_06_duplicate_apex_cloud()
    gen_07_scanned_messy_missing_po()
    gen_08_unapproved_vendor()
    print(f"Generated 8 sample PDF invoices in {OUT_DIR}")


if __name__ == "__main__":
    main()
