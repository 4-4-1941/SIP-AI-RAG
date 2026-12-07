# CRITERIOS DE IDENTIFICACIÓN Y CONSTRUCCIÓN DE FICHAS NORMATIVA SERUMS

**Archivo de referencia:** `core/sip-data-fichas.js`  
**Ficha modelo:** `nts-139-historia-clinica`  
**Norma:** NTS N.° 139-MINSA/2018/DGAIN  
**Finalidad:** Documentar la estructura de las fichas, los criterios de organización del contenido y las condiciones de aplicación de cada bloque.

## 1. Identificación normativa

Cada ficha debe permitir reconocer con precisión la norma que desarrolla y su situación documental.

Se consideran los siguientes campos:

- `id`: identificador único de la ficha.
- `match`: referencia utilizada para reconocer la norma.
- `code`: código oficial de la norma.
- `title`: título o materia desarrollada.
- `aprobada`: resolución que aprueba la norma y antecedentes normativos pertinentes.
- `eje`: eje temático.
- `estado`: estado de revisión.
- `vigencia`: condición de vigencia, modificación o derogación.
- `fuente`: identificación y enlace de la fuente documental.

La información debe corresponder a documentos verificables. No se deben presentar como vigentes normas cuya situación no haya sido comprobada.

## 2. Línea visual (`linea`)

Representa visualmente información relevante de la norma: etapas, períodos, clasificaciones, procedimientos o recorridos.

Su estructura comprende:

- `titulo`: identificación de la representación.
- `tramos`: segmentos que contienen `t`, `s`, `c` y `w`.
- `sellos`: datos destacados que contienen `t`, `s` y `c`.
- `nota`: aclaración complementaria.

La línea visual debe responder a la naturaleza del contenido normativo. No todas las normas necesitan representar un procedimiento; también pueden utilizarse clasificaciones, etapas, plazos o relaciones entre conceptos.

## 3. Definiciones (`definiciones`)

Contiene los conceptos técnicos fundamentales para comprender la norma.

Cada registro utiliza tres elementos:

1. Concepto.
2. Definición.
3. Referencia documental, página o apartado.

Las definiciones deben conservar el significado técnico de la fuente y evitar interpretaciones que alteren su contenido.

## 4. Plazos y parámetros (`plazos`)

Organiza información normativa que requiere comparación o consulta rápida.

Cada grupo contiene:

- `norma`: identificación del procedimiento o tema.
- `filas`: registros con situación o supuesto, plazo o condición y referencia documental.

Deben diferenciarse los plazos, condiciones, responsables y excepciones para evitar confusiones durante el estudio.

## 5. Aplicación del campo flujo (`flujo`)

**El flujo no constituye un requisito obligatorio para todas las fichas.**

Este campo se utiliza únicamente cuando el contenido de la norma establece una secuencia de actuaciones, decisiones o etapas que necesita representarse como procedimiento.

Se aplican los siguientes criterios:

- **Corresponde incluir flujo:** cuando la norma describe actividades sucesivas, responsables, decisiones, derivaciones, procedimientos o rutas de actuación.
- **No corresponde incluir flujo:** cuando la norma desarrolla principalmente definiciones, clasificaciones, indicadores, requisitos, parámetros, plazos aislados u otras disposiciones que no establecen una secuencia operativa.
- **No se debe inventar un flujo:** la ausencia de un procedimiento secuencial en la norma no autoriza a construir pasos hipotéticos para completar la ficha.
- **No se debe duplicar contenido:** si la información ya está representada adecuadamente en `linea`, no es necesario repetirla como flujo.
- **Se debe conservar la estructura:** cuando no corresponda desarrollar este bloque, se mantienen `flujo: []` y `flujo_nota: ""`, siguiendo el formato de la ficha modelo.

La ausencia del flujo en estos casos no constituye una omisión, defecto o pendiente de la ficha. Es una decisión justificada por la naturaleza del contenido normativo.

## 6. Trampas frecuentes (`trampas`)

Identifica errores de interpretación que pueden producir respuestas incorrectas en una evaluación.

Pueden incluir:

- Confusión entre plazos.
- Diferencias entre reglas generales y excepciones.
- Interpretación incorrecta de responsabilidades.
- Confusión entre normas vigentes y derogadas.
- Diferencias entre conceptos técnicos similares.
- Condiciones que modifican la aplicación de una disposición.

Cada observación debe expresar una distinción concreta y estar sustentada en la fuente.

## 7. Preguntas de evaluación (`preguntas`)

Las preguntas deben evaluar comprensión y aplicación del contenido desarrollado en la ficha.

La estructura observada comprende:

- `tipo`: modalidad de pregunta.
- `q`: enunciado.
- `o`: alternativas.
- `k`: índice de la respuesta correcta, comenzando desde cero.
- `clave_texto`: respuesta correcta expresada en texto.
- `justificacion`: fundamento de la respuesta.
- `w`: explicación individual de las alternativas.

Las justificaciones deben ser coherentes con la norma y las explicaciones deben permitir comprender por qué cada alternativa es correcta o incorrecta.

## 8. Pendientes (`pendientes`)

Conserva las observaciones que requieren revisión, comprobación o desarrollo posterior.

Un pendiente debe identificar una cuestión real que todavía no se haya resuelto. No debe utilizarse para registrar como deficiencia la ausencia de un bloque que no corresponde a la naturaleza de la norma.

## 9. Preguntas anteriores (`preguntas_v1`)

Conserva preguntas de una estructura anterior cuando estén presentes en la ficha.

No debe confundirse con el formato actual de `preguntas`, ya que la versión anterior puede carecer de campos como `tipo`, `clave_texto` y `justificacion`.

## 10. Criterios generales de construcción

1. Mantener la estructura y los nombres de campos utilizados por el archivo de datos.
2. Organizar el contenido de acuerdo con la naturaleza de cada norma.
3. Utilizar información sustentada en fuentes documentales identificables.
4. No inventar procedimientos, plazos, definiciones ni referencias.
5. Incorporar una línea visual cuando aporte valor para comprender el contenido.
6. Incorporar un flujo únicamente cuando exista una secuencia normativa que lo justifique.
7. No considerar la ausencia de un flujo como una ficha incompleta cuando este no corresponde.
8. Evitar duplicar información entre línea visual, flujo, definiciones y plazos.
9. Mantener las preguntas vinculadas al contenido desarrollado.
10. Registrar en pendientes únicamente observaciones que realmente requieran atención.

## 11. Alcance y aplicación

Este documento establece criterios de interpretación y construcción basados en la estructura observada en la primera ficha real de `core/sip-data-fichas.js`.

No modifica el motor de visualización ni obliga a incorporar todos los bloques de contenido en cada norma.

**Criterio central:** la estructura de la ficha se conserva; el contenido de cada bloque se desarrolla según corresponda a la norma. Un campo vacío puede ser correcto cuando su contenido no resulta aplicable. No se deben crear contenidos artificiales para completar visualmente una ficha.
