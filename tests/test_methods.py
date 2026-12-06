import numpy as np
import pandas as pd

from kalmanrepro import FixedOLS, KalmanTVR, RollingOLS
from kalmanrepro.detection import calibrate, episodes, false_alarm_rate, score_events, signals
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
    mask = np.ones_like(z, dtype=bool)
    h = calibrate(z, mask, 1.0)
    assert false_alarm_rate(signals(z, h), mask) <= 1.0


def test_cusum_restarts_after_signal():
    # Tras una frenada larga, la siguiente tiene que poder detectarse.
    z = np.zeros(3000)
    z[100:400] = -30
    z[2000:2050] = -30
    starts = [s for s, _ in episodes(signals(z, 5.0))]
    assert starts == [100, 2000]


def test_episode_already_on_does_not_count():
    sig = np.zeros(100, dtype=bool)
    sig[10:60] = True
    ev = pd.DataFrame([{"onset": 20, "stop": 30, "end": 50, "cup": "b"}])
    assert not score_events(sig, ev, 0, 100)["detected"].iloc[0]
    sig[10:20] = False
    assert score_events(sig, ev, 0, 100)["detected"].iloc[0]


def test_kalman_fit_ignores_leaked_icing():
    # Filas con hielo coladas en el ajuste no deben inflar la deriva estimada.
    va, vb = _pair(5000)
    vb[1000:1150] = 0.25
    m = KalmanTVR().fit(va, vb)
    assert m.params.q_alpha < 1e-7


def test_synthetic_events_are_cold():
    d = generate("estacionario", 0, days=200)
    assert len(d.events) > 0
    assert (d.temp[d.events["onset"]] < 0.5).all()


def test_realistic_generator_matches_design():
    from kalmanrepro.synthetic_real import generate_realistic

    d = generate_realistic("realista_huecos", 0, days=365)
    assert len(d.events) > 5
    assert ((d.events["stop"] - d.events["onset"]) == 6).all()
    assert (d.cup[d.events["stop"]] < 0.35).all()          # detenida en el offset
    assert 0.5 < np.isnan(d.us).mean() < 0.75
    assert ((d.temp[d.events["onset"]] > -4) & (d.temp[d.events["onset"]] < 1)).all()


def test_prewhiten_removes_ar1():
    from kalmanrepro.detection import ar1_coefficient, prewhiten

    rng = np.random.default_rng(3)
    z = np.empty(20000)
    z[0] = 0
    for i in range(1, len(z)):
        z[i] = 0.8 * z[i - 1] + rng.normal(0, 0.6)
    mask = np.ones_like(z, dtype=bool)
    phi = ar1_coefficient(z, mask)
    assert abs(phi - 0.8) < 0.02
    e = prewhiten(z, phi)
    assert abs(ar1_coefficient(e, mask)) < 0.03
