"""
Canonical Pydantic v2 Data Models for VeritasDoc:
Automated Contract, Invoice & Financial Compliance Auditor.
"""
from __future__ import annotations

from enum import Enum
from typing import Dict, List, Optional, Tuple
from pydantic import BaseModel, Field


class Severity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ViolationCategory(str, Enum):
    VISUAL_FORGERY = "VISUAL_FORGERY"
    METADATA_TAMPERING = "METADATA_TAMPERING"
    MATH_ERROR = "MATH_ERROR"
    RATE_CARD_OVERBILLING = "RATE_CARD_OVERBILLING"
    PO_QUANTITY_MISMATCH = "PO_QUANTITY_MISMATCH"
    UNAPPROVED_LINE_ITEM = "UNAPPROVED_LINE_ITEM"
    PAYMENT_TERMS_VIOLATION = "PAYMENT_TERMS_VIOLATION"
    LATE_FEE_CLAUSE_VIOLATION = "LATE_FEE_CLAUSE_VIOLATION"
    TAX_SURCHARGE_VIOLATION = "TAX_SURCHARGE_VIOLATION"
    SPLIT_INVOICE_EVASION = "SPLIT_INVOICE_EVASION"
    DUPLICATE_INVOICE = "DUPLICATE_INVOICE"


class BoundingBox(BaseModel):
    """Normalized or pixel coordinates [x0, y0, x1, y1] on a specific document page."""
    page: int = 0
    x0: float
    y0: float
    x1: float
    y1: float
    label: str = ""
    confidence: float = 1.0

    def as_tuple(self) -> Tuple[float, float, float, float]:
        return (self.x0, self.y0, self.x1, self.y1)


class RateCardItem(BaseModel):
    role_or_sku: str
    description: str
    max_unit_rate: float
    unit: str = "unit"
    bbox: Optional[BoundingBox] = None


class ContractClause(BaseModel):
    clause_id: str
    title: str
    category: str  # e.g., "Payment Terms", "Late Fees", "Tax & Currency", "Approval Threshold", "Liability Cap"
    text: str
    page: int = 0
    bbox: Optional[BoundingBox] = None


class MasterContract(BaseModel):
    contract_id: str
    vendor_name: str
    client_name: str
    effective_date: str
    expiration_date: str
    payment_terms_days: int = Field(default=45, description="Net payment days required by MSA, e.g. 45 for Net-45")
    max_late_fee_pct: float = Field(default=1.5, description="Maximum allowed monthly late fee percentage")
    max_tax_pct: float = Field(default=10.0, description="Agreed tax rate cap percentage")
    single_invoice_limit: float = Field(default=25000.0, description="Manager approval threshold for split-invoice auditing")
    currency: str = "USD"
    rate_card: List[RateCardItem] = Field(default_factory=list)
    clauses: List[ContractClause] = Field(default_factory=list)
    raw_text: str = ""


class LineItem(BaseModel):
    item_code: str
    description: str
    quantity: float
    unit_price: float
    line_total: float
    bbox: Optional[BoundingBox] = None


class PurchaseOrder(BaseModel):
    po_number: str
    contract_id: str
    vendor_name: str
    issue_date: str
    authorized_by: str = "Procurement Dept"
    currency: str = "USD"
    line_items: List[LineItem] = Field(default_factory=list)
    subtotal: float
    tax_rate_pct: float = 8.0
    tax_amount: float = 0.0
    total_authorized: float
    raw_text: str = ""


class InvoiceDocument(BaseModel):
    invoice_number: str
    po_number: str
    contract_id: str
    vendor_name: str
    vendor_tax_id: str = ""
    bank_iban: str = ""
    issue_date: str
    due_date: str = ""
    payment_terms_days: int = 30
    claimed_late_fee_pct: float = 1.5
    currency: str = "USD"
    line_items: List[LineItem] = Field(default_factory=list)
    subtotal: float
    tax_rate_pct: float = 8.0
    tax_amount: float
    grand_total: float
    notes: str = ""
    raw_text: str = ""
    source_path: Optional[str] = None


class ForensicsRegion(BaseModel):
    bbox: BoundingBox
    anomaly_score: float
    method: str  # "ELA", "COPY_MOVE", "NOISE_VARIANCE", "PDF_FONT_OVERLAY"
    description: str


class ForensicsReport(BaseModel):
    is_forged: bool
    overall_forgery_probability: float = Field(ge=0.0, le=1.0)
    ela_max_zscore: float = 0.0
    ela_mean_error: float = 0.0
    copy_move_matches: int = 0
    metadata_flags: List[str] = Field(default_factory=list)
    suspicious_regions: List[ForensicsRegion] = Field(default_factory=list)
    ela_heatmap_image_b64: Optional[str] = None


class AuditFinding(BaseModel):
    finding_id: str
    category: ViolationCategory
    severity: Severity
    title: str
    description: str
    invoice_evidence: str
    reference_evidence: str  # From PO, MSA Clause, or Forensics
    financial_impact_usd: float = 0.0
    confidence: float = 0.95
    entailment_score: Optional[float] = None  # Contradiction probability from NLI/RAG
    invoice_bbox: Optional[BoundingBox] = None
    reference_bbox: Optional[BoundingBox] = None


class AuditReport(BaseModel):
    audit_id: str
    invoice_number: str
    po_number: str
    contract_id: str
    vendor_name: str
    overall_status: str  # "APPROVED", "FLAGGED_FOR_REVIEW", "REJECTED_CRITICAL"
    risk_score: float = Field(ge=0.0, le=100.0)
    total_billed_usd: float
    total_verified_usd: float
    total_discrepancy_usd: float
    forensics: ForensicsReport
    findings: List[AuditFinding] = Field(default_factory=list)
    retrieved_clauses: List[Dict[str, str]] = Field(default_factory=list)
