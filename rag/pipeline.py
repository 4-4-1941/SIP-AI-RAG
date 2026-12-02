#!/usr/bin/env python3
"""Justificador normativo de preguntas SERUMS vía RAG.

Integra:
- Carga completa de documentos (.md, .json, .pdf) con loader oficial.
- Chunking contextual con preservación de saltos de línea y páginas.
- Prompt unificado con especificación estricta de ENTRADA y SALIDA.
- Validación exacta de citas y protección estricta de bancos de datos.
"""

import argparse
import hashlib
import json
import math
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from collections import Counter, defaultdict

from rag.ingestion.loader import load_directory
from rag.chunking.chunker import chunk_document

RAIZ = os.getcwd()
PARAF = os.path.join(RAIZ, "data", "preguntas", "parafraseadas.json")
SALIDA = os.path.join(RAIZ, "data", "preguntas", "justificacion_normativa.json")
PROMPT = os.path.join(RAIZ, "data", "flashcards", "config", "prompt_justificacion_normativa.txt")
URL = "https://integrate.api.nvidia.com/v1/chat/completions"
MODELO = "nvidia/nemotron-3.5-lightning-30b-a3b"
VEREDICTOS = ("RESPALDADA", "PARCIAL", "SIN_RESPALDO", "CONTRADICE")
STOP = set("de la el los las del y o en a al un una por para con que se su sus es lo como e u "
           "son ser debe deben cual cuales segun entre sobre".split())

PROMPT_BASE = ("""ROL
Eres un auditor técnico-normativo especializado en preguntas de evaluación por competencias del examen SERUMS (Perú).
Tu función es evaluar si la respuesta marcada como correcta tiene respaldo documental verificable en los fragmentos proporcionados.

CRITERIOS DE VEREDICTO
- RESPALDADA: Un fragmento sustenta directamente la respuesta (ej. define el procedimiento, dosis, esquema de vacunación, criterio diagnóstico o pauta técnica evaluada).
- PARCIAL: El fragmento contiene la regla técnica, algoritmo o criterio que permite deducir con certeza la respuesta al caso o situación planteada.
- CONTRADICE: Un fragmento afirma de forma explícita algo incompatible o contradictorio con la respuesta correcta.
- SIN_RESPALDO: Ninguno de los fragmentos aborda el tema o la información es insuficiente.

REGLAS DE EVALUACIÓN
1. CITA TEXTUAL OBLIGATORIA: Si es RESPALDADA o PARCIAL, cita_textual debe ser copia EXACTA de 10 a 40 palabras tomada directamente de UN fragmento. No uses puntos suspensivos ni resúmenes. Si es SIN_RESPALDO, cita_textual es \"\".
2. EXPLICACIÓN: Máximo 25 palabras resumiendo por qué la respuesta es correcta.
3. NORMA: Nombre del documento del fragmento sustentatorio.

SALIDA (JSON puro sin markdown)
{\"veredicto\": \"RESPALDADA\", \"norma\": \"...\", \"cita_textual\": \"...\", \"explicacion\": \"...\"}""")


def norm(t):
    t = unicodedata.normalize("NFD", str(t).lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]+", " ", t)


def toks(t):
    return [w for w in norm(t).split() if w not in STOP and len(w) > 1]


# ---------- índice BM25 ----------
def construir_indice():
    knowledge_dir = os.path.join(RAIZ, "knowledge")
    print(f"Indexando corpus desde {knowledge_dir} (Markdown, JSON y PDF)...")
    docs = load_directory(knowledge_dir)
    chunks, origen = [], []
    for doc in docs:
        try:
            doc_chunks = chunk_document(doc, chunk_size=1500, overlap=250)
            for ch in doc_chunks:
                chunks.append(ch.text)
                origen.append(ch.title)
        except Exception as e:
            print(f"Aviso: no se pudo trocear {doc.title}: {e}")
            continue

    inv, largos = defaultdict(list), []
    for i, c in enumerate(chunks):
        t = toks(c)
        largos.append(len(t))
        for w, n in Counter(t).items():
            inv[w].append((i, n))
    prom = (sum(largos) / len(largos)) if largos else 1
    return {"chunks": chunks, "origen": origen, "inv": inv, "largos": largos, "prom": prom}


def buscar(ix, consulta, k=5):
    N = len(ix["chunks"])
    puntaje = defaultdict(float)
    for w in set(toks(consulta)):
        lista = ix["inv"].get(w)
        if not lista:
            continue
        idf = math.log(1 + (N - len(lista) + 0.5) / (len(lista) + 0.5))
        for i, n in lista:
            d = 1.5 * (1 - 0.75 + 0.75 * ix["largos"][i] / ix["prom"])
            puntaje[i] += idf * n * 2.5 / (n + d)
    return sorted(puntaje, key=puntaje.get, reverse=True)[:k]


# ---------- IA ----------
def leer_clave():
    for k, v in os.environ.items():
        if k.startswith("NVIDIA") and "KEY" in k and v:
            return v
    ruta = os.path.join(RAIZ, ".env")
    if os.path.exists(ruta):
        for linea in open(ruta, encoding="utf-8"):
            m = re.match(r"\s*(NVIDIA\w*KEY\w*)\s*=\s*(.+)", linea)
            if m:
                return m.group(2).strip().strip("\x27\x22")
    sys.exit("No encontré la clave NVIDIA en .env (variable que empiece con NVIDIA y tenga KEY).")


def llamar_ia(clave, sistema, usuario):
    cuerpo = {"model": MODELO, "temperature": 0, "max_tokens": 500,
              "messages": [{"role": "system", "content": sistema},
                           {"role": "user", "content": usuario}],
              "chat_template_kwargs": {"enable_thinking": False}}
    for intento in range(4):
        req = urllib.request.Request(URL, json.dumps(cuerpo).encode(), {
            "Authorization": "Bearer " + clave, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(15 * (intento + 1))
                continue
            raise
    raise RuntimeError("429 repetido")


def extraer_json(txt):
    m = re.search(r"\{.*\}", txt, re.S)
    return json.loads(m.group(0)) if m else None


def auditar(clave, sistema, p, ix):
    consulta = f"{p['enunciado']} {p.get('clave_texto', '')} {p.get('justificacion', '')}"
    idx = buscar(ix, consulta, k=5)
    frags = [(ix["origen"][i], ix["chunks"][i]) for i in idx]
    if not frags:
        return {"veredicto": "SIN_RESPALDO", "motivo": "sin_fragmentos"}
    bloque = "\n\n".join(f"[{n}] ({o}) {c}" for n, (o, c) in enumerate(frags, 1))
    usuario = (f"PREGUNTA: {p['enunciado']}\nOPCIONES: {json.dumps(p.get('opciones', {}), ensure_ascii=False)}\n"
               f"RESPUESTA CORRECTA: {p['clave']}) {p.get('clave_texto', '')}\n\nFRAGMENTOS:\n{bloque}")
    r = extraer_json(llamar_ia(clave, sistema, usuario))
    if not r or r.get("veredicto") not in VEREDICTOS:
        raise ValueError("respuesta de IA sin formato")
    cita = str(r.get("cita_textual") or "").strip()
    todo = norm(" ".join(c for _, c in frags))
    if r["veredicto"] != "SIN_RESPALDO":
        if not cita or norm(cita).strip() not in todo:
            r["motivo"] = "cita_no_literal_o_vacia"
            r["veredicto"] = "SIN_RESPALDO"
            cita = ""
    fuente_cita = ""
    if cita:
        nc = norm(cita).strip()
        for o, c in frags:
            if nc and nc in norm(c):
                fuente_cita = o
                break
    explicacion = r.get("explicacion") or r.get("justificacion_tecnica") or ""
    return {"veredicto": r["veredicto"], "norma": fuente_cita or r.get("norma", ""), "cita_textual": cita,
            "explicacion": explicacion, "motivo": r.get("motivo", ""),
            "fuentes": sorted({o for o, _ in frags}), "fuente_cita": fuente_cita}


def huella(p):
    base = json.dumps([norm(p["enunciado"]), p.get("opciones", {}), p["clave"], p.get("clave_texto", "")], ensure_ascii=False)
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def guardar(res):
    """Escritura atómica: primero archivo temporal validado, luego reemplazo."""
    tmp = SALIDA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    json.load(open(tmp, encoding="utf-8"))
    os.replace(tmp, SALIDA)


def main():
    global PARAF, SALIDA
    ap = argparse.ArgumentParser()
    ap.add_argument("--todo", action="store_true")
    ap.add_argument("--entrada", help="archivo de preguntas a evaluar (por defecto data/preguntas/parafraseadas.json)")
    ap.add_argument("--salida", help="archivo donde guardar los veredictos")
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--rpm", type=int, default=30)
    ap.add_argument("--reintentar", action="store_true")
    ap.add_argument("--guardar_cada", type=int, default=10, help="guardar y mostrar avance cada N preguntas (por defecto 10)")
    ap.add_argument("--reevaluar", action="store_true", help="repite las SIN_RESPALDO y con error usando el índice ampliado")
    a = ap.parse_args()
    HISTORICO = os.path.join(RAIZ, "data", "preguntas", "justificacion_normativa.json")
    PARAF_DEFECTO = os.path.join(RAIZ, "data", "preguntas", "parafraseadas.json")
    if a.entrada:
        PARAF = os.path.abspath(a.entrada)
        if not a.salida:
            sys.exit("Con --entrada debes indicar --salida explícito. No se escribe en el histórico por defecto.")
    if a.salida:
        SALIDA = os.path.abspath(a.salida)
    if os.path.abspath(SALIDA) == os.path.abspath(HISTORICO) and os.path.abspath(PARAF) != os.path.abspath(PARAF_DEFECTO):
        sys.exit("Negado: el histórico solo admite resultados de parafraseadas.json.")
    if not os.path.exists(PARAF):
        sys.exit("No existe el archivo de preguntas: " + PARAF + ". ¿Estás en ~/SIP-AI-RAG?")
    L = json.load(open(PARAF, encoding="utf-8"))
    BANCO = os.path.basename(PARAF)
    res = json.load(open(SALIDA, encoding="utf-8")) if os.path.exists(SALIDA) else {}
    if not a.todo and not a.reevaluar:
        L = L[:a.n]

    por_huella = {}
    for k, v in res.items():
        if isinstance(v, dict) and "huella" in v and v.get("veredicto") not in ("ERROR", None):
            por_huella[v["huella"]] = (k, v)

    cola = []
    reusadas = 0
    cambiadas = 0
    for p in L:
        pid = p["id"]
        h = huella(p)
        if a.reevaluar and pid in res:
            v_actual = res[pid].get("veredicto")
            if v_actual in ("SIN_RESPALDO", "ERROR", None):
                cola.append(p)
                continue
        if pid in res and not a.reintentar and res[pid].get("veredicto") != "ERROR":
            continue
        if pid in res:
            cambiadas += 1
            cola.append(p)
            continue
        if h in por_huella:
            oid, rec = por_huella[h]
            res[pid] = dict(rec, id_origen=oid, banco=BANCO, huella=h)
            reusadas += 1
            continue
        cola.append(p)
    if reusadas:
        guardar(res)
    print(f"Preguntas: {len(L)} | a validar: {len(cola)} | reutilizadas por contenido: {reusadas} | contenido cambiado: {cambiadas}")
    if not cola:
        resumen(L, res)
        return

    sistema = open(PROMPT, encoding="utf-8").read() if os.path.exists(PROMPT) else PROMPT_BASE
    ix = construir_indice()
    print(f"Índice construido: {len(ix['chunks'])} fragmentos contextuales de normas")
    if not ix["chunks"]:
        sys.exit("No encontré documentos en knowledge/. ¿Estás en ~/SIP-AI-RAG?")

    clave, espera = leer_clave(), 60.0 / a.rpm
    for n, p in enumerate(cola, 1):
        t0 = time.time()
        try:
            antes = res.get(p["id"], {}).get("veredicto")
            r = auditar(clave, sistema, p, ix)
            r.update({"banco": BANCO, "huella": huella(p)})
            res[p["id"]] = r
            if antes:
                res[p["id"]]["antes"] = antes
        except Exception as e:
            res[p["id"]] = {"error": str(e)[:150], "banco": BANCO, "huella": huella(p)}
        if n % a.guardar_cada == 0 or n == len(cola):
            guardar(res)
            print(f"[avance] {n}/{len(cola)}")
        time.sleep(max(0, espera - (time.time() - t0)))
    resumen(L, res)


def resumen(L, res):
    c = Counter(res[p["id"]].get("veredicto", "ERROR") for p in L if p["id"] in res)
    n = sum(c.values()) or 1
    print("\nRESULTADO:")
    for k, v in c.most_common():
        print(f"  {k:15s} {v:5d} ({100*v/n:.1f}%)")
    print(f"Total evaluadas: {len(L)} | Con resultado: {len(res)}")


if __name__ == "__main__":
    main()
