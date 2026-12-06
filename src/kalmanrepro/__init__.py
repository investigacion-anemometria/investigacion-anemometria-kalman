"""Filtros de Kalman contra métodos lineales en pares redundantes de anemómetros."""

from .baselines import FixedOLS, Identity, RollingOLS
from .kalman import KalmanTVR

METHODS = {
    "identidad": Identity,
    "ols_fija": FixedOLS,
    "ols_movil": RollingOLS,
    "kalman": KalmanTVR,
}
