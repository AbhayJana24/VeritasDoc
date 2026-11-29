"""
End-to-End VeritasDoc Audit Orchestrator Pipeline.
Coordinates Document Forensics, Layout-Aware Extraction, Hybrid Contract RAG,
and 3-Way Compliance Auditing.
"""
from __future__ import annotations

from typing import List, Optional, Tuple
from PIL import Image

from src.auditor.three_way_match import ThreeWayMatchAuditor
from src.extraction.layout_extractor import LayoutAwareExtractor
from src.forensics.pdf_metadata import DocumentForensicsEngine
from src.schemas import (
    AuditReport,
    InvoiceDocument,
    MasterContract,
    PurchaseOrder,
)


class VeritasAuditPipeline:
    """
    Main entrypoint for auditing a (MasterContract, PurchaseOrder, Invoice) PDF triplet.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        rag_mode: str = "hybrid",
        enable_forensics: bool = True,
        enable_deterministic_math: bool = True,
        enable_rag_entailment: bool = True,
    ) -> None:
        self.forensics_engine = DocumentForensicsEngine()
        self.extractor = LayoutAwareExtractor(api_key=api_key)
        self.auditor = ThreeWayMatchAuditor(
            extractor=self.extractor,
            rag_mode=rag_mode,
            enable_forensics=enable_forensics,
            enable_deterministic_math=enable_deterministic_math,
            enable_rag_entailment=enable_rag_entailment,
        )

    def run_full_audit(
        self,
        contract_path: str,
        po_path: str,
        invoice_path: str,
        historical_invoice_paths: Optional[List[str]] = None,
    ) -> Tuple[AuditReport, MasterContract, PurchaseOrder, InvoiceDocument, Image.Image, Image.Image]:
        """
        Executes full forensics, structured layout extraction, and cross-document audit.
        Returns:
            (AuditReport, MasterContract, PurchaseOrder, InvoiceDocument, invoice_pil_img, ela_heatmap_pil_img)
        """
        # 1. Run visual & PDF metadata forensics on the invoice
        forensics_report, inv_img, ela_img = self.forensics_engine.audit_document(invoice_path)

        # 2. Extract structured canonical models with bounding boxes
        contract = self.extractor.extract_contract(contract_path)
        po = self.extractor.extract_purchase_order(po_path)
        invoice = self.extractor.extract_invoice(invoice_path)

        historical_docs: List[InvoiceDocument] = []
        if historical_invoice_paths:
            for h_path in historical_invoice_paths:
                historical_docs.append(self.extractor.extract_invoice(h_path))

        # 3. Execute 3-Way Match + Hybrid Contract RAG Entailment
        report = self.auditor.audit_triplet(
            contract=contract,
            po=po,
            invoice=invoice,
            forensics=forensics_report,
            historical_invoices=historical_docs,
        )
        return report, contract, po, invoice, inv_img, ela_img
