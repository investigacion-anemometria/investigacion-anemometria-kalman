"""Par redundante sintético a 10 min, con frenadas por hielo conocidas.

Lo sintético sirve para una sola cosa: saber **cuándo empieza cada frenada**, que en las torres
no se sabe. No reemplaza la prueba con datos reales.

Escenarios de la relación entre cazoletas (``alpha`` en ``v_b = alpha·v_a + beta``):

- ``estacionario``: ``alpha`` fija. Aquí el Kalman no debería ganar: es el control.
- ``deriva``: ``alpha`` con paseo aleatorio lento y un ciclo anual (efecto térmico).
- ``escalon``: deriva más un salto de ``alpha`` en una fecha al azar (recambio o recalibración).
- ``sombra``: ``alpha`` depende de la dirección del viento, que cambia sola. El filtro no ve
  la dirección: tiene que seguirla como deriva.

Las frenadas solo ocurren con frío (``T < 0,5 °C``) y viento (``v > 4 m/s``). Cada una baja la
cazoleta afectada en rampa durante 1–12 h hasta 50–90 % de su valor; la mitad termina detenida
en el offset (0,25 m/s) durante 2–24 h, y se recupera en 1 h. Puede tocar a cualquiera de las
dos cazoletas.

Con ``severity="leve"`` (criterio v2) la frenada es sutil: rampa de 3–24 h hasta 85–97 % del
valor, nunca se detiene. ``stop`` es entonces el fin de la rampa.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

STEP = pd.Timedelta("10min")
PER_DAY = 144
SCENARIOS = ("estacionario", "deriva", "escalon", "sombra")


@dataclass
class SyntheticPair:
    index: pd.DatetimeIndex
    va: np.ndarray
    vb: np.ndarray
    temp: np.ndarray
    alpha: np.ndarray
    beta: float
    icing: np.ndarray          # True mientras dura una frenada
    events: pd.DataFrame       # onset, stop, end (posiciones), cup


def _ar1(rng, n, phi, sd):
    e = rng.normal(0.0, sd, n)
    out = np.empty(n)
    out[0] = e[0] / np.sqrt(1 - phi ** 2)
    for t in range(1, n):
        out[t] = phi * out[t - 1] + e[t]
    return out


def generate(scenario: str, seed: int, days: int = 365, n_events: int = 18,
             severity: str = "normal") -> SyntheticPair:
    if scenario not in SCENARIOS:
        raise ValueError(f"escenario desconocido: {scenario}")
    if severity not in ("normal", "leve"):
        raise ValueError(f"severidad desconocida: {severity}")
    rng = np.random.default_rng(seed)
    n = days * PER_DAY
    t = np.arange(n)
    index = pd.date_range("2025-01-01", periods=n, freq=STEP)
    day = t / PER_DAY

    # Viento: log-velocidad AR(1) más ciclo diario.
    logv = np.log(7.0) + _ar1(rng, n, 0.995, 0.05) + 0.1 * np.sin(2 * np.pi * day)
    v = np.exp(logv)

    # Temperatura: ciclo anual (mínimo a mitad de año) + diario + AR.
    temp = (5.0 + 7.0 * np.cos(2 * np.pi * day / 365) + 2.0 * np.sin(2 * np.pi * (day - 0.25))
            + _ar1(rng, n, 0.999, 0.08))

    # Relación entre cazoletas.
    alpha = np.full(n, 0.985)
    beta = 0.05
    if scenario in ("deriva", "escalon", "sombra"):
        alpha = alpha + np.cumsum(rng.normal(0, 4e-5, n)) + 0.005 * np.sin(2 * np.pi * day / 365)
    if scenario == "escalon":
        k = rng.integers(n // 2, n - 30 * PER_DAY)
        alpha[k:] += rng.choice([-1, 1]) * 0.02
    if scenario == "sombra":
        direction = np.cumsum(rng.normal(0, 0.03, n)) + np.where(rng.random(n) < 1 / 2000,
                                                                 rng.normal(0, 1.5, n), 0).cumsum()
        alpha = alpha + 0.03 * np.cos(direction)

    # Mediciones: error propio de cada cazoleta + diferencia espacial de turbulencia.
    va = v * (1 + rng.normal(0, 0.01, n)) + rng.normal(0, 0.03, n)
    vb = alpha * v * (1 + rng.normal(0, 0.012, n)) + beta + rng.normal(0, 0.03, n)

    # Frenadas.
    cold = np.flatnonzero((temp < 0.5) & (v > 4.0))
    icing = np.zeros(n, dtype=bool)
    rows = []
    starts = np.sort(rng.choice(cold, size=min(n_events * 3, len(cold)), replace=False))
    for s in starts:
        if len(rows) >= n_events:
            break
        if rows and s < rows[-1]["end"] + 3 * PER_DAY:
            continue
        ramp = int(rng.uniform(1, 12) * 6)
        floor = rng.uniform(0.5, 0.9)
        stopped = rng.random() < 0.5
        if severity == "leve":
            ramp = int(rng.uniform(3, 24) * 6)
            floor = rng.uniform(0.85, 0.97)
            stopped = False
        hold = int(rng.uniform(2, 24) * 6)
        stop = s + ramp
        end = stop + hold + 6
        if end >= n:
            break
        factor = np.ones(end - s)
        factor[:ramp] = np.linspace(1.0, floor, ramp)
        factor[ramp:ramp + hold] = floor
        factor[ramp + hold:] = np.linspace(floor, 1.0, 6)
        cup = rng.choice(["a", "b"])
        target = va if cup == "a" else vb
        seg = target[s:end] * factor
        if stopped:
            seg[ramp:ramp + hold] = 0.25
        target[s:end] = seg
        icing[s:end] = True
        rows.append({"onset": int(s), "stop": int(stop), "end": int(end), "cup": cup,
                     "stopped": bool(stopped)})
    events = pd.DataFrame(rows, columns=["onset", "stop", "end", "cup", "stopped"])
    return SyntheticPair(index, va, vb, temp, alpha, beta, icing, events)
