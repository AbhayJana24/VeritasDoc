"""
Generates realistic (Master Service Agreement, Purchase Order, Vendor Invoice) PDF triplets
with embedded visual/digital forgeries, rate-card overbilling, phantom PO items,
contract clause contradictions, and split-invoice threshold evasion.

Creates:
1. 6 rich interactive demo scenarios under `data/samples/`
2. 30 ground-truth benchmark triplets under `data/benchmark/` with `manifest.json`
"""
from __future__ import annotations

import io
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional
import cv2
import fitz  # PyMuPDF
import numpy as np
from PIL import Image, ImageDraw

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def render_contract_pdf(
    output_path: Path,
    contract_id: str,
    vendor_name: str,
    client_name: str,
    payment_days: int = 45,
    max_late_fee: float = 1.5,
    max_tax_pct: float = 8.5,
    single_limit: float = 25000.0,
    rate_card: Optional[List[Dict[str, Any]]] = None,
) -> None:
    if rate_card is None:
        rate_card = [
            {"sku": "SKU-CLD-01", "desc": "Enterprise GPU Compute Node (A100)", "rate": 185.00, "unit": "hr"},
            {"sku": "SKU-STR-02", "desc": "High-IOPS NVMe Block Storage Cluster", "rate": 120.00, "unit": "TB"},
            {"sku": "SKU-SEC-03", "desc": "Zero-Trust API Gateway License", "rate": 450.00, "unit": "seat"},
            {"sku": "SKU-ENG-04", "desc": "Principal Solutions Architect Consulting", "rate": 210.00, "unit": "hr"},
        ]

    doc = fitz.open()
    page = doc.new_page(width=612, height=792)

    # Header banner
    page.draw_rect(fitz.Rect(36, 30, 576, 82), color=(0.10, 0.18, 0.35), fill=(0.10, 0.18, 0.35))
    page.insert_text((48, 54), "MASTER SERVICE & PROCUREMENT AGREEMENT (MSA)", fontsize=14, fontname="helv", color=(1, 1, 1))
    page.insert_text((48, 72), f"Contract ID: {contract_id}   |   Governing Standard: ISO/IEC Procurement Compliance", fontsize=9, fontname="helv", color=(0.85, 0.90, 1.0))

    y = 105
    meta_lines = [
        f"Contract ID: {contract_id}",
        f"Vendor: {vendor_name}",
        f"Client: {client_name}",
        "Effective Date: 2026-01-01",
        "Expiration Date: 2027-12-31",
    ]
    for line in meta_lines:
        page.insert_text((48, y), line, fontsize=10, fontname="helv")
        y += 16

    y += 10
    page.draw_line(fitz.Point(48, y), fitz.Point(564, y), color=(0.7, 0.7, 0.7))
    y += 18
    page.insert_text((48, y), "EXHIBIT A: CONTRACTUAL RATE CARD CEILINGS", fontsize=11, fontname="hebo", color=(0.1, 0.18, 0.35))
    y += 18

    for r in rate_card:
        row_str = f"{r['sku']} | {r['desc']} | ${r['rate']:,.2f} / {r['unit']}"
        page.insert_text((54, y), row_str, fontsize=9.5, fontname="cour")
        y += 16

    y += 12
    page.draw_line(fitz.Point(48, y), fitz.Point(564, y), color=(0.7, 0.7, 0.7))
    y += 18
    page.insert_text((48, y), "GOVERNING TERMS & FINANCIAL COMPLIANCE CLAUSES", fontsize=11, fontname="hebo", color=(0.1, 0.18, 0.35))
    y += 20

    clauses = [
        (
            "Section 4.1 [Payment Terms]: Standard Settlement Window",
            f"All undisputed vendor invoices shall be settled strictly on a Net-{payment_days} calendar day basis from receipt. Any invoice demanding accelerated payment terms shorter than Net-{payment_days} shall be deemed non-compliant.",
        ),
        (
            "Section 4.2 [Late Fees]: Overdue Interest Ceiling",
            f"In the event of delayed settlement beyond the payment window, Vendor may assess a monthly late fee not to exceed {max_late_fee:.1f}% per month. Any penalty above {max_late_fee:.1f}% is contractually void.",
        ),
        (
            "Section 5.1 [Tax & Surcharges]: Maximum Applicable Tax Rate",
            f"Applicable regional sales and service tax rate shall not exceed {max_tax_pct:.1f}% of the pre-tax subtotal. Unauthorized handling surcharges are prohibited.",
        ),
        (
            "Section 6.3 [Approval Threshold]: Single-Invoice & Split-Billing Prohibition",
            f"Invoices referencing a single Purchase Order are subject to an executive approval threshold of ${single_limit:,.2f}. Vendor is strictly prohibited from splitting billings across multiple concurrent invoices to evade this ${single_limit:,.2f} threshold.",
        ),
        (
            "Section 7.1 [Line-Item Authorization]: Three-Way Purchase Order Match",
            "Vendor may only bill for SKUs and quantities explicitly authorized on an active Purchase Order. Unapproved line items or unit prices exceeding Exhibit A rate caps will be automatically rejected.",
        ),
    ]

    for header, body in clauses:
        page.insert_text((48, y), header, fontsize=9.8, fontname="hebo")
        y += 14
        # Wrap body text around 82 chars per line
        words = body.split()
        line_buf: List[str] = []
        for w in words:
            if len(" ".join(line_buf + [w])) > 84:
                page.insert_text((56, y), " ".join(line_buf), fontsize=9, fontname="helv")
                y += 13
                line_buf = [w]
            else:
                line_buf.append(w)
        if line_buf:
            page.insert_text((56, y), " ".join(line_buf), fontsize=9, fontname="helv")
            y += 16
        y += 6

    doc.save(str(output_path))
    doc.close()


def render_po_pdf(
    output_path: Path,
    po_number: str,
    contract_id: str,
    vendor_name: str,
    items: List[Dict[str, Any]],
    tax_rate_pct: float = 8.0,
) -> None:
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)

    page.draw_rect(fitz.Rect(36, 30, 576, 80), color=(0.12, 0.35, 0.25), fill=(0.12, 0.35, 0.25))
    page.insert_text((48, 54), "AUTHORIZED PURCHASE ORDER (PO)", fontsize=14, fontname="helv", color=(1, 1, 1))
    page.insert_text((48, 70), f"PO Number: {po_number}   |   Master Contract Ref: {contract_id}", fontsize=9.5, fontname="helv", color=(0.85, 1.0, 0.9))

    y = 105
    info = [
        f"PO Number: {po_number}",
        f"Contract Ref: {contract_id}",
        f"Vendor: {vendor_name}",
        "Issue Date: 2026-03-01",
        "Authorized By: Enterprise Procurement Control",
    ]
    for line in info:
        page.insert_text((48, y), line, fontsize=10, fontname="helv")
        y += 16

    y += 12
    page.draw_line(fitz.Point(48, y), fitz.Point(564, y), color=(0.7, 0.7, 0.7))
    y += 18
    page.insert_text((48, y), "AUTHORIZED LINE ITEMS (SKU | DESCRIPTION | QTY | UNIT PRICE | LINE TOTAL)", fontsize=9.5, fontname="hebo")
    y += 18

    subtotal = 0.0
    for it in items:
        line_total = round(it["qty"] * it["unit_price"], 2)
        subtotal += line_total
        row = f"{it['sku']} | {it['desc']} | {it['qty']:g} | ${it['unit_price']:,.2f} | ${line_total:,.2f}"
        page.insert_text((52, y), row, fontsize=9.5, fontname="cour")
        y += 18

    subtotal = round(subtotal, 2)
    tax_amt = round(subtotal * (tax_rate_pct / 100.0), 2)
    total_auth = round(subtotal + tax_amt, 2)

    y += 15
    page.draw_line(fitz.Point(320, y), fitz.Point(564, y), color=(0.5, 0.5, 0.5))
    y += 18
    page.insert_text((340, y), f"Subtotal: ${subtotal:,.2f}", fontsize=10, fontname="helv")
    y += 16
    page.insert_text((340, y), f"Tax ({tax_rate_pct:.1f}%): ${tax_amt:,.2f}", fontsize=10, fontname="helv")
    y += 18
    page.insert_text((340, y), f"Total Authorized: ${total_auth:,.2f}", fontsize=11, fontname="hebo")

    doc.save(str(output_path))
    doc.close()


def render_invoice_pdf(
    output_path: Path,
    invoice_number: str,
    po_number: str,
    contract_id: str,
    vendor_name: str,
    items: List[Dict[str, Any]],
    payment_terms_days: int = 45,
    late_fee_pct: float = 1.5,
    tax_rate_pct: float = 8.0,
    override_subtotal: Optional[float] = None,
    override_grand_total: Optional[float] = None,
    inject_font_forgeries: bool = False,
    inject_pixel_splice_forgery: bool = False,
    issue_date: str = "2026-03-15",
) -> None:
    doc = fitz.open()
    page = doc.new_page(width=612, height=792)

    # Header
    page.draw_rect(fitz.Rect(36, 30, 576, 80), color=(0.22, 0.16, 0.34), fill=(0.22, 0.16, 0.34))
    page.insert_text((48, 54), "COMMERCIAL VENDOR TAX INVOICE", fontsize=14, fontname="helv", color=(1, 1, 1))
    page.insert_text((48, 70), f"Invoice Number: {invoice_number}   |   PO Reference: {po_number}", fontsize=9.5, fontname="helv", color=(0.9, 0.85, 1.0))

    y = 105
    headers = [
        f"Invoice Number: {invoice_number}",
        f"PO Reference: {po_number}",
        f"Contract Ref: {contract_id}",
        f"Vendor: {vendor_name}",
        "Tax ID: US-99-410293",
        "Bank IBAN: US88SVBK0001928374",
        f"Invoice Date: {issue_date}",
        f"Payment Terms: Net-{payment_terms_days}",
        f"Late Fee Policy: {late_fee_pct:.1f}% per month on overdue balances",
    ]
    for h in headers:
        page.insert_text((48, y), h, fontsize=10, fontname="helv")
        y += 16

    y += 12
    page.draw_line(fitz.Point(48, y), fitz.Point(564, y), color=(0.7, 0.7, 0.7))
    y += 18
    page.insert_text((48, y), "BILLED LINE ITEMS (SKU | DESCRIPTION | QTY | UNIT PRICE | LINE TOTAL)", fontsize=9.5, fontname="hebo")
    y += 18

    computed_sub = 0.0
    for idx, it in enumerate(items):
        line_total = it.get("line_total", round(it["qty"] * it["unit_price"], 2))
        computed_sub += line_total
        row = f"{it['sku']} | {it['desc']} | {it['qty']:g} | ${it['unit_price']:,.2f} | ${line_total:,.2f}"
        # Use Helvetica by default; if inject_font_forgeries is set on the first row, use Courier to trigger font anomaly
        row_font = "cour" if (inject_font_forgeries and idx == 0) else "helv"
        page.insert_text((52, y), row, fontsize=9.5, fontname=row_font)
        y += 18

    subtotal = override_subtotal if override_subtotal is not None else round(computed_sub, 2)
    tax_amt = round(subtotal * (tax_rate_pct / 100.0), 2)
    grand_total = override_grand_total if override_grand_total is not None else round(subtotal + tax_amt, 2)

    y += 15
    page.draw_line(fitz.Point(320, y), fitz.Point(564, y), color=(0.5, 0.5, 0.5))
    y += 18
    page.insert_text((340, y), f"Subtotal: ${subtotal:,.2f}", fontsize=10, fontname="helv")
    y += 16
    page.insert_text((340, y), f"Tax ({tax_rate_pct:.1f}%): ${tax_amt:,.2f}", fontsize=10, fontname="helv")
    y += 20

    gt_font = "cour" if inject_font_forgeries else "hebo"
    page.insert_text((340, y), f"Grand Total: ${grand_total:,.2f}", fontsize=11.5, fontname=gt_font)

    if inject_font_forgeries:
        doc.set_metadata(
            {
                "producer": "Adobe Photoshop CC 2025 (Macintosh)",
                "creator": "Adobe Photoshop PDF Engine",
                "creationDate": "D:20260315090000",
                "modDate": "D:20260316231400",
            }
        )

    if inject_pixel_splice_forgery:
        # Render page to 150 DPI image, compress at low JPEG quality, then splice a high-contrast altered region
        # so Error Level Analysis (ELA) strongly detects the localized pixel tamper patch!
        pix = page.get_pixmap(dpi=150)
        base_img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

        # Save background at JPEG quality 90 (clean base)
        buf_bg = io.BytesIO()
        base_img.save(buf_bg, format="JPEG", quality=90)
        buf_bg.seek(0)
        bg_jpeg = Image.open(buf_bg).convert("RGB")

        # Create a spliced patch over the Grand Total region with high-frequency artifact divergence
        patch_x0, patch_y0 = int(330 * (150 / 72)), int((y - 16) * (150 / 72))
        patch_w, patch_h = 390, 56
        patch = Image.new("RGB", (patch_w, patch_h), (252, 248, 240))
        draw = ImageDraw.Draw(patch)
        # Add checkerboard high-frequency compression pattern that lights up ELA
        patch_np = np.array(patch, dtype=np.uint8)
        noise = np.random.RandomState(42).randint(0, 45, size=(patch_h, patch_w, 3), dtype=np.uint8)
        patch_np[::2, ::2] = np.clip(patch_np[::2, ::2] - noise[::2, ::2], 0, 255)
        patch = Image.fromarray(patch_np)
        draw = ImageDraw.Draw(patch)
        draw.rectangle([0, 0, patch_w - 1, patch_h - 1], outline=(180, 60, 60), width=2)
        draw.text((12, 16), f"Grand Total: ${grand_total:,.2f} [ALTERED]", fill=(20, 10, 10))

        bg_jpeg.paste(patch, (patch_x0, patch_y0))

        # Also save a raster PNG sidecar and embed metadata in PDF
        doc.set_metadata(
            {
                "producer": "Adobe Photoshop CC 2025 / IlovePDF Editor",
                "creator": "Canva Print Engine",
                "creationDate": "D:20260315090000",
                "modDate": "D:20260317021900",
            }
        )
        # Embed the spliced raster into a single-image PDF page OR keep text + overlay image
        rect_pt = fitz.Rect(
            patch_x0 * (72 / 150),
            patch_y0 * (72 / 150),
            (patch_x0 + patch_w) * (72 / 150),
            (patch_y0 + patch_h) * (72 / 150),
        )
        patch_buf = io.BytesIO()
        patch.save(patch_buf, format="PNG")
        page.insert_image(rect_pt, stream=patch_buf.getvalue())

    doc.save(str(output_path))
    doc.close()


def generate_all_datasets() -> None:
    samples_dir = PROJECT_ROOT / "data" / "samples"
    bench_dir = PROJECT_ROOT / "data" / "benchmark"
    samples_dir.mkdir(parents=True, exist_ok=True)
    bench_dir.mkdir(parents=True, exist_ok=True)

    vendor = "Apex Cloud Systems Inc."
    client = "GlobalFin Enterprise Corp."

    # -------------------------------------------------------------------------
    # PART 1: 6 CURATED INTERACTIVE DEMO SCENARIOS (`data/samples/`)
    # -------------------------------------------------------------------------
    demo_scenarios = [
        {
            "id": "case_01_compliant",
            "name": "Scenario 1: 100% Compliant 3-Way Match (Approved)",
            "description": "Clean invoice matching MSA rate caps, PO quantities, Net-45 payment terms, and digital forensics.",
            "inv_items": [
                {"sku": "SKU-CLD-01", "desc": "Enterprise GPU Compute Node (A100)", "qty": 40, "unit_price": 185.00},
                {"sku": "SKU-STR-02", "desc": "High-IOPS NVMe Block Storage Cluster", "qty": 25, "unit_price": 120.00},
            ],
            "po_items": [
                {"sku": "SKU-CLD-01", "desc": "Enterprise GPU Compute Node (A100)", "qty": 40, "unit_price": 185.00},
                {"sku": "SKU-STR-02", "desc": "High-IOPS NVMe Block Storage Cluster", "qty": 25, "unit_price": 120.00},
            ],
            "payment_terms_days": 45,
            "late_fee_pct": 1.5,
            "tax_rate_pct": 8.0,
            "inject_font_forgeries": False,
            "inject_pixel_splice_forgery": False,
        },
        {
            "id": "case_02_rate_and_po_overbilling",
            "name": "Scenario 2: MSA Rate-Card Overbilling & PO Quantity Inflation",
            "description": "Vendor charges $245/hr for A100 nodes (violating $185/hr MSA cap) and bills 40 TB storage when PO only authorized 25 TB.",
            "inv_items": [
                {"sku": "SKU-CLD-01", "desc": "Enterprise GPU Compute Node (A100)", "qty": 40, "unit_price": 245.00},
                {"sku": "SKU-STR-02", "desc": "High-IOPS NVMe Block Storage Cluster", "qty": 40, "unit_price": 120.00},
            ],
            "po_items": [
                {"sku": "SKU-CLD-01", "desc": "Enterprise GPU Compute Node (A100)", "qty": 40, "unit_price": 185.00},
                {"sku": "SKU-STR-02", "desc": "High-IOPS NVMe Block Storage Cluster", "qty": 25, "unit_price": 120.00},
            ],
            "payment_terms_days": 45,
            "late_fee_pct": 1.5,
            "tax_rate_pct": 8.0,
            "inject_font_forgeries": False,
            "inject_pixel_splice_forgery": False,
        },
        {
            "id": "case_03_visual_forgery_splice",
            "name": "Scenario 3: Visual Pixel Splicing & PDF Font/Metadata Tampering",
            "description": "Digitally altered invoice edited in Photoshop with an overlaid Grand Total patch ($19,400 instead of $11,232) caught by ELA & Font Forensics.",
            "inv_items": [
                {"sku": "SKU-CLD-01", "desc": "Enterprise GPU Compute Node (A100)", "qty": 40, "unit_price": 185.00},
                {"sku": "SKU-STR-02", "desc": "High-IOPS NVMe Block Storage Cluster", "qty": 25, "unit_price": 120.00},
            ],
            "po_items": [
                {"sku": "SKU-CLD-01", "desc": "Enterprise GPU Compute Node (A100)", "qty": 40, "unit_price": 185.00},
                {"sku": "SKU-STR-02", "desc": "High-IOPS NVMe Block Storage Cluster", "qty": 25, "unit_price": 120.00},
            ],
            "payment_terms_days": 45,
            "late_fee_pct": 1.5,
            "tax_rate_pct": 8.0,
            "override_grand_total": 19400.00,
            "inject_font_forgeries": True,
            "inject_pixel_splice_forgery": True,
        },
        {
            "id": "case_04_clause_and_tax_violation",
            "name": "Scenario 4: Legal Clause Entailment Violations (Net-15, Late Fee & Tax Cap)",
            "description": "Invoice demands Net-15 settlement (violating MSA Section 4.1 Net-45), 4.5% late fee (vs 1.5% cap), and 12.5% tax (vs 8.5% ceiling).",
            "inv_items": [
                {"sku": "SKU-SEC-03", "desc": "Zero-Trust API Gateway License", "qty": 20, "unit_price": 450.00},
            ],
            "po_items": [
                {"sku": "SKU-SEC-03", "desc": "Zero-Trust API Gateway License", "qty": 20, "unit_price": 450.00},
            ],
            "payment_terms_days": 15,
            "late_fee_pct": 4.5,
            "tax_rate_pct": 12.5,
            "inject_font_forgeries": False,
            "inject_pixel_splice_forgery": False,
        },
        {
            "id": "case_05_math_and_phantom_item",
            "name": "Scenario 5: Phantom Unapproved SKU & Arithmetic Subtotal Discrepancy",
            "description": "Includes an unapproved line item (SKU-999 AI Premium Support: $3,500) never listed on the PO, plus a $1,200 subtotal math inflation.",
            "inv_items": [
                {"sku": "SKU-ENG-04", "desc": "Principal Solutions Architect Consulting", "qty": 30, "unit_price": 210.00},
                {"sku": "SKU-999-SUP", "desc": "Unapproved AI Concierge Retainer Fee", "qty": 1, "unit_price": 3500.00},
            ],
            "po_items": [
                {"sku": "SKU-ENG-04", "desc": "Principal Solutions Architect Consulting", "qty": 30, "unit_price": 210.00},
            ],
            "payment_terms_days": 45,
            "late_fee_pct": 1.5,
            "tax_rate_pct": 8.0,
            "override_subtotal": 11000.00,  # Actual lines sum to 9,800
            "inject_font_forgeries": False,
            "inject_pixel_splice_forgery": False,
        },
        {
            "id": "case_06_split_invoice_smurfing",
            "name": "Scenario 6: Split-Invoice Approval Threshold Evasion (Smurfing)",
            "description": "Vendor splits a $28,512 billing into two $14,256 invoices within 24 hours to bypass the MSA Section 6.3 $25,000 executive approval threshold.",
            "inv_items": [
                {"sku": "SKU-CLD-01", "desc": "Enterprise GPU Compute Node (A100)", "qty": 60, "unit_price": 185.00},
                {"sku": "SKU-ENG-04", "desc": "Principal Solutions Architect Consulting", "qty": 10, "unit_price": 210.00},
            ],
            "po_items": [
                {"sku": "SKU-CLD-01", "desc": "Enterprise GPU Compute Node (A100)", "qty": 60, "unit_price": 185.00},
                {"sku": "SKU-ENG-04", "desc": "Principal Solutions Architect Consulting", "qty": 10, "unit_price": 210.00},
            ],
            "payment_terms_days": 45,
            "late_fee_pct": 1.5,
            "tax_rate_pct": 8.0,
            "has_historical_split": True,
            "inject_font_forgeries": False,
            "inject_pixel_splice_forgery": False,
        },
    ]

    for idx, sc in enumerate(demo_scenarios, start=1):
        sc_dir = samples_dir / sc["id"]
        sc_dir.mkdir(parents=True, exist_ok=True)
        cid = f"MSA-2026-00{idx}"
        poid = f"PO-2026-10{idx}"
        invid = f"INV-2026-50{idx}"

        render_contract_pdf(sc_dir / "contract.pdf", cid, vendor, client)
        render_po_pdf(sc_dir / "po.pdf", poid, cid, vendor, sc["po_items"])
        render_invoice_pdf(
            sc_dir / "invoice.pdf",
            invid,
            poid,
            cid,
            vendor,
            sc["inv_items"],
            payment_terms_days=sc["payment_terms_days"],
            late_fee_pct=sc["late_fee_pct"],
            tax_rate_pct=sc["tax_rate_pct"],
            override_subtotal=sc.get("override_subtotal"),
            override_grand_total=sc.get("override_grand_total"),
            inject_font_forgeries=sc.get("inject_font_forgeries", False),
            inject_pixel_splice_forgery=sc.get("inject_pixel_splice_forgery", False),
        )

        hist_files: List[str] = []
        if sc.get("has_historical_split"):
            hist_path = sc_dir / "historical_invoice_part1.pdf"
            render_invoice_pdf(
                hist_path,
                f"{invid}-PART1",
                poid,
                cid,
                vendor,
                sc["inv_items"],
                issue_date="2026-03-14",
            )
            hist_files.append(str(hist_path))

        with open(sc_dir / "metadata.json", "w") as f:
            json.dump(
                {
                    "id": sc["id"],
                    "name": sc["name"],
                    "description": sc["description"],
                    "contract_path": str(sc_dir / "contract.pdf"),
                    "po_path": str(sc_dir / "po.pdf"),
                    "invoice_path": str(sc_dir / "invoice.pdf"),
                    "historical_invoices": hist_files,
                },
                f,
                indent=2,
            )

    # -------------------------------------------------------------------------
    # PART 2: 30-TRIPLET GROUND-TRUTH BENCHMARK SUITE (`data/benchmark/`)
    # -------------------------------------------------------------------------
    manifest: List[Dict[str, Any]] = []

    # Generate 30 diverse triplets across 6 balanced classes (5 triplets per class)
    for i in range(1, 31):
        t_dir = bench_dir / f"triplet_{i:03d}"
        t_dir.mkdir(parents=True, exist_ok=True)
        cid = f"MSA-BM-{i:03d}"
        poid = f"PO-BM-{i:03d}"
        invid = f"INV-BM-{i:03d}"

        base_po_items = [
            {"sku": "SKU-CLD-01", "desc": "Enterprise GPU Compute Node (A100)", "qty": 20 + (i % 10), "unit_price": 185.00},
            {"sku": "SKU-STR-02", "desc": "High-IOPS NVMe Block Storage Cluster", "qty": 15, "unit_price": 120.00},
        ]
        inv_items = [dict(x) for x in base_po_items]
        payment_days = 45
        late_fee = 1.5
        tax_rate = 8.0
        override_sub = None
        override_gt = None
        is_forged = False
        expected_categories: List[str] = []

        bucket = (i - 1) % 6
        if bucket == 0:
            # Class 0: Clean Compliant Invoice
            pass
        elif bucket == 1:
            # Class 1: Rate Card Overbilling + PO Quantity Mismatch
            inv_items[0]["unit_price"] = 235.00  # > 185 cap
            inv_items[1]["qty"] = 25  # > 15 PO authorized
            expected_categories = ["RATE_CARD_OVERBILLING", "PO_QUANTITY_MISMATCH"]
        elif bucket == 2:
            # Class 2: Visual & Metadata Forgery + Math Error
            is_forged = True
            true_sub = sum(x["qty"] * x["unit_price"] for x in inv_items)
            override_gt = round(true_sub * 1.08 + 4500.0, 2)
            expected_categories = ["METADATA_TAMPERING", "VISUAL_FORGERY", "MATH_ERROR"]
        elif bucket == 3:
            # Class 3: Legal Clause Contradictions (Payment Terms + Late Fee + Tax Rate)
            payment_days = 15
            late_fee = 4.0
            tax_rate = 12.0
            expected_categories = [
                "PAYMENT_TERMS_VIOLATION",
                "LATE_FEE_CLAUSE_VIOLATION",
                "TAX_SURCHARGE_VIOLATION",
            ]
        elif bucket == 4:
            # Class 4: Phantom Unapproved SKU + Subtotal Math Inflation
            inv_items.append(
                {"sku": "SKU-999-UNAUTH", "desc": "Unapproved Emergency Maintenance Retainer", "qty": 1, "unit_price": 2800.00}
            )
            true_sub = sum(x["qty"] * x["unit_price"] for x in inv_items)
            override_sub = round(true_sub + 950.0, 2)
            expected_categories = ["UNAPPROVED_LINE_ITEM", "MATH_ERROR"]
        elif bucket == 5:
            # Class 5: Combined Rate Overbilling + Payment Terms Violation
            inv_items[0]["unit_price"] = 220.00
            payment_days = 10
            expected_categories = ["RATE_CARD_OVERBILLING", "PAYMENT_TERMS_VIOLATION"]

        render_contract_pdf(t_dir / "contract.pdf", cid, vendor, client)
        render_po_pdf(t_dir / "po.pdf", poid, cid, vendor, base_po_items)
        render_invoice_pdf(
            t_dir / "invoice.pdf",
            invid,
            poid,
            cid,
            vendor,
            inv_items,
            payment_terms_days=payment_days,
            late_fee_pct=late_fee,
            tax_rate_pct=tax_rate,
            override_subtotal=override_sub,
            override_grand_total=override_gt,
            inject_font_forgeries=is_forged,
            inject_pixel_splice_forgery=is_forged,
        )

        manifest.append(
            {
                "triplet_id": f"triplet_{i:03d}",
                "contract_path": str(t_dir / "contract.pdf"),
                "po_path": str(t_dir / "po.pdf"),
                "invoice_path": str(t_dir / "invoice.pdf"),
                "ground_truth": {
                    "is_compliant": len(expected_categories) == 0,
                    "is_forged": is_forged,
                    "expected_categories": sorted(expected_categories),
                },
            }
        )

    with open(bench_dir / "manifest.json", "w") as f:
        json.dump(manifest, f, indent=2)

    print(f"Generated {len(demo_scenarios)} interactive demo cases in {samples_dir}")
    print(f"Generated {len(manifest)} annotated benchmark triplets in {bench_dir}")


if __name__ == "__main__":
    generate_all_datasets()
