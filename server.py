"""
FastAPI Backend Server for VeritasDoc Minimalist Web Workbench.
Provides endpoints for preset scenario auditing, custom PDF triplet upload,
3-way match matrix inspection, and capstone benchmark metrics.
"""
from __future__ import annotations

import base64
import io
import json
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional
import cv2
import fitz  # PyMuPDF
import numpy as np
from PIL import Image
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src.pipeline import VeritasAuditPipeline
from src.schemas import AuditFinding, Severity

PROJECT_ROOT = Path(__file__).resolve().parent
SAMPLES_DIR = PROJECT_ROOT / "data" / "samples"
BENCHMARK_RESULTS_PATH = PROJECT_ROOT / "data" / "benchmark" / "eval_results.json"
FRONTEND_DIR = PROJECT_ROOT / "frontend"

app = FastAPI(
    title="VeritasDoc API",
    description="Multimodal Document Forensics & Cross-Document Financial Compliance Engine",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ScenarioAuditRequest(BaseModel):
    scenario_id: str
    rag_mode: str = "hybrid"
    enable_forensics: bool = True
    enable_math: bool = True
    enable_rag: bool = True


def pil_to_b64(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def build_three_way_matrix(contract, po, invoice) -> List[Dict[str, Any]]:
    rate_lookup = {r.role_or_sku: r.max_unit_rate for r in contract.rate_card}
    po_lookup = {p.item_code: p for p in po.line_items}

    rows: List[Dict[str, Any]] = []
    for item in invoice.line_items:
        po_it = po_lookup.get(item.item_code)
        msa_cap = rate_lookup.get(item.item_code)
        flags: List[str] = []
        if po_it is None:
            flags.append("Unapproved SKU")
        elif item.quantity > po_it.quantity:
            flags.append(f"Qty +{item.quantity - po_it.quantity:g} over PO")
        if msa_cap is not None and item.unit_price > msa_cap:
            flags.append(f"Rate +${item.unit_price - msa_cap:,.2f} over MSA")
        if abs(item.line_total - item.quantity * item.unit_price) > 0.05:
            flags.append("Math Discrepancy")

        rows.append(
            {
                "sku": item.item_code,
                "description": item.description,
                "msa_cap": msa_cap,
                "po_qty": po_it.quantity if po_it is not None else None,
                "inv_qty": item.quantity,
                "unit_price": item.unit_price,
                "line_total": item.line_total,
                "is_compliant": len(flags) == 0,
                "verdict": "Compliant" if not flags else " · ".join(flags),
            }
        )
    return rows


def render_pdf_first_page_b64(pdf_path: str, dpi: int = 130) -> str:
    doc = fitz.open(pdf_path)
    pix = doc[0].get_pixmap(dpi=dpi)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    doc.close()
    return pil_to_b64(img)


def format_audit_response(
    report,
    contract,
    po,
    invoice,
    inv_img: Image.Image,
    ela_img: Image.Image,
    contract_path: Optional[str] = None,
    po_path: Optional[str] = None,
) -> Dict[str, Any]:
    w, h = inv_img.size
    images_dict = {
        "invoice_b64": pil_to_b64(inv_img),
        "ela_b64": pil_to_b64(ela_img),
    }
    if contract_path:
        images_dict["contract_b64"] = render_pdf_first_page_b64(contract_path)
    if po_path:
        images_dict["po_b64"] = render_pdf_first_page_b64(po_path)

    return {
        "report": report.model_dump(exclude={"forensics": {"ela_heatmap_image_b64"}}),
        "contract": contract.model_dump(exclude={"raw_text"}),
        "po": po.model_dump(exclude={"raw_text"}),
        "invoice": invoice.model_dump(exclude={"raw_text"}),
        "three_way_matrix": build_three_way_matrix(contract, po, invoice),
        "image_dimensions": {"width": w, "height": h},
        "images": images_dict,
    }


@app.get("/api/scenarios")
def list_scenarios() -> List[Dict[str, Any]]:
    scenarios: List[Dict[str, Any]] = []
    if SAMPLES_DIR.exists():
        for sc_dir in sorted(SAMPLES_DIR.iterdir()):
            meta_file = sc_dir / "metadata.json"
            if meta_file.exists():
                with open(meta_file, "r") as f:
                    scenarios.append(json.load(f))
    return scenarios


@app.post("/api/audit/scenario")
def audit_scenario(req: ScenarioAuditRequest) -> Dict[str, Any]:
    meta_file = SAMPLES_DIR / req.scenario_id / "metadata.json"
    if not meta_file.exists():
        raise HTTPException(status_code=404, detail=f"Scenario '{req.scenario_id}' not found.")

    with open(meta_file, "r") as f:
        meta = json.load(f)

    pipeline = VeritasAuditPipeline(
        rag_mode=req.rag_mode,
        enable_forensics=req.enable_forensics,
        enable_deterministic_math=req.enable_math,
        enable_rag_entailment=req.enable_rag,
    )
    report, contract, po, invoice, inv_img, ela_img = pipeline.run_full_audit(
        contract_path=meta["contract_path"],
        po_path=meta["po_path"],
        invoice_path=meta["invoice_path"],
        historical_invoice_paths=meta.get("historical_invoices", []),
    )
    return format_audit_response(
        report, contract, po, invoice, inv_img, ela_img, contract_path=meta["contract_path"], po_path=meta["po_path"]
    )


@app.post("/api/audit/upload")
async def audit_uploaded_triplet(
    contract_pdf: UploadFile = File(...),
    po_pdf: UploadFile = File(...),
    invoice_pdf: UploadFile = File(...),
    rag_mode: str = Form("hybrid"),
    enable_forensics: bool = Form(True),
    enable_math: bool = Form(True),
    enable_rag: bool = Form(True),
) -> Dict[str, Any]:
    tmp_dir = Path(tempfile.mkdtemp())
    c_path = str(tmp_dir / "contract.pdf")
    p_path = str(tmp_dir / "po.pdf")
    i_path = str(tmp_dir / "invoice.pdf")

    Path(c_path).write_bytes(await contract_pdf.read())
    Path(p_path).write_bytes(await po_pdf.read())
    Path(i_path).write_bytes(await invoice_pdf.read())

    pipeline = VeritasAuditPipeline(
        rag_mode=rag_mode,
        enable_forensics=enable_forensics,
        enable_deterministic_math=enable_math,
        enable_rag_entailment=enable_rag,
    )
    report, contract, po, invoice, inv_img, ela_img = pipeline.run_full_audit(
        contract_path=c_path,
        po_path=p_path,
        invoice_path=i_path,
    )
    return format_audit_response(
        report, contract, po, invoice, inv_img, ela_img, contract_path=c_path, po_path=p_path
    )


@app.get("/api/benchmark")
def get_benchmark_results() -> Dict[str, Any]:
    if not BENCHMARK_RESULTS_PATH.exists():
        raise HTTPException(status_code=404, detail="Benchmark results not generated yet.")
    with open(BENCHMARK_RESULTS_PATH, "r") as f:
        return json.load(f)


app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(str(FRONTEND_DIR / "index.html"))
