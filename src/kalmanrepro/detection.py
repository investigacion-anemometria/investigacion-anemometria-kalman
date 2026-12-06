"""Detección común a todos los métodos: CUSUM bilateral de Page sobre ``z = (v_b − pred) / sd``.

Cada vez que la estadística supera ``h`` se emite una señal y el CUSUM **se reinicia a cero**.
Sin reinicio, una frenada deja la estadística en cientos y tarda semanas en bajar, y la frenada
siguiente queda tapada. Las señales a menos de una hora entre sí forman un **episodio**.

El umbral ``h`` se calibra **por método** para que en las filas cálidas del tramo de ajuste
haya la misma tasa de episodios (por defecto, uno cada 30 días). Así se comparan métodos con la
misma tolerancia a falsas alarmas, no con el mismo número mágico.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

PER_DAY = 144


def signals(z: np.ndarray, h: float, k: float = 0.5) -> np.ndarray:
    """Señales del CUSUM bilateral con reinicio. Una fila sin ``z`` no cambia el estado."""
    up = down = 0.0
    out = np.zeros(len(z), dtype=bool)
    for i, v in enumerate(z):
        if v != v:
            continue
        up = max(0.0, up + v - k)
        down = max(0.0, down - v - k)
        if up > h or down > h:
            out[i] = True
            up = down = 0.0
    return out


def ar1_coefficient(z: np.ndarray, mask: np.ndarray) -> float:
    """Autocorrelación a un paso de ``z`` usando solo pares de filas consecutivas en ``mask``."""
    a, b = z[:-1], z[1:]
    ok = mask[:-1] & mask[1:] & np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 10:
        return 0.0
    return float(np.clip(np.corrcoef(a[ok], b[ok])[0, 1], 0.0, 0.99))


def prewhiten(z: np.ndarray, phi: float) -> np.ndarray:
    """Residuo de un AR(1): ``(z_t − φ·z_{t−1}) / √(1 − φ²)``.

    Si falta ``z_{t−1}``, se usa ``z_t`` sin restar nada. Un escalón sostenido queda atenuado
    por ``1 − φ`` después de la primera fila: es el precio del blanqueo.
    """
    prev = np.concatenate([[np.nan], z[:-1]])
    e = (z - phi * np.where(np.isfinite(prev), prev, 0.0)) / np.sqrt(1 - phi ** 2)
    return np.where(np.isfinite(prev), e, z)


def episodes(flag: np.ndarray, merge_gap: int = 6) -> list[tuple[int, int]]:
    """Corridas de ``True`` como ``(inicio, fin_exclusivo)``, uniendo huecos de hasta
    ``merge_gap`` filas."""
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


def false_alarm_rate(sig: np.ndarray, mask: np.ndarray) -> float:
    """Episodios que empiezan en ``mask``, por cada 30 días de ``mask``."""
    eps = [s for s, _ in episodes(sig) if mask[s]]
    days = mask.sum() / PER_DAY
    return 30.0 * len(eps) / days if days > 0 else np.nan


def calibrate(z: np.ndarray, mask: np.ndarray, target_per_30d: float = 1.0,
              k: float = 0.5) -> float:
    """Menor ``h`` cuya tasa de episodios en ``mask`` no supera el objetivo."""
    lo, hi = 0.0, 1.0
    while false_alarm_rate(signals(z, hi, k), mask) > target_per_30d and hi < 1e6:
        lo, hi = hi, hi * 2
    for _ in range(30):
        mid = 0.5 * (lo + hi)
        if false_alarm_rate(signals(z, mid, k), mask) > target_per_30d:
            lo = mid
        else:
            hi = mid
    return hi


def score_events(sig: np.ndarray, events: pd.DataFrame, lo: int, hi: int) -> pd.DataFrame:
    """Para cada evento con inicio en ``[lo, hi)``: si hubo aviso y con qué demora.

    Detectar es que **empiece un episodio** dentro del evento; un episodio que ya venía de
    antes no cuenta. Demora en horas desde el comienzo de la rampa.
    """
    starts = np.array([s for s, _ in episodes(sig)], dtype=int)
    rows = []
    for ev in events.itertuples():
        if not (lo <= ev.onset < hi):
            continue
        inside = starts[(starts >= ev.onset) & (starts < ev.end)]
        detected = len(inside) > 0
        first = int(inside[0]) if detected else None
        rows.append({"onset": ev.onset, "detected": detected,
                     "delay_h": (first - ev.onset) / 6.0 if detected else np.nan,
                     "before_stop": bool(detected and first < ev.stop), "cup": ev.cup})
    return pd.DataFrame(rows)
