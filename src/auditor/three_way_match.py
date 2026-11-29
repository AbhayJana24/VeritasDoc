"""
Cross-Document 3-Way Match & Financial Compliance Engine.
Reconciles Master Service Agreement (MSA) <-> Purchase Order (PO) <-> Vendor Invoice,
plus historical Split-Invoice / Duplicate Billing fraud detection.
"""
from __future__ import annotations

from difflib import SequenceMatcher
from typing import Dict, List, Optional, Tuple

from src.auditor.contract_rag import HybridContractRAG
from src.extraction.layout_extractor import LayoutAwareExtractor
from src.schemas import (
    AuditFinding,
    AuditReport,
    ForensicsReport,
    InvoiceDocument,
    LineItem,
    MasterContract,
    PurchaseOrder,
    RateCardItem,
    Severity,
    ViolationCategory,
)


class ThreeWayMatchAuditor:
    """
    Executes multi-stage compliance auditing across Contract, Purchase Order,
    Invoice, and Visual Forensics Report.
    """

    def __init__(
        self,
        extractor: Optional[LayoutAwareExtractor] = None,
        rag_mode: str = "hybrid",
        enable_forensics: bool = True,
        enable_deterministic_math: bool = True,
        enable_rag_entailment: bool = True,
    ) -> None:
        self.extractor = extractor or LayoutAwareExtractor()
        self.rag_mode = rag_mode
        self.enable_forensics = enable_forensics
        self.enable_deterministic_math = enable_deterministic_math
        self.enable_rag_entailment = enable_rag_entailment

    def audit_triplet(
        self,
        contract: MasterContract,
        po: PurchaseOrder,
        invoice: InvoiceDocument,
        forensics: ForensicsReport,
        historical_invoices: Optional[List[InvoiceDocument]] = None,
    ) -> AuditReport:
        findings: List[AuditFinding] = []
        retrieved_clauses_log: List[Dict[str, str]] = []
        finding_counter = 1

        def next_id() -> str:
            nonlocal finding_counter
            fid = f"F-{finding_counter:03d}"
            finding_counter += 1
            return fid

        # ------------------------------------------------------------------
        # 1. VISUAL & DIGITAL FORENSICS AUDIT
        # ------------------------------------------------------------------
        if self.enable_forensics and forensics.is_forged:
            top_region = forensics.suspicious_regions[0] if forensics.suspicious_regions else None
            if forensics.metadata_flags:
                findings.append(
                    AuditFinding(
                        finding_id=next_id(),
                        category=ViolationCategory.METADATA_TAMPERING,
                        severity=Severity.HIGH,
                        title="PDF Stream / Producer Metadata Tampering Detected",
                        description=" ".join(forensics.metadata_flags),
                        invoice_evidence=f"PDF Metadata Audit (Forgery Prob: {forensics.overall_forgery_probability:.0%})",
                        reference_evidence="ISO 32000-1 Digital Invoice Integrity Standard",
                        financial_impact_usd=0.0,
                        confidence=forensics.overall_forgery_probability,
                        invoice_bbox=top_region.bbox if top_region else None,
                    )
                )

            if forensics.suspicious_regions:
                for reg in forensics.suspicious_regions[:2]:
                    cat = (
                        ViolationCategory.VISUAL_FORGERY
                        if reg.method in ("ELA", "COPY_MOVE", "PDF_FONT_OVERLAY")
                        else ViolationCategory.METADATA_TAMPERING
                    )
                    findings.append(
                        AuditFinding(
                            finding_id=next_id(),
                            category=cat,
                            severity=Severity.CRITICAL,
                            title=f"Visual Document Forgery Detected ({reg.method})",
                            description=reg.description,
                            invoice_evidence=f"Region [{reg.bbox.x0:.0f}, {reg.bbox.y0:.0f}, {reg.bbox.x1:.0f}, {reg.bbox.y1:.0f}] score={reg.anomaly_score}",
                            reference_evidence="Error Level Analysis (ELA) & Font Consistency Forensics",
                            financial_impact_usd=max(0.0, invoice.grand_total - po.total_authorized),
                            confidence=reg.bbox.confidence,
                            invoice_bbox=reg.bbox,
                        )
                    )

        # ------------------------------------------------------------------
        # 2. MATHEMATICAL INTEGRITY AUDIT
        # ------------------------------------------------------------------
        if self.enable_deterministic_math:
            computed_subtotal = 0.0
            for item in invoice.line_items:
                expected_line_total = round(item.quantity * item.unit_price, 2)
                computed_subtotal += expected_line_total
                if abs(item.line_total - expected_line_total) > 0.05:
                    findings.append(
                        AuditFinding(
                            finding_id=next_id(),
                            category=ViolationCategory.MATH_ERROR,
                            severity=Severity.HIGH,
                            title=f"Line-Item Multiplication Discrepancy ({item.item_code})",
                            description=(
                                f"Line item '{item.description}' bills {item.quantity:g} x ${item.unit_price:,.2f} "
                                f"as ${item.line_total:,.2f}, but exact product is ${expected_line_total:,.2f}."
                            ),
                            invoice_evidence=f"{item.item_code}: {item.quantity:g} x ${item.unit_price:,.2f} = ${item.line_total:,.2f}",
                            reference_evidence=f"Arithmetic Expected: ${expected_line_total:,.2f}",
                            financial_impact_usd=round(max(0.0, item.line_total - expected_line_total), 2),
                            confidence=1.0,
                            invoice_bbox=item.bbox,
                        )
                    )

            computed_subtotal = round(computed_subtotal, 2)
            sum_of_listed_lines = round(sum(i.line_total for i in invoice.line_items), 2)
            if abs(invoice.subtotal - sum_of_listed_lines) > 0.05:
                sub_bbox = (
                    self.extractor.find_field_bbox(invoice.source_path, "Subtotal", "Subtotal Mismatch")
                    if invoice.source_path
                    else None
                )
                findings.append(
                    AuditFinding(
                        finding_id=next_id(),
                        category=ViolationCategory.MATH_ERROR,
                        severity=Severity.HIGH,
                        title="Invoice Subtotal Does Not Match Sum of Line Items",
                        description=(
                            f"Listed line items sum to ${sum_of_listed_lines:,.2f}, "
                            f"but invoice states a Subtotal of ${invoice.subtotal:,.2f}."
                        ),
                        invoice_evidence=f"Stated Subtotal: ${invoice.subtotal:,.2f}",
                        reference_evidence=f"Sum of Line Totals: ${sum_of_listed_lines:,.2f}",
                        financial_impact_usd=round(max(0.0, invoice.subtotal - sum_of_listed_lines), 2),
                        confidence=1.0,
                        invoice_bbox=sub_bbox,
                    )
                )

            expected_tax = round(invoice.subtotal * (invoice.tax_rate_pct / 100.0), 2)
            expected_grand = round(invoice.subtotal + invoice.tax_amount, 2)
            if abs(invoice.grand_total - expected_grand) > 0.05 or abs(invoice.tax_amount - expected_tax) > 0.50:
                gt_bbox = (
                    self.extractor.find_field_bbox(invoice.source_path, "Grand Total", "Grand Total Math Error")
                    if invoice.source_path
                    else None
                )
                findings.append(
                    AuditFinding(
                        finding_id=next_id(),
                        category=ViolationCategory.MATH_ERROR,
                        severity=Severity.HIGH,
                        title="Grand Total / Tax Calculation Discrepancy",
                        description=(
                            f"Subtotal (${invoice.subtotal:,.2f}) + Tax at {invoice.tax_rate_pct}% "
                            f"(${expected_tax:,.2f}) should equal ${invoice.subtotal + expected_tax:,.2f}, "
                            f"but Invoice Grand Total bills ${invoice.grand_total:,.2f}."
                        ),
                        invoice_evidence=f"Grand Total: ${invoice.grand_total:,.2f} (Tax: ${invoice.tax_amount:,.2f})",
                        reference_evidence=f"Expected Total: ${invoice.subtotal + expected_tax:,.2f}",
                        financial_impact_usd=round(max(0.0, invoice.grand_total - (invoice.subtotal + expected_tax)), 2),
                        confidence=1.0,
                        invoice_bbox=gt_bbox,
                    )
                )

        # ------------------------------------------------------------------
        # 3. MASTER CONTRACT RATE-CARD & PO 3-WAY LINE ITEM RECONCILIATION
        # ------------------------------------------------------------------
        rate_map: Dict[str, RateCardItem] = {r.role_or_sku.upper(): r for r in contract.rate_card}
        po_map: Dict[str, LineItem] = {p.item_code.upper(): p for p in po.line_items}

        for inv_item in invoice.line_items:
            sku_key = inv_item.item_code.upper()
            matched_rate = rate_map.get(sku_key) or self._fuzzy_match_rate(inv_item, contract.rate_card)
            matched_po = po_map.get(sku_key) or self._fuzzy_match_po(inv_item, po.line_items)

            # Check A: Is this item authorized on the Purchase Order?
            if matched_po is None:
                findings.append(
                    AuditFinding(
                        finding_id=next_id(),
                        category=ViolationCategory.UNAPPROVED_LINE_ITEM,
                        severity=Severity.CRITICAL,
                        title=f"Unapproved / Phantom Line Item Not on Purchase Order ({inv_item.item_code})",
                        description=(
                            f"Invoice charges ${inv_item.line_total:,.2f} for '{inv_item.description}' "
                            f"({inv_item.item_code}), which was never authorized on Purchase Order {po.po_number}."
                        ),
                        invoice_evidence=f"{inv_item.item_code} ({inv_item.description}): ${inv_item.line_total:,.2f}",
                        reference_evidence=f"PO {po.po_number} Authorized SKUs: {', '.join(po_map.keys())}",
                        financial_impact_usd=round(inv_item.line_total, 2),
                        confidence=0.98,
                        invoice_bbox=inv_item.bbox,
                    )
                )
            else:
                # Check B: Does billed quantity exceed PO authorized quantity?
                if inv_item.quantity > matched_po.quantity + 1e-4:
                    excess_qty = inv_item.quantity - matched_po.quantity
                    overcharge = round(excess_qty * inv_item.unit_price, 2)
                    findings.append(
                        AuditFinding(
                            finding_id=next_id(),
                            category=ViolationCategory.PO_QUANTITY_MISMATCH,
                            severity=Severity.HIGH,
                            title=f"Billed Quantity Exceeds PO Authorization ({inv_item.item_code})",
                            description=(
                                f"Invoice bills for {inv_item.quantity:g} units of '{inv_item.description}', "
                                f"but Purchase Order {po.po_number} only authorized {matched_po.quantity:g} units."
                            ),
                            invoice_evidence=f"Billed Qty: {inv_item.quantity:g} @ ${inv_item.unit_price:,.2f}",
                            reference_evidence=f"PO {po.po_number} Authorized Qty: {matched_po.quantity:g}",
                            financial_impact_usd=overcharge,
                            confidence=0.99,
                            invoice_bbox=inv_item.bbox,
                            reference_bbox=matched_po.bbox,
                        )
                    )

            # Check C: Does unit price violate Master Contract Rate Card cap?
            if matched_rate is not None and inv_item.unit_price > matched_rate.max_unit_rate + 1e-4:
                rate_diff = inv_item.unit_price - matched_rate.max_unit_rate
                valid_qty = min(inv_item.quantity, matched_po.quantity) if matched_po else inv_item.quantity
                rate_overcharge = round(rate_diff * valid_qty, 2)
                findings.append(
                    AuditFinding(
                        finding_id=next_id(),
                        category=ViolationCategory.RATE_CARD_OVERBILLING,
                        severity=Severity.HIGH,
                        title=f"Unit Price Violates Master Contract Rate Card ({inv_item.item_code})",
                        description=(
                            f"Invoice charges ${inv_item.unit_price:,.2f}/{matched_rate.unit} for '{inv_item.description}', "
                            f"exceeding Contract {contract.contract_id} Exhibit A cap of ${matched_rate.max_unit_rate:,.2f}/{matched_rate.unit}."
                        ),
                        invoice_evidence=f"Billed Rate: ${inv_item.unit_price:,.2f}/{matched_rate.unit}",
                        reference_evidence=f"MSA {contract.contract_id} Rate Cap: ${matched_rate.max_unit_rate:,.2f}/{matched_rate.unit}",
                        financial_impact_usd=rate_overcharge,
                        confidence=0.98,
                        invoice_bbox=inv_item.bbox,
                        reference_bbox=matched_rate.bbox,
                    )
                )

        # ------------------------------------------------------------------
        # 4. HYBRID RAG & NLI CLAUSE ENTAILMENT AUDIT
        # ------------------------------------------------------------------
        if self.enable_rag_entailment and contract.clauses:
            rag = HybridContractRAG(contract)

            # Query 1: Payment Terms
            pt_hits = rag.retrieve(
                f"Payment terms Net-{invoice.payment_terms_days} invoice due date days",
                top_k=1,
                mode=self.rag_mode,
            )
            if pt_hits:
                clause, rrf_score = pt_hits[0]
                retrieved_clauses_log.append(
                    {
                        "query": f"Payment Terms: Net-{invoice.payment_terms_days}",
                        "clause_id": clause.clause_id,
                        "category": clause.category,
                        "score": str(rrf_score),
                        "text": clause.text,
                    }
                )
                label, contra_prob, explanation = rag.evaluate_clause_entailment(
                    f"Payment Terms: Net-{invoice.payment_terms_days}", clause
                )
                if label == "CONTRADICTION":
                    pt_bbox = (
                        self.extractor.find_field_bbox(invoice.source_path, "Payment Terms", "Payment Terms Violation")
                        if invoice.source_path
                        else None
                    )
                    findings.append(
                        AuditFinding(
                            finding_id=next_id(),
                            category=ViolationCategory.PAYMENT_TERMS_VIOLATION,
                            severity=Severity.MEDIUM,
                            title=f"Contractual Payment Terms Violation (Net-{invoice.payment_terms_days} vs Net-{contract.payment_terms_days})",
                            description=explanation,
                            invoice_evidence=f"Payment Terms: Net-{invoice.payment_terms_days}",
                            reference_evidence=f"{clause.clause_id} [{clause.category}]: {clause.text}",
                            financial_impact_usd=0.0,
                            confidence=contra_prob,
                            entailment_score=contra_prob,
                            invoice_bbox=pt_bbox,
                            reference_bbox=clause.bbox,
                        )
                    )

            # Query 2: Late Fee Policy
            lf_hits = rag.retrieve(
                f"Late fee penalty interest percentage {invoice.claimed_late_fee_pct}% overdue",
                top_k=1,
                mode=self.rag_mode,
            )
            if lf_hits:
                clause, rrf_score = lf_hits[0]
                retrieved_clauses_log.append(
                    {
                        "query": f"Late Fee Policy: {invoice.claimed_late_fee_pct}%",
                        "clause_id": clause.clause_id,
                        "category": clause.category,
                        "score": str(rrf_score),
                        "text": clause.text,
                    }
                )
                label, contra_prob, explanation = rag.evaluate_clause_entailment(
                    f"Late Fee Policy: {invoice.claimed_late_fee_pct}% per month", clause
                )
                if label == "CONTRADICTION":
                    lf_bbox = (
                        self.extractor.find_field_bbox(invoice.source_path, "Late Fee", "Late Fee Clause Violation")
                        if invoice.source_path
                        else None
                    )
                    findings.append(
                        AuditFinding(
                            finding_id=next_id(),
                            category=ViolationCategory.LATE_FEE_CLAUSE_VIOLATION,
                            severity=Severity.MEDIUM,
                            title=f"Excessive Late Fee Clause Violation ({invoice.claimed_late_fee_pct}% vs {contract.max_late_fee_pct}% Cap)",
                            description=explanation,
                            invoice_evidence=f"Claimed Late Fee: {invoice.claimed_late_fee_pct}% / month",
                            reference_evidence=f"{clause.clause_id} [{clause.category}]: {clause.text}",
                            financial_impact_usd=0.0,
                            confidence=contra_prob,
                            entailment_score=contra_prob,
                            invoice_bbox=lf_bbox,
                            reference_bbox=clause.bbox,
                        )
                    )

            # Query 3: Tax Rate & Surcharge Cap
            tx_hits = rag.retrieve(
                f"Tax rate sales tax cap percentage {invoice.tax_rate_pct}% surcharge",
                top_k=1,
                mode=self.rag_mode,
            )
            if tx_hits:
                clause, rrf_score = tx_hits[0]
                retrieved_clauses_log.append(
                    {
                        "query": f"Tax Rate: {invoice.tax_rate_pct}%",
                        "clause_id": clause.clause_id,
                        "category": clause.category,
                        "score": str(rrf_score),
                        "text": clause.text,
                    }
                )
                label, contra_prob, explanation = rag.evaluate_clause_entailment(
                    f"Tax ({invoice.tax_rate_pct}%)", clause
                )
                if label == "CONTRADICTION":
                    tx_bbox = (
                        self.extractor.find_field_bbox(invoice.source_path, "Tax (", "Tax Cap Violation")
                        if invoice.source_path
                        else None
                    )
                    excess_tax = round(
                        invoice.subtotal * ((invoice.tax_rate_pct - contract.max_tax_pct) / 100.0), 2
                    )
                    findings.append(
                        AuditFinding(
                            finding_id=next_id(),
                            category=ViolationCategory.TAX_SURCHARGE_VIOLATION,
                            severity=Severity.HIGH,
                            title=f"Tax Rate Exceeds Contractual Ceiling ({invoice.tax_rate_pct}% vs {contract.max_tax_pct}%)",
                            description=explanation,
                            invoice_evidence=f"Billed Tax: {invoice.tax_rate_pct}% (${invoice.tax_amount:,.2f})",
                            reference_evidence=f"{clause.clause_id} [{clause.category}]: {clause.text}",
                            financial_impact_usd=max(0.0, excess_tax),
                            confidence=contra_prob,
                            entailment_score=contra_prob,
                            invoice_bbox=tx_bbox,
                            reference_bbox=clause.bbox,
                        )
                    )

        # ------------------------------------------------------------------
        # 5. HISTORICAL SPLIT-INVOICE & DUPLICATE BILLING DETECTION
        # ------------------------------------------------------------------
        if historical_invoices:
            same_vendor_po = [
                h
                for h in historical_invoices
                if h.invoice_number != invoice.invoice_number
                and h.vendor_name.lower() == invoice.vendor_name.lower()
                and h.po_number == invoice.po_number
            ]

            # Check for exact duplicate billing (same line items + same grand total)
            for hist in same_vendor_po:
                if abs(hist.grand_total - invoice.grand_total) < 0.05 and len(hist.line_items) == len(invoice.line_items):
                    findings.append(
                        AuditFinding(
                            finding_id=next_id(),
                            category=ViolationCategory.DUPLICATE_INVOICE,
                            severity=Severity.CRITICAL,
                            title=f"Duplicate Billing Detected Against Historical Invoice {hist.invoice_number}",
                            description=(
                                f"Invoice {invoice.invoice_number} (${invoice.grand_total:,.2f}) has identical PO reference "
                                f"({invoice.po_number}), line item structure, and amount as previously submitted Invoice {hist.invoice_number}."
                            ),
                            invoice_evidence=f"Invoice {invoice.invoice_number}: ${invoice.grand_total:,.2f} on {invoice.issue_date}",
                            reference_evidence=f"Prior Invoice {hist.invoice_number}: ${hist.grand_total:,.2f} on {hist.issue_date}",
                            financial_impact_usd=round(invoice.grand_total, 2),
                            confidence=0.99,
                        )
                    )
                    break

            # Check for Split-Invoice Approval Threshold Evasion
            # (Individual invoices are under single_invoice_limit, e.g. $24,000 < $25,000, but combined they exceed it)
            if invoice.grand_total < contract.single_invoice_limit:
                combined_total = invoice.grand_total + sum(h.grand_total for h in same_vendor_po)
                if same_vendor_po and combined_total > contract.single_invoice_limit:
                    prior_ids = ", ".join(f"{h.invoice_number} (${h.grand_total:,.2f})" for h in same_vendor_po)
                    findings.append(
                        AuditFinding(
                            finding_id=next_id(),
                            category=ViolationCategory.SPLIT_INVOICE_EVASION,
                            severity=Severity.CRITICAL,
                            title="Split-Invoice Approval Threshold Evasion (Smurfing) Detected",
                            description=(
                                f"Invoice {invoice.invoice_number} (${invoice.grand_total:,.2f}) stays just below the "
                                f"MSA single-invoice approval threshold of ${contract.single_invoice_limit:,.2f}, "
                                f"but combined with concurrent invoices on PO {po.po_number} ({prior_ids}) totals "
                                f"${combined_total:,.2f}."
                            ),
                            invoice_evidence=f"Current Invoice: ${invoice.grand_total:,.2f} (< ${contract.single_invoice_limit:,.2f} limit)",
                            reference_evidence=f"Cumulative PO {po.po_number} Spend: ${combined_total:,.2f} across {len(same_vendor_po)+1} split bills",
                            financial_impact_usd=round(max(0.0, combined_total - po.total_authorized), 2),
                            confidence=0.95,
                        )
                    )

        # ------------------------------------------------------------------
        # 6. COMPUTE OVERALL RISK SCORE & VERIFIED PAYABLE AMOUNT
        # ------------------------------------------------------------------
        total_discrepancy = round(sum(f.financial_impact_usd for f in findings), 2)
        total_discrepancy = min(invoice.grand_total, total_discrepancy)
        verified_usd = round(max(0.0, invoice.grand_total - total_discrepancy), 2)

        severity_weights = {
            Severity.LOW: 10.0,
            Severity.MEDIUM: 22.0,
            Severity.HIGH: 35.0,
            Severity.CRITICAL: 55.0,
        }
        raw_risk = sum(severity_weights[f.severity] * f.confidence for f in findings)
        if forensics.is_forged:
            raw_risk = max(raw_risk, forensics.overall_forgery_probability * 95.0)
        risk_score = round(min(100.0, raw_risk), 1)

        if any(f.severity == Severity.CRITICAL for f in findings) or risk_score >= 65.0:
            status = "REJECTED_CRITICAL"
        elif findings:
            status = "FLAGGED_FOR_REVIEW"
        else:
            status = "APPROVED"

        return AuditReport(
            audit_id=f"AUD-{invoice.invoice_number}",
            invoice_number=invoice.invoice_number,
            po_number=po.po_number,
            contract_id=contract.contract_id,
            vendor_name=invoice.vendor_name,
            overall_status=status,
            risk_score=risk_score,
            total_billed_usd=invoice.grand_total,
            total_verified_usd=verified_usd,
            total_discrepancy_usd=total_discrepancy,
            forensics=forensics,
            findings=findings,
            retrieved_clauses=retrieved_clauses_log,
        )

    @staticmethod
    def _fuzzy_match_rate(item: LineItem, rate_card: List[RateCardItem]) -> Optional[RateCardItem]:
        best_score = 0.0
        best_match: Optional[RateCardItem] = None
        for r in rate_card:
            score = SequenceMatcher(None, item.description.lower(), r.description.lower()).ratio()
            if score > best_score and score >= 0.72:
                best_score = score
                best_match = r
        return best_match

    @staticmethod
    def _fuzzy_match_po(item: LineItem, po_items: List[LineItem]) -> Optional[LineItem]:
        best_score = 0.0
        best_match: Optional[LineItem] = None
        for p in po_items:
            score = SequenceMatcher(None, item.description.lower(), p.description.lower()).ratio()
            if score > best_score and score >= 0.72:
                best_score = score
                best_match = p
        return best_match
