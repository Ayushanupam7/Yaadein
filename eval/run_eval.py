"""Automated evaluation harness for Yaadein 1.0.

Computes with pandas + NumPy:
- Occasion Classifier Macro F1
- Retrieval Recall@3: keyword vs vector vs hybrid
- Grounding / Anti-hallucination Fallback accuracy (threshold = 0.45)
- Mean and P95 retrieval latency (ms)

Exports /eval/results.csv and prints a Markdown summary table for the README.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.services.classifier import OccasionClassifierService  # noqa: E402
from backend.services.rag import (  # noqa: E402
    build_memory_chunk,
    compute_keyword_score,
    compute_local_embedding,
    cosine_similarity,
)

EVAL_DIR = Path(__file__).resolve().parent
GOLDEN_PATH = EVAL_DIR / "golden_memories.json"
RESULTS_CSV = EVAL_DIR / "results.csv"
GROUNDING_THRESHOLD = 0.45


def run_evaluation() -> pd.DataFrame:
    data = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    memories: list[dict] = data["memories"]
    queries: list[dict] = data["queries"]

    # 1. Occasion Classifier Macro F1
    clf = OccasionClassifierService(use_torch=False)
    y_true: list[str] = []
    y_pred: list[str] = []
    clf_latencies: list[float] = []

    for mem in memories:
        t0 = time.perf_counter()
        pred = clf.predict(mem["transcript"])
        clf_latencies.append((time.perf_counter() - t0) * 1000)
        y_true.append(mem["occasion"])
        y_pred.append(pred.occasion)

    macro_f1 = float(f1_score(y_true, y_pred, average="macro", zero_division=0))

    # 2. Pre-compute chunks and 768-dim embeddings for retrieval eval
    chunks: dict[int, str] = {}
    embeddings: dict[int, list[float]] = {}
    for mem in memories:
        chunk = build_memory_chunk(
            transcript=mem["transcript"],
            ai_description="",
            occasion=mem["occasion"],
            approx_year=mem.get("approx_year"),
            place=mem.get("place"),
            people_tags=mem.get("people_tags", []),
        )
        chunks[mem["id"]] = chunk
        embeddings[mem["id"]] = compute_local_embedding(chunk)

    # 3. Evaluate Retrieval Recall@3 (keyword vs vector vs hybrid) & Grounding accuracy
    kw_hits = 0
    vec_hits = 0
    hyb_hits = 0
    groundable_total = 0
    grounding_correct = 0
    fallback_correct = 0
    fallback_total = 0
    search_latencies: list[float] = []

    for q_item in queries:
        query_text = q_item["query"]
        expected = set(q_item["expected_ids"])
        should_ground = bool(q_item["should_ground"])

        t0 = time.perf_counter()
        q_vec = compute_local_embedding(query_text)

        scored = []
        for mem in memories:
            mid = mem["id"]
            kw = compute_keyword_score(query_text, chunks[mid])
            sim = max(0.0, cosine_similarity(q_vec, embeddings[mid]))
            hyb = 0.75 * sim + 0.25 * kw
            scored.append((mid, kw, sim, hyb))

        search_latencies.append((time.perf_counter() - t0) * 1000)

        top_kw = {mid for mid, _, _, _ in sorted(scored, key=lambda x: x[1], reverse=True)[:3]}
        top_vec = {mid for mid, _, _, _ in sorted(scored, key=lambda x: x[2], reverse=True)[:3]}
        top_hyb = {mid for mid, _, _, _ in sorted(scored, key=lambda x: x[3], reverse=True)[:3]}
        top_sim = max((s[2] for s in scored), default=0.0)
        predicted_grounded = top_sim >= GROUNDING_THRESHOLD

        if should_ground:
            groundable_total += 1
            if expected & top_kw:
                kw_hits += 1
            if expected & top_vec:
                vec_hits += 1
            if expected & top_hyb:
                hyb_hits += 1
            if predicted_grounded:
                grounding_correct += 1
        else:
            fallback_total += 1
            if not predicted_grounded:
                fallback_correct += 1

    kw_recall3 = kw_hits / max(1, groundable_total)
    vec_recall3 = vec_hits / max(1, groundable_total)
    hyb_recall3 = hyb_hits / max(1, groundable_total)
    grounding_accuracy = (grounding_correct + fallback_correct) / max(1, len(queries))
    fallback_accuracy = fallback_correct / max(1, fallback_total)

    lat_arr = np.asarray(search_latencies, dtype=np.float64)
    mean_lat = float(lat_arr.mean())
    p95_lat = float(np.percentile(lat_arr, 95))

    rows = [
        {
            "metric": "Occasion Classifier Macro F1",
            "value": round(macro_f1, 4),
            "unit": "score (0-1)",
            "notes": f"scikit-learn TF-IDF + LogReg on {len(memories)} golden memories",
        },
        {
            "metric": "Retrieval Recall@3 (Keyword)",
            "value": round(kw_recall3, 4),
            "unit": "ratio (0-1)",
            "notes": f"{kw_hits}/{groundable_total} answerable queries",
        },
        {
            "metric": "Retrieval Recall@3 (Vector 768-dim)",
            "value": round(vec_recall3, 4),
            "unit": "ratio (0-1)",
            "notes": f"{vec_hits}/{groundable_total} answerable queries",
        },
        {
            "metric": "Retrieval Recall@3 (Hybrid 0.75/0.25)",
            "value": round(hyb_recall3, 4),
            "unit": "ratio (0-1)",
            "notes": f"{hyb_hits}/{groundable_total} answerable queries",
        },
        {
            "metric": "Grounding / Gate Overall Accuracy",
            "value": round(grounding_accuracy, 4),
            "unit": "ratio (0-1)",
            "notes": f"threshold={GROUNDING_THRESHOLD} across {len(queries)} queries",
        },
        {
            "metric": "Anti-Hallucination Fallback Accuracy",
            "value": round(fallback_accuracy, 4),
            "unit": "ratio (0-1)",
            "notes": f"{fallback_correct}/{fallback_total} unanswerable queries refused",
        },
        {
            "metric": "Retrieval Mean Latency",
            "value": round(mean_lat, 3),
            "unit": "ms",
            "notes": "Local deterministic vector + keyword scoring",
        },
        {
            "metric": "Retrieval P95 Latency",
            "value": round(p95_lat, 3),
            "unit": "ms",
            "notes": "NumPy 95th percentile across eval queries",
        },
    ]

    df = pd.DataFrame(rows)
    df.to_csv(RESULTS_CSV, index=False)

    print("\n### Yaadein 1.0 Evaluation Results\n")
    print("| Metric | Value | Unit | Notes |")
    print("| :--- | ---: | :--- | :--- |")
    for row in rows:
        print(f"| {row['metric']} | {row['value']:.4f} | {row['unit']} | {row['notes']} |")
    print(f"\nSaved CSV results to: {RESULTS_CSV}\n")
    return df


if __name__ == "__main__":
    run_evaluation()
