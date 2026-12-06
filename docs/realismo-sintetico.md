# ¿El banco sintético se parece a los datos reales?

**Fecha:** 2026-12-06

Se comparan los generadores de este repositorio con lo observado en torres de medición reales:
pares redundantes de cazoletas a varias alturas, dos ultrasónicos declarados calefaccionables
(no está probado que la calefacción funcione), veletas y
sondas de temperatura y humedad, a 10 min. Las torres no se identifican y sus datos no están
aquí; se usan solo órdenes de magnitud de análisis ya hechos sobre ellas.

## Qué canales hay en una torre así

Cada canal trae promedio, máximo, mínimo, desvío y número de muestras por intervalo de 10 min.

| Canal | Qué aporta al problema |
|---|---|
| Cazoletas, en pares por altura | La señal a vigilar. Una cazoleta detenida no marca 0 m/s, sino el **offset** de su función de transferencia (0,2–0,35 m/s), con desvío 0 |
| Ultrasónicos (1 o 2, a alturas distintas de las cazoletas) | **La mejor referencia disponible, no una que no se congela:** siguen coherentes entre sí durante las frenadas, pero eso no descarta que se equivoquen los dos a la vez, y no hay canal que diga si la calefacción anda. La pendiente de calibración de uno de ellos es ~7 % menor que la de los demás, sin confirmar. Están a otra altura, así que el cociente cazoleta/ultrasónico incluye la cizalladura |
| Veletas | Dirección, para la sombra del mástil. **Se congelan** en horas frías y húmedas: hay que usar la dirección del ultrasónico |
| Temperatura y humedad | Las condiciones de hielo. Las sondas de humedad pueden diferir mucho entre sí |
| Registrador | Pulsos diarios que parten una detención en dos; consumo, tensión |

## Comparación

| | v1 / v2 (`synthetic.py`) | Torres reales | v3 (`synthetic_real.py`) |
|---|---|---|---|
| ¿Se congela la gemela? | Nunca | En **~70 %** de las frenadas frías | 72 % |
| Frenado previo | Rampa de 1–12 h (v1) o 3–24 h (v2) | Ninguno medible entre 6 y 4 h antes; en la **última hora** la **mediana** del cociente baja a ~0,89, pero solo algo más de la mitad de las detenciones (27 de 49) baja de 0,9. Hay detenciones abruptas, de todas las cazoletas en la misma fila de 10 min, sin frenado previo | En **todas**, 1 h a 0,89 ± 0,05: optimista |
| Detención | 2–24 h | Mediana 3,5 h (7 h uniendo cortes del registrador), máxima ~45 h | Log-normal, mediana 3,5 h, hasta 45 h |
| Hielo parcial sin detención | No | Cociente 0,89–0,92 sostenido en frío y húmedo | 25 tramos de 2–12 h, al 0,89–0,92 |
| Cuándo | T < 0,5 °C | Mediana ~0 °C; nunca bajo −4 °C en el sitio templado. ~80 % en los tres meses más fríos. Las liberaciones llegan a +1,6 °C; con más de 5 °C se toma como falla, no hielo | −4 a 1 °C y humedad alta |
| Sombra del mástil | ±3 % suave (`sombra`) | Hasta **±14 %** en el cociente del par, concentrada en ±30° de la estela | Estela de 10–14 % en ±30°, brazos opuestos |
| Referencia | La gemela | El ultrasónico, a otra altura: el cociente va de 0,8 a 1,1 según la altura y **cambia con la estabilidad** | Ultrasónico con cizalladura de ciclo diario y proceso lento (~3,5 %) |
| Deriva del par | ±3 % al año | Un sitio: 0,99–1,04. Otro: cociente semanal de **0,65 a 1,17**, sin causa conocida | Sin deriva del par (no la entiende nadie todavía) |
| Huecos | No | En un sitio el ultrasónico falta el 62 % del tiempo | `realista_huecos`: ~60 % en bloques |
| Pulso del registrador | No | Corta una detención con una fila aislada | No modelado |
| Fallas que parecen detenciones | No | Cazoletas detenidas con calor y viento (falla mecánica o eléctrica). El control de calidad las marca igual que al hielo | No modeladas |

## Consecuencias para el Kalman

1. **Comparar contra la gemela no alcanza.** Si las dos se congelan juntas, su cociente apenas
   cambia. Los resultados v1 y v2 son optimistas por eso.
2. **El caso natural del Kalman es el cociente con el ultrasónico**: una relación que cambia
   sola con la estabilidad del aire, que es exactamente lo que modela un coeficiente con paseo
   aleatorio. Un paso siguiente es darle la estabilidad (gradiente térmico o la hora del día)
   como regresora, en vez de que la siga a ciegas.
3. **Avisar antes de la detención es difícil con cualquier método.** El frenado previo dura
   una hora y baja ~11 % en la mediana, y en casi la mitad de las detenciones no aparece; con
   un ruido del cociente de ~5 % hay poco margen.
4. **El hielo parcial confunde las métricas:** las alarmas ahí no son ni aciertos ni falsas. Se
   reportan aparte.

## Lo que el v3 todavía no tiene

- La deriva grande de un par sin causa conocida (0,65–1,17).
- Detenciones sin frenado previo (casi la mitad) y detenciones simultáneas de todas las
  cazoletas: el aviso previo del v3 es una cota optimista.
- Fallas con calor que el control de calidad no separa del hielo.
- El pulso del registrador y los demás canales (desvío, máximo y mínimo de 10 min).
- Varias alturas a la vez: las frenadas suelen tocar varias cazoletas en el mismo episodio.
- Sesgos de las sondas de humedad: el generador usa una humedad «verdadera».
