#!/usr/bin/env python3
"""Justificador normativo: busca en las normas y guías (knowledge/**/*.md y *.json con texto extraído) el respaldo
de la clave de cada pregunta parafraseada y la audita con la IA.
Veredictos: RESPALDADA / PARCIAL / SIN_RESPALDO / CONTRADICE.
La cita textual se verifica por código: si no existe literal en la norma,
el veredicto baja a SIN_RESPALDO.
NO modifica parafraseadas.json ni toca Supabase.
Uso (desde ~/SIP-AI-RAG):
  python3 rag/justificador_normativo.py            -> prueba con 100 preguntas
  python3 rag/justificador_normativo.py --todo     -> todas
  python3 rag/justificador_normativo.py --todo --reevaluar -> repite las SIN_RESPALDO con las guías y normas JSON
  python3 rag/justificador_normativo.py --todo --entrada data/preguntas/serum_app_bien_estructuradas.json --salida data/preguntas/justificacion_serum_app.json
Opciones: --n 100  --rpm 30  --reintentar (repite las que fallaron)"""
import argparse, json, math, os, random, re, sys, time, unicodedata, urllib.error, urllib.request, hashlib
from collections import Counter, defaultdict

RAIZ = os.getcwd()
PARAF = os.path.join(RAIZ, "data", "preguntas", "parafraseadas.json")
SALIDA = os.path.join(RAIZ, "data", "preguntas", "justificacion_normativa.json")
PROMPT = os.path.join(RAIZ, "data", "flashcards", "config", "prompt_justificacion_normativa.txt")
URL = "https://integrate.api.nvidia.com/v1/chat/completions"
MODELO = "nvidia/nemotron-3.5-lightning-30b-a3b"
VEREDICTOS = ("RESPALDADA", "PARCIAL", "SIN_RESPALDO", "CONTRADICE")
STOP = set("de la el los las del y o en a al un una por para con que se su sus es lo como e u "
           "son ser debe deben cual cuales segun entre sobre".split())
INSTRUCCION = (
    "\n\nResponde SOLO un JSON con estas claves: veredicto (RESPALDADA, PARCIAL, SIN_RESPALDO o "
    "CONTRADICE), norma (nombre del documento o vacio), cita_textual (copia EXACTA de un "
    "fragmento dado, maximo 40 palabras, o vacio), explicacion (maximo 25 palabras). "
    "Si ningun fragmento respalda la respuesta, usa SIN_RESPALDO. No inventes citas.")
PROMPT_BASE = ("Eres auditor normativo de preguntas del examen SERUMS (Peru). Te doy una pregunta, "
               "su respuesta marcada como correcta y fragmentos de normas oficiales. Decide si los "
               "fragmentos respaldan, respaldan en parte, no respaldan o contradicen esa respuesta.")


def norm(t):
    t = unicodedata.normalize("NFD", str(t).lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]+", " ", t)


def toks(t):
    return [w for w in norm(t).split() if w not in STOP and len(w) > 1]


# ---------- índice BM25 ----------
def trocear(texto, palabras=120, paso=90):
    w = texto.split()
    for i in range(0, max(len(w), 1), paso):
        trozo = " ".join(w[i:i + palabras])
        if len(trozo.split()) >= 25:
            yield trozo


def textos_json(obj, minimo=150):
    """Devuelve todos los textos largos de un JSON (páginas, contenido documental, etc.)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k.startswith(("huella", "url", "pdf_", "archivo")):
                continue
            yield from textos_json(v, minimo)
    elif isinstance(obj, list):
        for v in obj:
            yield from textos_json(v, minimo)
    elif isinstance(obj, str) and len(obj) >= minimo:
        yield obj


def construir_indice():
    import sys
    if RAIZ not in sys.path:
        sys.path.insert(0, RAIZ)
    from pathlib import Path
    from rag.chunking.chunker import chunk_document
    from rag.ingestion.loader import Document, load_document

    chunks, origen = [], []
    omitidos = []
    rutas = []
    for raiz in (os.path.join(RAIZ, "knowledge"), os.path.join(RAIZ, "data", "metadata")):
        for base, dirs, files in os.walk(raiz):
            dirs[:] = [d for d in dirs if d not in (".git", "archive", "banco_preguntas")]
            nombres = set(files)
            for f in files:
                if f.endswith(("metadata.json", "manifest.json")):
                    continue
                orig = re.sub(r"\s*\(\d+\)", "", f)
                orig = re.sub(r"_\d\.json$", ".json", orig)
                if orig != f and orig in nombres:
                    continue
                rutas.append((base, f))
    md_stems = {os.path.splitext(f)[0] for b, f in rutas if f.lower().endswith(".md")}
    for base, f in rutas:
        ruta = os.path.join(base, f)
        stem, ext = os.path.splitext(f)
        ext = ext.lower()
        try:
            if ext == ".md":
                txt, nombre = open(ruta, encoding="utf-8", errors="ignore").read(), stem
            elif ext == ".json":
                d = json.load(open(ruta, encoding="utf-8"))
                txt = "\n".join(textos_json(d))
                nombre = str((d.get("titulo") or d.get("title") or stem) if isinstance(d, dict) else stem)[:110]
            elif ext == ".pdf":
                if stem in md_stems:
                    continue
                txt, nombre = load_document(Path(ruta)).text, stem
            else:
                continue
        except Exception:
            omitidos.append(f)
            continue
        if not txt or not txt.strip():
            continue
        doc = Document(document_id=stem, source_path=ruta, title=nombre, text=txt, metadata=None)
        for c in chunk_document(doc, chunk_size=1500, overlap=250):
            chunks.append(c.text)
            origen.append(nombre)
    print(f"Archivos omitidos por error de lectura: {len(omitidos)}")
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
                return m.group(2).strip().strip("'\"")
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
    consulta = f"{p['enunciado']} {p['clave_texto']} {p.get('justificacion', '')}"
    idx = buscar(ix, consulta)
    frags = [(ix["origen"][i], ix["chunks"][i]) for i in idx]
    if not frags:
        return {"veredicto": "SIN_RESPALDO", "motivo": "sin_fragmentos"}
    bloque = "\n\n".join(f"[{n}] ({o}) {c}" for n, (o, c) in enumerate(frags, 1))
    usuario = (f"PREGUNTA: {p['enunciado']}\nOPCIONES: {json.dumps(p['opciones'], ensure_ascii=False)}\n"
               f"RESPUESTA CORRECTA: {p['clave']}) {p['clave_texto']}\n\nFRAGMENTOS:\n{bloque}")
    r = extraer_json(llamar_ia(clave, sistema, usuario))
    if not r or r.get("veredicto") not in VEREDICTOS:
        raise ValueError("respuesta de IA sin formato")
    cita = str(r.get("cita_textual") or "").strip()
    cita_ia = ""
    todo = norm(" ".join(c for _, c in frags))
    if r["veredicto"] != "SIN_RESPALDO":
        if not cita or norm(cita).strip() not in todo:
            cita_ia = cita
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
    return {"veredicto": r["veredicto"], "norma": fuente_cita or r.get("norma", ""), "cita_textual": cita,
            "explicacion": r.get("explicacion", ""), "motivo": r.get("motivo", ""),
            "fuentes": sorted({o for o, _ in frags}), "fuente_cita": fuente_cita, "cita_ia": cita_ia}


def huella(p):
    base = json.dumps([norm(p["enunciado"]), p["opciones"], p["clave"], p.get("clave_texto", "")], ensure_ascii=False)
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
    L = L if isinstance(L, list) else next(v for v in L.values() if isinstance(v, list))
    if not a.todo:
        L = random.Random(7).sample(L, min(a.n, len(L)))
    BANCO = os.path.basename(PARAF)
    res = json.load(open(SALIDA, encoding="utf-8")) if os.path.exists(SALIDA) else {}
    ajenas = [k for k, v in res.items() if not isinstance(v, dict) or v.get("banco") != BANCO]
    if ajenas:
        sys.exit(f"Negado: {len(ajenas)} resultados de la salida no son de {BANCO}. Usa otro --salida.")
    por_huella = {v["huella"]: (k, v) for k, v in res.items() if v.get("huella")}

    def repetir(r):
        return "error" in r or r.get("veredicto") == "SIN_RESPALDO"

    cola, reusadas, cambiadas = [], 0, 0
    for p in L:
        h, pid = huella(p), p["id"]
        if pid in res and res[pid].get("huella") == h:
            r = res[pid]
            if ((a.reintentar or a.reevaluar) and "error" in r) or (a.reevaluar and repetir(r)):
                cola.append(p)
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
    sistema = (open(PROMPT, encoding="utf-8").read() if os.path.exists(PROMPT) else PROMPT_BASE) + INSTRUCCION
    ix = construir_indice()
    print(f"Índice: {len(ix['chunks'])} fragmentos de normas")
    if not ix["chunks"]:
        sys.exit("No encontré .md en knowledge/. ¿Estás en ~/SIP-AI-RAG?")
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
        print(f"  {k}: {v} ({100 * v / n:.0f}%)")
    print("\nDetalle:", os.path.relpath(SALIDA, RAIZ))


if __name__ == "__main__":
    main()
