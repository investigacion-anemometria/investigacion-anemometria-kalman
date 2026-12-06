"""Métodos lineales contra los que compite el Kalman.

- ``Identity``: ``v_b = v_a``, la relación de transferencia del Anexo K.
- ``FixedOLS``: recta ajustada una vez sobre el tramo de ajuste. Es lo que hace un ajuste
  lineal clásico entre cazoletas.
- ``RollingOLS``: recta reajustada en cada paso con las últimas ``window`` filas válidas. La
  ventana se elige por verosimilitud sobre el tramo de ajuste, como los hiperparámetros del
  Kalman. Usa la misma puerta de innovaciones (al reabrirla vacía la ventana), para que la comparación sea justa: sin puerta,
  la ventana aprendería la frenada.

La varianza de los tres usa el mismo modelo que el Kalman, ``s0² + (s1·v_a)²``, ajustado
sobre sus residuos en el tramo de ajuste. Todos los ajustes son **robustos** (verosimilitud
truncada en ``|z| = 4``, como la puerta): una fila con hielo colada en el ajuste no lo arrastra.
"""

from __future__ import annotations

import math
from collections import deque

import numpy as np

from .common import (GATE, MIN_SPEED, Gate, Prediction, fit_variance_model, robust_line,
                     truncated_nll, valid_rows)


class Identity:
    name = "identidad"

    def fit(self, va, vb):
        ok = valid_rows(va, vb)
        self.s0, self.s1 = fit_variance_model(vb[ok] - va[ok], va[ok])
        return self

    def run(self, va, vb) -> Prediction:
        pred = np.where(va >= MIN_SPEED, va, np.nan)
        return Prediction(pred, np.sqrt(self.s0 ** 2 + (self.s1 * va) ** 2))


class FixedOLS:
    name = "ols_fija"

    def fit(self, va, vb):
        self.slope, self.intercept, self.s0, self.s1 = robust_line(va, vb)
        return self

    def run(self, va, vb) -> Prediction:
        pred = np.where(va >= MIN_SPEED, self.slope * va + self.intercept, np.nan)
        return Prediction(pred, np.sqrt(self.s0 ** 2 + (self.s1 * va) ** 2))


def _rolling_pass(va, vb, window, s0, s1, gate: Gate | None = None):
    """OLS sobre las últimas ``window`` filas aceptadas, con sumas corridas."""
    n = len(va)
    pred = np.full(n, np.nan)
    buf: deque = deque()
    sx = sy = sxx = sxy = 0.0
    for t in range(n):
        x, y = va[t], vb[t]
        if not (x >= MIN_SPEED) or not (y == y):
            continue
        m = len(buf)
        if m >= 30:
            den = m * sxx - sx * sx
            slope = (m * sxy - sx * sy) / den if den > 0 else 1.0
            icpt = (sy - slope * sx) / m
            pred[t] = slope * x + icpt
            sd = math.sqrt(s0 * s0 + (s1 * x) ** 2)
            verdict = gate(abs(y - pred[t]) / sd) if gate is not None else "accept"
            if verdict == "reject":
                continue
            if verdict == "reopen":
                # Demasiados rechazos: vaciar la ventana y reaprender.
                buf.clear()
                sx = sy = sxx = sxy = 0.0
        buf.append((x, y))
        sx += x
        sy += y
        sxx += x * x
        sxy += x * y
        if len(buf) > window:
            ox, oy = buf.popleft()
            sx -= ox
            sy -= oy
            sxx -= ox * ox
            sxy -= ox * oy
    return pred


class RollingOLS:
    name = "ols_movil"

    # Ventanas candidatas en filas válidas de 10 min: 1, 3, 7, 14 y 28 días.
    WINDOWS = (144, 432, 1008, 2016, 4032)

    def __init__(self, gate: float = 4.0, gate_max: int = 432):
        self.gate = gate
        self.gate_max = gate_max

    def fit(self, va, vb):
        ok = valid_rows(va, vb)
        # La puerta necesita una escala de ruido: se toma la de la recta fija robusta.
        *_, g0, g1 = robust_line(va, vb)
        best = None
        for w in self.WINDOWS:
            pred = _rolling_pass(va, vb, w, g0, g1, Gate(self.gate, max_rejected=self.gate_max))
            res = (vb - pred)[ok]
            s0, s1 = fit_variance_model(res, va[ok])
            nll = truncated_nll(res, s0 ** 2 + (s1 * va[ok]) ** 2)
            if best is None or nll < best[0]:
                best = (nll, w, s0, s1)
        _, self.window, self.s0, self.s1 = best
        return self

    def run(self, va, vb) -> Prediction:
        pred = _rolling_pass(va, vb, self.window, self.s0, self.s1,
                             Gate(self.gate, max_rejected=self.gate_max))
        return Prediction(pred, np.sqrt(self.s0 ** 2 + (self.s1 * va) ** 2))
