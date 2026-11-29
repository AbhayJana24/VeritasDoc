# 🛡️ VeritasDoc: Automated Contract, Invoice & Financial Compliance Auditor

**VeritasDoc** is an end-to-end multimodal Document AI & FinTech compliance workbench that detects **visual & digital invoice forgery**, extracts **150-DPI layout-grounded structured tables with bounding boxes**, and performs **Cross-Document 3-Way Match & Hybrid Legal RAG Entailment** across Master Service Agreements (MSAs), Purchase Orders (POs), and Vendor Invoices.

---

## ✨ Key Technical Highlights

1. **Visual & Digital Document Forensics (`src/forensics/`)**
   - **Error Level Analysis (ELA) & Local Laplacian Noise Variance:** Detects spliced or overwritten invoice amounts by analyzing high-frequency JPEG re-compression residuals and localized z-score divergence (`σ`).
   - **Copy-Move Forgery Detection (CMFD):** Uses dense `ORB` keypoint matching with spatial distance filtering to catch cloned digits or signatures.
   - **PDF Stream & Font Subset Audit:** Inspects PDF XRef metadata (`Producer`/`Creator` flags such as Photoshop/Canva, creation vs. modification timestamp drift) and injected font mismatches.
2. **Layout-Aware Structured Extraction with Bounding-Box Grounding (`src/extraction/`)**
   - Parses PDFs at 150-DPI spatial resolution into strict `Pydantic v2` canonical schemas (`MasterContract`, `PurchaseOrder`, `InvoiceDocument`) while preserving exact `[x0, y0, x1, y1]` page coordinates for every line item and clause.
3. **Hybrid Legal RAG & 3-Way Match Compliance Engine (`src/auditor/`)**
   - **Reciprocal Rank Fusion (RRF) Hybrid Retrieval:** Combines **BM25 Sparse Retrieval** with **Pure-NumPy Subword N-Gram TF-IDF Cosine Similarity** to retrieve governing contract clauses with a lightweight serverless footprint.
   - **NLI Clause Entailment Verifier:** Detects contradictions in payment terms (`Net-15` vs `Net-45`), overdue late fee caps (`4.5%` vs `1.5%`), and tax rate ceilings (`12.5%` vs `8.5%`).
   - **3-Way Reconciliation & Split-Invoice Smurfing Detection:** Flags rate-card overbilling, PO quantity inflation, phantom SKUs, arithmetic errors, and split-invoice threshold evasion across historical invoices.
4. **Interactive Minimalist Web Workbench (`server.py` + `frontend/`)**
   - FastAPI backend paired with a responsive, user-friendly frontend featuring 1-click visual scenario cards, Plain-English Executive Summary banners, numbered `#1`/`#2` SVG bounding-box callout pins, side-by-side **Forgery X-Ray (ELA Heatmap)** comparison, and multi-document preview tabs (**Invoice**, **Purchase Order**, **Master Contract**).

---

## 📊 Quantitative Ablation Benchmark (`N = 30` Triplets)

| System Configuration | Precision | Recall | F1-Score | Forgery ROC-AUC | Avg Latency |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **1. Baseline:** Naive 3-Way Match Only | 100.00% | 33.33% | 50.00% | 0.500 | 126.8 ms |
| **2. Ablation A:** 3-Way Match + Arithmetic Verifier | 100.00% | 50.00% | 66.67% | 0.500 | 122.6 ms |
| **3. Ablation B:** 3-Way Match + Hybrid Contract RAG + NLI | 100.00% | 83.33% | 90.91% | 0.500 | 124.7 ms |
| **4. VeritasDoc Full System (ELA/Font Forensics + Hybrid RAG + 3-Way Match)** | **100.00%** | **100.00%** | **100.00%** | **1.000** | **124.4 ms** |

---

## 🚀 Quickstart

```bash
# 1. Create virtual environment & install lightweight dependencies
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. (Optional) Regenerate the 6 demo scenarios & 30 benchmark triplets and run evaluation
.venv/bin/python scripts/generate_benchmark.py
.venv/bin/python scripts/run_eval.py

# 3. Launch the FastAPI & Minimalist Web Workbench on http://127.0.0.1:8080
.venv/bin/uvicorn server:app --reload --port 8080
```

---

## 📂 Repository Structure

```text
VeritasDoc/
├── server.py                                   # FastAPI backend API & static frontend host
├── frontend/
│   ├── index.html                              # User-friendly Audit Workbench UI
│   ├── styles.css                              # Light/Dark minimalist design system
│   └── app.js                                  # Interactive SVG bounding-box & Forgery X-Ray controller
├── requirements.txt                            # Lightweight production dependencies (<250 MB)
├── vercel.json                                 # Serverless deployment configuration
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
│       ├── contract_rag.py                     # Hybrid BM25 + Pure-NumPy TF-IDF RRF retrieval & NLI entailment
│       └── three_way_match.py                  # 3-Way Match, Rate-Card, Arithmetic & Split-Invoice auditor
├── scripts/
│   ├── generate_benchmark.py                   # Synthetic PDF triplet & pixel-splice forgery generator
│   └── run_eval.py                             # Quantitative Ablation & Per-Category F1/ROC-AUC harness
├── tests/
│   └── test_pipeline.py                        # End-to-end unit tests across all 6 audit scenarios
└── notebooks/
    └── VeritasDoc_Colab_GPU_Training.ipynb     # Google Colab T4 notebook for Dual-Stream CNN & Qwen2-VL
```
