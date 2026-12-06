# investigacion-anemometria-kalman

> **Resultados (2026-12-06):**
> - Bancos v1 y v2, poco realistas: el Kalman **no vence**; empata con la OLS móvil
>   ([`docs/resultados-sintetico.md`](docs/resultados-sintetico.md)).
> - Banco v3 realista: vence en 1 de 3 bancos por la regla fijada. Es el único que avisa antes
>   de la detención y detecta la detención en el acto, porque deja residuos blancos. Falta un
>   control con lineales blanqueados y la prueba con datos reales
>   ([`docs/resultados-realista.md`](docs/resultados-realista.md)).
> - Control v4: detectar la detención en el acto es mérito del blanqueo; avisar en la hora
>   previa es mérito del Kalman ([`docs/resultados-blanqueo.md`](docs/resultados-blanqueo.md)).
> - Diagnóstico real, exploratorio, una torre (**corregido**): las detenciones de prueba son 4
>   episodios, no 18 independientes, y dos eran fallas sin hielo. Por episodio, el Kalman detecta
>   en la primera hora 1 de 4 y un lineal blanqueado 4 de 4. Ningún método avisa antes; con la
>   gemela, todos quedan casi ciegos
>   ([`docs/resultados-reales-diagnostico.md`](docs/resultados-reales-diagnostico.md)).

¿Un filtro de Kalman detecta antes que los métodos lineales el frenado de una cazoleta,
comparándola con su gemela del mismo par redundante?

La literatura de anemometría casi no usa Kalman: la doble anemometría compara las dos
cazoletas con una relación fija (identidad, como el Anexo K de IEC 61400-12-1) o con una recta
ajustada. La hipótesis es que esa relación **no es fija**: cambia con la temperatura, la
dirección del viento (sombra del mástil) y el desgaste. Un Kalman la sigue y debería separar
mejor una frenada de una deriva.

## Método

Para un par `a`, `b`, todos los métodos predicen `v_b` a un paso, de forma causal, con su
desvío. Con eso calculan `z = (v_b − pred) / sd`:

| Método | Relación `v_b ≈ α·v_a + β` |
|---|---|
| `identidad` | `α = 1`, `β = 0` (Anexo K) |
| `ols_fija` | recta ajustada una vez |
| `ols_movil` | recta reajustada con las últimas N filas; N ∈ {1, 3, 7, 14, 28 días} elegido por verosimilitud |
| `kalman` | `α`, `β` con paseo aleatorio; varianzas por máxima verosimilitud (`src/kalmanrepro/kalman.py`) |

Reglas iguales para todos:

- Varianza de medición `s0² + (s1·v_a)²`, ajustada por máxima verosimilitud.
- Solo filas con `v_a ≥ 3 m/s`.
- **El ajuste usa solo filas cálidas** (`T > 3 °C`), donde no puede haber hielo.
- `ols_movil` y `kalman` usan la misma **puerta de innovaciones**: si `|z| > 4`, no aprenden
  de esa fila. Si en los últimos 7 días rechazó el equivalente a 3 días de filas, se reabre
  y reaprende: así sigue un recambio, a costa de aprender una frenada muy larga.
- Detector: **CUSUM bilateral** sobre `z` (`k = 0,5`). Su umbral se calibra **por método**
  para dar 1 falsa alarma cada 30 días en las filas cálidas del ajuste.
- Detectar es que la alarma **se encienda** durante la frenada; si ya sonaba antes, no cuenta.

## Criterio (fijado antes de correr el banco)

El banco es sintético (`src/kalmanrepro/synthetic.py`): un año a 10 min, 40 % para ajustar y
60 % para probar. Hay 18 frenadas en frío, de comienzo conocido, y cuatro escenarios de
relación entre cazoletas: `estacionario` (control), `deriva`, `escalon` y `sombra`.

**Métrica principal:** frenadas avisadas **antes de que la cazoleta toque el piso**. Se compara
con el mejor de los tres lineales en ese escenario, por semilla.

**El Kalman vence a los lineales en un escenario si** gana en al menos el 70 % de las semillas
y su tasa de falsas alarmas cálidas en la prueba no supera 1,5 veces la del mejor lineal.

Lo esperado: **no** vencer en `estacionario`, y vencer en `deriva`, `escalon` o `sombra`. Si
vence en `estacionario`, hay un error en el banco, no una virtud del Kalman.

### Criterio v2: frenadas leves (fijado el 2026-12-06, antes de correrlo)

Al depurar el v1 se vio que sus frenadas son tan marcadas que todos los métodos las avisan
antes de la detención: la métrica principal se satura y no puede separar métodos. El v1 se corre
y se publica igual, tal como estaba escrito.

El v2 cambia **solo las frenadas** (`--severity leve`): rampa de 3–24 h hasta 85–97 % del valor,
sin detención. **Métrica principal:** frenadas avisadas **antes de que termine la rampa**.
Mismos escenarios, semillas, reglas y regla de victoria que el v1. Resultados en
`results/metrics/bench_synthetic_v2_leve.json`.

### Criterio v3: banco realista (fijado el 2026-12-06, antes de correrlo)

El v1 y el v2 no se parecen a los datos reales en lo que más importa (ver
[`docs/realismo-sintetico.md`](docs/realismo-sintetico.md)): la gemela casi siempre se congela
también, el frenado previo dura alrededor de una hora y la referencia útil es un ultrasónico a
otra altura, con un cociente que cambia con la estabilidad del aire. El v3
(`src/kalmanrepro/synthetic_real.py`, `scripts/bench_realistic.py`) incorpora eso.

- **Dos referencias**, cada una un banco aparte: `ultrasonico` (`v_a` = ultrasónico) y
  `gemela` (`v_a` = la otra cazoleta del par).
- **Dos escenarios:** `realista` (ultrasónico siempre disponible) y `realista_huecos`
  (le falta ~60 % del tiempo, en bloques de días).
- **Métrica principal:** frenadas avisadas **antes de la detención**, es decir, un episodio que
  empieza durante la hora de frenado previo. Secundarias: frenadas detectadas en algún momento,
  detectadas cuando la gemela también se congeló, falsas alarmas fuera de todo hielo y alarmas
  durante hielo parcial (que no se cuentan como falsas ni como aciertos).
- **Regla de victoria:** la misma del v1, por referencia y escenario.

**Lo esperado:** con la gemela, todos los métodos quedan ciegos en la mayoría de las frenadas.
Con el ultrasónico, el Kalman y la OLS móvil siguen la cizalladura y tienen menos falsas
alarmas que la identidad y la recta fija. El Kalman no supera a la OLS móvil en la métrica
principal. Si el v3 lo contradice, se informa como está.

### Criterio v4: control con residuos blanqueados (fijado el 2026-12-06, antes de correrlo)

En el v3 el Kalman gana porque sus residuos no tienen autocorrelación y los de los lineales sí
(0,6–0,8 a 10 min). El v4 pregunta si eso es mérito del Kalman o de **blanquear** los
residuos, cosa que se le puede hacer a cualquier método.

- **Blanqueo:** `e_t = (z_t − φ·z_{t−1}) / √(1 − φ²)`, con `φ` = autocorrelación a un paso de
  `z` en las filas cálidas y limpias del ajuste, **por método**. El CUSUM corre sobre `e`. Se
  marca con el sufijo `+bl`.
- **Mismo banco** que el v3 (`realista`, ultrasónico y gemela, 10 semillas), mismas métricas.
- **Comparación principal:** el Kalman sin blanquear contra el mejor de `identidad+bl`,
  `ols_fija+bl` y `ols_movil+bl`, con la regla de victoria del v1.
- **Lo esperado:** no se sabe. Blanquear baja el umbral de los lineales, pero también atenúa un
  escalón sostenido, como una detención, por un factor `1 − φ`. Si el mejor lineal blanqueado
  alcanza al Kalman, la ventaja del v3 es de blanqueo y no de Kalman.

Lo sintético solo dice si la idea tiene sentido. La prueba que vale es con datos reales
(ver «Datos reales»).

### Antes de fijar un criterio v5 con datos reales

La revisión del diagnóstico real (2026-12-06,
[`docs/resultados-reales-diagnostico.md`](docs/resultados-reales-diagnostico.md), «Corrección»)
dejó estas condiciones para el v5:

- **La unidad es el episodio, no la cazoleta.** Varias cazoletas detenidas a la vez son un solo
  evento meteorológico; sumarlas infla el n y lo vuelve dependiente.
- **Fuera las fallas.** Una detención con más de `--warm` °C, o dentro de una falla conocida de
  la cazoleta, no es hielo (`--exclude`).
- **Decir qué sonda da la temperatura** de las filas cálidas. Una sonda cerca del suelo, con
  sesgo frío, cambia qué filas entran al ajuste.
- **Rivales que valgan.** Detectar la detención en el acto no tiene mérito: una regla trivial
  (desvío 0 y valor en el offset) la marca en la primera fila. Con el ultrasónico de
  referencia, la identidad del Anexo K tampoco es un rival: está pensada para dos cazoletas a la
  misma altura. El Kalman tiene que ganar **avisando antes**, contra la OLS móvil blanqueada y
  contra los detectores de hielo que ya existan para la torre, con la misma tolerancia a falsas
  alarmas.
- **Datos reservados de verdad:** un invierno o una torre que nadie haya mirado con ningún
  detector, elegido antes de correr.

## Uso

```bash
python -m venv ~/.venvs/kalman && ~/.venvs/kalman/bin/pip install -e '.[dev]'
~/.venvs/kalman/bin/pytest
~/.venvs/kalman/bin/python scripts/bench_synthetic.py --seeds 10
```

Los resultados quedan en `results/metrics/bench_synthetic_v1.json`. Los resultados se versionan.

## Datos reales

**Este repositorio es público. No se versionan datos de torres, nombres de sitios, proyectos
ni ubicaciones.** Los datos reales se leen desde fuera del repositorio, en la máquina de quien
corre el análisis, y aquí solo se suben cifras agregadas, si se decide publicarlas.

## Estructura

```
src/kalmanrepro/   common.py (interfaz), baselines.py, kalman.py, detection.py, synthetic.py,
                   synthetic_real.py
scripts/           bench_synthetic.py, bench_realistic.py, diag_cold_false_alarms.py,
                   diag_real_pair.py (datos reales: solo cifras agregadas, no commitear la salida)
docs/              resultados-sintetico.md, realismo-sintetico.md, resultados-realista.md,
                   resultados-blanqueo.md, resultados-reales-diagnostico.md
tests/
results/metrics/
```
