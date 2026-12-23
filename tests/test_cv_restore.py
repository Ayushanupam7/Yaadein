"""Tests for OpenCV vintage photo restoration pipeline."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from backend.services.cv_restore import restore_photo_bytes
from tests.conftest import make_synthetic_vintage_jpeg


def test_restore_crops_white_scanner_borders() -> None:
    raw = make_synthetic_vintage_jpeg(width=240, height=180, border=30, with_border=True)
    result = restore_photo_bytes(raw, output_ext=".jpg")

    assert result.cropped is True
    assert result.width < 300
    assert result.height < 240
    assert len(result.restored_bytes) > 0
    assert result.content_type == "image/jpeg"


def test_restore_enhances_contrast_and_decodes_cleanly() -> None:
    raw = make_synthetic_vintage_jpeg(width=200, height=160, with_border=False)
    result = restore_photo_bytes(raw, output_ext=".png")

    arr = np.frombuffer(result.restored_bytes, dtype=np.uint8)
    decoded = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    assert decoded is not None
    assert decoded.shape[1] == result.width
    assert decoded.shape[0] == result.height
    assert result.content_type == "image/png"
    assert result.contrast_after >= result.contrast_before * 0.9


def test_restore_rejects_invalid_bytes() -> None:
    with pytest.raises(ValueError, match="Unable to decode"):
        restore_photo_bytes(b"not-a-valid-image")
