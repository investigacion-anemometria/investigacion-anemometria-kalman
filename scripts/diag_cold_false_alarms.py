"""Diagnóstico: ¿las falsas alarmas frías caen en las 24 h que siguen a una frenada?

Corre 3 semillas de `deriva` y `sombra` con frenadas leves (v2). Uso: python scripts/diag_cold_false_alarms.py
"""
import numpy as np
from kalmanrepro import METHODS
from kalmanrepro.common import valid_rows
from kalmanrepro.detection import calibrate, signals, episodes
from kalmanrepro.synthetic import generate
tot={}
for sc in ["deriva","sombra"]:
  for seed in range(3):
    d=generate(sc,seed,severity="leve"); n=len(d.va); cut=int(.4*n); warm=d.temp>3; ok=valid_rows(d.va,d.vb)
    after=np.zeros(n,bool)
    for ev in d.events.itertuples(): after[ev.end:ev.end+144]=True
    for name in ["ols_fija","ols_movil","kalman"]:
        m=METHODS[name]().fit(d.va[:cut],np.where(warm,d.vb,np.nan)[:cut]); z=m.run(d.va,d.vb).z(d.vb)
        h=calibrate(z[:cut],(warm&ok&~d.icing)[:cut]); sig=signals(z,h)
        st=[s for s,_ in episodes(sig) if s>=cut and not warm[s] and not d.icing[s]]
        a=sum(after[s] for s in st)
        t=tot.setdefault((sc,name),[0,0]); t[0]+=a; t[1]+=len(st)
for k,(a,b) in tot.items(): print(k, f"{a}/{b} falsas alarmas frías en las 24 h tras una frenada")
