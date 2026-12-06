# Diagnóstico con datos reales: una torre, diez cazoletas

**Fecha:** 2026-12-06 · **Script:** `scripts/diag_real_pair.py` · **Datos:** una torre real, no
identificada, a 10 min, algo más de dos inviernos · **Carácter:** exploratorio (no es una prueba
de victoria; ver «Lo que no prueba»)

Solo se publican cifras agregadas sobre las diez cazoletas. Los datos, el catálogo y las salidas
por cazoleta quedan fuera del repositorio.

> **Corregido el 2026-12-06** (ver «Corrección», al final). El catálogo incluía dos fallas con
> calor que no son hielo, y 12 de las 18 detenciones de prueba son **un solo episodio**: todas
> las cazoletas detenidas en la misma fila. Contado por episodio, el Kalman detecta en la primera
> hora 1 de 4 y un lineal blanqueado los 4. **La lectura 3 no se sostiene.** Las cifras de abajo
> quedan como se publicaron.

## Qué se corrió

- **Torre:** cinco alturas con un par de cazoletas cada una (diez cazoletas) y un ultrasónico
  calefaccionado a una altura intermedia.
- **Cada cazoleta, dos veces:** contra el ultrasónico y contra su gemela del par.
- **Métodos y reglas:** los del README, sin cambios (identidad, recta fija, OLS móvil y Kalman,
  con y sin blanqueo; CUSUM calibrado a 1 falsa alarma cada 30 días en filas cálidas del ajuste).
- **Partición:** la del script, 40 % para ajustar. El ajuste incluye el primer invierno, que
  concentra la mayoría de las detenciones.
- **Catálogo de detenciones (etiqueta débil):** corridas que el control de calidad previo marca
  como cazoleta detenida o con hielo, uniendo cortes de hasta 30 min.

### Ajuste del catálogo

Muchas detenciones del catálogo ocurren con calma: el ultrasónico marca menos de 3 m/s. Esas
filas no entran a ningún método (regla `v_a ≥ 3 m/s`), así que ninguno puede detectarlas. Se
dejaron solo las detenciones con el ultrasónico ≥ 3 m/s en al menos la mitad del evento: **83 de
119**. En la prueba quedan **18**, sumando las diez cazoletas.

## Cifras

Sumas sobre las diez cazoletas (18 detenciones en la prueba por referencia). Falsas alarmas:
promedio por cazoleta, en filas de prueba fuera de todo evento (±6 h). Autocorrelación: mediana.

| Referencia | Método | Detectadas | En la 1.ª hora | Alarma en las 6 h previas | Falsas / 30 d, cálidas | Falsas / 30 d, frías | Autocorr. 10 min | Autocorr. 1 h |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Ultrasónico | identidad | 4 | 1 | 4 | 1,19 | 2,79 | 0,88 | 0,64 |
| | identidad + bl | 9 | 4 | 12 | 1,79 | 6,14 | −0,05 | 0,05 |
| | recta fija | 11 | 2 | 3 | 1,68 | 7,29 | 0,88 | 0,63 |
| | recta fija + bl | 8 | 3 | 13 | 1,97 | 6,08 | −0,05 | 0,06 |
| | OLS móvil | 14 | 6 | 3 | 1,02 | 4,73 | 0,85 | 0,54 |
| | OLS móvil + bl | 12 | 7 | 9 | 0,84 | 3,72 | −0,07 | 0,03 |
| | **Kalman** | 12 | **12** | 6 | 0,96 | **2,08** | 0,40 | 0,06 |
| | Kalman + bl | 11 | 11 | 7 | 0,90 | 2,06 | 0,03 | 0,03 |
| Gemela | identidad | 4 | 3 | 0 | 3,55 | 2,98 | 0,85 | 0,51 |
| | identidad + bl | 7 | 4 | 2 | 3,95 | 3,79 | 0,02 | 0,06 |
| | recta fija | 3 | 1 | 1 | 3,35 | 3,06 | 0,85 | 0,51 |
| | recta fija + bl | 6 | 4 | 2 | 3,60 | 3,19 | 0,02 | 0,06 |
| | OLS móvil | 5 | 3 | 1 | 4,02 | 3,36 | 0,86 | 0,51 |
| | OLS móvil + bl | 6 | 4 | 2 | 4,18 | 4,80 | 0,03 | 0,06 |
| | Kalman | 2 | 1 | 1 | 3,42 | 4,13 | 0,81 | 0,43 |
| | Kalman + bl | 7 | 3 | 2 | 3,34 | 4,36 | 0,02 | 0,06 |

## Lectura

1. **La autocorrelación de los lineales existe en lo real.** Con el ultrasónico, sus residuos
   tienen 0,85–0,88 a 10 min, como en el v3. Es la primera condición de `resultados-blanqueo.md`.
2. **El Kalman blanquea a medias.** A 1 h queda en ~0, pero a 10 min conserva 0,40 (en el
   sintético, ~0). Hay estructura rápida que el paseo aleatorio no sigue.
3. **Con el ultrasónico, el Kalman detecta en el acto y con pocas falsas alarmas frías.** Las
   12 detecciones caen en la primera hora; ningún lineal pasa de 7. Sus falsas alarmas frías
   (2,1 cada 30 días) son las más bajas.
4. **El aviso previo no se puede juzgar con esto.** Los lineales blanqueados tienen más alarmas
   en las 6 h previas (12–13), pero también unas tres veces más falsas alarmas frías, y las
   detenciones son 18. El catálogo tampoco separa hielo parcial previo de falsas alarmas.
5. **Con la gemela, todos quedan casi ciegos** (2–7 de 18), como predijo
   `realismo-sintetico.md`. El Kalman no blanquea esta relación (0,81 a 10 min). Además, las
   falsas alarmas cálidas de la prueba son 3–4 cada 30 días, contra 1 calibrada: la relación
   entre gemelas cambia entre el ajuste y la prueba.

## Lo que no prueba

- **No es una prueba de victoria.** No hubo criterio fijado antes de correrlo, y la partición
  deja la mayor parte del hielo en el ajuste.
- **Una sola torre y 18 detenciones de prueba.** Una diferencia de 3–4 eventos no es
  significativa.
- **El catálogo es una etiqueta débil** que viene de otro control de calidad, no una verdad.

El paso siguiente es fijar en el README un criterio v5 para datos reales y correrlo una sola
vez en una torre que todavía no se haya mirado.

## Corrección (2026-12-06)

Una revisión del catálogo contra el análisis de las detenciones encontró dos problemas.

1. **Dos de las 18 detenciones de prueba son fallas, no hielo.** Una cazoleta detenida durante
   días con 9 a 14 °C y viento. El control de calidad marca igual una cazoleta detenida por
   hielo que una rota, y el catálogo las tomaba todas.
2. **Las detenciones no son independientes.** 12 de las 18 son un mismo episodio: las diez
   cazoletas pasan de ~6 m/s al offset en una sola fila de 10 min, cerca de 0 °C y con humedad
   saturada, mientras el ultrasónico sigue en ~6 m/s. **No hay frenado previo**: en la fila
   anterior la cazoleta marca más que el ultrasónico. Quedan **4 episodios de hielo** en la
   prueba.

`scripts/diag_real_pair.py` ahora filtra el catálogo (calma, calor y `--exclude`) y cuenta
episodios (`--events-episode-col`). Se corrió de nuevo con las mismas reglas de los métodos, la
referencia ultrasónica y la sonda de temperatura alta, excluyendo las fallas conocidas. La
referencia o la sonda pueden no ser las de la corrida original, así que las cifras por cazoleta
no se comparan una a una con la tabla de arriba.

### Cifras corregidas, con el ultrasónico de referencia

Prueba: 16 detenciones de las diez cazoletas, en **4 episodios**. Detectadas y alarmas previas:
cazoletas (episodios distintos). Falsas alarmas: promedio por cazoleta. Autocorrelación: mediana.

| Método | Detectadas | En la 1.ª hora | Alarma en las 6 h previas | Falsas / 30 d, cálidas | Falsas / 30 d, frías | Autocorr. 10 min |
|---|---:|---:|---:|---:|---:|---:|
| identidad | 6 (1) | 2 (1) | 4 (1) | 1,14 | 2,39 | 0,89 |
| identidad + bl | 7 (4) | 6 (**4**) | 9 (1) | 2,01 | 3,67 | −0,03 |
| recta fija | 11 (1) | 5 (1) | 4 (1) | 2,52 | 5,54 | 0,90 |
| recta fija + bl | 6 (3) | 4 (2) | 9 (1) | 3,00 | 4,49 | −0,03 |
| OLS móvil | 10 (1) | 3 (1) | 4 (1) | 1,68 | 3,92 | 0,88 |
| OLS móvil + bl | 8 (3) | 4 (2) | 9 (1) | 1,63 | 3,84 | −0,03 |
| Kalman | 9 (1) | 9 (**1**) | 3 (1) | 2,25 | 3,13 | 0,17 |
| Kalman + bl | 6 (1) | 6 (1) | 6 (1) | 2,20 | 3,30 | 0,02 |

Con la gemela de referencia, la regla de la mitad del evento con la referencia ≥ 3 m/s deja solo
4 detenciones de prueba: en las demás la gemela también estaba detenida. Ningún método da
alarmas en las 6 h previas.

### Lectura corregida

1. **Las 9 detecciones en la primera hora del Kalman son el episodio simultáneo.** En los otros
   tres no detecta en la primera hora. Los lineales blanqueados detectan 2 a 4 de los 4
   episodios.
2. **Nadie avisa antes.** Todos los métodos tienen alarmas previas en un solo episodio, el mismo,
   y con 2 a 6 falsas alarmas frías cada 30 días eso es compatible con el azar.
3. **Las falsas alarmas frías del Kalman ya no son las menores** (3,1 contra 2,4 de la identidad
   sin blanquear).
4. **Se mantienen** la autocorrelación alta de los lineales (0,88–0,90 a 10 min) y que el
   Kalman la baja (0,17).
5. **Detectar la detención en el acto no prueba nada.** Una cazoleta detenida queda en el offset
   con desvío 0, y una regla trivial la marca en la primera fila. El valor está en avisar antes,
   y con 4 episodios no hay con qué juzgarlo.
