from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta

import pytest

from apps.ml import engine

START = datetime(2026, 1, 1, tzinfo=UTC)


def synthetic_dataset(
    normal: int = 300, failures: int = 5, seed: int = 42
) -> tuple[list[dict], list[str]]:
    rng = random.Random(seed)
    readings: list[dict] = []
    for index in range(normal):
        readings.append(
            {
                "t": (START + timedelta(seconds=60 * index)).isoformat(),
                "v": {
                    "temperatura": 50 + rng.uniform(-2, 2),
                    "vibracao": 2 + rng.uniform(-0.3, 0.3),
                    "frequencia": 60,
                },
            }
        )
    marked: list[str] = []
    for index in range(failures):
        moment = START + timedelta(seconds=60 * (normal + index))
        readings.append(
            {
                "t": moment.isoformat(),
                "v": {"temperatura": 75, "vibracao": 6, "frequencia": 60},
            }
        )
        marked.append(moment.isoformat())
    return readings, marked


def test_treino_com_falhas_marcadas_detecta_e_descarta_constante():
    readings, marked = synthetic_dataset()

    result = engine.train(
        readings,
        ["temperatura", "vibracao", "frequencia"],
        marked,
        persistence=3,
    )

    metrics = result["metrics"]
    assert metrics["readings"] == 305
    assert metrics["normal"] == 300
    assert metrics["failures_marked"] == 5
    assert metrics["failures_detected"] == 5
    assert metrics["false_alarms"] == 0
    assert metrics["historical_orders"] == 1
    assert metrics["warning"] == ""
    assert any(item["name"] == "frequencia" for item in metrics["discarded"])
    assert "constante" in next(
        item["reason"] for item in metrics["discarded"] if item["name"] == "frequencia"
    )
    assert result["params"]["method"] == "rms-z-v1"
    assert result["params"]["threshold"] > 0
    assert "temperatura" in result["params"]["stats"]

    normal_scores = [item["score"] for item in metrics["scores"] if not item["marked"]]
    assert max(normal_scores) < result["params"]["threshold"]
    assert all(item["anomaly"] for item in metrics["scores"] if item["marked"])


def test_treino_sem_marcacoes_usa_limiar_estatistico():
    readings, _ = synthetic_dataset(failures=0)

    result = engine.train(readings, ["temperatura", "vibracao"])

    metrics = result["metrics"]
    assert metrics["failures_marked"] == 0
    assert metrics["warning"] == ""
    assert metrics["threshold"] >= engine.MIN_THRESHOLD
    assert "estatístico" in metrics["reason"]
    assert 0 <= metrics["false_alarm_rate"] <= engine.MAX_FALSE_ALARM_RATE


def test_treino_exige_minimo_de_leituras_normais():
    readings = [
        {"t": (START + timedelta(minutes=index)).isoformat(), "v": {"temperatura": 50 + index}}
        for index in range(10)
    ]
    with pytest.raises(ValueError, match="20"):
        engine.train(readings, ["temperatura"])


def test_treino_sem_variaveis_utilizaveis():
    readings = [
        {"t": (START + timedelta(minutes=index)).isoformat(), "v": {"constante": 60}}
        for index in range(40)
    ]
    with pytest.raises(ValueError, match="Nenhuma variável"):
        engine.train(readings, ["constante"])


def test_marcacoes_indistinguiveis_avisam_e_usam_limiar_estatistico():
    readings, _ = synthetic_dataset(failures=0)
    baseline = engine.train(readings, ["temperatura", "vibracao"])
    scored = [(item["score"], item["t"]) for item in baseline["metrics"]["scores"]]
    scored.sort()
    median = scored[len(scored) // 2][1]
    other = scored[len(scored) // 2 + 1][1]

    result = engine.train(
        readings,
        ["temperatura", "vibracao"],
        [median, other],
        persistence=3,
    )

    metrics = result["metrics"]
    assert metrics["warning"] != ""
    assert "não se distinguem" in metrics["warning"]
    assert metrics["threshold"] == pytest.approx(
        max(
            engine.percentile(
                [item["score"] for item in metrics["scores"] if not item["marked"]],
                engine.STATISTICAL_PERCENTILE,
            )
            * engine.STATISTICAL_MULTIPLIER,
            engine.MIN_THRESHOLD,
        )
    )


def test_compute_score_ordena_contribuicoes_por_z():
    stats = {
        "a": {"mean": 10.0, "std": 2.0},
        "b": {"mean": 5.0, "std": 1.0},
    }
    result = engine.compute_score({"a": 14.0, "b": 5.5}, stats)

    assert result["score"] == pytest.approx(((2.0**2 + 0.5**2) / 2) ** 0.5)
    assert [item["variable"] for item in result["contributions"]] == ["a", "b"]
    assert result["contributions"][0]["z"] == pytest.approx(2.0)
    assert result["contributions"][0]["value"] == 14.0


def test_compute_score_sem_variaveis_presentes():
    stats = {"a": {"mean": 1.0, "std": 1.0}}
    assert engine.compute_score({"b": 3.0}, stats) == {"score": None, "contributions": []}


def test_sequencia_episodio_apenas_na_n_esima_leitura():
    state = {}
    threshold = 1.0
    moment = START

    first = engine.sequence_step(state, 2.0, threshold, moment, 3, 30)
    assert first["anomaly"] is True and first["episode"] is False
    state = first["state"]

    second = engine.sequence_step(state, 2.0, threshold, moment + timedelta(minutes=1), 3, 30)
    assert second["episode"] is False
    state = second["state"]

    third = engine.sequence_step(state, 2.0, threshold, moment + timedelta(minutes=2), 3, 30)
    assert third["episode"] is True
    assert third["state"]["consecutive"] == 3

    fourth = engine.sequence_step(
        third["state"], 2.0, threshold, moment + timedelta(minutes=3), 3, 30
    )
    assert fourth["episode"] is False
    assert fourth["state"]["consecutive"] == 4


def test_sequencia_ignora_instante_repetido_e_normal_zera():
    state = engine.sequence_step({}, 2.0, 1.0, START, 3, 30)["state"]
    repeated = engine.sequence_step(state, 9.0, 1.0, START, 3, 30)
    assert repeated["ignored"] is True
    assert repeated["state"]["evaluated"] == 1

    normal = engine.sequence_step(repeated["state"], 0.2, 1.0, START + timedelta(minutes=1), 3, 30)
    assert normal["anomaly"] is False
    assert normal["state"]["consecutive"] == 0
    assert normal["state"]["last_status"] == "ok"


def test_sequencia_intervalo_maior_que_maximo_zera_contagem():
    state = {}
    for offset in range(2):
        state = engine.sequence_step(state, 2.0, 1.0, START + timedelta(minutes=offset), 3, 30)[
            "state"
        ]
    assert state["consecutive"] == 2

    after_gap = engine.sequence_step(state, 2.0, 1.0, START + timedelta(minutes=120), 3, 30)
    assert after_gap["state"]["consecutive"] == 1
    assert after_gap["episode"] is False


def test_parse_time_aceita_z_e_naive():
    assert engine.parse_time("2026-01-01T00:00:00Z").tzinfo is not None
    assert engine.parse_time("2026-01-01T00:00:00").tzinfo is not None
