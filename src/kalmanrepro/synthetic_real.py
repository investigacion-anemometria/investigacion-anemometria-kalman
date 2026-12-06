"""Generador v3 «realista»: una cazoleta, su gemela y un ultrasónico a otra altura.

Los órdenes de magnitud salen de lo observado en torres de medición reales con pares
redundantes de cazoletas y ultrasónicos (ver ``docs/realismo-sintetico.md``). No reproduce
ninguna torre en particular.

Lo que cambia respecto del v1/v2 (``synthetic.py``):

- **Referencia ultrasónica.** Aquí el ultrasónico no se congela (en las torres no está
  probado), pero está a otra altura: el
  cociente cazoleta/ultrasónico depende de la cizalladura, que cambia con la estabilidad del
  aire (ciclo diario más un proceso lento).
- **La gemela también se congela** en la mayoría de las frenadas (``p_twin``), con su propio
  desfase y duración. Comparar contra la gemela queda ciego en esos casos.
- **Frenado previo corto:** nada hasta la última hora; en ella la cazoleta baja a ~0,89 de su
  valor y después se detiene en el offset de su función de transferencia (0,21–0,34 m/s).
  En las torres ese frenado aparece en algo más de la mitad de las detenciones; el v3 se lo
  pone a todas, así que su aviso previo es optimista.
- **Detención** log-normal, mediana 3,5 h, recortada a 45 h.
- **Hielo parcial sin detención:** horas frías y húmedas con la cazoleta al 0,89–0,92 de su
  valor. No es una frenada, pero tampoco es «normal»: se reporta aparte.
- **Sombra del mástil en sector:** cada cazoleta pierde hasta 10–14 % con el viento en ±30° de
  su estela (brazo + 180°); los brazos de un par están opuestos.
- **Huecos del ultrasónico** opcionales (``us_missing``), en bloques de días.

Hielo solo con ``T`` entre −4 y 1 °C y humedad alta, como en los datos.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

PER_DAY = 144
REAL_SCENARIOS = ("realista", "realista_huecos")


@dataclass
class RealisticSite:
    index: pd.DatetimeIndex
    cup: np.ndarray        # cazoleta evaluada
    twin: np.ndarray       # su gemela (mismo nivel, brazo opuesto)
    us: np.ndarray         # ultrasónico a otra altura (NaN en huecos)
    temp: np.ndarray
    rh: np.ndarray
    direction: np.ndarray
    icing: np.ndarray      # True durante frenado previo + detención de la cazoleta evaluada
    partial: np.ndarray    # True durante hielo parcial sin detención
    twin_icing: np.ndarray # True durante frenado previo + detención de la gemela
    events: pd.DataFrame   # onset (comienzo del frenado previo), stop, end, twin_iced


def _ar1(rng, n, phi, sd):
    e = rng.normal(0.0, sd, n)
    out = np.empty(n)
    out[0] = e[0] / np.sqrt(1 - phi ** 2)
    for t in range(1, n):
        out[t] = phi * out[t - 1] + e[t]
    return out


def _wake(direction_deg, boom_deg, depth):
    """Pérdida por estela: coseno elevado de ±30° alrededor de ``boom + 180°``."""
    d = (direction_deg - (boom_deg + 180.0) + 180.0) % 360.0 - 180.0
    w = np.where(np.abs(d) < 30.0, 0.5 * (1 + np.cos(np.pi * d / 30.0)), 0.0)
    return 1.0 - depth * w


def _apply_stop(series, rng, start, stop, end, offset):
    """Frenado previo de ``start`` a ``stop`` y detención hasta ``end``."""
    ramp = stop - start
    floor = float(np.clip(rng.normal(0.89, 0.05), 0.75, 0.98))
    series[start:stop] *= np.linspace(1.0, floor, ramp)
    series[stop:end] = offset


def generate_realistic(scenario: str, seed: int, days: int = 365, n_events: int = 20,
                       p_twin: float = 0.72) -> RealisticSite:
    if scenario not in REAL_SCENARIOS:
        raise ValueError(f"escenario desconocido: {scenario}")
    rng = np.random.default_rng(seed)
    n = days * PER_DAY
    t = np.arange(n)
    day = t / PER_DAY
    index = pd.date_range("2025-01-01", periods=n, freq="10min")
    diurnal = np.sin(2 * np.pi * (day - 0.25))

    # Clima: verano en enero (~11,5 °C), invierno en junio (~1 °C).
    temp = 6.2 + 5.3 * np.cos(2 * np.pi * day / 365) + 2.0 * diurnal + _ar1(rng, n, 0.999, 0.09)
    rh = np.clip(82 - 2.0 * (temp - 6) - 6 * diurnal + _ar1(rng, n, 0.995, 1.2), 30, 100)

    # Viento a la altura de la cazoleta y dirección (paseo aleatorio con saltos).
    v = np.exp(np.log(7.0) + _ar1(rng, n, 0.995, 0.05) + 0.08 * diurnal)
    jumps = np.where(rng.random(n) < 1 / 1500, rng.normal(0, 90, n), 0.0)
    direction = (200 + np.cumsum(rng.normal(0, 2.0, n)) + np.cumsum(jumps)) % 360

    # Cizalladura hacia el ultrasónico: mayor de noche (estable) y con un proceso lento.
    stability = -diurnal + _ar1(rng, n, 0.998, 0.06)
    shear = 0.95 * np.exp(0.035 * stability)

    # Mediciones limpias.
    depth_a, depth_b = rng.uniform(0.10, 0.14, 2)
    cup = v * _wake(direction, 0.0, depth_a) * (1 + rng.normal(0, 0.01, n)) + rng.normal(0, 0.03, n)
    twin = (v * _wake(direction, 180.0, depth_b) * (1 + rng.normal(0, 0.01, n))
            + rng.normal(0, 0.03, n))
    us = v / shear * (1 + rng.normal(0, 0.02, n)) + rng.normal(0, 0.05, n)

    # Hielo parcial sin detención: tramos frío-húmedos con la cazoleta al 0,89–0,92.
    icing_ok = (temp > -4) & (temp < 1) & (rh > 93)
    partial = np.zeros(n, dtype=bool)
    for s in rng.choice(np.flatnonzero(icing_ok), size=min(25, icing_ok.sum()), replace=False):
        e = min(n, s + int(rng.uniform(2, 12) * 6))
        f = rng.uniform(0.89, 0.92)
        cup[s:e] *= f
        twin[s:e] *= rng.uniform(0.89, 0.92)
        partial[s:e] = True

    # Frenadas con detención.
    icing = np.zeros(n, dtype=bool)
    twin_icing = np.zeros(n, dtype=bool)
    rows = []
    cands = np.sort(rng.choice(np.flatnonzero(icing_ok & (v > 3)),
                               size=min(n_events * 5, icing_ok.sum()), replace=False))
    for s in cands:
        if len(rows) >= n_events:
            break
        if rows and s < rows[-1]["end"] + 2 * PER_DAY:
            continue
        stop = s + 6                                   # una hora de frenado previo
        hold = int(min(45.0, rng.lognormal(np.log(3.5), 0.9)) * 6)
        end = stop + hold
        if end + 6 >= n:
            break
        partial[s:end] = False
        _apply_stop(cup, rng, s, stop, end, rng.uniform(0.21, 0.34))
        twin_iced = bool(rng.random() < p_twin)
        if twin_iced:
            lag = int(rng.normal(0, 6))
            ts = int(np.clip(s + lag, 0, n - 20))
            th = int(min(45.0, rng.lognormal(np.log(3.5), 0.9)) * 6)
            te = min(n - 1, ts + 6 + th)
            _apply_stop(twin, rng, ts, ts + 6, te, rng.uniform(0.21, 0.34))
            twin_icing[ts:te] = True
        icing[s:end] = True
        rows.append({"onset": int(s), "stop": int(stop), "end": int(end), "twin_iced": twin_iced})

    # Huecos del ultrasónico: bloques de 1–10 días hasta ~60 % del tiempo.
    if scenario == "realista_huecos":
        missing = np.zeros(n, dtype=bool)
        while missing.mean() < 0.6:
            s = rng.integers(0, n)
            missing[s:s + int(rng.uniform(1, 10) * PER_DAY)] = True
        us = np.where(missing, np.nan, us)

    events = pd.DataFrame(rows, columns=["onset", "stop", "end", "twin_iced"])
    return RealisticSite(index, cup, twin, us, temp, rh, direction, icing, partial, twin_icing,
                         events)
