"""Occasion ML classifier combining a scikit-learn baseline with optional PyTorch/HF inference.

Gracefully falls back to the scikit-learn TF-IDF + LogisticRegression model when
PyTorch, Hugging Face Transformers, GPU, or model weights are unavailable locally.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from backend.schemas.api_schemas import VALID_OCCASIONS

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ClassificationResult:
    occasion: str
    confidence: float
    backend_used: str  # "sklearn" | "torch-hf" | "sklearn-fallback"
    probabilities: dict[str, float] = field(default_factory=dict)


# Balanced seed training corpus for the zero-cold-start scikit-learn baseline
SEED_TRAINING_SAMPLES: list[tuple[str, str]] = [
    # Festival
    ("diwali lights diyas rangoli terrace sweets fireworks evening", "Festival"),
    ("holi colors gulal courtyard dancing laughter water balloons", "Festival"),
    ("eid celebration sheer khurma new kurta family feast mosque", "Festival"),
    ("durga puja pandal dhak drums saree evening lamps", "Festival"),
    ("navratri garba dandiya night lights festive clothes", "Festival"),
    ("christmas tree ornaments dinner gifts carols winter celebration", "Festival"),
    ("pongal harvest rangoli sugarcane family gathering morning festival", "Festival"),
    # Travel
    ("shimla train trip mountains snow vacation family suitcase", "Travel"),
    ("goa beach sunset road trip waves coconut palms holiday", "Travel"),
    ("jaipur fort palace sightseeing camera tourists rajasthan tour", "Travel"),
    ("kerala backwaters houseboat river palm trees journey", "Travel"),
    ("varanasi ghats boat ride temple sunrise travel adventure", "Travel"),
    ("darjeeling tea garden hills toy train mist vacation", "Travel"),
    ("summer road trip highway mountains lake camping tent", "Travel"),
    # Childhood
    ("learning to ride bicycle park scraped knee first cycle", "Childhood"),
    ("school uniform backpack first day nursery classroom drawing", "Childhood"),
    ("kids playing cricket gulli street bat ball summer holidays", "Childhood"),
    ("baby crawling living room toddler smile toy blocks", "Childhood"),
    ("children flying kites rooftop afternoon cartoon lunchbox", "Childhood"),
    ("siblings laughing sandbox swing playground childhood memory", "Childhood"),
    ("grandmother feeding mango summer afternoon kids veranda", "Childhood"),
    # Portrait
    ("formal studio portrait smiling camera black and white photo", "Portrait"),
    ("grandparents portrait wooden frame vintage headshot couple", "Portrait"),
    ("family group portrait living room sofa formal pose", "Portrait"),
    ("solo black and white portrait saree suit studio backdrop", "Portrait"),
    ("mother father framed wedding style portrait vintage studio", "Portrait"),
    ("passport style headshot close up portrait smiling", "Portrait"),
    ("elderly dada dadi portrait armchair glasses warm smile", "Portrait"),
    # Milestone
    ("wedding ceremony garland pheras mandap bride groom marriage", "Milestone"),
    ("graduation convocation cap gown diploma university ceremony", "Milestone"),
    ("birthday cake candles blowing celebration party fiftieth", "Milestone"),
    ("griha pravesh new house warming keys ribbon ceremony", "Milestone"),
    ("anniversary silver jubilee toast bouquet family dinner", "Milestone"),
    ("first job offer letter promotion celebration pride", "Milestone"),
    ("engagement ring ceremony blessing elders celebration", "Milestone"),
    # Everyday
    ("sunday lunch dining table dal rice chai evening veranda", "Everyday"),
    ("grandma reading newspaper balcony morning tea glasses", "Everyday"),
    ("cooking kitchen spices paratha recipe afternoon routine", "Everyday"),
    ("rainy day pakoras chai window courtyard quiet evening", "Everyday"),
    ("gardening watering plants terrace pots sunny morning", "Everyday"),
    ("evening walk neighborhood market vegetables home", "Everyday"),
    ("sleeping dog sofa afternoon nap quiet living room", "Everyday"),
]


def _extract_image_features(image_bytes: bytes | None) -> np.ndarray:
    """Compute lightweight 4-dim color/brightness statistics (neutral zeros if unavailable)."""
    if not image_bytes:
        return np.zeros(4, dtype=np.float32)
    try:
        import cv2

        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            return np.zeros(4, dtype=np.float32)
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.float32)
        # [mean_brightness, mean_saturation, warmth_ratio (R-B), brightness_std]
        brightness = float(hsv[:, :, 2].mean() / 255.0)
        saturation = float(hsv[:, :, 1].mean() / 255.0)
        warmth = float((img[:, :, 2].mean() - img[:, :, 0].mean()) / 255.0)
        contrast = float(hsv[:, :, 2].std() / 255.0)
        return np.array([brightness, saturation, warmth, contrast], dtype=np.float32)
    except Exception:
        return np.zeros(4, dtype=np.float32)


class SklearnOccasionClassifier:
    """TF-IDF + LogisticRegression baseline fused with lightweight visual color features."""

    def __init__(self, samples: list[tuple[str, str]] | None = None) -> None:
        training_data = samples or SEED_TRAINING_SAMPLES
        texts = [t for t, _ in training_data]
        labels = [label for _, label in training_data]

        self.vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            sublinear_tf=True,
            min_df=1,
            lowercase=True,
        )
        x_text = self.vectorizer.fit_transform(texts)
        # Zero image priors for text-only seed corpus, scaled consistently at inference
        self.scaler = StandardScaler()
        x_img = np.zeros((len(texts), 4), dtype=np.float32)
        self.scaler.fit(x_img)

        self.model = LogisticRegression(
            C=4.0,
            max_iter=1000,
            class_weight="balanced",
            random_state=42,
        )
        self.model.fit(x_text, labels)
        self.classes_ = list(self.model.classes_)

    def predict(self, text: str, image_bytes: bytes | None = None) -> ClassificationResult:
        safe_text = (text or "").strip() or "everyday family memory"
        vec = self.vectorizer.transform([safe_text])
        probs = self.model.predict_proba(vec)[0]
        prob_map = {cls: float(p) for cls, p in zip(self.classes_, probs, strict=False)}

        # Gentle visual heuristic fusion (e.g., bright warm high-sat slightly nudges Festival/Travel)
        img_feats = _extract_image_features(image_bytes)
        if float(np.abs(img_feats).sum()) > 0:
            brightness, saturation, warmth, _contrast = img_feats
            if warmth > 0.10 and saturation > 0.35 and "Festival" in prob_map:
                prob_map["Festival"] += 0.03
            if brightness > 0.55 and saturation < 0.12 and "Portrait" in prob_map:
                prob_map["Portrait"] += 0.03
            total = sum(prob_map.values()) or 1.0
            prob_map = {k: v / total for k, v in prob_map.items()}

        best_label = max(prob_map, key=lambda k: prob_map[k])
        return ClassificationResult(
            occasion=best_label if best_label in VALID_OCCASIONS else "Everyday",
            confidence=round(prob_map[best_label], 4),
            backend_used="sklearn",
            probabilities={k: round(v, 4) for k, v in prob_map.items()},
        )


class TorchHFOccasionClassifier:
    """Optional PyTorch / Hugging Face zero-shot classifier interface."""

    def __init__(self, model_name: str = "facebook/bart-large-mnli") -> None:
        self.model_name = model_name
        self._pipeline = None
        self._load_attempted = False

    def _try_load(self) -> bool:
        if self._load_attempted:
            return self._pipeline is not None
        self._load_attempted = True
        try:
            import torch  # type: ignore[import-not-found]
            from transformers import pipeline  # type: ignore[import-not-found]

            device = 0 if torch.cuda.is_available() else -1
            self._pipeline = pipeline(
                "zero-shot-classification",
                model=self.model_name,
                device=device,
            )
            logger.info("Loaded PyTorch/HF classifier model '%s' on device=%s", self.model_name, device)
            return True
        except Exception as exc:
            logger.info(
                "PyTorch/HF classifier unavailable (%s); falling back to scikit-learn baseline.",
                exc,
            )
            self._pipeline = None
            return False

    def predict(self, text: str, image_bytes: bytes | None = None) -> ClassificationResult:
        if not self._try_load() or self._pipeline is None:
            raise RuntimeError("PyTorch/Hugging Face classifier weights or runtime unavailable.")
        _ = image_bytes
        output = self._pipeline(
            (text or "").strip() or "family memory",
            candidate_labels=list(VALID_OCCASIONS),
        )
        labels = output["labels"]
        scores = output["scores"]
        prob_map = {str(lbl): round(float(sc), 4) for lbl, sc in zip(labels, scores, strict=False)}
        best_label = str(labels[0])
        return ClassificationResult(
            occasion=best_label if best_label in VALID_OCCASIONS else "Everyday",
            confidence=round(float(scores[0]), 4),
            backend_used="torch-hf",
            probabilities=prob_map,
        )


class OccasionClassifierService:
    """Facade selecting PyTorch/HF when enabled and available, else scikit-learn baseline."""

    def __init__(
        self,
        use_torch: bool = False,
        hf_model_name: str = "facebook/bart-large-mnli",
    ) -> None:
        self.use_torch = use_torch
        self.baseline = SklearnOccasionClassifier()
        self.torch_model = TorchHFOccasionClassifier(model_name=hf_model_name)

    def predict(self, text: str, image_bytes: bytes | None = None) -> ClassificationResult:
        if self.use_torch:
            try:
                return self.torch_model.predict(text, image_bytes=image_bytes)
            except Exception as exc:
                logger.warning("Falling back to scikit-learn baseline after torch error: %s", exc)
                res = self.baseline.predict(text, image_bytes=image_bytes)
                return ClassificationResult(
                    occasion=res.occasion,
                    confidence=res.confidence,
                    backend_used="sklearn-fallback",
                    probabilities=res.probabilities,
                )
        return self.baseline.predict(text, image_bytes=image_bytes)
