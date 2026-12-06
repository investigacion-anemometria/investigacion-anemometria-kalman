"""Detección común a todos los métodos: CUSUM bilateral sobre ``z = (v_b − pred) / sd``.

El umbral ``h`` se calibra **por método** para que en las filas cálidas del tramo de ajuste
haya la misma tasa de falsas alarmas (por defecto, un episodio cada 30 días). Así se comparan
métodos con la misma tolerancia a falsas alarmas, no con el mismo número mágico.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

PER_DAY = 144


def cusum(z: np.ndarray, k: float = 0.5) -> np.ndarray:
    """Máximo de los dos CUSUM. Una fila sin ``z`` conserva el valor anterior."""
    up = down = 0.0
    out = np.empty(len(z))
    for i, v in enumerate(z):
        if v == v:
            up = max(0.0, up + v - k)
            down = max(0.0, down - v - k)
        out[i] = max(up, down)
    return out


def episodes(flag: np.ndarray, merge_gap: int = 6) -> list[tuple[int, int]]:
    """Corridas de ``True`` como ``(inicio, fin_exclusivo)``, uniendo huecos cortos."""
    idx = np.flatnonzero(flag)
    if len(idx) == 0:
        return []
    runs = []
    start = prev = idx[0]
    for i in idx[1:]:
        if i - prev > merge_gap:
            runs.append((start, prev + 1))
            start = i
        prev = i
    runs.append((start, prev + 1))
    return runs


def false_alarm_rate(stat, h, mask) -> float:
    """Episodios de alarma que empiezan en ``mask``, por cada 30 días de ``mask``."""
    eps = [s for s, _ in episodes(stat > h) if mask[s]]
    days = mask.sum() / PER_DAY
    return 30.0 * len(eps) / days if days > 0 else np.nan


def calibrate(stat, mask, target_per_30d: float = 1.0) -> float:
    """Menor ``h`` cuya tasa de falsas alarmas en ``mask`` no supera el objetivo."""
    finite = stat[mask & np.isfinite(stat)]
    hi = float(np.max(finite)) + 1e-6 if len(finite) else 1.0
    lo = 0.0
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if false_alarm_rate(stat, mid, mask) > target_per_30d:
            lo = mid
        else:
            hi = mid
    return hi


def score_events(stat, h, events: pd.DataFrame, lo: int, hi: int) -> pd.DataFrame:
    """Para cada evento con inicio en ``[lo, hi)``: si hubo alarma y con qué demora.

    Demora en horas desde el comienzo de la rampa. Detectar es que la alarma **se encienda**
    dentro del evento; si ya estaba encendida al empezar, no cuenta.
    """
    alarm = stat > h
    # Solo cuentan los encendidos: una alarma que ya sonaba antes del evento no lo detecta.
    rising = alarm & ~np.concatenate([[False], alarm[:-1]])
    rows = []
    for ev in events.itertuples():
        if not (lo <= ev.onset < hi):
            continue
        hit = np.flatnonzero(rising[ev.onset:ev.end])
        detected = len(hit) > 0
        delay = hit[0] / 6.0 if detected else np.nan
        before_stop = detected and ev.onset + hit[0] < ev.stop
        rows.append({"onset": ev.onset, "detected": detected, "delay_h": delay,
                     "before_stop": bool(before_stop), "cup": ev.cup})
    return pd.DataFrame(rows)
