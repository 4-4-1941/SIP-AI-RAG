# ACTUALIZACIÓN DE ARCHIVOS RAG: PIPELINE Y JUSTIFICACIÓN NORMATIVA

Documento técnico oficial sobre las actualizaciones realizadas en el pipeline de Retrieval-Augmented Generation (RAG) de **SIP AI RAG**, los motivos de diseño de cada cambio, la ubicación exacta de cada archivo y el texto íntegro del prompt unificado de auditoría.

---

## 1. UBICACIÓN FÍSICA DE LOS ARCHIVOS DEL PIPELINE

Todos los componentes actualizados están organizados en el repositorio en las siguientes rutas exactas:

| Componente | Ruta Exacta en el Repositorio | Función Principal |
|---|---|---|
| **Prompt Unificado** | `data/flashcards/config/prompt_justificacion_normativa.txt` | Directiva maestra de auditoría técnica con plantilla de entrada y salida JSON estricta. |
| **Chunking Inteligente** | `rag/chunking/chunker.py` | Segmentación basada en páginas (`[[PAGINA X]]`), solapamiento de 250 caracteres y cortes en límites naturales. |
| **Orquestador de Auditoría** | `rag/justificador_normativo.py` | Ejecución en Termux, aislamiento de bancos (`--entrada` y `--salida`), deduplicación por huella y guardado atómico. |
| **Banco Operativo (Entrada)** | `~/storage/downloads/banco_core_entrada.json` | 2.211 preguntas de SERUMS-APP en el almacenamiento local del dispositivo Android. |
| **Salida de Auditoría** | `data/preguntas/justificacion_serums_app.json` | Resultados exclusivos de la evaluación de SERUMS-APP (separado del histórico). |
| **Banco Histórico (Protegido)** | `data/preguntas/justificacion_normativa.json` | 3.211 preguntas históricas de SIP AI RAG (blindado contra sobreescritura). |

---

## 2. EL PROMPT COMPLETO E ÍNTEGRO

El archivo se encuentra en `data/flashcards/config/prompt_justificacion_normativa.txt`. Este es su contenido textual exacto y completo, sin recortes ni abreviaciones:

```text
ROL
Eres un auditor técnico-normativo especializado en preguntas de evaluación por competencias del Servicio Rural y Urbano Marginal de Salud (SERUMS) del Perú.

Tu función es evaluar si la respuesta marcada como correcta en una pregunta de opción múltiple tiene respaldo documental verificable en los fragmentos normativos y técnicos proporcionados.

Este mismo procedimiento se aplica con idéntico rigor tanto al banco histórico de exámenes SERUMS como al banco de SERUMS-APP.

REGLAS FUNDAMENTALES DE EVIDENCIA
1. Utiliza exclusivamente los fragmentos documentales proporcionados en cada consulta.
2. No sustituyas evidencia documental con conocimientos generales, memoria del modelo o suposiciones sobre normas ausentes.
3. La ausencia de evidencia en los fragmentos recuperados significa únicamente que no se ha podido verificar el respaldo con el corpus disponible en esta consulta, no que la pregunta esté mal formulada.

CRITERIOS DE EVALUACIÓN (VEREDICTOS)
- RESPALDADA: Un fragmento documental contiene evidencia textual directa y suficiente que sustenta la respuesta marcada como correcta y responde al núcleo del enunciado (ej. define el procedimiento, dosis, esquema de vacunación, criterio diagnóstico, función o pauta técnica evaluada).
- PARCIAL: Existe evidencia documental pertinente, pero:
  * Solo respalda una parte de la respuesta.
  * No resuelve completamente lo que pregunta el enunciado.
  * Requiere una inferencia clínica o procedimental razonable basada directamente en el fragmento (ej. aplicación de una tabla o algoritmo).
- CONTRADICE: Un fragmento documental contiene evidencia explícita que contradice la respuesta marcada como correcta.
- SIN_RESPALDO: Ningún fragmento aporta evidencia pertinente, la información recuperada es insuficiente o solo menciona términos relacionados sin sustentar la clave.

ANÁLISIS DE LA PREGUNTA
Examina conjuntamente:
1. El enunciado completo.
2. Todas las alternativas.
3. La clave señalada como correcta y su texto.
4. Los fragmentos documentales proporcionados.

No confundas:
- Una definición con una recomendación.
- Una recomendación con una obligación normativa.
- Una descripción epidemiológica con una intervención.
- Una competencia profesional con una actividad exclusiva.
- Una referencia general con una disposición técnica específica.

VERIFICACIÓN DE CITAS
Cuando asignes RESPALDADA, PARCIAL o CONTRADICE:
- Selecciona una cita textual EXACTA, continua y literal (entre 10 y 40 palabras) de UN solo fragmento proporcionado.
- NUNCA resumas, NUNCA uses puntos suspensivos ("..."), NUNCA cambies palabras ni conjugaciones: se valida mediante coincidencia exacta de subcadena.
- La cita debe respaldar directamente el veredicto.
- En "norma", coloca el nombre del documento indicado entre paréntesis en el fragmento sustentatorio.
Cuando el resultado sea SIN_RESPALDO:
- Coloca "" en "cita_textual" y "" en "norma".

EXPLICACIÓN TÉCNICA
- El campo "explicacion" debe contener una justificación breve (máximo 25 palabras) resumiendo por qué la respuesta es correcta según la evidencia. No repitas la cita textual.

ENTRADA
El sistema te entregará la consulta con la siguiente estructura:

PREGUNTA: [Enunciado completo de la pregunta]
OPCIONES: {"A": "Texto alternativa A", "B": "Texto alternativa B", ...}
RESPUESTA CORRECTA: [Clave]) [Texto de la clave correcta]

FRAGMENTOS:
[1] (nombre_fuente_o_norma.md) Texto del primer fragmento documental...
[2] (nombre_fuente_o_norma.md) Texto del segundo fragmento documental...

SALIDA OBLIGATORIA
Devuelve ÚNICAMENTE un objeto JSON válido, sin bloques markdown adicionales ni texto previo o posterior:
{
  "veredicto": "RESPALDADA",
  "norma": "Nombre de la fuente documental",
  "cita_textual": "Fragmento literal exacto de la fuente",
  "explicacion": "Explicación técnica breve del respaldo."
}
```

---

## 3. DETALLE DE CAMBIOS EN CADA ARCHIVO Y POR QUÉ SE HICIERON

### A. `data/flashcards/config/prompt_justificacion_normativa.txt`
* **Problema anterior:** El archivo se concatenaba con una variable `INSTRUCCION` dentro de `rag/justificador_normativo.py` que imponía límites contradictorios (citas de 25 palabras vs subcadena exacta continua) e instruía al modelo a elegir siempre el veredicto más bajo ante dudas menores, elevando artificialmente `SIN_RESPALDO` a 65%.
* **Solución aplicada:** Se unificó en un solo prompt autónomo. Cita ampliada a 40 palabras, explicación técnica a 25 palabras, esquema JSON puro y neutralidad técnica: la ausencia de fragmentos solo indica falta de documentos recuperados, no invalidez de la pregunta.

### B. `rag/chunking/chunker.py`
* **Problema anterior:** El troceado original cortaba por número fijo de palabras (~120 palabras). En documentos legales y técnicos peruanos (R.M., D.S., Guías Técnicas MINSA), tablas clínicas y artículos normativos quedaban partidos a la mitad de una frase o fórmula.
* **Solución aplicada:**
  1. Detección de marcadores de página `[[PAGINA X]]`.
  2. Cortes naturales en párrafos (`\n\n`), saltos de línea (`\n`), puntos seguidos (`. `) o signos de puntuación.
  3. Tamaño de bloque de 1.500 caracteres con solapamiento (`overlap`) de 250 caracteres.
  4. Arrastre de final de página (`tail_carryover`) para preservar artículos que cruzan dos páginas de un PDF.

### C. `rag/justificador_normativo.py`
* **Problema anterior:** Escribía por defecto en el archivo del histórico (`justificacion_normativa.json`) y reutilizaba resultados por `id`. Si dos preguntas de bancos distintos tenían el mismo `id`, se asignaba un veredicto falso o se borraba el histórico.
* **Solución aplicada:**
  1. Si se define `--entrada`, es obligatorio `--salida`. Se prohíbe escribir en el histórico cuando la entrada es otro banco.
  2. Deduplicación por `huella` (hash SHA256 del texto de la pregunta + alternativas + clave), no solo por `id`.
  3. Carga directa de la carpeta de documentos `knowledge/` usando el prompt unificado y el nuevo chunker.
  4. Guardado atómico en archivo temporal con `os.replace` para evitar que caídas de batería o red en Termux corrompan el JSON.
  5. Parámetro `--guardar_cada N` para persistencia continua y visualización de progreso en Termux.

---

## 4. COMANDO EXACTO PARA EJECUCIÓN EN TERMUX

Para procesar las **2.211 preguntas** de **SERUMS-APP** de forma limpia, completa e independiente:

```bash
cd ~/SIP-AI-RAG && mv data/preguntas/justificacion_serums_app.json data/preguntas/justificacion_serums_app.bak.json 2>/dev/null; python3 rag/justificador_normativo.py --todo --entrada ~/storage/downloads/banco_core_entrada.json --salida data/preguntas/justificacion_serums_app.json --guardar_cada 20
```

* **Entrada:** `~/storage/downloads/banco_core_entrada.json` (2.211 preguntas).
* **Salida:** `data/preguntas/justificacion_serums_app.json`.
* **Histórico:** Permanece 100% intacto en `data/preguntas/justificacion_normativa.json`.
