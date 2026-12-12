"""Detector de anomalias multivariado, em Python puro.

Método ``rms-z-v1``: cada variável escolhida é padronizada pela média e desvio
do período considerado normal (z = (x - média) / desvio). O score da leitura é
a raiz da média dos z ao quadrado. Leitura com score acima do limiar é anômala.

A mesma conta está reimplementada no app edge (Go). Mantenha as duas iguais:
o teste ``edge/engine_test.go`` confere os mesmos números do ``test_ml.py``.
"""

from __future__ import annotations

import math
from datetime import datetime

METHOD = "rms-z-v1"
MAX_FALSE_ALARM_RATE = 0.02


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def quantile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    pos = (len(ordered) - 1) * q
    low, high = math.floor(pos), math.ceil(pos)
    return ordered[low] + (ordered[high] - ordered[low]) * (pos - low)


def score(params: dict, values: dict) -> dict:
    """Avalia uma leitura. ``values`` é o dicionário achatado da leitura."""

    contributions = []
    squares = []
    missing = []
    for stat in params["variables"]:
        raw = values.get(stat["name"])
        if not isinstance(raw, (int, float)) or isinstance(raw, bool) or not math.isfinite(raw):
            missing.append(stat["name"])
            continue
        z = (raw - stat["mean"]) / stat["std"]
        squares.append(z * z)
        contributions.append({"variable": stat["name"], "z": round(z, 3), "value": raw})
    if not squares:
        return {"score": None, "anomaly": False, "contributions": [], "missing": missing}
    value = math.sqrt(sum(squares) / len(squares))
    contributions.sort(key=lambda item: abs(item["z"]), reverse=True)
    return {
        "score": round(value, 4),
        "anomaly": value >= params["threshold"],
        "contributions": contributions,
        "missing": missing,
    }


def _episodes(flags: list[bool], persistence: int) -> int:
    """Quantas ordens o histórico teria aberto: N anomalias seguidas = 1 episódio."""

    count = run = 0
    for flag in flags:
        run = run + 1 if flag else 0
        if run == persistence:
            count += 1
    return count


def fit(
    readings: list[dict], variables: list[str], failures: list[str], persistence: int = 3
) -> dict:
    """Treina o detector.

    ``readings``: ``[{"t": iso, "v": {variavel: numero}}]`` em qualquer ordem.
    ``failures``: instantes marcados pelo usuário como falha conhecida. Eles
    ficam fora do cálculo de média/desvio e servem para escolher o limiar.
    """

    if not variables:
        raise ValueError("Escolha ao menos uma variável.")
    if persistence < 1:
        raise ValueError("A persistência mínima é 1 leitura.")
    rows = sorted(
        (row for row in readings if isinstance(row, dict) and "t" in row),
        key=lambda row: _parse(row["t"]),
    )
    failure_set = {_parse(ts) for ts in failures}
    marked = [_parse(row["t"]) in failure_set for row in rows]
    normal_rows = [row for row, mark in zip(rows, marked, strict=True) if not mark]
    if len(normal_rows) < 20:
        raise ValueError("São necessárias ao menos 20 leituras normais para treinar.")

    stats, dropped = [], []
    for name in variables:
        values = [
            row["v"][name]
            for row in normal_rows
            if isinstance(row.get("v", {}).get(name), (int, float))
            and not isinstance(row["v"][name], bool)
        ]
        if len(values) < 20:
            dropped.append({"variable": name, "reason": "poucas leituras numéricas"})
            continue
        mean = sum(values) / len(values)
        std = math.sqrt(sum((x - mean) ** 2 for x in values) / (len(values) - 1))
        if std < 1e-9:
            dropped.append({"variable": name, "reason": "valor constante, não informa nada"})
            continue
        stats.append({"name": name, "mean": round(mean, 6), "std": round(std, 6)})
    if not stats:
        raise ValueError("Nenhuma variável útil: todas constantes ou sem dados suficientes.")

    params = {"method": METHOD, "variables": stats, "threshold": 0.0}
    scores = [score(params, row["v"])["score"] for row in rows]
    normal_scores = [s for s, m in zip(scores, marked, strict=True) if s is not None and not m]
    marked_scores = [s for s, m in zip(scores, marked, strict=True) if s is not None and m]

    base = max(quantile(normal_scores, 0.995) * 1.10, 1.0)
    threshold, basis, warning = base, "percentil 99,5% do período normal + 10% de margem", ""
    if marked_scores:
        best = None
        for candidate in sorted(set(normal_scores + marked_scores)):
            detected = sum(1 for s in marked_scores if s >= candidate)
            false_alarms = sum(1 for s in normal_scores if s >= candidate)
            if detected == 0 or false_alarms / len(normal_scores) > MAX_FALSE_ALARM_RATE:
                continue
            precision = detected / (detected + false_alarms)
            recall = detected / len(marked_scores)
            f1 = 2 * precision * recall / (precision + recall)
            if best is None or f1 >= best[0]:
                best = (f1, candidate)
        if best:
            # Limiar entre o maior score normal abaixo do candidato e o próprio candidato.
            below = [s for s in normal_scores if s < best[1]]
            threshold = (best[1] + max(below)) / 2 if below else best[1]
            threshold = max(threshold, 1.0)
            basis = "escolhido para separar as falhas marcadas do comportamento normal"
        else:
            warning = (
                "As falhas marcadas não se distinguem do comportamento normal nas variáveis "
                "escolhidas. Usei o limiar estatístico; tente outras variáveis."
            )
    params["threshold"] = round(threshold, 4)

    flags = [s is not None and s >= params["threshold"] for s in scores]
    detected = sum(1 for f, m in zip(flags, marked, strict=True) if f and m)
    false_alarms = sum(1 for f, m in zip(flags, marked, strict=True) if f and not m)
    metrics = {
        "readings": len(rows),
        "normal_readings": len(normal_rows),
        "marked_failures": sum(marked),
        "detected_failures": detected,
        "recall": round(detected / sum(marked), 3) if sum(marked) else None,
        "false_alarms": false_alarms,
        "false_alarm_rate": round(false_alarms / max(1, len(normal_rows)), 4),
        "threshold": params["threshold"],
        "threshold_basis": basis,
        "persistence": persistence,
        "historical_orders": _episodes(flags, persistence),
        "dropped_variables": dropped,
        "warning": warning,
        "period": {"start": rows[0]["t"], "end": rows[-1]["t"]} if rows else None,
    }
    return {
        "params": params,
        "metrics": metrics,
        "scores": [
            {"t": row["t"], "score": s, "anomaly": f, "marked": m}
            for row, s, f, m in zip(rows, scores, flags, marked, strict=True)
        ],
    }
