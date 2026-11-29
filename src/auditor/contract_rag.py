"""
Hybrid Legal Contract RAG (BM25 Sparse + Dense TF-IDF/N-gram Vector Fusion via Reciprocal Rank Fusion)
and Natural Language Inference (NLI) Cross-Document Clause Entailment Verifier.
Implemented in pure NumPy + rank_bm25 (zero scipy/scikit-learn dependency to keep serverless bundle lightweight).
"""
from __future__ import annotations

import math
import re
from collections import Counter
from typing import Dict, List, Tuple
import numpy as np
from rank_bm25 import BM25Okapi

from src.schemas import ContractClause, MasterContract


class PureNumpyTfidf:
    """
    Lightweight pure-NumPy word & n-gram (1..3) TF-IDF vectorizer with sublinear TF
    and L2 normalization—replacing scikit-learn's TfidfVectorizer (~146 MB with scipy).
    """

    def __init__(self, ngram_range: Tuple[int, int] = (1, 3)) -> None:
        self.min_n, self.max_n = ngram_range
        self.vocab: Dict[str, int] = {}
        self.idf: np.ndarray = np.array([], dtype=np.float64)

    def _extract_ngrams(self, text: str) -> List[str]:
        tokens = [tok for tok in re.split(r"\W+", text.lower()) if len(tok) > 1]
        ngrams: List[str] = []
        n_tok = len(tokens)
        for n in range(self.min_n, self.max_n + 1):
            for i in range(n_tok - n + 1):
                ngrams.append(" ".join(tokens[i : i + n]))
        return ngrams

    def fit_transform(self, texts: List[str]) -> np.ndarray:
        doc_ngrams = [self._extract_ngrams(t) for t in texts]
        df_counts: Counter = Counter()
        for ngs in doc_ngrams:
            for term in set(ngs):
                df_counts[term] += 1

        self.vocab = {term: idx for idx, term in enumerate(sorted(df_counts.keys()))}
        n_docs = len(texts)
        n_terms = len(self.vocab)
        if n_terms == 0:
            return np.zeros((n_docs, 1), dtype=np.float64)

        self.idf = np.zeros(n_terms, dtype=np.float64)
        for term, idx in self.vocab.items():
            self.idf[idx] = math.log((1.0 + n_docs) / (1.0 + df_counts[term])) + 1.0

        return self._encode(doc_ngrams)

    def transform(self, texts: List[str]) -> np.ndarray:
        doc_ngrams = [self._extract_ngrams(t) for t in texts]
        return self._encode(doc_ngrams)

    def _encode(self, doc_ngrams: List[List[str]]) -> np.ndarray:
        n_docs = len(doc_ngrams)
        n_terms = max(1, len(self.vocab))
        mat = np.zeros((n_docs, n_terms), dtype=np.float64)
        if not self.vocab:
            return mat

        for d_idx, ngs in enumerate(doc_ngrams):
            counts = Counter(ngs)
            for term, count in counts.items():
                t_idx = self.vocab.get(term)
                if t_idx is not None and count > 0:
                    # Sublinear TF: 1 + log(tf)
                    tf = 1.0 + math.log(count)
                    mat[d_idx, t_idx] = tf * self.idf[t_idx]

            norm = float(np.linalg.norm(mat[d_idx]))
            if norm > 1e-12:
                mat[d_idx] /= norm
        return mat


class HybridContractRAG:
    """
    Indexes clauses from a Master Service Agreement (MSA) and performs
    Hybrid Retrieval (BM25 + N-gram TF-IDF Vector Cosine Similarity via Reciprocal Rank Fusion)
    plus NLI Contradiction Scoring.
    """

    def __init__(self, contract: MasterContract, rrf_k: int = 15) -> None:
        self.contract = contract
        self.clauses: List[ContractClause] = contract.clauses
        self.rrf_k = rrf_k

        self.corpus_texts = [
            f"{c.clause_id} {c.category} {c.title}: {c.text}" for c in self.clauses
        ]
        self.tokenized_corpus = [self._tokenize(t) for t in self.corpus_texts]

        if self.corpus_texts:
            self.bm25 = BM25Okapi(self.tokenized_corpus)
            self.vectorizer = PureNumpyTfidf(ngram_range=(1, 3))
            self.tfidf_matrix = self.vectorizer.fit_transform(self.corpus_texts)
        else:
            self.bm25 = None
            self.vectorizer = None
            self.tfidf_matrix = None

    @staticmethod
    def _tokenize(text: str) -> List[str]:
        return [tok for tok in re.split(r"\W+", text.lower()) if len(tok) > 1]

    def retrieve(
        self, query: str, top_k: int = 2, mode: str = "hybrid"
    ) -> List[Tuple[ContractClause, float]]:
        """
        Retrieves top-k relevant contract clauses using:
        - 'hybrid': Reciprocal Rank Fusion of BM25 + Vector similarity
        - 'bm25': Sparse BM25 only (for ablation studies)
        - 'vector': Dense TF-IDF n-gram cosine similarity only (for ablation studies)
        """
        if not self.clauses or self.bm25 is None or self.vectorizer is None or self.tfidf_matrix is None:
            return []

        n = len(self.clauses)
        bm25_scores = np.array(self.bm25.get_scores(self._tokenize(query)), dtype=np.float64)
        q_vec = self.vectorizer.transform([query])  # Shape (1, V), L2-normalized
        vec_scores = (self.tfidf_matrix @ q_vec.T).flatten()

        if mode == "bm25":
            final_scores = bm25_scores
        elif mode == "vector":
            final_scores = vec_scores
        else:
            # Reciprocal Rank Fusion (RRF)
            bm25_ranks = np.argsort(np.argsort(-bm25_scores)) + 1
            vec_ranks = np.argsort(np.argsort(-vec_scores)) + 1
            rrf_scores = (1.0 / (self.rrf_k + bm25_ranks)) + (1.0 / (self.rrf_k + vec_ranks))
            q_low = query.lower()
            cat_boost = np.array(
                [0.05 if c.category.lower() in q_low else 0.0 for c in self.clauses]
            )
            final_scores = rrf_scores + cat_boost

        top_indices = np.argsort(-final_scores)[: min(top_k, n)]
        return [(self.clauses[idx], round(float(final_scores[idx]), 4)) for idx in top_indices]

    def evaluate_clause_entailment(
        self, invoice_claim: str, clause: ContractClause
    ) -> Tuple[str, float, str]:
        """
        Evaluates whether an invoice claim ENTAILS, is NEUTRAL to, or CONTRADICTS
        a retrieved Master Contract clause.
        Returns (label, contradiction_probability, explanation).
        """
        claim_low = invoice_claim.lower()
        clause_low = clause.text.lower()

        # 1. Payment Terms Entailment (Net-X days)
        inv_net = re.search(r"net-(\d+)", claim_low)
        msa_net = re.search(r"net-(\d+)", clause_low)
        if inv_net and msa_net:
            inv_days = int(inv_net.group(1))
            msa_days = int(msa_net.group(1))
            if inv_days < msa_days:
                return (
                    "CONTRADICTION",
                    0.97,
                    f"Invoice accelerates payment schedule to Net-{inv_days}, violating {clause.clause_id} mandate of Net-{msa_days} days.",
                )
            return ("ENTAILMENT", 0.04, f"Payment terms Net-{inv_days} comply with Net-{msa_days}.")

        # 2. Late Fee Entailment (% per month)
        inv_fee = re.search(r"late\s*fee.*?(\d+(?:\.\d+)?)%", claim_low)
        msa_fee = re.search(r"not\s+to\s+exceed\s+(\d+(?:\.\d+)?)%", clause_low)
        if inv_fee and msa_fee:
            inv_pct = float(inv_fee.group(1))
            msa_pct = float(msa_fee.group(1))
            if inv_pct > msa_pct + 1e-4:
                return (
                    "CONTRADICTION",
                    0.96,
                    f"Invoice claims {inv_pct}% late fee penalty, exceeding {clause.clause_id} contractual cap of {msa_pct}%.",
                )
            return ("ENTAILMENT", 0.05, f"Late fee {inv_pct}% is within {msa_pct}% cap.")

        # 3. Tax / Surcharge Rate Entailment
        inv_tax = re.search(r"tax.*?(\d+(?:\.\d+)?)%", claim_low)
        msa_tax = re.search(r"tax\s+rate\s+shall\s+not\s+exceed\s+(\d+(?:\.\d+)?)%", clause_low)
        if inv_tax and msa_tax:
            inv_t = float(inv_tax.group(1))
            msa_t = float(msa_tax.group(1))
            if inv_t > msa_t + 1e-4:
                return (
                    "CONTRADICTION",
                    0.94,
                    f"Invoice applies {inv_t}% tax/surcharge, violating {clause.clause_id} maximum threshold of {msa_t}%.",
                )

        return ("NEUTRAL", 0.12, "No direct numerical clause contradiction found.")
