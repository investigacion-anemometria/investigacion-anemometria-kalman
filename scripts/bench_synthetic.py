"""Banco sintético: Kalman contra métodos lineales (ver README, «Criterio»).

Uso:
    python scripts/bench_synthetic.py [--seeds 10] [--days 365] [--severity normal|leve]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

import numpy as np
import pandas as pd

from kalmanrepro import METHODS
from kalmanrepro.common import valid_rows
from kalmanrepro.detection import calibrate, false_alarm_rate, score_events, signals
from kalmanrepro.synthetic import SCENARIOS, generate

TRAIN_FRAC = 0.4
FA_TARGET = 1.0      # falsas alarmas por 30 días en filas cálidas del ajuste
WARM = 3.0           # °C


def run_one(scenario: str, seed: int, days: int, severity: str = "normal") -> list[dict]:
    d = generate(scenario, seed, days=days, severity=severity)
    n = len(d.va)
    cut = int(TRAIN_FRAC * n)
    tr = slice(0, cut)
    test = np.zeros(n, dtype=bool)
    test[cut:] = True
    ok = valid_rows(d.va, d.vb)
    warm = d.temp > WARM
    clean_test = test & ok & ~d.icing
    out = []
    for name, cls in METHODS.items():
        t0 = time.time()
        # Ajuste solo con filas cálidas: ahí no puede haber hielo. Las frías quedan sin dato.
        vb_fit = np.where(warm, d.vb, np.nan)[tr]
        m = cls().fit(d.va[tr], vb_fit)
        p = m.run(d.va, d.vb)
        z = p.z(d.vb)
        h = calibrate(z[:cut], (warm & ok & ~d.icing)[:cut], FA_TARGET)
        sig = signals(z, h)
        err = (d.vb - p.pred)[clean_test]
        ev = score_events(sig, d.events, cut, n)
        out.append({
            "scenario": scenario, "seed": seed, "method": name,
            "rmse_clean": float(np.sqrt(np.nanmean(err ** 2))),
            "h": h,
            "fa_warm_test": false_alarm_rate(sig, test & warm & ok & ~d.icing),
            "fa_cold_test": false_alarm_rate(sig, test & ~warm & ok & ~d.icing),
            "n_events": int(len(ev)),
            "detected": int(ev["detected"].sum()) if len(ev) else 0,
            "before_stop": int(ev["before_stop"].sum()) if len(ev) else 0,
            "median_delay_h": float(ev["delay_h"].median()) if len(ev) and ev["detected"].any() else None,
            "seconds": round(time.time() - t0, 1),
            "params": _params(m),
        })
    return out


def _params(m) -> dict:
    if hasattr(m, "params") and m.params is not None:
        return {k: float(v) for k, v in vars(m.params).items()}
    if hasattr(m, "window"):
        return {"window": int(m.window)}
    if hasattr(m, "slope"):
        return {"slope": float(m.slope), "intercept": float(m.intercept)}
    return {}


def summarize(df: pd.DataFrame) -> dict:
    """Criterio preregistrado: aviso antes de la detención, pareado por semilla."""
    summary = {}
    linear = ["identidad", "ols_fija", "ols_movil"]
    for sc, g in df.groupby("scenario"):
        tab = g.pivot(index="seed", columns="method", values="before_stop")
        rate = g.groupby("method")[["before_stop", "detected", "n_events"]].sum()
        best_lin = max(linear, key=lambda k: rate.loc[k, "before_stop"])
        wins = int((tab["kalman"] > tab[best_lin]).sum())
        ties = int((tab["kalman"] == tab[best_lin]).sum())
        fa = g.groupby("method")[["fa_warm_test", "fa_cold_test"]].median()
        rmse = g.groupby("method")["rmse_clean"].median()
        summary[sc] = {
            "before_stop_rate": (rate["before_stop"] / rate["n_events"]).round(3).to_dict(),
            "detected_rate": (rate["detected"] / rate["n_events"]).round(3).to_dict(),
            "median_delay_h": g.groupby("method")["median_delay_h"].median().round(2).to_dict(),
            "fa_warm_test_median": fa["fa_warm_test"].round(2).to_dict(),
            "fa_cold_test_median": fa["fa_cold_test"].round(2).to_dict(),
            "rmse_clean_median": rmse.round(4).to_dict(),
            "best_linear": best_lin,
            "kalman_wins_seeds": wins,
            "kalman_ties_seeds": ties,
            "n_seeds": int(tab.shape[0]),
        }
        n = tab.shape[0]
        fa_ok = fa.loc["kalman", "fa_warm_test"] <= 1.5 * max(fa.loc[best_lin, "fa_warm_test"], 0.5)
        summary[sc]["kalman_beats_linear"] = bool(wins >= int(np.ceil(0.7 * n)) and fa_ok)
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--days", type=int, default=365)
    ap.add_argument("--scenarios", nargs="*", default=list(SCENARIOS))
    ap.add_argument("--severity", choices=["normal", "leve"], default="normal")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    rows = []
    for sc in a.scenarios:
        for seed in range(a.seeds):
            rows += run_one(sc, seed, a.days, a.severity)
            print(sc, seed, "ok", flush=True)
    df = pd.DataFrame(rows)
    out = a.out or ("results/metrics/bench_synthetic_v1.json" if a.severity == "normal"
                    else "results/metrics/bench_synthetic_v2_leve.json")
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True).stdout.strip()
    payload = {
        "provenance": {"git_commit": commit, "seeds": a.seeds, "days": a.days,
                       "train_frac": TRAIN_FRAC, "fa_target_per_30d": FA_TARGET,
                       "severity": a.severity},
        "summary": summarize(df),
        "runs": df.to_dict(orient="records"),
    }
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=float))
    print(json.dumps(payload["summary"], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
