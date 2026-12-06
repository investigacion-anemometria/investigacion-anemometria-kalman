# CLAUDE.md

Leer `README.md` antes de trabajar: el criterio de éxito está fijado ahí y **no se cambia
después de ver resultados**. Si hay que cambiarlo, se versiona como criterio nuevo (v2), con
fecha, y el v1 sigue publicado.

## Convenciones

- Documentación y comentarios en español; código, nombres y mensajes de commit en inglés.
- Todos los métodos implementan `fit(va, vb)` y `run(va, vb) -> Prediction` (`common.py`) y
  compiten con las mismas reglas: mismo modelo de varianza, misma puerta y mismo detector.
- `results/` se versiona; `data/` no.

## Confidencialidad

**Repositorio público.** Nunca commitear datos de torres reales, códigos o alias de torres,
nombres de proyectos, ubicaciones, países ni configuraciones de registradores. Los datos reales
se leen desde una ruta externa pasada por argumento.
