# Control v4: ¿la ventaja es del Kalman o de blanquear los residuos?

**Fecha:** 2026-12-06 · **Commit:** `d9c4400` · **Datos:** sintéticos v3, escenario
`realista`, 10 semillas · **Cifras:** `results/metrics/bench_realistic_v4_prewhiten.json` ·
**Criterio:** README, «Criterio v4»

## Respuesta corta

**Las dos cosas, en partes distintas.**

- **Detectar la detención en el acto es mérito del blanqueo.** Un lineal blanqueado la detecta
  casi tan bien como el Kalman.
- **Avisar antes de la detención es mérito del Kalman.** El blanqueo no lo recupera.

Por la regla fijada, el Kalman sin blanquear vence al mejor lineal blanqueado con la gemela
(7 de 10 semillas). Con el ultrasónico gana en 10 de 10, pero sus falsas alarmas (1,77 cada
30 días) superan 1,5 veces las de la recta fija blanqueada (1,04): no vence.

## Cifras

Frenadas en la prueba, sumadas en 10 semillas: 140 por referencia.

| Referencia | Método | Antes de detenerse | Al detenerse | Detectadas | Umbral | Falsas alarmas / 30 d | En frío | Alarmas en hielo parcial |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Ultrasónico | recta fija | 0 | 0 | 60 | 407 | 1,26 | 0,75 | 1 |
| | recta fija + bl | 2 | 94 | 138 | 18 | 1,04 | 0,47 | 3 |
| | OLS móvil + bl | 0 | 106 | 139 | 26 | 1,60 | 2,42 | 3 |
| | **Kalman** | **32** | 105 | 139 | 11 | 1,77 | 3,06 | 9 |
| Gemela | identidad + bl | 8 | 75 | 113 | 28 | 1,06 | 0,94 | 0 |
| | OLS móvil + bl | 3 | 46 | 105 | 47 | 0,90 | 1,11 | 0 |
| | **Kalman** | **20** | 71 | 114 | 15 | 0,88 | 0,61 | 0 |

Blanquear al Kalman no cambia nada: su `φ` ya es ~0.

## Por qué

El blanqueo resta `φ·z_{t−1}` con `φ ≈ 0,8`. Un salto brusco, como una cazoleta que pasa a
0,25 m/s, sobrevive la primera fila entera. Un cambio gradual, como el frenado previo (baja
~11 % en una hora), queda atenuado a ~20 % de su tamaño en cada fila. Por eso el lineal
blanqueado ve la detención pero no la rampa.

El Kalman llega a residuos blancos por otro camino: modela la cizalladura y la saca de la
predicción. La rampa queda entera en `z` y el CUSUM la acumula.

No es azar. Con 3 falsas alarmas cada 30 días en frío, la probabilidad de que una caiga por
casualidad en la hora previa a una detención es de ~0,4 %. El Kalman avisa en el 23 %.

## El precio

El Kalman es más sensible en frío. Con el ultrasónico tiene 3,06 falsas alarmas cada 30 días
contra 0,47 de la recta fija blanqueada, y 9 alarmas por año durante hielo parcial contra 3.
Las del hielo parcial pueden ser útiles si interesa el hielo que no detiene. Las otras son
costo.

## Qué cambia en la hipótesis

Ahora hay una afirmación concreta para probar con datos reales: **con el ultrasónico como
referencia, el Kalman avisa algunas frenadas en la hora previa, y un lineal blanqueado no.**
En el sintético depende de dos cosas que hay que verificar en las torres:

1. que la cizalladura cambie de forma suave (autocorrelación de `z` de los lineales ≈ 0,6–0,8 y
   del Kalman ≈ 0), y
2. que el frenado previo exista en la última hora, como dice el análisis de las detenciones
   (cociente ~0,89).

`scripts/diag_real_pair.py` mide lo primero y cuenta alarmas en las 6 h previas a cada
detención de un catálogo.
