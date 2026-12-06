"""Banco v3 «realista» (ver README, «Criterio v3»).

Uso:
    python scripts/bench_realistic.py [--seeds 10] [--scenarios realista realista_huecos]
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
from kalmanrepro.detection import (ar1_coefficient, calibrate, episodes, false_alarm_rate,
                                   prewhiten, signals)
from kalmanrepro.synthetic_real import REAL_SCENARIOS, generate_realistic

TRAIN_FRAC = 0.4
FA_TARGET = 1.0
WARM = 3.0
REFERENCES = ("ultrasonico", "gemela")


def score(sig, events, lo, hi):
    starts = np.array([s for s, _ in episodes(sig)], dtype=int)
    rows = []
    for ev in events.itertuples():
        if not (lo <= ev.onset < hi):
            continue
        inside = starts[(starts >= ev.onset) & (starts < ev.end)]
        rows.append({"detected": len(inside) > 0,
                     # Estrictamente antes: la fila de la detención ya no es aviso previo.
                     "before_stop": bool(len(inside) and inside[0] < ev.stop),
                     "at_stop": bool(len(inside) and inside[0] == ev.stop),
                     "delay_h": (inside[0] - ev.stop) / 6.0 if len(inside) else np.nan,
                     "twin_iced": ev.twin_iced})
    return pd.DataFrame(rows)


def _metrics(sig, ev, d, test, clean, warm, cut, n, z, vb, pred) -> dict:
    has = len(ev) > 0
    part_eps = [s for s, _ in episodes(sig) if s >= cut and d.partial[s]]
    return {
        "rmse_clean": float(np.sqrt(np.nanmean((vb - pred)[test & clean] ** 2))),
        "coverage_test": float(np.isfinite(z[test]).mean()),
        "fa_test": false_alarm_rate(sig, test & clean),
        "fa_cold_test": false_alarm_rate(sig, test & clean & ~warm),
        "alarms_partial_test": len(part_eps),
        "n_events": int(len(ev)),
        "detected": int(ev["detected"].sum()) if has else 0,
        "before_stop": int(ev["before_stop"].sum()) if has else 0,
        "at_stop": int(ev["at_stop"].sum()) if has else 0,
        "detected_twin_iced": int(ev.loc[ev.twin_iced, "detected"].sum()) if has else 0,
        "n_twin_iced": int(ev["twin_iced"].sum()) if has else 0,
        "median_delay_from_stop_h": (float(ev["delay_h"].median())
                                     if has and ev["detected"].any() else None),
    }


def run_one(scenario, seed, days, variants=("raw",)):
    d = generate_realistic(scenario, seed, days=days)
    n = len(d.cup)
    cut = int(TRAIN_FRAC * n)
    warm = d.temp > WARM
    test = np.arange(n) >= cut
    out = []
    for ref in REFERENCES:
        va = d.us if ref == "ultrasonico" else d.twin
        vb = d.cup
        ok = valid_rows(va, vb)
        clean = ok & ~d.icing & ~d.partial & ~d.twin_icing
        for name, cls in METHODS.items():
            t0 = time.time()
            m = cls().fit(va[:cut], np.where(warm, vb, np.nan)[:cut])
            p = m.run(va, vb)
            fit_s = round(time.time() - t0, 1)
            z_raw = p.z(vb)
            calib = (warm & clean)[:cut]
            for variant in variants:
                phi = ar1_coefficient(z_raw[:cut], calib) if variant == "bl" else 0.0
                z = prewhiten(z_raw, phi) if variant == "bl" else z_raw
                h = calibrate(z[:cut], calib, FA_TARGET)
                sig = signals(z, h)
                ev = score(sig, d.events, cut, n)
                row = _metrics(sig, ev, d, test, clean, warm, cut, n, z, vb, p.pred)
                row.update({"scenario": scenario, "seed": seed, "reference": ref,
                            "method": name if variant == "raw" else f"{name}+bl",
                            "phi": phi, "h": h, "seconds": fit_s})
                out.append(row)
    return out


def summarize(df, linear=("identidad", "ols_fija", "ols_movil")):
    linear = list(linear)
    summary = {}
    for (sc, ref), g in df.groupby(["scenario", "reference"]):
        tot = g.groupby("method")[["before_stop", "at_stop", "detected", "n_events", "detected_twin_iced",
                                   "n_twin_iced"]].sum()
        tab = g.pivot(index="seed", columns="method", values="before_stop")
        best = max(linear, key=lambda k: (tot.loc[k, "before_stop"], tot.loc[k, "detected"]))
        fa = g.groupby("method")["fa_test"].median()
        wins = int((tab["kalman"] > tab[best]).sum())
        n = tab.shape[0]
        summary[f"{sc}/{ref}"] = {
            "before_stop_rate": (tot["before_stop"] / tot["n_events"]).round(3).to_dict(),
            "at_stop_rate": (tot["at_stop"] / tot["n_events"]).round(3).to_dict(),
            "detected_rate": (tot["detected"] / tot["n_events"]).round(3).to_dict(),
            "h_median": g.groupby("method")["h"].median().round(1).to_dict(),
            "detected_rate_twin_iced": (tot["detected_twin_iced"] / tot["n_twin_iced"]).round(3).to_dict(),
            "median_delay_from_stop_h": g.groupby("method")["median_delay_from_stop_h"].median().round(2).to_dict(),
            "fa_test_median": fa.round(2).to_dict(),
            "fa_cold_test_median": g.groupby("method")["fa_cold_test"].median().round(2).to_dict(),
            "alarms_partial_test_median": g.groupby("method")["alarms_partial_test"].median().to_dict(),
            "rmse_clean_median": g.groupby("method")["rmse_clean"].median().round(4).to_dict(),
            "coverage_test_median": g.groupby("method")["coverage_test"].median().round(3).to_dict(),
            "best_linear": best,
            "kalman_wins_seeds": wins,
            "kalman_ties_seeds": int((tab["kalman"] == tab[best]).sum()),
            "n_seeds": n,
            "kalman_beats_linear": bool(wins >= int(np.ceil(0.7 * n))
                                        and fa["kalman"] <= 1.5 * max(fa[best], 0.5)),
        }
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=10)
    ap.add_argument("--seed-start", type=int, default=0, help="para repartir semillas entre procesos")
    ap.add_argument("--days", type=int, default=365)
    ap.add_argument("--scenarios", nargs="*", default=list(REAL_SCENARIOS))
    ap.add_argument("--prewhiten", action="store_true",
                    help="criterio v4: agrega las variantes +bl y compara contra los lineales +bl")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    rows = []
    for sc in a.scenarios:
        for seed in range(a.seed_start, a.seed_start + a.seeds):
            rows += run_one(sc, seed, a.days, ("raw", "bl") if a.prewhiten else ("raw",))
            print(sc, seed, "ok", flush=True)
    df = pd.DataFrame(rows)
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True,
                            text=True).stdout.strip()
    linear = ("identidad", "ols_fija", "ols_movil")
    if a.prewhiten:
        linear = tuple(f"{x}+bl" for x in linear)
    out = a.out or ("results/metrics/bench_realistic_v4_prewhiten.json" if a.prewhiten
                    else "results/metrics/bench_realistic_v3.json")
    payload = {"provenance": {"git_commit": commit, "seeds": a.seeds, "days": a.days,
                              "train_frac": TRAIN_FRAC, "fa_target_per_30d": FA_TARGET,
                              "prewhiten": a.prewhiten},
               "summary": summarize(df, linear), "runs": df.to_dict(orient="records")}
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=float))
    print(json.dumps(payload["summary"], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
