# 🛡️ VeritasDoc: Automated Contract, Invoice & Financial Compliance Auditor

**VeritasDoc** is an end-to-end multimodal Document AI capstone project that detects **invoice forgery**, extracts **layout-grounded structured tables with bounding boxes**, and performs **Cross-Document 3-Way Match & Hybrid Legal RAG Entailment** across Master Service Agreements (MSAs), Purchase Orders (POs), and Vendor Invoices.

---

## ✨ Key Technical Highlights

1. **Visual & Digital Document Forensics (`src/forensics/`)**
   - **Error Level Analysis (ELA) & Local Laplacian Noise Variance:** Detects spliced or overwritten invoice amounts by analyzing high-frequency JPEG re-compression residuals and localized z-score divergence.
   - **Copy-Move Forgery Detection (CMFD):** Uses dense `ORB` keypoint matching with spatial distance filtering to catch cloned digits or signatures.
   - **PDF Stream & Font Subset Audit:** Inspects PDF XRef metadata (`Producer`/`Creator` flags such as Photoshop/Canva, creation vs. modification timestamp drift) and injected font mismatches.
2. **Layout-Aware Structured Extraction with Bounding-Box Grounding (`src/extraction/`)**
   - Parses PDFs at 150-DPI spatial resolution into strict `Pydantic v2` canonical schemas (`MasterContract`, `PurchaseOrder`, `InvoiceDocument`) while preserving exact `[x0, y0, x1, y1]` page coordinates for every line item and clause.
3. **Hybrid Legal RAG & 3-Way Match Compliance Engine (`src/auditor/`)**
   - **Reciprocal Rank Fusion (RRF) Hybrid Retrieval:** Combines **BM25 Sparse Retrieval** with **Subword N-Gram Vector Cosine Similarity** to retrieve governing contract clauses.
   - **NLI Clause Entailment Verifier:** Detects contradictions in payment terms (`Net-15` vs `Net-45`), overdue late fee caps (`4.5%` vs `1.5%`), and tax rate ceilings (`12.5%` vs `8.5%`).
   - **3-Way Reconciliation & Split-Invoice Smurfing Detection:** Flags rate-card overbilling, PO quantity inflation, phantom SKUs, arithmetic errors, and split-invoice threshold evasion across historical invoices.
4. **Quantitative Capstone Benchmark & Ablation Suite (`scripts/run_eval.py`)**
   - Evaluates 30 synthetic ground-truth `(Contract, PO, Invoice)` triplets across 4 ablation configurations, reporting Precision, Recall, F1-Score, Forgery ROC-AUC, and per-doc latency.

---

## 🚀 Quickstart

```bash
cd "/Users/abhayjana/Documents/Portfolio Projects/New Project/VeritasDoc"

# 1. Generate the 6 interactive demo scenarios and 30 benchmark triplets
.venv/bin/python scripts/generate_benchmark.py

# 2. Run the Capstone Evaluation & Ablation Benchmark Suite
.venv/bin/python scripts/run_eval.py

# 3. Launch the Interactive Streamlit Audit Workbench
.venv/bin/streamlit run app.py
```

---

## 📂 Repository Structure

```text
VeritasDoc/
├── app.py                                      # Interactive Streamlit Audit Workbench UI
├── requirements.txt                            # Project dependencies
├── data/
│   ├── samples/                                # 6 interactive demo scenarios (compliant, overbilling, forgery, etc.)
│   └── benchmark/                              # 30 ground-truth triplets + eval_results.json
├── src/
│   ├── schemas.py                              # Canonical Pydantic v2 data models & bounding boxes
│   ├── pipeline.py                             # End-to-end VeritasAuditPipeline orchestrator
│   ├── forensics/
│   │   ├── ela_detector.py                     # Error Level Analysis (ELA) & noise residual z-score detector
│   │   └── pdf_metadata.py                     # Copy-Move ORB detector & PDF metadata/font forensics
│   ├── extraction/
│   │   └── layout_extractor.py                 # 150-DPI layout-grounded PDF parser & VLM schema extractor
│   └── auditor/
│       ├── contract_rag.py                     # Hybrid BM25 + TF-IDF Vector RRF retrieval & NLI entailment
│       └── three_way_match.py                  # 3-Way Match, Rate-Card, Arithmetic & Split-Invoice auditor
├── scripts/
│   ├── generate_benchmark.py                   # Synthetic PDF triplet & pixel-splice forgery generator
│   └── run_eval.py                             # Quantitative Ablation & Per-Category F1/ROC-AUC harness
└── notebooks/
    └── VeritasDoc_Colab_GPU_Training.ipynb     # Google Colab T4 notebook for Dual-Stream CNN & Qwen2-VL
```
