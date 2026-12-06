# Resultados del banco sintético (v1 y v2)

**Fecha:** 2026-12-06 · **Commit:** `2936f02` · **Datos:** sintéticos, 10 semillas × 4 escenarios,
un año a 10 min (40 % ajuste, 60 % prueba) · **Cifras:** `results/metrics/bench_synthetic_v1.json`
y `results/metrics/bench_synthetic_v2_leve.json`

> El v1 se lanzó con el árbol de trabajo de `2936f02` antes de commitearlo. Ese commit solo
> agrega la opción `--severity leve`, que por defecto no cambia nada, así que `2936f02`
> reproduce el v1.

## Respuesta corta

**El Kalman no vence a los métodos lineales**, ni en el v1 ni en el v2, según el criterio
fijado de antemano (README). Empata con la OLS móvil en casi todo. La ventaja real es de
**seguir la relación entre cazoletas**, y eso también lo hace la OLS móvil.

Donde el Kalman se separa es en el escenario `sombra`, con la relación dependiente de la
dirección: avisa antes. Pero la métrica principal no lo premia lo suficiente.

## Métrica principal

v1 cuenta frenadas avisadas antes de la detención. v2 cuenta frenadas leves avisadas antes del fin
de la rampa. Cada celda dice cuántas semillas ganó y empató el Kalman contra el mejor lineal.

| Escenario | v1: mejor lineal → Kalman | v1 gana/empata | v2: mejor lineal → Kalman | v2 gana/empata |
|---|---|---|---|---|
| estacionario (control) | 100 % → 100 % | 0 / 10 | 100 % → 99 % | 0 / 9 |
| deriva | 100 % → 100 % | 0 / 10 | 100 % → 92 % | 0 / 7 |
| escalón | 100 % → 100 % | 0 / 10 | 99 % → 99 % | 1 / 8 |
| sombra | 98 % → 100 % | 2 / 8 | 76 % → 78 % | 4 / 2 |

Para vencer hacían falta 7 de 10 semillas. En el v1 la métrica se satura: todos avisan casi
todo. El v2 se declaró para evitarlo, antes de correrlo.

## Lo que sí se aprende

**1. Lo que importa es seguir la relación, no el Kalman.** Con deriva o escalón, la identidad
(Anexo K) y la recta fija se disparan en la prueba. Las cifras son falsas alarmas cálidas cada
30 días, en v1:

| | identidad | recta fija | OLS móvil | Kalman |
|---|---:|---:|---:|---:|
| deriva | 13 | 22 | 0,6 | 0,5 |
| escalón | 98 | 190 | 1,0 | 1,2 |

**2. Con la sombra, el Kalman avisa antes.** Mediana de demora desde el comienzo de la frenada:

| | OLS móvil | Kalman |
|---|---:|---:|
| v1 | 2,3 h | 1,3 h |
| v2 | 8,2 h | 4,4 h |

En v2 tiene además un tercio de las falsas alarmas frías de la OLS móvil (6,9 contra 22,5 cada
30 días). Pero detecta algo menos de frenadas en total (81 % contra 92 %).

**3. Los métodos adaptativos aprenden las frenadas lentas.** Una rampa lenta nunca supera
`|z| = 4`, así que pasa la puerta y el método la toma como deriva. Al recuperarse la cazoleta, el
error cambia de signo y suena una alarma que cuenta como falsa. En 3 semillas de v2
(`scripts/diag_cold_false_alarms.py`), las falsas alarmas frías en las 24 h siguientes a una
frenada fueron:

| | recta fija | OLS móvil | Kalman |
|---|---:|---:|---:|
| deriva | 34 de 345 | 48 de 168 | 120 de 152 |
| sombra | 8 de 60 | 183 de 251 | 84 de 95 |

Es el límite del enfoque: **un adaptativo no distingue una deriva lenta de un hielo lento**
mirando solo las dos velocidades.

## Qué sigue

1. **No aprender en frío.** Congelar la actualización en horas frías y húmedas, donde puede
   haber hielo, en vez de depender solo de la puerta. Es usar información que el método hoy no
   tiene, y se puede aplicar igual a la OLS móvil. Va como criterio nuevo, declarado antes.
2. **Kalman con la dirección como regresora**, que es la ventaja natural del espacio de estados.
   En `sombra` hoy la sigue como si fuera deriva.
3. **Datos reales.** Correr los cuatro métodos sobre un par real, en la máquina de quien tiene
   los datos, y usar un catálogo de frenadas como etiqueta débil. Aquí solo se suben cifras
   agregadas y sin identificar la torre.

## Errores del banco ya corregidos

La primera corrida completa no sirvió (`70d3a32`). Tenía dos errores:

- **El CUSUM no se reiniciaba.** Una frenada dejaba la estadística en cientos, la siguiente
  quedaba tapada y ningún método detectaba más del 7 %.
- **Se colaba hielo en el ajuste.** Algunas frenadas siguen después de que la temperatura sube
  de 3 °C, y esas filas inflaban la deriva estimada del Kalman. Ahora los cuatro ajustes usan una
  verosimilitud truncada en `|z| = 4`.
