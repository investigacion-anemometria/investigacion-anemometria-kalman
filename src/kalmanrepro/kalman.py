"""Regresión con coeficientes variables en el tiempo, estimada con un filtro de Kalman.

Modelo para un par redundante de cazoletas ``a`` (regresora) y ``b`` (respuesta):

    v_b[t] = alpha[t] · v_a[t] + beta[t] + e[t],     e[t] ~ N(0, R[t])
    alpha[t] = alpha[t-1] + w_alpha,                 w_alpha ~ N(0, q_alpha)
    beta[t]  = beta[t-1]  + w_beta,                  w_beta  ~ N(0, q_beta)
    R[t] = s0² + (s1 · v_a[t])²

La versión lineal fija es el caso ``q_alpha = q_beta = 0``. Los hiperparámetros
``(q_alpha, q_beta, s0, s1)`` se estiman por máxima verosimilitud **truncada** (``common.
truncated_nll``) sobre el tramo de ajuste, recorriéndolo con la misma puerta que en la prueba.

Puerta de innovaciones (``common.Gate``): si ``|z| > gate`` el filtro predice pero no
actualiza, para que el estado no aprenda la frenada. Si la puerta rechazó demasiadas filas en
los últimos 7 días, se reabre sumando una covarianza de reinicio: así el filtro puede seguir un
escalón real (recambio, recalibración), a costa de aprender también un evento de hielo muy largo.

El paso es escalar a mano (matrices 2×2) porque numpy por paso es mucho más lento.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.optimize import minimize

from .common import MIN_SPEED, Gate, Prediction, robust_line, truncated_nll


@dataclass
class KFParams:
    q_alpha: float
    q_beta: float
    s0: float
    s1: float


def _kf_pass(va, vb, p: KFParams, x0, P0, gate: Gate | None = None, reset=(1e-3, 1e-2)):
    """Recorrido causal. Devuelve predicción a un paso, su varianza y el estado previo."""
    n = len(va)
    pred = np.full(n, np.nan)
    var = np.full(n, np.nan)
    alpha_hist = np.full(n, np.nan)
    beta_hist = np.full(n, np.nan)
    a, b = float(x0[0]), float(x0[1])
    p11, p12, p22 = float(P0[0][0]), float(P0[0][1]), float(P0[1][1])
    qa, qb = p.q_alpha, p.q_beta
    s0sq, s1sq = p.s0 ** 2, p.s1 ** 2
    for t in range(n):
        # Predicción del estado (paseo aleatorio): solo crece la covarianza.
        p11 += qa
        p22 += qb
        alpha_hist[t] = a
        beta_hist[t] = b
        x = va[t]
        y = vb[t]
        if not (x >= MIN_SPEED) or not (y == y):
            continue
        h1, h2 = x, 1.0
        yhat = a * h1 + b
        ph1 = p11 * h1 + p12 * h2
        ph2 = p12 * h1 + p22 * h2
        s = h1 * ph1 + h2 * ph2 + s0sq + s1sq * x * x
        pred[t] = yhat
        var[t] = s
        e = y - yhat
        verdict = gate(abs(e) / math.sqrt(s)) if gate is not None else "accept"
        if verdict == "reject":
            continue
        if verdict == "reopen":
            # Demasiados rechazos: reabrir sumando una covarianza de reinicio
            # (desvío ~3 % en alpha y ~0,1 m/s en beta), para poder seguir un escalón.
            p11 += reset[0]
            p22 += reset[1]
            ph1 = p11 * h1 + p12 * h2
            ph2 = p12 * h1 + p22 * h2
            s = h1 * ph1 + h2 * ph2 + s0sq + s1sq * x * x
        k1, k2 = ph1 / s, ph2 / s
        a += k1 * e
        b += k2 * e
        p11 -= k1 * ph1
        p12 -= k1 * ph2
        p22 -= k2 * ph2
    return pred, var, alpha_hist, beta_hist


class KalmanTVR:
    """Kalman de regresión variable con puerta de innovaciones."""

    name = "kalman"

    def __init__(self, gate: float = 4.0, gate_max: int = 432, fixed_coefs: bool = False):
        self.gate = gate
        self.gate_max = gate_max
        self.fixed_coefs = fixed_coefs
        self.params: KFParams | None = None
        self.x0 = None
        self.P0 = None

    def fit(self, va, vb):
        slope, icpt, s0, s1 = robust_line(va, vb)
        self.x0 = [slope, icpt]
        self.P0 = [[1e-4, 0.0], [0.0, 1e-3]]

        def unpack(theta):
            if self.fixed_coefs:
                return KFParams(0.0, 0.0, math.exp(theta[0]), math.exp(theta[1]))
            return KFParams(*np.exp(theta))

        def objective(theta):
            pred, var, *_ = _kf_pass(va, vb, unpack(theta), self.x0, self.P0,
                                     gate=Gate(self.gate, max_rejected=self.gate_max))
            return truncated_nll(vb - pred, var, self.gate)

        noise = [math.log(max(s0, 1e-3)), math.log(max(s1, 1e-4))]
        starts = [noise] if self.fixed_coefs else [
            [math.log(1e-10), math.log(1e-9)] + noise,
            [math.log(1e-7), math.log(1e-6)] + noise,
        ]
        best = None
        for start in starts:
            r = minimize(objective, start, method="Nelder-Mead",
                         options={"xatol": 1e-2, "fatol": 1e-5, "maxiter": 400})
            if best is None or r.fun < best.fun:
                best = r
        self.params = unpack(best.x)
        self.opt_ = {"nll": float(best.fun), "nit": int(best.nit), "success": bool(best.success)}
        return self

    def run(self, va, vb) -> Prediction:
        pred, var, al, be = _kf_pass(va, vb, self.params, self.x0, self.P0,
                                     gate=Gate(self.gate, max_rejected=self.gate_max))
        return Prediction(pred=pred, sd=np.sqrt(var), extra={"alpha": al, "beta": be})
