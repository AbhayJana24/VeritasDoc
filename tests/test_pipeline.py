"""
End-to-End Verification Tests for VeritasDoc across all 6 interactive audit scenarios.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.pipeline import VeritasAuditPipeline


class TestVeritasDocScenarios(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pipeline = VeritasAuditPipeline()
        cls.samples_dir = PROJECT_ROOT / "data" / "samples"

    def _run_scenario(self, folder_name: str):
        meta_path = self.samples_dir / folder_name / "metadata.json"
        with open(meta_path, "r") as f:
            meta = json.load(f)
        report, _, _, _, _, _ = self.pipeline.run_full_audit(
            contract_path=meta["contract_path"],
            po_path=meta["po_path"],
            invoice_path=meta["invoice_path"],
            historical_invoice_paths=meta.get("historical_invoices", []),
        )
        return report

    def test_case_01_compliant(self) -> None:
        report = self._run_scenario("case_01_compliant")
        self.assertEqual(report.overall_status, "APPROVED")
        self.assertEqual(len(report.findings), 0)
        self.assertFalse(report.forensics.is_forged)

    def test_case_02_rate_and_po_overbilling(self) -> None:
        report = self._run_scenario("case_02_rate_and_po_overbilling")
        cats = {f.category.value for f in report.findings}
        self.assertIn("RATE_CARD_OVERBILLING", cats)
        self.assertIn("PO_QUANTITY_MISMATCH", cats)
        self.assertGreater(report.total_discrepancy_usd, 4000.0)

    def test_case_03_visual_forgery_splice(self) -> None:
        report = self._run_scenario("case_03_visual_forgery_splice")
        cats = {f.category.value for f in report.findings}
        self.assertTrue(report.forensics.is_forged)
        self.assertIn("METADATA_TAMPERING", cats)
        self.assertIn("VISUAL_FORGERY", cats)
        self.assertEqual(report.overall_status, "REJECTED_CRITICAL")

    def test_case_04_clause_and_tax_violation(self) -> None:
        report = self._run_scenario("case_04_clause_and_tax_violation")
        cats = {f.category.value for f in report.findings}
        self.assertIn("PAYMENT_TERMS_VIOLATION", cats)
        self.assertIn("LATE_FEE_CLAUSE_VIOLATION", cats)
        self.assertIn("TAX_SURCHARGE_VIOLATION", cats)

    def test_case_05_math_and_phantom_item(self) -> None:
        report = self._run_scenario("case_05_math_and_phantom_item")
        cats = {f.category.value for f in report.findings}
        self.assertIn("UNAPPROVED_LINE_ITEM", cats)
        self.assertIn("MATH_ERROR", cats)

    def test_case_06_split_invoice_smurfing(self) -> None:
        report = self._run_scenario("case_06_split_invoice_smurfing")
        cats = {f.category.value for f in report.findings}
        self.assertIn("SPLIT_INVOICE_EVASION", cats)


if __name__ == "__main__":
    unittest.main()
