"""OpenCV + NumPy vintage photo restoration pipeline.

Steps performed on each uploaded photograph:
1. Border detection & auto-crop of faded white/yellowed scanned edges.
2. Auto-deskewing (clamped to +/- 15 deg to avoid flipping upright photos).
3. Color denoising via cv2.fastNlMeansDenoisingColored.
4. Gray-world white balance & CLAHE contrast enhancement in LAB color space.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import cv2
import numpy as np

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RestorationResult:
    restored_bytes: bytes
    content_type: str
    width: int
    height: int
    cropped: bool
    skew_angle_deg: float
    brightness_before: float
    brightness_after: float
    contrast_before: float
    contrast_after: float

    def to_metrics_dict(self) -> dict[str, float | bool]:
        return {
            "width": float(self.width),
            "height": float(self.height),
            "cropped": self.cropped,
            "skew_angle_deg": round(self.skew_angle_deg, 2),
            "brightness_before": round(self.brightness_before, 2),
            "brightness_after": round(self.brightness_after, 2),
            "contrast_before": round(self.contrast_before, 2),
            "contrast_after": round(self.contrast_after, 2),
        }


def _detect_and_crop_borders(img: np.ndarray, threshold: int = 232) -> tuple[np.ndarray, bool]:
    """Trim faded white or off-white scanner margins while preserving content."""
    h, w = img.shape[:2]
    if h < 40 or w < 40:
        return img, False

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    # Identify pixels meaningfully darker than faded white borders
    # Also check saturation so warm yellowed scanner paper counts as border
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    sat = hsv[:, :, 1]
    content_mask = (gray < threshold) | (sat > 28)

    # Row/column must contain at least 12% content pixels to count as photo interior
    row_frac = content_mask.mean(axis=1)
    col_frac = content_mask.mean(axis=0)
    rows = np.where(row_frac > 0.12)[0]
    cols = np.where(col_frac > 0.12)[0]

    if rows.size == 0 or cols.size == 0:
        return img, False

    top, bottom = int(rows[0]), int(rows[-1]) + 1
    left, right = int(cols[0]), int(cols[-1]) + 1

    new_h = bottom - top
    new_w = right - left
    # Guard against aggressive over-cropping and skip negligible (< 2%) margins
    if new_h < h * 0.45 or new_w < w * 0.45:
        return img, False
    if (top < h * 0.02 and (h - bottom) < h * 0.02) and (
        left < w * 0.02 and (w - right) < w * 0.02
    ):
        return img, False

    return img[top:bottom, left:right].copy(), True


def _estimate_skew_angle(img: np.ndarray, max_abs_angle: float = 15.0) -> float:
    """Estimate small tilt angles using Hough lines on strong photo edges."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150, apertureSize=3)
    min_dim = min(img.shape[:2])
    lines = cv2.HoughLinesP(
        edges,
        rho=1,
        theta=np.pi / 180.0,
        threshold=max(40, int(min_dim * 0.15)),
        minLineLength=max(30, int(min_dim * 0.25)),
        maxLineGap=20,
    )
    if lines is None:
        return 0.0

    angles: list[float] = []
    # OpenCV 4 returns (N, 1, 4) while OpenCV 5 returns (N, 4)
    for line in np.asarray(lines).reshape(-1, 4):
        x1, y1, x2, y2 = line
        dx = float(x2 - x1)
        dy = float(y2 - y1)
        if abs(dx) < 1e-3:
            continue
        angle = float(np.degrees(np.arctan2(dy, dx)))
        if -max_abs_angle <= angle <= max_abs_angle:
            angles.append(angle)

    if len(angles) < 3:
        return 0.0
    median_angle = float(np.median(angles))
    return median_angle if abs(median_angle) >= 0.6 else 0.0


def _rotate_image(img: np.ndarray, angle_deg: float) -> np.ndarray:
    if abs(angle_deg) < 0.6:
        return img
    h, w = img.shape[:2]
    center = (w / 2.0, h / 2.0)
    matrix = cv2.getRotationMatrix2D(center, angle_deg, 1.0)
    return cv2.warpAffine(
        img,
        matrix,
        (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )


def _gray_world_white_balance(img: np.ndarray) -> np.ndarray:
    """Gentle gray-world white balance correction to counter sepia/yellow fading."""
    result = img.astype(np.float32)
    channel_means = result.mean(axis=(0, 1))
    avg_mean = float(channel_means.mean())
    if avg_mean < 1.0:
        return img

    for c in range(3):
        if channel_means[c] > 1.0:
            # Blend 60% toward neutral to retain nostalgic warmth without unnatural casts
            gain = float(np.clip(avg_mean / channel_means[c], 0.80, 1.25))
            blended_gain = 0.40 + 0.60 * gain
            result[:, :, c] = np.clip(result[:, :, c] * blended_gain, 0.0, 255.0)
    return result.astype(np.uint8)


def _enhance_clahe_lab(img: np.ndarray, clip_limit: float = 2.2) -> np.ndarray:
    """Apply CLAHE strictly on the luminance (L) channel in LAB color space."""
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(8, 8))
    l_enhanced = clahe.apply(l_ch)
    merged = cv2.merge((l_enhanced, a_ch, b_ch))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


def restore_photo_bytes(image_bytes: bytes, output_ext: str = ".jpg") -> RestorationResult:
    """Run full OpenCV restoration pipeline on encoded image bytes."""
    if not image_bytes:
        raise ValueError("Empty image payload provided for restoration.")

    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Unable to decode image bytes. Ensure a valid JPEG, PNG, or WebP file.")

    # Measure original luminance statistics
    orig_gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    brightness_before = float(orig_gray.mean())
    contrast_before = float(orig_gray.std())

    # Step 1: Border detection & auto-crop
    cropped_img, was_cropped = _detect_and_crop_borders(img)

    # Step 2: Auto-deskew
    skew_angle = _estimate_skew_angle(cropped_img)
    deskewed = _rotate_image(cropped_img, skew_angle)

    # Step 3: Denoise (adaptive kernel size so small thumbnails stay fast)
    h, w = deskewed.shape[:2]
    if min(h, w) >= 32:
        denoised = cv2.fastNlMeansDenoisingColored(
            deskewed,
            None,
            h=5,
            hColor=5,
            templateWindowSize=7,
            searchWindowSize=15,
        )
    else:
        denoised = deskewed

    # Step 4: White balance + CLAHE in LAB color space
    balanced = _gray_world_white_balance(denoised)
    restored = _enhance_clahe_lab(balanced, clip_limit=2.2)

    restored_gray = cv2.cvtColor(restored, cv2.COLOR_BGR2GRAY)
    brightness_after = float(restored_gray.mean())
    contrast_after = float(restored_gray.std())

    ext = output_ext.lower()
    if ext == ".png":
        ok, encoded = cv2.imencode(".png", restored)
        content_type = "image/png"
    else:
        ok, encoded = cv2.imencode(".jpg", restored, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
        content_type = "image/jpeg"

    if not ok:
        raise RuntimeError("OpenCV failed to encode restored image.")

    return RestorationResult(
        restored_bytes=encoded.tobytes(),
        content_type=content_type,
        width=int(restored.shape[1]),
        height=int(restored.shape[0]),
        cropped=was_cropped,
        skew_angle_deg=skew_angle,
        brightness_before=brightness_before,
        brightness_after=brightness_after,
        contrast_before=contrast_before,
        contrast_after=contrast_after,
    )
