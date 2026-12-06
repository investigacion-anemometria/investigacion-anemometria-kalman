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


GATE = 4.0


def truncated_nll(e: np.ndarray, var: np.ndarray, limit: float = GATE) -> float:
    """Log-verosimilitud gaussiana negativa media, con ``z²`` truncado en ``limit²``.

    Es la versión robusta de la verosimilitud: una fila con hielo que se coló en el ajuste
    pesa lo mismo que cualquier fila rechazada por la puerta, no cientos de veces más.
    """
    ok = np.isfinite(e) & np.isfinite(var)
    z2 = np.minimum(e[ok] ** 2 / var[ok], limit ** 2)
    return 0.5 * float(np.mean(np.log(var[ok]) + z2)) if ok.any() else np.inf


def fit_variance_model(res: np.ndarray, x: np.ndarray, limit: float = GATE) -> tuple[float, float]:
    """``var = s0² + (s1·x)²`` para residuos de media 0, por verosimilitud truncada."""
    ok = np.isfinite(res) & np.isfinite(x)
    r, xx = res[ok], x[ok]

    def nll(theta):
        s = np.exp(2 * theta[0]) + np.exp(2 * theta[1]) * xx ** 2
        return truncated_nll(r, s, limit)

    sd = float(np.median(np.abs(r))) / 0.6745
    best = minimize(nll, [np.log(sd / 2), np.log(0.01)], method="Nelder-Mead")
    return float(np.exp(best.x[0])), float(np.exp(best.x[1]))


def robust_line(va, vb, limit: float = GATE, iters: int = 4):
    """Recta por mínimos cuadrados descartando en cada vuelta las filas con ``|z| > limit``."""
    ok = valid_rows(va, vb)
    keep = ok.copy()
    for _ in range(iters):
        slope, icpt = np.polyfit(va[keep], vb[keep], 1)
        res = vb - (slope * va + icpt)
        s0, s1 = fit_variance_model(res[ok], va[ok], limit)
        z = np.abs(res) / np.sqrt(s0 ** 2 + (s1 * va) ** 2)
        keep = ok & (z <= limit)
    return float(slope), float(icpt), s0, s1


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
