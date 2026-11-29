"""
Capstone Quantitative Evaluation & Ablation Study Harness for VeritasDoc.
Evaluates the 30-triplet benchmark across 4 ablation configurations and computes:
- Violation Category Precision, Recall, F1-Score (Micro & Macro)
- Document Forgery Detection ROC-AUC & F1
- Per-Category Detection Accuracy Breakdown
Saves results to `data/benchmark/eval_results.json` for the Streamlit UI & Capstone Report.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Set

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.pipeline import VeritasAuditPipeline


def compute_roc_auc(y_true: List[int], y_score: List[float]) -> float:
    """Pure Python/NumPy Mann-Whitney U statistic ROC-AUC implementation (no sklearn dependency)."""
    pos = [s for t, s in zip(y_true, y_score) if t == 1]
    neg = [s for t, s in zip(y_true, y_score) if t == 0]
    if not pos or not neg:
        return 0.5
    wins = 0.0
    for p in pos:
        for n in neg:
            if p > n:
                wins += 1.0
            elif p == n:
                wins += 0.5
    return wins / (len(pos) * len(neg))


def evaluate_configuration(
    manifest: List[Dict[str, Any]],
    config_name: str,
    rag_mode: str = "hybrid",
    enable_forensics: bool = True,
    enable_deterministic_math: bool = True,
    enable_rag_entailment: bool = True,
) -> Dict[str, Any]:
    pipeline = VeritasAuditPipeline(
        rag_mode=rag_mode,
        enable_forensics=enable_forensics,
        enable_deterministic_math=enable_deterministic_math,
        enable_rag_entailment=enable_rag_entailment,
    )

    tp_total = 0
    fp_total = 0
    fn_total = 0
    exact_matches = 0

    y_true_forgery: List[int] = []
    y_score_forgery: List[float] = []

    category_stats: Dict[str, Dict[str, int]] = {}
    t0 = time.perf_counter()

    for item in manifest:
        gt = item["ground_truth"]
        gt_cats: Set[str] = set(gt["expected_categories"])

        report, _, _, _, _, _ = pipeline.run_full_audit(
            contract_path=item["contract_path"],
            po_path=item["po_path"],
            invoice_path=item["invoice_path"],
        )
        pred_cats: Set[str] = {f.category.value for f in report.findings}

        tp = len(gt_cats & pred_cats)
        fp = len(pred_cats - gt_cats)
        fn = len(gt_cats - pred_cats)

        tp_total += tp
        fp_total += fp
        fn_total += fn

        if gt_cats == pred_cats:
            exact_matches += 1

        for c in gt_cats | pred_cats:
            if c not in category_stats:
                category_stats[c] = {"tp": 0, "fp": 0, "fn": 0}
            if c in gt_cats and c in pred_cats:
                category_stats[c]["tp"] += 1
            elif c in pred_cats and c not in gt_cats:
                category_stats[c]["fp"] += 1
            elif c in gt_cats and c not in pred_cats:
                category_stats[c]["fn"] += 1

        y_true_forgery.append(1 if gt["is_forged"] else 0)
        y_score_forgery.append(
            report.forensics.overall_forgery_probability if enable_forensics else 0.05
        )

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    avg_latency_ms = elapsed_ms / max(1, len(manifest))

    precision = tp_total / max(1, tp_total + fp_total)
    recall = tp_total / max(1, tp_total + fn_total)
    f1 = (2 * precision * recall) / max(1e-9, precision + recall)
    exact_acc = exact_matches / max(1, len(manifest))

    forgery_auc = compute_roc_auc(y_true_forgery, y_score_forgery)

    per_category_metrics: List[Dict[str, Any]] = []
    for cat, st in sorted(category_stats.items()):
        c_p = st["tp"] / max(1, st["tp"] + st["fp"])
        c_r = st["tp"] / max(1, st["tp"] + st["fn"])
        c_f1 = (2 * c_p * c_r) / max(1e-9, c_p + c_r)
        per_category_metrics.append(
            {
                "category": cat,
                "precision": round(c_p, 4),
                "recall": round(c_r, 4),
                "f1": round(c_f1, 4),
                "support": st["tp"] + st["fn"],
            }
        )

    return {
        "configuration": config_name,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "exact_triplet_accuracy": round(exact_acc, 4),
        "forgery_roc_auc": round(forgery_auc, 4),
        "avg_latency_ms": round(avg_latency_ms, 1),
        "tp": tp_total,
        "fp": fp_total,
        "fn": fn_total,
        "per_category": per_category_metrics,
    }


def run_benchmark_suite() -> Dict[str, Any]:
    manifest_path = PROJECT_ROOT / "data" / "benchmark" / "manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Benchmark manifest not found at {manifest_path}. Run generate_benchmark.py first.")

    with open(manifest_path, "r") as f:
        manifest = json.load(f)

    ablation_configs = [
        {
            "name": "1. Baseline: Naive 3-Way Match Only (No RAG / No Forensics / No Math)",
            "rag_mode": "bm25",
            "enable_forensics": False,
            "enable_deterministic_math": False,
            "enable_rag_entailment": False,
        },
        {
            "name": "2. Ablation A: 3-Way Match + Arithmetic Verifier (No Legal RAG / No Forensics)",
            "rag_mode": "vector",
            "enable_forensics": False,
            "enable_deterministic_math": True,
            "enable_rag_entailment": False,
        },
        {
            "name": "3. Ablation B: 3-Way Match + Hybrid Contract RAG + NLI (No Visual Forensics)",
            "rag_mode": "hybrid",
            "enable_forensics": False,
            "enable_deterministic_math": True,
            "enable_rag_entailment": True,
        },
        {
            "name": "4. VeritasDoc Full System (ELA/Font Forensics + Hybrid RAG + 3-Way Match)",
            "rag_mode": "hybrid",
            "enable_forensics": True,
            "enable_deterministic_math": True,
            "enable_rag_entailment": True,
        },
    ]

    results: List[Dict[str, Any]] = []
    print("=" * 88)
    print("VERITASDOC CAPSTONE BENCHMARK & ABLATION STUDY (N = 30 Contract-PO-Invoice Triplets)")
    print("=" * 88)

    for cfg in ablation_configs:
        res = evaluate_configuration(
            manifest,
            config_name=cfg["name"],
            rag_mode=cfg["rag_mode"],
            enable_forensics=cfg["enable_forensics"],
            enable_deterministic_math=cfg["enable_deterministic_math"],
            enable_rag_entailment=cfg["enable_rag_entailment"],
        )
        results.append(res)
        print(
            f"{res['configuration']:<76} | "
            f"P: {res['precision']:.2%} | R: {res['recall']:.2%} | "
            f"F1: {res['f1_score']:.2%} | Forgery AUC: {res['forgery_roc_auc']:.3f} | "
            f"{res['avg_latency_ms']:.1f}ms/doc"
        )

    output = {
        "num_triplets": len(manifest),
        "ablation_results": results,
        "full_system_per_category": results[-1]["per_category"],
    }

    out_path = PROJECT_ROOT / "data" / "benchmark" / "eval_results.json"
    with open(out_path, "w") as f:
        json.dump(output, f, indent=2)

    print("=" * 88)
    print(f"Saved quantitative benchmark report to {out_path}")
    return output


if __name__ == "__main__":
    run_benchmark_suite()
