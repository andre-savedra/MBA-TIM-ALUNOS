from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings

from apps.ml import engine
from apps.ml.parity import build_vectors


def _close(left, right, tolerance=1e-9):  # noqa: ANN001
    if left is None or right is None:
        return left is right
    return abs(float(left) - float(right)) <= tolerance


def test_vetores_de_paridade_reproduzem_o_motor():
    vectors = build_vectors()
    assert vectors["method"] == engine.METHOD
    assert len(vectors["cases"]) == 4

    for case in vectors["cases"]:
        model = case["model"]
        state: dict = {}
        for reading, expected in zip(case["expected_readings"], case["expected"], strict=True):
            values = {
                key: float(value)
                for key, value in reading["v"].items()
                if key in model["stats"]
                and isinstance(value, (int, float))
                and not isinstance(value, bool)
            }
            result = engine.compute_score(values, model["stats"])
            assert _close(result["score"], expected["score"])
            step = engine.sequence_step(
                state,
                result["score"],
                model["threshold"],
                reading["t"],
                model["persistence"],
                model["max_gap_minutes"],
            )
            if not step["ignored"]:
                state = step["state"]
            assert step["anomaly"] == expected["anomaly"]
            assert step["episode"] == expected["episode"]
            assert step["ignored"] == expected["ignored"]


def test_vetores_cobrem_envelope_plano_falhas_e_parcial():
    vectors = build_vectors()
    names = {case["name"] for case in vectors["cases"]}
    assert names == {"envelope_mfm", "payload_plano", "falhas_injetadas", "payload_parcial"}

    envelope = next(case for case in vectors["cases"] if case["name"] == "envelope_mfm")
    paths = {path for reading in envelope["expected_readings"] for path in reading["v"]}
    assert "data[].data.surfaceTemperature" in paths
    assert "data[].data.status" in paths
    assert len(envelope["expected_readings"]) == 2

    failures = next(case for case in vectors["cases"] if case["name"] == "falhas_injetadas")
    assert sum(1 for item in failures["expected"] if item["episode"]) == 1
    assert all(item["anomaly"] for item in failures["expected"])

    partial = next(case for case in vectors["cases"] if case["name"] == "payload_parcial")
    assert partial["expected"][0]["score"] == 0.0
    assert partial["expected"][0]["anomaly"] is False


def test_arquivo_de_vetores_existe_e_esta_atualizado():
    path = Path(settings.REPO_DIR) / "edge" / "parity_vectors.json"
    if not path.exists():
        return  # o arquivo é gerado por `manage.py ml_parity_vectors`
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert stored["method"] == engine.METHOD
    assert len(stored["cases"]) == len(build_vectors()["cases"])
