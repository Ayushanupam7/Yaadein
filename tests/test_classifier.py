"""Tests for scikit-learn occasion classifier and PyTorch/HF graceful fallback."""

from __future__ import annotations

from unittest.mock import patch

from backend.schemas.api_schemas import VALID_OCCASIONS
from backend.services.classifier import OccasionClassifierService


def test_sklearn_classifier_predicts_festival_and_travel() -> None:
    service = OccasionClassifierService(use_torch=False)
    festival = service.predict("Diwali diyas rangoli fireworks celebration on terrace")
    travel = service.predict("Winter train trip to Shimla snow mountains vacation")

    assert festival.occasion == "Festival"
    assert festival.backend_used == "sklearn"
    assert festival.occasion in VALID_OCCASIONS
    assert travel.occasion == "Travel"
    assert travel.confidence > 0.25


def test_classifier_falls_back_gracefully_when_torch_unavailable() -> None:
    service = OccasionClassifierService(use_torch=True)
    with patch.object(
        service.torch_model,
        "predict",
        side_effect=RuntimeError("CUDA / weights unavailable"),
    ):
        result = service.predict("Ananya wedding ceremony garland mandap milestone")

    assert result.backend_used == "sklearn-fallback"
    assert result.occasion == "Milestone"
    assert result.confidence > 0.0
