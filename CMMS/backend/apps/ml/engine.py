"""Motor do detector de anomalias ``rms-z-v1`` (puro, sem dependências externas).

O mesmo algoritmo é portado para o app edge em Go. Mantenha os nomes de campos
e a matemática exatamente iguais: o teste de paridade do edge compara estes
resultados com os do backend.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

METHOD = "rms-z-v1"
MIN_NORMAL_READINGS = 20
STD_EPSILON = 1e-9
MAX_FALSE_ALARM_RATE = 0.02
STATISTICAL_MULTIPLIER = 1.10
STATISTICAL_PERCENTILE = 99.5
MIN_THRESHOLD = 1.0


def parse_time(value) -> datetime:  # noqa: ANN001
    """Aceita ``datetime`` ou string ISO 8601 e devolve um datetime com fuso."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    text = str(value).strip()
    if text.endswith("Z"):
        text = f"{text[:-1]}+00:00"
    parsed = datetime.fromisoformat(text)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def normalize_readings(readings) -> list[dict]:  # noqa: ANN001
    """Ordena e converte as leituras para ``{t: datetime, v: dict[str, float]}``."""
    normalized: list[dict] = []
    for item in readings or []:
        values = {
            str(name): float(value)
            for name, value in (item.get("v") or {}).items()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        }
        if not values:
            continue
        normalized.append({"t": parse_time(item["t"]), "v": values})
    normalized.sort(key=lambda entry: entry["t"])
    return normalized


def compute_score(values: dict[str, float], stats: dict) -> dict:
    """Score RMS dos z-scores das variáveis presentes na leitura.

    Devolve ``{"score": float | None, "contributions": [...]}`` com as
    contribuições ordenadas por ``|z|`` (desempate pelo nome da variável).
    """
    squared: list[float] = []
    contributions: list[dict] = []
    for name, stat in stats.items():
        if name not in values:
            continue
        mean = float(stat["mean"])
        std = float(stat["std"])
        if std <= STD_EPSILON:
            continue
        z = (float(values[name]) - mean) / std
        squared.append(z * z)
        contributions.append({"variable": name, "z": z, "value": float(values[name])})
    if not squared:
        return {"score": None, "contributions": []}
    contributions.sort(key=lambda item: (-abs(item["z"]), item["variable"]))
    return {"score": math.sqrt(sum(squared) / len(squared)), "contributions": contributions}


def percentile(values: list[float], percent: float) -> float:
    """Percentil por posto mais próximo (determinístico e portável)."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, math.ceil(percent / 100.0 * len(ordered)))
    return ordered[min(rank, len(ordered)) - 1]


def _f1(true_positive: int, false_positive: int, false_negative: int) -> float:
    denominator = 2 * true_positive + false_positive + false_negative
    if denominator == 0:
        return 0.0
    return (2 * true_positive) / denominator


def _episodes(scores: list[dict], persistence: int, max_gap_minutes: int) -> int:
    """Quantas ordens o histórico teria aberto (N anômalas seguidas)."""
    consecutive = 0
    episodes = 0
    previous: datetime | None = None
    for entry in scores:
        moment = parse_time(entry["t"])
        if previous is not None and (
            moment - previous > timedelta(minutes=max_gap_minutes) or moment <= previous
        ):
            consecutive = 0
        previous = moment
        if entry["anomaly"]:
            consecutive += 1
            if consecutive == persistence:
                episodes += 1
        else:
            consecutive = 0
    return episodes


def train(
    readings,
    variables,
    failures=None,
    persistence: int = 3,
    max_gap_minutes: int = 30,
) -> dict:
    """Treina o detector e devolve ``params``, ``metrics`` e ``scores``.

    Levanta ``ValueError`` quando não há dados suficientes ou nenhuma variável
    utilizável (a API converte em 400).
    """
    persistence = max(1, int(persistence or 3))
    max_gap_minutes = max(1, int(max_gap_minutes or 30))
    selected = list(dict.fromkeys(str(name) for name in (variables or []) if name))
    if not selected:
        raise ValueError("Selecione ao menos uma variável numérica para treinar.")

    all_readings = normalize_readings(readings)
    if not all_readings:
        raise ValueError("Não há leituras para treinar.")
    marked_times = {parse_time(value) for value in (failures or [])}
    for entry in all_readings:
        entry["marked"] = entry["t"] in marked_times

    normal = [entry for entry in all_readings if not entry["marked"]]
    if len(normal) < MIN_NORMAL_READINGS:
        raise ValueError(
            f"São necessárias ao menos {MIN_NORMAL_READINGS} leituras normais; "
            f"o período tem {len(normal)}."
        )

    stats: dict[str, dict] = {}
    discarded: list[dict] = []
    for name in selected:
        values = [entry["v"][name] for entry in normal if name in entry["v"]]
        if len(values) < MIN_NORMAL_READINGS:
            discarded.append(
                {
                    "name": name,
                    "reason": f"menos de {MIN_NORMAL_READINGS} valores no período normal",
                }
            )
            continue
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / len(values)
        std = math.sqrt(variance)
        if std <= STD_EPSILON:
            discarded.append({"name": name, "reason": "variável constante no período normal"})
            continue
        stats[name] = {"mean": mean, "std": std, "count": len(values)}

    if not stats:
        raise ValueError(
            "Nenhuma variável utilizável: todas foram descartadas por serem constantes "
            "ou por terem poucos valores no período normal."
        )

    scored: list[dict] = []
    for entry in all_readings:
        result = compute_score(entry["v"], stats)
        if result["score"] is None:
            continue
        scored.append(
            {
                "t": iso(entry["t"]),
                "score": result["score"],
                "contributions": result["contributions"],
                "marked": entry["marked"],
            }
        )
    if not scored:
        raise ValueError("Nenhuma leitura tem valores das variáveis escolhidas.")

    normal_scores = [entry["score"] for entry in scored if not entry["marked"]]
    marked_scores = [entry["score"] for entry in scored if entry["marked"]]
    threshold: float
    reason: str
    warning = ""

    statistical = max(
        percentile(normal_scores, STATISTICAL_PERCENTILE) * STATISTICAL_MULTIPLIER,
        MIN_THRESHOLD,
    )

    if marked_times:
        candidates = sorted({entry["score"] for entry in scored})
        best = None
        for candidate in candidates:
            true_positive = sum(1 for score in marked_scores if score >= candidate)
            false_positive = sum(1 for score in normal_scores if score >= candidate)
            false_negative = len(marked_scores) - true_positive
            false_rate = false_positive / len(normal_scores) if normal_scores else 0.0
            if false_rate > MAX_FALSE_ALARM_RATE:
                continue
            f1 = _f1(true_positive, false_positive, false_negative)
            if best is None or (f1, -false_rate, candidate) > (
                best["f1"],
                -best["false_rate"],
                best["candidate"],
            ):
                best = {
                    "candidate": candidate,
                    "f1": f1,
                    "false_rate": false_rate,
                    "true_positive": true_positive,
                }

        if best is None or best["true_positive"] == 0:
            threshold = statistical
            reason = "Limiar estatístico: percentil 99,5% dos scores normais × 1,10 (mínimo 1,0)."
            warning = (
                "As falhas marcadas não se distinguem do comportamento normal nas "
                "variáveis escolhidas; foi usado o limiar estatístico."
            )
        else:
            candidate = best["candidate"]
            below = [score for score in normal_scores if score < candidate]
            base = max(below) if below else candidate * 0.9
            threshold = (candidate + base) / 2
            reason = (
                "Limiar escolhido pelo melhor F1 entre as falhas marcadas e o "
                "comportamento normal, no ponto médio entre o candidato e o maior "
                "score normal abaixo dele."
            )
    else:
        threshold = statistical
        reason = "Limiar estatístico: percentil 99,5% dos scores normais × 1,10 (mínimo 1,0)."

    for entry in scored:
        entry["anomaly"] = entry["score"] >= threshold

    failures_marked = len(marked_scores)
    failures_detected = sum(1 for entry in scored if entry["marked"] and entry["anomaly"])
    false_alarms = sum(1 for entry in scored if not entry["marked"] and entry["anomaly"])
    false_alarm_rate = false_alarms / len(normal_scores) if normal_scores else 0.0
    historical_orders = _episodes(scored, persistence, max_gap_minutes)

    period_start = scored[0]["t"] if scored else None
    period_end = scored[-1]["t"] if scored else None

    metrics = {
        "readings": len(scored),
        "normal": len(normal_scores),
        "failures_marked": failures_marked,
        "failures_detected": failures_detected,
        "false_alarms": false_alarms,
        "false_alarm_rate": false_alarm_rate,
        "threshold": threshold,
        "reason": reason,
        "discarded": discarded,
        "warning": warning,
        "period": {"start": period_start, "end": period_end},
        "historical_orders": historical_orders,
        "scores": [
            {
                "t": entry["t"],
                "score": entry["score"],
                "anomaly": entry["anomaly"],
                "marked": entry["marked"],
            }
            for entry in scored
        ],
    }

    params = {
        "method": METHOD,
        "threshold": threshold,
        "stats": stats,
        "persistence": persistence,
        "max_gap_minutes": max_gap_minutes,
    }
    return {"params": params, "metrics": metrics, "scores": scored}


def sequence_step(
    state: dict | None,
    score: float | None,
    threshold: float,
    reading_time,
    persistence: int,
    max_gap_minutes: int,
) -> dict:
    """Aplica a regra de sequência usada no background e no edge.

    Devolve ``{"ignored", "anomaly", "episode", "state"}``. O estado carrega
    ``last_reading_at`` (ISO), ``consecutive``, ``evaluated``, ``last_score`` e
    ``last_status``.
    """
    state = dict(state or {})
    last_raw = state.get("last_reading_at")
    moment = parse_time(reading_time)
    if last_raw:
        last = parse_time(last_raw)
        if moment <= last:
            return {"ignored": True, "anomaly": False, "episode": False, "state": state}

    consecutive = int(state.get("consecutive") or 0)
    if last_raw and (moment - parse_time(last_raw)) > timedelta(minutes=max_gap_minutes):
        consecutive = 0

    anomaly = score is not None and score >= threshold
    consecutive = consecutive + 1 if anomaly else 0
    episode = bool(anomaly and consecutive == max(1, persistence))

    new_state = {
        "last_reading_at": iso(moment),
        "consecutive": consecutive,
        "evaluated": int(state.get("evaluated") or 0) + 1,
        "last_score": score,
        "last_status": "anomalia" if anomaly else "ok",
    }
    return {"ignored": False, "anomaly": anomaly, "episode": episode, "state": new_state}
