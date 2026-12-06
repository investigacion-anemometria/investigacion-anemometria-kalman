"""Piezas compartidas por todos los métodos.

Todos los métodos exponen ``fit(va, vb)`` sobre el tramo de ajuste y ``run(va, vb)`` sobre la
serie completa, y devuelven una predicción **causal a un paso** de ``vb`` con su desvío. Con
eso la detección es idéntica para todos: ``z = (vb − pred) / sd``.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import minimize

# Por debajo de esta velocidad la relación entre cazoletas no informa (offset, arranque).
MIN_SPEED = 3.0


@dataclass
class Prediction:
    pred: np.ndarray
    sd: np.ndarray
    extra: dict = field(default_factory=dict)

    def z(self, vb: np.ndarray) -> np.ndarray:
        return (vb - self.pred) / self.sd


def valid_rows(va, vb) -> np.ndarray:
    return np.isfinite(va) & np.isfinite(vb) & (va >= MIN_SPEED)


def fit_variance_model(res: np.ndarray, x: np.ndarray) -> tuple[float, float]:
    """Máxima verosimilitud de ``var = s0² + (s1·x)²`` para residuos ``res`` de media 0."""
    ok = np.isfinite(res) & np.isfinite(x)
    r2, x2 = res[ok] ** 2, x[ok] ** 2

    def nll(theta):
        s = np.exp(2 * theta[0]) + np.exp(2 * theta[1]) * x2
        return 0.5 * float(np.mean(np.log(s) + r2 / s))

    sd = float(np.std(res[ok]))
    best = minimize(nll, [np.log(sd / 2), np.log(0.01)], method="Nelder-Mead")
    return float(np.exp(best.x[0])), float(np.exp(best.x[1]))


class Gate:
    """Puerta de innovaciones compartida por los métodos adaptativos.

    Rechaza la fila si ``|z| > limit``. Lleva la cuenta de rechazos en las últimas ``span``
    filas válidas (7 días); si llega a ``max_rejected`` (3 días), pide **reabrir**: la
    relación cambió de verdad (recambio, recalibración) y hay que reaprenderla. Una frenada de
    hasta ~37 h no la reabre.
    """

    def __init__(self, limit: float = 4.0, span: int = 1008, max_rejected: int = 432):
        self.limit = limit
        self.span = span
        self.max_rejected = max_rejected
        self.hist: deque = deque()
        self.count = 0

    def __call__(self, abs_z: float) -> str:
        reject = abs_z > self.limit
        self.hist.append(reject)
        self.count += reject
        if len(self.hist) > self.span:
            self.count -= self.hist.popleft()
        if not reject:
            return "accept"
        if self.count >= self.max_rejected:
            self.hist.clear()
            self.count = 0
            return "reopen"
        return "reject"
