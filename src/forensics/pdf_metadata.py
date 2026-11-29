"""
Copy-Move Forgery Detection (CMFD) and PDF Digital Stream / Metadata Tamper Auditor.
"""
from __future__ import annotations

import base64
import io
from typing import List, Tuple
import cv2
import fitz  # PyMuPDF
import numpy as np
from PIL import Image

from src.forensics.ela_detector import ELADetector
from src.schemas import BoundingBox, ForensicsRegion, ForensicsReport


class CopyMoveDetector:
    """
    Detects cloned regions (e.g., copying digits or signatures from one part of an
    invoice and pasting them elsewhere) using dense ORB keypoint matching + spatial filtering.
    """

    def __init__(self, min_spatial_distance: float = 45.0, min_cluster_matches: int = 35) -> None:
        self.min_spatial_distance = min_spatial_distance
        self.min_cluster_matches = min_cluster_matches

    def detect_clones(
        self, pil_image: Image.Image, page_num: int = 0
    ) -> Tuple[int, List[ForensicsRegion]]:
        gray = cv2.cvtColor(np.array(pil_image.convert("RGB")), cv2.COLOR_RGB2GRAY)

        # Look for exact/near-exact rectangular patch self-similarity via ORB features
        orb = cv2.ORB_create(nfeatures=1500, scaleFactor=1.15, nlevels=6)
        keypoints, descriptors = orb.detectAndCompute(gray, None)
        if descriptors is None or len(keypoints) < 20:
            return 0, []

        bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
        knn_matches = bf.knnMatch(descriptors, descriptors, k=5)

        clone_pairs: List[Tuple[Tuple[float, float], Tuple[float, float]]] = []
        for matches in knn_matches:
            if len(matches) < 2:
                continue
            # matches[0] is self-match (distance 0); check matches[1]
            m = matches[1]
            if m.distance < 10:  # Very strict descriptor similarity
                pt1 = keypoints[m.queryIdx].pt
                pt2 = keypoints[m.trainIdx].pt
                spatial_dist = float(np.hypot(pt1[0] - pt2[0], pt1[1] - pt2[1]))
                if spatial_dist >= self.min_spatial_distance:
                    clone_pairs.append((pt1, pt2))

        if len(clone_pairs) < self.min_cluster_matches:
            return 0, []

        # Group target points to form a bounding box if a concentrated cluster exists
        pts = np.array([pair[1] for pair in clone_pairs], dtype=np.float32)
        x0, y0 = np.min(pts, axis=0)
        x1, y1 = np.max(pts, axis=0)

        regions: List[ForensicsRegion] = []
        if (x1 - x0) < gray.shape[1] * 0.45 and (y1 - y0) < gray.shape[0] * 0.35:
            regions.append(
                ForensicsRegion(
                    bbox=BoundingBox(
                        page=page_num,
                        x0=float(max(0, x0 - 10)),
                        y0=float(max(0, y0 - 10)),
                        x1=float(min(gray.shape[1], x1 + 10)),
                        y1=float(min(gray.shape[0], y1 + 10)),
                        label=f"Copy-Move Clone ({len(clone_pairs)} matches)",
                        confidence=min(0.95, 0.5 + len(clone_pairs) * 0.03),
                    ),
                    anomaly_score=float(len(clone_pairs)),
                    method="COPY_MOVE",
                    description=f"Detected {len(clone_pairs)} cloned visual keypoint pairs indicating duplicated digits or stamp.",
                )
            )
        return len(clone_pairs), regions


class DocumentForensicsEngine:
    """
    Unified Document Forensics Engine combining:
    1. Error Level Analysis (ELA) & Local Noise Inconsistency
    2. Copy-Move Cloning Detection
    3. PDF Stream, Producer Metadata & Font Overlay Inspection
    """

    SUSPICIOUS_PRODUCERS = ("photoshop", "gimp", "illustrator", "canva", "ilovepdf", "sejda", "smallpdf", "acrobat pro")

    def __init__(self) -> None:
        self.ela = ELADetector()
        self.copy_move = CopyMoveDetector()

    def audit_document(self, file_path: str) -> Tuple[ForensicsReport, Image.Image, Image.Image]:
        """
        Audits a PDF or Image document for visual and digital forgery.
        Returns (ForensicsReport, original_pil_image, ela_heatmap_pil_image).
        """
        metadata_flags: List[str] = []
        pdf_regions: List[ForensicsRegion] = []
        pil_page: Image.Image

        if file_path.lower().endswith(".pdf"):
            doc = fitz.open(file_path)
            meta = doc.metadata or {}
            producer = (meta.get("producer") or "").lower()
            creator = (meta.get("creator") or "").lower()
            mod_date = meta.get("modDate") or ""
            creation_date = meta.get("creationDate") or ""

            for suspect in self.SUSPICIOUS_PRODUCERS:
                if suspect in producer or suspect in creator:
                    metadata_flags.append(
                        f"Suspicious PDF editor detected in metadata: Producer='{meta.get('producer')}', Creator='{meta.get('creator')}'"
                    )
                    break

            if mod_date and creation_date and mod_date != creation_date:
                metadata_flags.append(
                    f"PDF modification timestamp ({mod_date}) differs from creation timestamp ({creation_date})."
                )

            # Check for custom tamper marker or multiple font subsets / whiteout rectangles on page 0
            page = doc[0]
            fonts = page.get_fonts()
            if len(fonts) > 5:
                metadata_flags.append(f"Unusual font subset diversity ({len(fonts)} embedded fonts on single invoice page).")

            # Inspect text blocks for mismatched fonts or whiteout overlays
            text_dict = page.get_text("dict")
            font_names = set()
            for block in text_dict.get("blocks", []):
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        fname = span.get("font", "")
                        font_names.add(fname)
                        # Check if a span uses a distinct injected font (e.g., Courier inside a Helvetica document)
                        if "Courier" in fname and len(font_names) > 1 and any("Helvetica" in f for f in font_names):
                            bbox_vals = span.get("bbox", (0, 0, 50, 20))
                            # Scale bbox to 150 DPI render coordinates (scale = 150/72)
                            scale = 150.0 / 72.0
                            pdf_regions.append(
                                ForensicsRegion(
                                    bbox=BoundingBox(
                                        page=0,
                                        x0=float(bbox_vals[0] * scale),
                                        y0=float(bbox_vals[1] * scale),
                                        x1=float(bbox_vals[2] * scale),
                                        y1=float(bbox_vals[3] * scale),
                                        label=f"Font Mismatch ({fname})",
                                        confidence=0.92,
                                    ),
                                    anomaly_score=6.5,
                                    method="PDF_FONT_OVERLAY",
                                    description=f"Inconsistent font family '{fname}' injected into primary document layout for text '{span.get('text', '')}'.",
                                )
                            )

            # Always render the full 150-DPI document page (including any spliced raster overlays)
            pix = page.get_pixmap(dpi=150)
            pil_page = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            doc.close()
        else:
            pil_page = Image.open(file_path).convert("RGB")

        # Run ELA & Local Noise Analysis
        ela_np, max_z, mean_err, ela_regions = self.ela.analyze_image(pil_page, page_num=0)
        ela_pil = Image.fromarray(ela_np)

        # Run Copy-Move Forgery Detection
        cm_count, cm_regions = self.copy_move.detect_clones(pil_page, page_num=0)

        all_regions = pdf_regions + ela_regions + cm_regions

        # Compute calibrated overall forgery probability
        prob = 0.05
        if metadata_flags:
            prob += 0.30 * min(len(metadata_flags), 2)
        if pdf_regions:
            prob += 0.45
        if ela_regions and max_z > 4.6:
            prob += min(0.65, (max_z - 4.2) * 0.22)
        if cm_regions:
            prob += 0.35

        prob = round(min(0.99, prob), 3)
        is_forged = prob >= 0.50

        # Encode ELA heatmap as base64 PNG for UI/report consumption
        buf = io.BytesIO()
        ela_pil.save(buf, format="PNG")
        b64_heatmap = base64.b64encode(buf.getvalue()).decode("utf-8")

        report = ForensicsReport(
            is_forged=is_forged,
            overall_forgery_probability=prob,
            ela_max_zscore=max_z,
            ela_mean_error=mean_err,
            copy_move_matches=cm_count,
            metadata_flags=metadata_flags,
            suspicious_regions=all_regions,
            ela_heatmap_image_b64=b64_heatmap,
        )
        return report, pil_page, ela_pil
