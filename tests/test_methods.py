import numpy as np
import pandas as pd

from kalmanrepro import FixedOLS, KalmanTVR, RollingOLS
from kalmanrepro.detection import calibrate, cusum, false_alarm_rate, score_events
from kalmanrepro.kalman import KFParams, _kf_pass
from kalmanrepro.synthetic import generate


def _pair(n=3000, seed=0, alpha=0.98, beta=0.05):
    rng = np.random.default_rng(seed)
    va = rng.uniform(4, 12, n)
    vb = alpha * va + beta + rng.normal(0, 0.05, n)
    return va, vb


def test_kalman_without_drift_matches_ols():
    # Con q = 0 el Kalman es mínimos cuadrados recursivos: converge a la recta OLS.
    va, vb = _pair()
    pred, var, al, be = _kf_pass(va, vb, KFParams(0, 0, 0.05, 0.0), [1.0, 0.0],
                                 [[1e2, 0], [0, 1e2]])
    slope, icpt = np.polyfit(va, vb, 1)
    assert abs(al[-1] - slope) < 2e-3
    assert abs(be[-1] - icpt) < 2e-2


def test_kalman_tracks_step_change():
    va, vb = _pair(6000)
    vb[3000:] += 0.03 * va[3000:]
    m = KalmanTVR().fit(va[:2500], vb[:2500])
    p = m.run(va, vb)
    assert abs(p.extra["alpha"][-1] - 1.01) < 0.01


def test_predictions_are_causal():
    va, vb = _pair(2000)
    for m in (FixedOLS(), RollingOLS(), KalmanTVR()):
        m.fit(va[:1000], vb[:1000])
        p1 = m.run(va, vb).pred
        vb2 = vb.copy()
        vb2[1500:] += 5.0
        p2 = m.run(va, vb2).pred
        np.testing.assert_allclose(p1[:1501], p2[:1501])


def test_cusum_and_calibration():
    rng = np.random.default_rng(1)
    z = rng.normal(0, 1, 20000)
    stat = cusum(z)
    mask = np.ones_like(z, dtype=bool)
    h = calibrate(stat, mask, 1.0)
    assert false_alarm_rate(stat, h, mask) <= 1.0


def test_alarm_already_on_does_not_count():
    stat = np.zeros(100)
    stat[10:60] = 10
    ev = pd.DataFrame([{"onset": 20, "stop": 30, "end": 50, "cup": "b"}])
    assert not score_events(stat, 5, ev, 0, 100)["detected"].iloc[0]
    stat[10:20] = 0
    assert score_events(stat, 5, ev, 0, 100)["detected"].iloc[0]


def test_synthetic_events_are_cold():
    d = generate("estacionario", 0, days=200)
    assert len(d.events) > 0
    assert (d.temp[d.events["onset"]] < 0.5).all()
