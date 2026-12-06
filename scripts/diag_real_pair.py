"""Diagnóstico sobre datos reales: ¿los residuos de cada método tienen autocorrelación?

Corre en la máquina de quien tiene los datos. **Lee los datos desde una ruta externa y escribe
solo cifras agregadas** (autocorrelaciones, umbrales, tasas, conteos). No escribe filas, fechas
de eventos ni nombres de columnas de la torre en la salida. Aun así, la salida describe una
torre real: **no commitearla en este repositorio, que es público.**

Qué mide, para cada método (identidad, recta fija, OLS móvil, Kalman), con y sin blanqueo:

- autocorrelación de ``z`` a 10 min, 1 h y 6 h en las filas limpias de prueba;
- ``φ`` del blanqueo y umbral CUSUM calibrado a 1 falsa alarma cada 30 días en filas cálidas;
- falsas alarmas en la prueba, en filas cálidas y frías fuera de eventos;
- si se da un catálogo de detenciones (etiqueta débil): detecciones en la primera hora de cada
  detención y alarmas que empiezan en las 6 h previas.

El catálogo se filtra aquí, no a mano, y se informa cuánto se descartó:

- **en calma:** la referencia marca menos de ``MIN_SPEED`` en más de la mitad del evento, y
  ningún método puede verlo (``--events-min-ref-frac``);
- **cálidas:** la mediana de temperatura del evento supera ``--warm``. Por la propia regla del
  ajuste ahí no hay hielo: son fallas de la cazoleta, no frenadas;
- **excluidas:** tocan un intervalo de ``--exclude`` (por ejemplo, fallas conocidas de la
  cazoleta). Esas filas tampoco entran al ajuste ni a las falsas alarmas.

Una detención de varias cazoletas a la vez es **un solo episodio**. Si el catálogo trae una
columna de episodio (``--events-episode-col``), la salida da también los identificadores de los
episodios detectados, para contar episodios distintos al sumar cazoletas. Los identificadores
los pone quien arma el catálogo: no deben ser fechas.

Es **exploratorio**: no es una prueba de victoria. Esa tiene que fijarse antes y correrse una
sola vez sobre un invierno reservado.

Ejemplo:
    python scripts/diag_real_pair.py --csv RUTA.csv.gz --cup COL_CAZOLETA --ref COL_REFERENCIA \\
        --temp COL_TEMPERATURA [--cup-qc COL_QC] [--events CATALOGO.csv --events-cup 3] \\
        [--events-episode-col episode] [--exclude FALLAS.csv] [--train-end AAAA-MM-DD] \\
        --out salida.json
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from kalmanrepro import METHODS
from kalmanrepro.common import MIN_SPEED, valid_rows
from kalmanrepro.detection import (ar1_coefficient, calibrate, episodes, false_alarm_rate,
                                   prewhiten, signals)

PRE_H = 6
EXCLUDE_H = 6


def autocorr(z, mask, lag):
    a, b = z[:-lag], z[lag:]
    ok = mask[:-lag] & mask[lag:] & np.isfinite(a) & np.isfinite(b)
    return float(np.corrcoef(a[ok], b[ok])[0, 1]) if ok.sum() > 100 else None


def load(a) -> pd.DataFrame:
    cols = [a.time_col, a.cup, a.ref, a.temp] + ([a.cup_qc] if a.cup_qc else [])
    df = pd.read_csv(a.csv, usecols=cols, parse_dates=[a.time_col], low_memory=False)
    df = df.set_index(a.time_col).sort_index()
    df = df[~df.index.duplicated()]
    df = df.reindex(pd.date_range(df.index[0], df.index[-1], freq="10min"))
    if a.cup_qc:
        bad = ~df[a.cup_qc].isin(["ok", "suspect"])
        df.loc[bad, a.cup] = np.nan
    return df


def interval_mask(index, starts, ends) -> np.ndarray:
    """Filas de ``index`` dentro de algún ``[inicio, fin]`` (cerrado en los dos extremos)."""
    m = np.zeros(len(index), dtype=bool)
    for s, e in zip(starts, ends):
        m[index.searchsorted(s): index.searchsorted(e, side="right")] = True
    return m


def exclude_mask(index, a) -> np.ndarray:
    if not a.exclude:
        return np.zeros(len(index), dtype=bool)
    ex = pd.read_csv(a.exclude, parse_dates=[a.events_start, a.events_end])
    if a.events_cup is not None and a.events_cup_col in ex:
        ex = ex[ex[a.events_cup_col].astype(str) == str(a.events_cup)]
    return interval_mask(index, ex[a.events_start], ex[a.events_end])


def event_masks(index, a, va, temp, excluded):
    """Detenciones del catálogo, filtradas.

    Devuelve las filas dentro de una detención, las filas a ±EXCLUDE_H h de **cualquier**
    detención del catálogo (también de las descartadas, que no son filas limpias), la lista de
    detenciones que se evalúan como ``(inicio, fin, episodio)`` y cuántas se descartaron.
    """
    n = len(index)
    inside = np.zeros(n, dtype=bool)
    near = np.zeros(n, dtype=bool)
    spans = []
    dropped = {"calm": 0, "warm": 0, "excluded": 0}
    if not a.events:
        return inside, near, spans, dropped
    ev = pd.read_csv(a.events, parse_dates=[a.events_start, a.events_end])
    if a.events_cup is not None:
        ev = ev[ev[a.events_cup_col].astype(str) == str(a.events_cup)]
    pad = pd.Timedelta(hours=EXCLUDE_H)
    for k, r in enumerate(ev.itertuples(index=False)):
        r = r._asdict()
        s, e = r[a.events_start], r[a.events_end]
        i0, i1 = index.searchsorted(s), index.searchsorted(e, side="right")
        if i1 <= i0:
            continue
        j0, j1 = index.searchsorted(s - pad), index.searchsorted(e + pad, side="right")
        near[j0:j1] = True
        if excluded[i0:i1].any():
            dropped["excluded"] += 1
            continue
        if np.mean(va[i0:i1] >= MIN_SPEED) < a.events_min_ref_frac:
            dropped["calm"] += 1
            continue
        t = temp[i0:i1]
        if np.isfinite(t).any() and np.nanmedian(t) > a.warm:
            dropped["warm"] += 1
            continue
        inside[i0:i1] = True
        episode = r[a.events_episode_col] if a.events_episode_col else k
        spans.append((i0, i1, str(episode)))
    return inside, near, spans, dropped


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--csv", required=True)
    ap.add_argument("--time-col", default="datetime")
    ap.add_argument("--cup", required=True, help="columna de la cazoleta evaluada")
    ap.add_argument("--ref", required=True, help="columna de la referencia (ultrasónico o gemela)")
    ap.add_argument("--temp", required=True, help="columna de temperatura del aire")
    ap.add_argument("--cup-qc", default=None, help="columna de calidad: se usan ok y suspect")
    ap.add_argument("--events", default=None, help="catálogo de detenciones (CSV)")
    ap.add_argument("--events-cup-col", default="cup")
    ap.add_argument("--events-cup", default=None)
    ap.add_argument("--events-start", default="start")
    ap.add_argument("--events-end", default="end")
    ap.add_argument("--events-episode-col", default=None,
                    help="columna con un identificador de episodio común a varias cazoletas")
    ap.add_argument("--events-min-ref-frac", type=float, default=0.5,
                    help="fracción mínima del evento con la referencia >= MIN_SPEED")
    ap.add_argument("--exclude", default=None,
                    help="intervalos a descartar (CSV con las columnas de inicio y fin del catálogo)")
    ap.add_argument("--warm", type=float, default=3.0,
                    help="umbral de filas cálidas, en °C; decir en el informe de qué sonda es")
    ap.add_argument("--train-end", default=None, help="fecha de fin del ajuste (por defecto 40 %%)")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    df = load(a)
    idx = df.index
    n = len(df)
    cut = idx.searchsorted(pd.Timestamp(a.train_end)) if a.train_end else int(0.4 * n)
    va, vb, temp = (df[c].to_numpy(float) for c in (a.ref, a.cup, a.temp))
    excluded = exclude_mask(idx, a)
    vb = np.where(excluded, np.nan, vb)
    inside, near, spans, dropped = event_masks(idx, a, va, temp, excluded)
    near |= excluded
    warm = temp > a.warm
    test = np.arange(n) >= cut
    ok = valid_rows(va, vb)
    clean = ok & ~near
    calib = (warm & clean)[:cut]

    result = {"n_rows": n, "train_frac": round(cut / n, 3),
              "coverage_ok": round(float(ok.mean()), 3),
              "warm_threshold": a.warm,
              "n_events_test": int(sum(s >= cut for s, _, _ in spans)),
              "n_events_train": int(sum(s < cut for s, _, _ in spans)),
              "n_episodes_test": len({ep for s, _, ep in spans if s >= cut}),
              "events_dropped": dropped,
              "methods": {}}
    for name, cls in METHODS.items():
        t0 = time.time()
        m = cls().fit(va[:cut], np.where(warm & ~near, vb, np.nan)[:cut])
        z_raw = m.run(va, vb).z(vb)
        for variant in ("raw", "bl"):
            phi = ar1_coefficient(z_raw[:cut], calib) if variant == "bl" else 0.0
            z = prewhiten(z_raw, phi) if variant == "bl" else z_raw
            h = calibrate(z[:cut], calib, 1.0)
            sig = signals(z, h)
            starts = np.array([s for s, _ in episodes(sig)], dtype=int)
            row = {
                "phi": round(phi, 3), "h": round(h, 1),
                "autocorr_10min": autocorr(z, test & clean, 1),
                "autocorr_1h": autocorr(z, test & clean, 6),
                "autocorr_6h": autocorr(z, test & clean, 36),
                "fa_warm_test_per30d": round(false_alarm_rate(sig, test & clean & warm), 2),
                "fa_cold_test_per30d": round(false_alarm_rate(sig, test & clean & ~warm), 2),
            }
            if spans:
                hits = {"detected": set(), "first_hour": set(), "alarm_6h_before": set()}
                counts = dict.fromkeys(hits, 0)
                for s, e, ep in spans:
                    if s < cut:
                        continue
                    found = {
                        "detected": ((starts >= s) & (starts < e)).any(),
                        "first_hour": ((starts >= s) & (starts < min(e, s + 6))).any(),
                        "alarm_6h_before": ((starts >= s - PRE_H * 6) & (starts < s)).any(),
                    }
                    for key, ok_ in found.items():
                        counts[key] += bool(ok_)
                        if ok_:
                            hits[key].add(ep)
                row.update({"events_detected": counts["detected"],
                            "events_detected_first_hour": counts["first_hour"],
                            "events_alarm_6h_before": counts["alarm_6h_before"]})
                if a.events_episode_col:
                    row.update({f"episodes_{k}": sorted(v) for k, v in hits.items()})
            label = name if variant == "raw" else f"{name}+bl"
            result["methods"][label] = row
        if hasattr(m, "params") and m.params is not None:
            result["kalman_params"] = {k: float(v) for k, v in vars(m.params).items()}
        if hasattr(m, "window"):
            result["rolling_window_rows"] = int(m.window)
        print(f"{name}: {time.time() - t0:.0f} s", flush=True)

    text = json.dumps(result, indent=2, ensure_ascii=False)
    if a.out:
        Path(a.out).write_text(text)
    print(text)


if __name__ == "__main__":
    main()
