"""
Error Level Analysis (ELA) and Local High-Frequency Noise Variance Detector
for visual document & invoice forgery forensics.
"""
from __future__ import annotations

import io
from typing import List, Tuple
import cv2
import numpy as np
from PIL import Image

from src.schemas import BoundingBox, ForensicsRegion


class ELADetector:
    """
    Detects pixel-level splicing, digital pasting, and font overwrite tampering on
    scanned or rasterized documents using multi-scale Error Level Analysis (ELA)
    and block-wise high-frequency residual z-scores.
    """

    def __init__(
        self,
        jpeg_quality: int = 88,
        scale_multiplier: float = 18.0,
        zscore_threshold: float = 4.3,
        min_region_area: int = 120,
    ) -> None:
        self.jpeg_quality = jpeg_quality
        self.scale_multiplier = scale_multiplier
        self.zscore_threshold = zscore_threshold
        self.min_region_area = min_region_area

    def analyze_image(
        self, pil_image: Image.Image, page_num: int = 0
    ) -> Tuple[np.ndarray, float, float, List[ForensicsRegion]]:
        """
        Runs ELA + Local Compression Artifact inconsistency analysis on a document page.

        Returns:
            heatmap_rgb: RGB numpy image overlaying the ELA anomaly heatmap on the document
            max_patch_zscore: Highest regional anomaly z-score
            mean_ela_error: Global average ELA residual
            suspicious_regions: List of bounding boxes where splicing/tampering was detected
        """
        rgb_img = pil_image.convert("RGB")
        orig_np = np.array(rgb_img, dtype=np.float32)
        h, w, _ = orig_np.shape

        # 1. Re-compress at reference JPEG quality
        buf = io.BytesIO()
        rgb_img.save(buf, format="JPEG", quality=self.jpeg_quality)
        buf.seek(0)
        recompressed_img = Image.open(buf).convert("RGB")
        recomp_np = np.array(recompressed_img, dtype=np.float32)

        # 2. Compute absolute pixel-level residual and high-frequency residual gradient
        diff = np.abs(orig_np - recomp_np)
        diff_gray = np.mean(diff, axis=2)

        # Also check local Laplacian noise variance inconsistency (catches pasted clean patches on noisy scans)
        gray_orig = cv2.cvtColor(orig_np.astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
        laplacian = np.abs(cv2.Laplacian(gray_orig, cv2.CV_32F, ksize=3))

        # Suppress natural uniform text edge spikes by normalizing ELA residual against local edge energy
        edge_energy = cv2.GaussianBlur(laplacian, (15, 15), 0) + 1.0
        ela_ratio = cv2.GaussianBlur(diff_gray, (9, 9), 0) / np.sqrt(edge_energy)

        # 3. Compute 16x16 block statistics over document body (excluding top solid header banner y < 14% height)
        body_mask = np.ones_like(ela_ratio, dtype=np.float32)
        body_mask[: int(h * 0.14), :] = 0.0
        ela_body = ela_ratio * body_mask

        block_map = cv2.resize(ela_body, (max(w // 8, 16), max(h // 8, 16)), interpolation=cv2.INTER_AREA)
        mean_val = float(np.mean(block_map))
        # Enforce a minimum noise floor (0.38) so clean vector PDFs with zero background noise don't divide by ~0
        std_val = max(float(np.std(block_map)), 0.38)
        z_map = (block_map - mean_val) / std_val
        max_zscore = float(np.max(z_map))

        # Upsample Z-score map back to image resolution
        z_full = cv2.resize(z_map, (w, h), interpolation=cv2.INTER_CUBIC)

        # 4. Create visual ELA heatmap overlay
        scaled_ela = np.clip(diff_gray * self.scale_multiplier, 0, 255).astype(np.uint8)
        heatmap_color = cv2.applyColorMap(scaled_ela, cv2.COLORMAP_INFERNO)
        heatmap_rgb = cv2.cvtColor(heatmap_color, cv2.COLOR_BGR2RGB)
        blended = cv2.addWeighted(orig_np.astype(np.uint8), 0.42, heatmap_rgb, 0.58, 0)

        # 5. Segment high-anomaly regions if z-score exceeds threshold
        suspicious_regions: List[ForensicsRegion] = []
        binary_mask = (z_full > self.zscore_threshold).astype(np.uint8) * 255
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 9))
        closed_mask = cv2.morphologyEx(binary_mask, cv2.MORPH_CLOSE, kernel)

        contours, _ = cv2.findContours(closed_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            x, y, cw, ch = cv2.boundingRect(cnt)
            area = cw * ch
            if area < self.min_region_area or area > (w * h * 0.35):
                continue

            roi_z = float(np.max(z_full[y : y + ch, x : x + cw]))
            if roi_z < self.zscore_threshold + 0.4:
                continue

            bbox = BoundingBox(
                page=page_num,
                x0=float(x),
                y0=float(y),
                x1=float(x + cw),
                y1=float(y + ch),
                label=f"ELA Anomaly (z={roi_z:.1f})",
                confidence=min(0.99, float(0.55 + (roi_z - self.zscore_threshold) * 0.12)),
            )
            suspicious_regions.append(
                ForensicsRegion(
                    bbox=bbox,
                    anomaly_score=round(roi_z, 2),
                    method="ELA",
                    description=(
                        f"Localized compression & noise residual divergence (z={roi_z:.2f}σ) "
                        f"at [{x}, {y}, {x+cw}, {y+ch}] indicating potential digital splice or amount overwrite."
                    ),
                )
            )
            # Draw high-visibility bounding box on blended heatmap
            cv2.rectangle(blended, (x, y), (x + cw, y + ch), (0, 255, 180), 2)

        suspicious_regions.sort(key=lambda r: r.anomaly_score, reverse=True)
        return blended, round(max_zscore, 2), round(float(np.mean(diff_gray)), 3), suspicious_regions[:5]
