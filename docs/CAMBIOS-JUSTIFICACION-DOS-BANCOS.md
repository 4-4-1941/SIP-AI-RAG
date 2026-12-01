# Justificación normativa con dos bancos: estado, motivo y procedimiento

Fecha de este documento: 01/12/2026.
Repos: SIP-AI-RAG (motor) y SERUM-APP (banco operativo). Usuario: Richard, trabaja desde Android con Termux. Solo tiene acceso de lectura a GitHub: los archivos se suben a mano.

## 0. Estado al cierre de esta conversación

| Elemento | Estado |
|---|---|
| `rag/justificador_normativo.py` en GitHub | Versión nueva, verificada (idéntica a la probada, salvo una línea en blanco final). Commit 5529824. |
| `rag/blueprint_normativo.py` en GitHub | Versión nueva, verificada (igual salvo una línea en blanco final). |
| Histórico `data/preguntas/justificacion_normativa.json` | Intacto. Hash `4623433d7b045d01` (16 primeros caracteres de sha256). 1411 RESPALDADA. |
| `banco_core_entrada.json` (local en Termux, `~/storage/downloads/`) | Copia de las 2211 preguntas de la app. Verificada contra `profesiones/*.json`. No está en GitHub. |
| Prueba de 5 preguntas en Termux | Iniciada. La primera línea salió bien: `Preguntas: 5 \| a validar: 5 \| reutilizadas por contenido: 0 \| contenido cambiado: 0`. **El resultado final aún no se ha confirmado.** |
| Corrida completa de 2211 | No iniciada. Depende de que la prueba de 5 salga bien. |
| Blueprint de SERUM-APP | No generado. |

## 1. Problema que se resuelve

El justificador escribía siempre en `justificacion_normativa.json`, que es el histórico de SIP-AI-RAG (3211 registros). Además, reutilizaba resultados por `id`. Eso significaba dos riesgos:

1. Procesar el banco de SERUM-APP podía sobrescribir o mezclar datos del histórico.
2. Dos bancos con el mismo `id` pero contenido distinto podían recibir la justificación equivocada.

Por eso se separaron los dos bancos: cada uno tiene su entrada, su salida y su procedencia.

## 2. Qué se cambió y por qué

### `rag/justificador_normativo.py`

| Cambio | Motivo |
|---|---|
| Con `--entrada` es obligatorio `--salida`. | Evita escribir en el histórico por defecto. |
| Si la salida es el histórico y la entrada no es `parafraseadas.json`, se detiene. | Protege el histórico aunque alguien olvide cambiar la ruta. |
| Cada resultado guarda `banco` (nombre del archivo de entrada). | Permite saber de qué banco viene cada resultado. |
| Si la salida contiene resultados de otro banco, se detiene. | Impide mezclar bancos en un mismo archivo. |
| Cada resultado guarda `huella` = sha256 de enunciado normalizado, opciones, clave y clave_texto. | Un `id` repetido no demuestra que sea la misma pregunta. |
| Mismo `id` y misma huella: se conserva, sin llamar a la IA. | Evita gastar llamadas y mantiene resultados válidos. |
| Mismo `id` y huella distinta: se recalcula. | La pregunta cambió; el resultado anterior ya no corresponde. |
| `id` distinto y misma huella (dentro de la misma salida): se reutiliza y se guarda `id_origen`. | Permite renombrar ids sin perder trabajo, con trazabilidad. |
| Escritura atómica: `.tmp`, validación del JSON, luego reemplazo. | Una interrupción no deja el archivo corrupto. |

**Sin cambios:** búsqueda de fragmentos, prompt, veredictos y cálculo de respaldo. No se tocó la lógica de evaluación.

### `rag/blueprint_normativo.py`

| Cambio | Motivo |
|---|---|
| Parámetros `--justificacion`, `--banco`, `--salida`. Sin parámetros usa las rutas anteriores. | El blueprint de SERUM-APP no debe leer el histórico por defecto. |
| El banco puede ser lista o `{"preguntas": [...]}`. | Los dos formatos existen en el repo. |
| `convocatorias_origen`, `eje` y `tema` son opcionales. | El banco de SERUM-APP no trae convocatorias. |

**Consecuencia conocida:** el blueprint de SERUM-APP tendrá `preguntas_por_examen` en 0, porque no hay datos de convocatoria.

### Archivo local `banco_core_entrada.json`

- Es una conversión del catálogo de SERUM-APP a los nombres de campo que lee el justificador (`enunciado`, `opciones`, `clave`, `clave_texto`).
- Verificado: mismas 2211 preguntas que `banco-preguntas/profesiones/*.json` (ids, enunciados y alternativas, sin diferencias).
- **No se sube a GitHub.** No reemplaza `core/banco-loader.js`, que lee `profesiones/` y Supabase.
- El justificador lo lee como entrada local, desde `~/storage/downloads/`.

## 3. Procedimiento para continuar (paso a paso)

Todos los comandos son para Termux, en `~/SIP-AI-RAG`. Ninguno sube nada a GitHub.

**Paso 1. Confirmar la prueba de 5 preguntas.**
Si la prueba ya terminó, pedir la captura o revisar el archivo generado:

```
cd ~/SIP-AI-RAG && python3 -c "import json,collections;d=json.load(open('data/preguntas/justificacion_serums_app_prueba.json'));print(len(d),collections.Counter(x.get('veredicto') for x in d.values()))"
```

Debe salir `5` y un conteo de veredictos. Si no existe el archivo, la prueba no terminó.

**Paso 2. Verificar que el histórico no cambió.**

```
cd ~/SIP-AI-RAG && git status --short data/preguntas/justificacion_normativa.json
```

Debe salir vacío. Si sale `M`, el histórico fue modificado: detenerse y revisar antes de continuar.

**Paso 3. Corrida completa del banco de SERUM-APP (2211 preguntas).** Solo si los pasos 1 y 2 están bien.

```
cd ~/SIP-AI-RAG && python3 rag/justificador_normativo.py --todo --entrada ~/storage/downloads/banco_core_entrada.json --salida data/preguntas/justificacion_serums_app.json --guardar_cada 20
```

Dura bastante (2211 llamadas a la IA, a 30 por minuto). Se puede interrumpir: al reanudar con el mismo comando, solo procesa lo pendiente. Lo verifica la prueba G.

**Paso 4. Conteo final.**

```
cd ~/SIP-AI-RAG && python3 -c "import json,collections;d=json.load(open('data/preguntas/justificacion_serums_app.json'));print(len(d),collections.Counter(x.get('veredicto') for x in d.values()))"
```

**Paso 5. Blueprint de SERUM-APP** (solo después del paso 4, y siempre con los tres parámetros):

```
cd ~/SIP-AI-RAG && python3 rag/blueprint_normativo.py --justificacion data/preguntas/justificacion_serums_app.json --banco ~/storage/downloads/banco_core_entrada.json --salida data/metadata/serums/blueprint_normativo_serums_app.json
```

**Paso 6. Subir a GitHub** (manualmente, desde el navegador):
- `data/preguntas/justificacion_serums_app.json` → nuevo archivo, no reemplaza el histórico.
- `data/metadata/serums/blueprint_normativo_serums_app.json` → nuevo archivo.
- **No subir** `banco_core_entrada.json` ni `justificacion_serums_app_prueba.json`.

## 4. Decisiones pendientes

| Decisión | Criterio |
|---|---|
| ¿Validar también `banco_preguntas_serums.json` (3146)? | Ninguna pregunta está en la app. Solo tiene sentido si se va a incorporar a la app. Pendiente de decisión del usuario. |
| ¿Qué son los "2940 casos" de la pantalla de la app? | No coinciden con 2211 ni con 2232. No se encontró su origen en los archivos revisados (puede venir de Supabase). Pendiente de investigar. |
| ¿Subir el blueprint de SERUM-APP? | Solo después de revisar el resultado del paso 4. |

## 5. Qué NO hacer

- No ejecutar el justificador sin `--salida` explícito.
- No usar `--salida` apuntando a `justificacion_normativa.json` con otra entrada: el script lo rechaza, pero no conviene provocarlo.
- No ejecutar el blueprint sin parámetros: usaría el blueprint histórico.
- No subir archivos de prueba ni la copia local del banco a GitHub.
- No ejecutar `git checkout`, `git pull` ni `git reset` sobre `data/preguntas/justificacion_normativa.json` después de una corrida: borra el resultado si no está guardado.
- No dar por confirmado un conteo que no se haya visto en pantalla.

## 6. Límites conocidos

- Las pruebas usaron una IA simulada. **La respuesta real de NVIDIA no está probada** hasta que el paso 1 se complete con resultados reales.
- La validación usa el texto de las normas en `knowledge/`. No verifica que la norma esté vigente (esa verificación es manual, en SPIJ o El Peruano).
- `banco-preguntas/ORIGEN.md` del repo SERUM-APP dice que las preguntas están en `REVIEW_REQUIRED` y no son una aprobación oficial. Los resultados de este procesamiento tampoco lo son.
- Cada banco se identifica por el nombre de su archivo. Si se renombra, el script lo trata como otro banco.

## 7. Pruebas realizadas (IA simulada)

| Prueba | Qué comprueba | Resultado |
|---|---|---|
| A | Histórico intacto | Hash igual antes y después |
| B | Banco de origen intacto | Hash igual |
| C | Mismo `id`, contenido distinto | Rechazo en la misma salida; independiente en salida propia |
| D | `id` cambiado, mismo contenido | 5/5 reutilizadas, 0 llamadas a la IA |
| E1 | Histórico como salida desde otro banco | Rechazo |
| E2 | `--entrada` sin `--salida` | Rechazo |
| F | Blueprint con justificación sintética | Genera la salida; histórico intacto |
| G | Interrupción y reanudación | 2 guardadas, 3 pendientes, total 5 |

## 8. Archivos

| Archivo | Ubicación | Estado |
|---|---|---|
| `justificador_normativo.py` | `rag/` (GitHub) | Versión nueva |
| `blueprint_normativo.py` | `rag/` (GitHub) | Versión nueva |
| `justificacion_normativa.json` | `data/preguntas/` (GitHub) | Histórico, sin cambios |
| `banco_core_entrada.json` | `~/storage/downloads/` (Termux) | Local, no subir |
| `justificacion_serums_app_prueba.json` | `data/preguntas/` (Termux) | Prueba, no subir |
| `justificacion_serums_app.json` | `data/preguntas/` (Termux) | Pendiente (paso 3) |
| `blueprint_normativo_serums_app.json` | `data/metadata/serums/` | Pendiente (paso 5) |

Este documento va en `docs/CAMBIOS-JUSTIFICACION-DOS-BANCOS.md` del repo SIP-AI-RAG.
