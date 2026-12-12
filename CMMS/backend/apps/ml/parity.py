"""Vetores de paridade entre o motor Python (backend) e o motor Go (edge)."""

from __future__ import annotations

from datetime import UTC, datetime

from apps.ml import engine
from apps.telemetry.services import expand_readings

RECEIVED = datetime(2026, 12, 12, 9, 31, 31, tzinfo=UTC)

BASE_STATS = {
    "temperatura": {"mean": 50.0, "std": 2.0, "count": 100},
    "vibracao": {"mean": 2.0, "std": 0.5, "count": 100},
    "velX": {"mean": 1.8, "std": 0.2, "count": 100},
}


def _model(**overrides) -> dict:
    model = {
        "method": engine.METHOD,
        "threshold": 1.0,
        "stats": {name: dict(stat) for name, stat in BASE_STATS.items()},
        "persistence": 3,
        "max_gap_minutes": 30,
    }
    model.update(overrides)
    return model


def _case(name: str, payloads: list[dict], model: dict) -> dict:
    readings: list[dict] = []
    for item in payloads:
        received = engine.parse_time(item["received_at"])
        for reading in expand_readings(item["payload"], received):
            readings.append({"t": engine.iso(reading["t"]), "v": reading["v"]})
    readings.sort(key=lambda entry: entry["t"])

    state: dict = {}
    expected: list[dict] = []
    for reading in readings:
        values = {
            key: float(value)
            for key, value in reading["v"].items()
            if key in model["stats"]
            and isinstance(value, (int, float))
            and not isinstance(value, bool)
        }
        result = engine.compute_score(values, model["stats"])
        step = engine.sequence_step(
            state,
            result["score"],
            model["threshold"],
            reading["t"],
            model["persistence"],
            model["max_gap_minutes"],
        )
        state = step["state"] if not step["ignored"] else state
        expected.append(
            {
                "t": reading["t"],
                "score": result["score"],
                "contributions": result["contributions"],
                "anomaly": step["anomaly"],
                "episode": step["episode"],
                "ignored": step["ignored"],
            }
        )

    return {
        "name": name,
        "model": model,
        "payloads": [
            {"received_at": item["received_at"], "payload": item["payload"]} for item in payloads
        ],
        "expected_readings": readings,
        "expected": expected,
    }


def build_vectors() -> dict:
    """Casos determinísticos cobrindo envelope, payload plano, falhas e parciais."""
    envelope = {
        "sensorId": "0cdf340984cbae93dcc4d193",
        "data": [
            {
                "timestamp": "2026-12-12T09:31:30.449Z",
                "data": {
                    "surfaceTemperature": 49.2,
                    "velX": 1.77,
                    "status": True,
                },
            },
            {
                "timestamp": "2026-12-12T09:32:00.000Z",
                "data": {"surfaceTemperature": 50.4, "velX": 1.9},
            },
        ],
    }

    flat = {
        "temperatura": 51.0,
        "vibracao": 2.2,
        "origem": {"gateway": "gw-01"},
    }

    failures = [
        {
            "received_at": f"2026-12-12T10:0{index}:00Z",
            "payload": {"temperatura": 75.0, "vibracao": 6.0, "velX": 1.8},
        }
        for index in range(5)
    ]

    partial = {
        "received_at": "2026-12-12T10:10:00Z",
        "payload": {"temperatura": 50.0},
    }

    return {
        "method": engine.METHOD,
        "cases": [
            _case(
                "envelope_mfm",
                [{"received_at": engine.iso(RECEIVED), "payload": envelope}],
                _model(),
            ),
            _case(
                "payload_plano",
                [{"received_at": engine.iso(RECEIVED), "payload": flat}],
                _model(),
            ),
            _case("falhas_injetadas", failures, _model()),
            _case(
                "payload_parcial",
                [partial],
                _model(threshold=0.5),
            ),
        ],
    }
