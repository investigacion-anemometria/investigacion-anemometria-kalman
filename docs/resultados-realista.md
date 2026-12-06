# Resultados del banco realista (v3)

**Fecha:** 2026-12-06 · **Commit:** `2f271dd` · **Datos:** sintéticos v3
(`synthetic_real.py`), 10 semillas por escenario, un año a 10 min · **Cifras:**
`results/metrics/bench_realistic_v3.json` · **Criterio:** README, «Criterio v3»

> La primera corrida (`5fd8e0d`) contaba como aviso previo una alarma en la misma fila de la
> detención, contra lo declarado. Se corrigió en `2f271dd` y se corrió de nuevo; esa primera
> corrida no se usa.

## Respuesta corta

**Por la regla fijada, el Kalman vence en un solo banco de tres:** con la gemela como
referencia. Con el ultrasónico gana en 10 de 10 semillas, pero su tasa de falsas alarmas
(1,77 cada 30 días) supera 1,5 veces la del lineal que la regla toma como mejor (0,91). Con
huecos en el ultrasónico gana en 6 de 10, y hacían falta 7.

Más importante que el veredicto: **el Kalman es el único que avisa algo antes de la detención,
y detecta la detención en el acto.** Los lineales tardan horas. El motivo es estadístico, no
físico (ver «Por qué»).

## Cifras

Frenadas en la parte de prueba, sumadas en 10 semillas: 140 por banco.

| Referencia | Método | Aviso antes de detenerse | En la fila de la detención | Detectadas | Umbral CUSUM (mediana) | Falsas alarmas / 30 d |
|---|---|---:|---:|---:|---:|---:|
| Ultrasónico | identidad | 1 | 0 | 41 | 1.030 | 0,91 |
| | recta fija | 0 | 0 | 60 | 407 | 1,26 |
| | OLS móvil | 0 | 0 | 129 | 111 | 1,25 |
| | **Kalman** | **32** | **105** | **139** | **11** | 1,77 |
| Gemela | identidad | 0 | 0 | 38 | 607 | 1,11 |
| | recta fija | 0 | 0 | 39 | 560 | 1,44 |
| | OLS móvil | 0 | 0 | 83 | 186 | 1,05 |
| | **Kalman** | **20** | **71** | **114** | **15** | 0,88 |

Con huecos en el ultrasónico (~60 % del tiempo sin dato), todo se derrumba. El Kalman detecta el
41 % y la OLS móvil el 38 %; el Kalman avisa antes de detenerse el 9 %. Sin referencia no hay
método que valga. Con la gemela, el escenario con huecos repite al otro, porque los huecos solo
tocan al ultrasónico.

**El precio del Kalman con el ultrasónico** es su sensibilidad. Da más falsas alarmas en frío
(3,1 contra 1,9 de la OLS móvil, cada 30 días) y más alarmas durante el hielo parcial sin
detención (9 contra 3 por año de prueba). Esas últimas pueden ser útiles o molestas: depende de
si el hielo parcial interesa.

## Por qué

El cociente cazoleta/ultrasónico cambia con la estabilidad del aire, que tiene ciclo diario.
Un método que no lo sigue deja residuos sesgados durante horas. Autocorrelación de `z` en las
filas limpias de prueba (semilla 1, ultrasónico):

| Método | 10 min | 1 h | 6 h |
|---|---:|---:|---:|
| identidad | 0,77 | 0,75 | 0,46 |
| recta fija | 0,77 | 0,76 | 0,49 |
| OLS móvil | 0,68 | 0,63 | 0,21 |
| **Kalman** | **0,01** | **0,01** | **0,01** |

El CUSUM acumula ese sesgo. Para no pasar de una falsa alarma cada 30 días, los lineales
necesitan umbrales de 100 a 1.000, y una cazoleta detenida tarda horas en superarlos. El Kalman
sigue la cizalladura, deja residuos blancos y puede usar un umbral de ~11.

## Cuidado antes de creerlo

1. **La ventaja depende de cómo cambia la cizalladura.** En el v3 cambia suave (ciclo diario y
   un proceso lento), justo lo que sigue un paseo aleatorio. Si en las torres cambia a saltos,
   la ventaja puede achicarse. **Es lo primero que hay que medir con datos reales:** la
   autocorrelación de `z` de cada método sobre un par cazoleta/ultrasónico real.
2. **Puede ser una ventaja de blanqueo, no de Kalman.** Un lineal con residuos blanqueados
   (por ejemplo, un AR(1) sobre `z` antes del CUSUM) podría recuperar buena parte. Es el
   control que falta, y va como criterio nuevo.
3. **El aviso previo sigue siendo poco:** 23 % con el ultrasónico. Lo que el Kalman gana es
   sobre todo detectar la detención en el acto, no anticiparla.
4. **La regla de victoria tomó a la identidad como «mejor lineal»** con el ultrasónico, por 1
   aviso previo contra 0. Es una consecuencia mecánica de la regla, no un mérito de la
   identidad. Contra la OLS móvil, la tasa de falsas alarmas del Kalman (1,77 contra 1,25)
   habría pasado el límite de 1,5 veces.
