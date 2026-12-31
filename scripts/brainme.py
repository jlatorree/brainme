#!/usr/bin/env python3
"""brainme: la herramienta del skill. Lee el proyecto y escribe solo lo indispensable.

Comandos (se corren desde la raíz del proyecto):
  crear       lo mínimo de un proyecto (inbox, tablero, AGENTS.md y CLAUDE.md), o una carpeta multiproyecto
  adaptar     adapta un proyecto o multiproyecto de Claude Code (o versiones anteriores) a brainme 5
  autor       quién trabaja en este computador, para firmar la bitácora
  estado      para ponerse al día: inbox, preguntas, decisiones, tablero y última sesión
  cambia      reemplaza un dato en el tablero, lo anota en historial.md y dice dónde sigue el anterior
  donde       en qué notas y entregables aparece un valor, también dentro de Word, Excel y PowerPoint
  buscar      lo que el tablero y las notas dicen de algo, sin importar tildes ni plurales
  leer        notas completas con sus enlaces, y el texto de Word, Excel o PowerPoint
  inbox       lo que hay en 00_inbox/ y el origen que llevará lo que salga de cada archivo
  procesado   saca del inbox un archivo ya procesado, sin escribir encima de otro
  comprueba   lo escrito hoy (o, con --todo, todo el proyecto): resumen, enlaces, nombres y campos
  jardin      la próxima tanda de notas por revisar contra su original, y marca las revisadas
  bitacora    agrega o muestra entradas de bitacora.md, también los handoffs
  ordenar     pone en la estructura una carpeta con avance previo (scripts/ordenar.py)

Solo lee y escribe dentro del proyecto. No mueve ni reescribe notas, salvo `cambia`, que reemplaza un
dato y guarda el anterior, `ordenar mover` y
`ordenar deshacer`, que mueven archivos con un plan aprobado y corrigen sus enlaces, y
`ordenar resumenes --poner`, que agrega los resúmenes que faltan. Usa solo
la biblioteca estándar de Python (3.9 o superior).
"""

import argparse
import contextlib
import datetime
import hashlib
import json
import os
import re
import shlex
import shutil
import sys
import unicodedata
import zipfile
import xml.etree.ElementTree as ET

try:
    import fcntl
except ImportError:  # sin fcntl (Windows) no hay bloqueo entre agentes
    fcntl = None

VERSION = "5.3.0"

INBOX = "00_inbox"  # la única carpeta con la que nace un proyecto; las demás aparecen con su primer archivo
CARPETAS_NOTAS = ("01_knowledge", "02_decisions", "03_open_questions", "04_sources", "05_exports")
# Nunca se recorren
OCULTAS = {".git", ".obsidian", ".trash", ".claude", ".brainme", "graphify-out", "node_modules", ".claude-plugin"}
# Se recorren para que sus enlaces funcionen, pero sus notas no se buscan ni se revisan
APARTE = {"versiones", "_versiones", "_taller"}
IGNORAR = {".ds_store", "icon\r", ".gitkeep"}
OFFICE = (".docx", ".xlsx", ".pptx")
TEXTO = {".md", ".txt", ".vtt", ".srt", ".html", ".htm", ".csv", ".json", ".eml"}

BITACORA, TABLERO, HISTORIAL = "bitacora.md", "tablero.md", "historial.md"
# Las instrucciones del proyecto van en AGENTS.md, que leen Codex y Antigravity. CLAUDE.md solo lo
# importa para Claude Code. Los proyectos de brainme 4 las tienen en CLAUDE.md: también se leen.
AGENTS, CLAUDE = "AGENTS.md", "CLAUDE.md"
PROCESADOS = os.path.join(".brainme", "inbox-procesado")
JARDIN = os.path.join(".brainme", "jardin.json")  # {nota: huella de su texto al revisarla}
MAX_TABLERO, MAX_PALABRAS_TABLERO = 200, 2500  # líneas con texto y palabras: se carga en cada sesión
MAX_REGLAS = 24000  # bytes: Antigravity corta un AGENTS.md más largo, contando el tablero que incluye
PROYECTOS = "proyectos"
PLANTILLAS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates")

RE_WIKI = re.compile(r"(!?)\[\[([^\[\]]+?)\]\]")
RE_PROYECTO = re.compile(r"^## brainme[ \t]*$", re.M)
RE_MULTI = re.compile(r"^## brainme · (?:multiproyecto|espacio)[ \t]*$", re.M)  # «espacio»: hasta la 3.2
RE_PLACEHOLDER = re.compile(r"<[^<>\n]+>")
RE_ANIO = re.compile(r"^\d{4}$")
RE_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RE_PREFIJO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")

# Comandos de versiones anteriores: qué usar ahora
VIEJOS = {"texto": "brainme leer <archivo>", "verificar": "brainme comprueba --todo",
          "sincroniza": "brainme comprueba", "mapa": "brainme leer <nota> (muestra sus enlaces)",
          "nombres": "brainme buscar <palabras>", "multiproyecto": "brainme estado, en la raíz de la carpeta multiproyecto",
          "espacio": "brainme estado, en la raíz de la carpeta multiproyecto",
          "guia": "lee references/<flujo>.md, en la carpeta del skill",
          "inventario": "brainme ordenar inventario", "mover": "brainme ordenar mover --plan <plan>",
          "respaldo": "brainme ordenar respaldo", "deshacer": "brainme ordenar deshacer",
          "a-wikilinks": "brainme ordenar wikilinks",
          "sin-resumen": "brainme ordenar resumenes", "poner-resumenes": "brainme ordenar resumenes --poner <archivo>"}


# ---------------------------------------------------------------- utilidades

def nfc(s):
    return unicodedata.normalize("NFC", s)


def clave(s):
    return nfc(s).lower()


def plano(s):
    """Minúsculas y sin tildes."""
    return "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))


def hoy():
    return datetime.date.today().isoformat()


def cuantos(n, uno, varios):
    return "%d %s" % (n, uno if n == 1 else varios)


def leer_texto(ruta):
    try:
        with open(ruta, "rb") as f:
            return f.read().decode("utf-8").replace("\r\n", "\n")
    except (OSError, UnicodeDecodeError):
        return None


def leer_texto_con_respaldo(ruta):
    """Lee UTF-8; si falla y no parece binario, intenta cp1252 (común en .txt/.csv de Windows)."""
    try:
        with open(ruta, "rb") as f:
            datos = f.read()
    except OSError:
        return None
    try:
        return datos.decode("utf-8").replace("\r\n", "\n")
    except UnicodeDecodeError:
        if b"\x00" in datos:
            return None
        try:
            return datos.decode("cp1252").replace("\r\n", "\n")
        except UnicodeDecodeError:
            return None


def citar(s):
    return shlex.quote(s)


def escribir(ruta, texto):
    """Escribe el archivo de una vez: otro agente que lo lea al mismo tiempo ve el texto anterior
    o el nuevo, nunca uno a medias."""
    ruta = os.path.realpath(ruta)
    carpeta = os.path.dirname(ruta)
    os.makedirs(carpeta, exist_ok=True)
    temporal = os.path.join(carpeta, ".%s.%d.tmp" % (os.path.basename(ruta), os.getpid()))
    try:
        with open(temporal, "w", encoding="utf-8") as f:
            f.write(texto)
        if os.path.exists(ruta):
            shutil.copymode(ruta, temporal)
        os.replace(temporal, ruta)
    finally:
        if os.path.exists(temporal):
            os.remove(temporal)


@contextlib.contextmanager
def bloqueo(raiz):
    """Un agente a la vez en lo que se lee y se reescribe entero (bitácora, jardín, salida del inbox):
    con Claude Code, Codex y Antigravity en el mismo proyecto, ninguno pisa lo que escribió otro."""
    if fcntl is None:
        yield
        return
    os.makedirs(os.path.join(raiz, ".brainme"), exist_ok=True)
    with open(os.path.join(raiz, ".brainme", "bloqueo"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def leer_fm(texto):
    """Campos simples (clave: valor) del frontmatter."""
    campos = {}
    if texto and texto.startswith("---\n"):
        fin = texto.find("\n---", 3)
        for linea in texto[4:fin if fin > 0 else 0].split("\n"):
            m = re.match(r"^([A-Za-z_][\w\-]*)\s*:\s*(.*)$", linea)
            if m:
                campos[m.group(1)] = m.group(2).strip().strip("\"'")
    return campos


def resumen_de(fm):
    """El resumen de una nota (en notas antiguas, a veces description o summary)."""
    return fm.get("resumen") or fm.get("description") or fm.get("summary") or ""


def valor(fm, nombre):
    """Un campo del frontmatter, vacío si quedó el <...> de la plantilla."""
    v = (fm.get(nombre) or "").strip()
    return "" if RE_PLACEHOLDER.search(v) else v


def cuerpo_de(texto):
    return re.sub(r"\A---\n.*?\n---[ \t]*(?:\n|\Z)", "", texto or "", flags=re.S)


def sin_codigo(texto):
    texto = re.sub(r"^(```|~~~).*?^\1[ \t]*$", "", texto, flags=re.M | re.S)
    return re.sub(r"`[^`\n]*`", "", texto)


def destinos(texto):
    """Nombres a los que apuntan los wikilinks del texto (también los del frontmatter)."""
    salida = []
    for m in RE_WIKI.finditer(sin_codigo(texto or "")):
        objetivo = re.split(r"[|#]", m.group(2), 1)[0].rstrip("\\").strip()
        if objetivo:
            salida.append(objetivo)
    return salida


def nombre_nota(rel):
    return rel.rsplit("/", 1)[-1][:-3]


def wiki(rel):
    return "[[%s]]" % nombre_nota(rel)


def lista(rels, n=8):
    return ", ".join(wiki(r) for r in rels[:n]) + (" y %d más" % (len(rels) - n) if len(rels) > n else "")


def listar(raiz):
    """Rutas relativas (con /) de los archivos del proyecto, sin las carpetas ocultas."""
    salida = []
    for d, carpetas, archivos in os.walk(raiz):
        carpetas[:] = sorted(c for c in carpetas if c not in OCULTAS)
        rel_d = os.path.relpath(d, raiz)
        for a in sorted(archivos):
            if a.lower() in IGNORAR or a.endswith(".icloud"):
                continue
            salida.append((a if rel_d == "." else os.path.join(rel_d, a)).replace(os.sep, "/"))
    return salida


def es_nota(rel):
    partes = rel.split("/")
    return rel.endswith(".md") and partes[0] in CARPETAS_NOTAS and not APARTE & set(partes)


def archivada(rel):
    return "/archive/" in rel


# ----------------------------------------------------------------- proyecto

def campo(texto, nombre):
    """Valor de '**Nombre:** valor', hasta el siguiente ' · **' o el fin de la línea."""
    m = re.search(r"\*\*%s:\*\*[ \t]*(.*?)(?=[ \t]+·[ \t]+\*\*|[ \t]*$)" % re.escape(nombre), texto or "", re.M)
    return m.group(1).strip() if m else ""


def prefijo_de(texto):
    m = re.match(r"`?([A-Za-z0-9_-]+)", campo(texto, "Prefijo de notas"))
    return m.group(1) if m else ""


def instrucciones(carpeta):
    """Las instrucciones de una carpeta: AGENTS.md y, en proyectos de brainme 4, CLAUDE.md."""
    return "\n".join(t for t in (leer_texto(os.path.join(carpeta, n)) for n in (AGENTS, CLAUDE)) if t)


def buscar_multi(carpeta):
    """(raíz, texto de sus instrucciones) de la carpeta multiproyecto que contiene a carpeta, o (None, None)."""
    d = os.path.abspath(carpeta)
    while True:
        texto = instrucciones(d)
        if texto and RE_MULTI.search(texto):
            return d, texto
        padre = os.path.dirname(d)
        if padre == d:
            return None, None
        d = padre


class Proyecto:
    """Los archivos del proyecto y, en una carpeta multiproyecto, los del contexto general:
    con ellos se resuelven los wikilinks, igual que en Obsidian."""

    def __init__(self, raiz):
        self.raiz = os.path.abspath(raiz)
        self.claude = instrucciones(self.raiz)
        self.archivos = listar(self.raiz)
        self.notas = [r for r in self.archivos if es_nota(r)]
        self.multi, self.texto_multi = buscar_multi(self.raiz)
        self.general = None
        if self.multi:
            g = os.path.join(self.multi, campo(self.texto_multi, "Contexto general").strip("`/ "))
            if os.path.isdir(g) and os.path.realpath(g) != os.path.realpath(self.raiz) and g != self.multi:
                self.general = g
        self.prefijo = prefijo_de(self.claude)
        nombres = self.archivos + (listar(self.general) if self.general else [])
        self.por_nombre = {clave(r.rsplit("/", 1)[-1]) for r in nombres}
        self.por_stem = {}
        # Prioridad: notas vigentes, notas archivadas, otros .md fuera del inbox
        for r in sorted(self.notas, key=archivada):
            self.por_stem.setdefault(clave(nombre_nota(r)), r)
        for r in self.archivos:
            if r.endswith(".md") and not r.startswith("00_inbox/"):
                self.por_stem.setdefault(clave(nombre_nota(r)), r)
        self.stems = {clave(nombre_nota(r)) for r in nombres if r.endswith(".md")}
        self._textos = {}
        self._notas_set = set(self.notas)

    def texto(self, rel):
        if rel not in self._textos:
            self._textos[rel] = leer_texto(os.path.join(self.raiz, rel)) or ""
        return self._textos[rel]

    @staticmethod
    def stem(objetivo):
        nombre = clave(objetivo.rsplit("/", 1)[-1])
        return nombre[:-3] if nombre.endswith(".md") else nombre

    def existe(self, objetivo):
        """Un wikilink funciona si hay una nota con ese nombre o un archivo con ese nombre y extensión."""
        return clave(objetivo.rsplit("/", 1)[-1]) in self.por_nombre or self.stem(objetivo) in self.stems

    def enlaza_nota(self, objetivo, propia):
        """El wikilink lleva a otra nota (del proyecto o del contexto general), no a un archivo ni a sí misma."""
        return self.stem(objetivo) in self.stems and self.stem(objetivo) != clave(propia)

    def nota(self, objetivo):
        """Nota del proyecto a la que apunta un wikilink, o None."""
        return self.por_stem.get(self.stem(objetivo))

    def reemplazos(self):
        """{decisión: la decisión que la reemplaza}, según el reemplaza_a de cada una."""
        salida = {}
        for r in self.notas:
            for d in destinos(leer_fm(self.texto(r)).get("reemplaza_a") or ""):
                vieja = self.nota(d)
                if vieja and vieja != r and vieja in self._notas_set:
                    salida[vieja] = r
        return salida

    def enlaces(self):
        """(sale, entra): de cada nota, las notas del proyecto que enlaza y las que la enlazan."""
        sale = {r: set() for r in self.notas}
        entra = {r: set() for r in self.notas}
        for r in self.notas:
            for d in destinos(self.texto(r)):
                destino = self.nota(d)
                if destino and destino != r and destino in self._notas_set:
                    sale[r].add(destino)
                    entra[destino].add(r)
        return sale, entra


def ruta_config():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "brainme", "config.json")


def leer_config():
    try:
        with open(ruta_config(), encoding="utf-8") as f:
            return json.load(f)
    except PermissionError:  # la terminal aislada de Antigravity no deja leer ~/.config: firma la cuenta del Mac
        return {"autor": nombre_del_sistema()}
    except (OSError, ValueError):
        return {}


# -------------------------------------------------------------------- crear

def plantilla(nombre, valores):
    texto = leer_texto(os.path.join(PLANTILLAS, nombre))
    for k, v in valores.items():
        texto = texto.replace(k, v)
    return texto


def crear_tablero(destino):
    if not os.path.exists(os.path.join(destino, TABLERO)):
        escribir(os.path.join(destino, TABLERO), plantilla(TABLERO, {"<AAAA-MM-DD>": hoy()}))


def ficha_comun(texto_multi):
    """Campos de '### Ficha de cada proyecto', siempre con estado y prefijo."""
    m = re.search(r"^### Ficha de cada proyecto[ \t]*\n(.*?)(?=^#|\Z)", texto_multi or "", re.M | re.S)
    campos = re.findall(r"^- \*\*(.+?):\*\*", m.group(1), re.M) if m else []
    for fijo in ("Prefijo de notas", "Estado"):
        if fijo not in campos:
            campos.insert(0, fijo)
    return campos


def iterar_proyectos(base):
    """(etiqueta, ruta, ficha) de cada proyecto brainme en proyectos/<proyecto>/ o proyectos/<año>/<proyecto>/."""
    carpeta = os.path.join(base, PROYECTOS)
    if not os.path.isdir(carpeta):
        return
    for entrada in sorted(os.listdir(carpeta)):
        if entrada in OCULTAS:
            continue
        ruta = os.path.join(carpeta, entrada)
        if not os.path.isdir(ruta):
            continue
        ficha = instrucciones(ruta)
        if RE_PROYECTO.search(ficha):
            yield entrada, ruta, ficha
        elif RE_ANIO.match(entrada):
            for h in sorted(os.listdir(ruta)):
                if h in OCULTAS:
                    continue
                sub = os.path.join(ruta, h)
                if not os.path.isdir(sub):
                    continue
                ficha_sub = instrucciones(sub)
                if RE_PROYECTO.search(ficha_sub):
                    yield "%s/%s" % (entrada, h), sub, ficha_sub


def resolver_proyecto(raiz, pedido):
    """Resuelve -p/--proyecto (nombre, año/nombre, prefijo o contexto general) dentro de un multiproyecto."""
    base, texto_multi = buscar_multi(os.path.abspath(raiz))
    if not base:
        print("--proyecto solo se usa dentro de una carpeta multiproyecto.")
        sys.exit(2)
    q = clave(pedido.strip().strip("/"))
    if q.startswith(PROYECTOS + "/"):
        q = q[len(PROYECTOS) + 1:]
    general_rel = campo(texto_multi, "Contexto general").strip("`/ ")
    general_dir = os.path.normpath(os.path.join(base, general_rel)) if general_rel else ""
    if general_dir and q in (clave(general_rel), clave(os.path.basename(general_dir))) and os.path.isdir(general_dir):
        return general_dir
    proyectos = list(iterar_proyectos(base))
    q_pref = q.rstrip("-")
    for filtro in (
        lambda et, r, f: clave(et) == q,
        lambda et, r, f: clave(os.path.basename(r)) == q,
        lambda et, r, f: prefijo_de(f) and clave(prefijo_de(f)).rstrip("-") == q_pref,
    ):
        cands = [(et, r) for et, r, f in proyectos if filtro(et, r, f)]
        if len(cands) == 1:
            return cands[0][1]
        if len(cands) > 1:
            print("Varios proyectos coinciden con «%s»: %s. Indica cuál (por ejemplo, -p %s)." % (
                pedido, ", ".join(et for et, _ in cands), cands[0][0]))
            sys.exit(2)
    if general_dir and q == "general" and os.path.isdir(general_dir):
        return general_dir
    disponibles = ([general_rel] if general_rel and os.path.isdir(general_dir) else []) + [et for et, _, _ in proyectos]
    print("No encuentro el proyecto «%s»%s." % (
        pedido, ". Disponibles: " + ", ".join(disponibles) if disponibles else " (todavía no hay proyectos)"))
    sys.exit(2)


def prefijos_usados(base, excluir=None):
    """{prefijo_en_minusculas: etiqueta} de todos los proyectos de una carpeta multiproyecto."""
    usados, excluir_real = {}, os.path.realpath(excluir) if excluir else None
    for etiqueta, ruta, ficha in iterar_proyectos(base):
        if excluir_real and os.path.realpath(ruta) == excluir_real:
            continue
        pref = prefijo_de(ficha)
        if pref:
            usados[pref.lower()] = etiqueta
    return usados


def cmd_crear(args):
    raiz = os.path.abspath(args.raiz)
    trata = " ".join((args.trata or "").split())
    if args.multiproyecto:
        crear_multi(raiz, trata, args.general)
        return
    base, texto_multi = buscar_multi(raiz)
    destino = os.path.normpath(os.path.join(base or raiz, args.carpeta)) if args.carpeta else raiz
    nombre = os.path.basename(destino)
    ficha, prefijo = [], ""
    if base and not RE_PROYECTO.search(instrucciones(destino)):
        proy_dir = os.path.join(base, PROYECTOS)
        anio = os.path.dirname(destino)
        general = os.path.normpath(os.path.join(base, campo(texto_multi, "Contexto general").strip("`/ ")))
        es_plano = os.path.dirname(destino) == proy_dir and not RE_ANIO.match(nombre)
        es_por_anio = os.path.dirname(anio) == proy_dir and RE_ANIO.match(os.path.basename(anio))
        if es_plano or es_por_anio:
            prefijo = (args.prefijo or "").strip().strip("`")
            if not prefijo:
                print("Un proyecto de una carpeta multiproyecto necesita --prefijo para sus notas (por ejemplo, acme-).")
                sys.exit(2)
            if not RE_PREFIJO.match(prefijo):
                print("El prefijo solo puede tener letras, números, guiones y guion bajo, sin espacios (por ejemplo, acme-).")
                sys.exit(2)
            prefijo += "" if prefijo.endswith("-") else "-"
            usados = prefijos_usados(base, excluir=destino)
            if prefijo.lower() in usados:
                print("El prefijo %s ya lo usa %s: elige otro." % (prefijo, usados[prefijo.lower()]))
                sys.exit(2)
            ficha = ficha_comun(texto_multi)
        elif destino != general:
            print("En esta carpeta multiproyecto, cada proyecto va en %s/<proyecto> o %s/<año>/<proyecto> "
                  "(por ejemplo, %s/acme) y el contexto general es %s/." % (
                      PROYECTOS, PROYECTOS, PROYECTOS, os.path.basename(general)))
            sys.exit(2)
    os.makedirs(os.path.join(destino, INBOX), exist_ok=True)
    if pasar_a_agents(destino, RE_PROYECTO):
        crear_tablero(destino)
        print("%s ya tenía brainme: pasé su sección de CLAUDE.md a AGENTS.md, para que la lean "
              "Codex y Antigravity; CLAUDE.md la importa." % nombre)
        return
    ruta = os.path.join(destino, AGENTS)
    actual = leer_texto(ruta)
    if actual and RE_PROYECTO.search(actual):
        crear_tablero(destino)
        puente_claude(destino)
        print("%s ya tenía AGENTS.md con brainme: lo dejé como estaba." % nombre)
        return
    texto = plantilla(AGENTS, {"<Nombre del proyecto>": nombre, "<nombre de la carpeta>": nombre,
                               "<AAAA-MM-DD>": hoy(), "<versión>": VERSION})
    if trata:
        texto = re.sub(r"<una o dos frases[^>]*>", lambda m: trata, texto)
    if base:  # fuera de un repositorio git, Codex y Antigravity no leen las instrucciones de la carpeta de arriba
        texto = texto.rstrip("\n") + ("\n\nEs parte de la carpeta multiproyecto `%s`: sus reglas comunes están en "
                                      "`%s`. Si no las tienes cargadas, léelas al empezar.\n"
                                      % (os.path.basename(base), os.path.join(os.path.relpath(base, destino), AGENTS)))
    if ficha:
        valores = {"Estado": "activo", "Prefijo de notas": "`%s`" % prefijo}
        texto = texto.rstrip("\n") + "\n\n## Proyecto\n\n" + "\n".join(
            "- **%s:** %s" % (c, valores.get(c, "<por completar>")) for c in ficha) + "\n"
    if actual:
        texto = actual.rstrip("\n") + "\n\n" + texto[texto.index("## brainme"):]
    escribir(ruta, texto)
    crear_tablero(destino)
    puente_claude(destino)
    print("Creé %s: 00_inbox/, tablero.md, AGENTS.md y CLAUDE.md%s. Las demás carpetas nacen con su primer archivo." % (
        os.path.relpath(destino, base) if base else nombre, ", con su ficha y el prefijo " + prefijo if ficha else ""))
    if not trata:
        print("Falta «De qué trata» en AGENTS.md: llénalo cuando el usuario lo cuente.")


def puente_claude(destino, tablero=True):
    """CLAUDE.md, para Claude Code: importa AGENTS.md y, en un proyecto, el tablero. Si ya existe, conserva
    lo que tiene y le agrega las líneas que falten."""
    ruta = os.path.join(destino, CLAUDE)
    actual = leer_texto(ruta) or ""
    faltan = [l for l in ["@" + AGENTS] + (["@" + TABLERO] if tablero else [])
              if not re.search(r"^%s[ \t]*$" % re.escape(l), actual, re.M)]
    if faltan:
        escribir(ruta, (actual.rstrip("\n") + "\n\n" if actual.strip() else "") + "\n".join(faltan) + "\n")


def pasar_a_agents(destino, patron):
    """Un proyecto de brainme 4 tiene su sección en CLAUDE.md: pasa a AGENTS.md (al final de lo que ya
    tenga) y CLAUDE.md queda con lo del usuario y la línea que la importa. True si la pasó."""
    viejo = leer_texto(os.path.join(destino, CLAUDE)) or ""
    m = patron.search(viejo)
    if not m or patron.search(leer_texto(os.path.join(destino, AGENTS)) or ""):
        return False
    seccion = re.sub(r"^Lo vigente del proyecto está en su tablero: @tablero\.md[ \t]*$",
                     LINEA_TABLERO,
                     viejo[m.start():], flags=re.M)
    actual = leer_texto(os.path.join(destino, AGENTS)) or ""
    escribir(os.path.join(destino, AGENTS), (actual.rstrip("\n") + "\n\n" if actual.strip() else "") + seccion)
    escribir(os.path.join(destino, CLAUDE), viejo[:m.start()].rstrip("\n") + "\n" if viejo[:m.start()].strip() else "")
    puente_claude(destino, tablero=patron is RE_PROYECTO)
    return True


def crear_multi(raiz, trata, general):
    general = (general or "general").strip("/ ")
    if pasar_a_agents(raiz, RE_MULTI):
        print("Esta carpeta ya era multiproyecto: pasé su sección de CLAUDE.md a AGENTS.md.")
        return
    ruta = os.path.join(raiz, AGENTS)
    actual = leer_texto(ruta)
    if actual and RE_MULTI.search(actual):
        puente_claude(raiz, tablero=False)
        print("Esta carpeta ya es multiproyecto: la dejé como estaba.")
        return
    if RE_PROYECTO.search(instrucciones(raiz)):
        print("Esta carpeta es un proyecto brainme. Una carpeta multiproyecto los agrupa desde la carpeta de arriba.")
        sys.exit(2)
    nombre = os.path.basename(raiz)
    texto = plantilla("AGENTS-multiproyecto.md", {"<Nombre de la carpeta multiproyecto>": nombre, "<nombre>": nombre,
                                                  "<general>": general, "<AAAA-MM-DD>": hoy(), "<versión>": VERSION})
    if trata:
        texto = texto.replace("<una o dos frases>", trata)
    if actual:
        texto = actual.rstrip("\n") + "\n\n" + texto[texto.index("## brainme"):]
    escribir(ruta, texto)
    puente_claude(raiz, tablero=False)
    os.makedirs(os.path.join(raiz, PROYECTOS), exist_ok=True)
    print("Creé la carpeta multiproyecto: AGENTS.md, CLAUDE.md y %s/." % PROYECTOS)
    args = argparse.Namespace(raiz=raiz, carpeta=general, trata="Lo que sirve a todos los proyectos", prefijo=None,
                              multiproyecto=False, general=None)
    cmd_crear(args)


# ------------------------------------------------------------------ adaptar

RE_IMPORT_CLAUDE = re.compile(r"^@([^\s`\"']+\.[A-Za-z0-9_-]+)[ \t]*$")
RE_VERSION_LINEA = re.compile(r"(\*\*Versión:\*\*[ \t]*)(\d+\.\d+\.\d+)")
# Antigravity incluye el tablero con @[...](...); Claude Code, desde CLAUDE.md; Codex lo lee por la frase.
FRASE_TABLERO = "Lo vigente del proyecto está en `tablero.md`: si no lo tienes cargado, léelo al empezar."
INCLUYE_TABLERO = "@[tablero](tablero.md)"
LINEA_TABLERO = FRASE_TABLERO + "\n\n" + INCLUYE_TABLERO


def _separar_claude(texto):
    """Separa un CLAUDE.md en (texto_sin_imports, imports_extra). Ignora líneas @archivo dentro de código."""
    cuerpo, extras, en_fence, marca = [], [], False, None
    for linea in (texto or "").split("\n"):
        mf = re.match(r"^\s*(```|~~~)", linea)
        if mf:
            if not en_fence:
                en_fence, marca = True, mf.group(1)
            elif mf.group(1) == marca:
                en_fence, marca = False, None
            cuerpo.append(linea)
            continue
        if not en_fence:
            mi = RE_IMPORT_CLAUDE.match(linea)
            if mi:
                objetivo = mi.group(1)
                if objetivo not in (AGENTS, TABLERO) and objetivo not in extras:
                    extras.append(objetivo)
                continue
        cuerpo.append(linea)
    limpio = re.sub(r"\n{3,}", "\n\n", "\n".join(cuerpo)).strip()
    return limpio, extras


def _normalizar_agents(texto, multi=False, base_multi=None, destino=None, extras=()):
    """Adapta las referencias de Claude Code a AGENTS.md (tablero, versión, espacio, puntero a la raíz)."""
    nuevo = re.sub(r"^Lo vigente del proyecto está en su tablero: @tablero\.md[ \t]*$",
                   LINEA_TABLERO, texto, flags=re.M)
    if INCLUYE_TABLERO not in nuevo:
        nuevo = nuevo.replace(FRASE_TABLERO, LINEA_TABLERO, 1)
    nuevo = RE_VERSION_LINEA.sub(r"\g<1>" + VERSION, nuevo)
    if multi:
        nuevo = re.sub(r"^## brainme · espacio[ \t]*$", "## brainme · multiproyecto", nuevo, flags=re.M)
        nuevo = nuevo.replace("**Espacio:**", "**Multiproyecto:**")
        nuevo = nuevo.replace("Espacio gestionado con el skill **brainme**",
                              "Carpeta multiproyecto gestionada con el skill **brainme**")
        nuevo = nuevo.replace("luego el `CLAUDE.md` del proyecto", "luego el `AGENTS.md` del proyecto")
    else:
        if RE_PROYECTO.search(nuevo) and "tablero.md" not in nuevo:
            m_proy = re.search(r"^## Proyecto[ \t]*$", nuevo, re.M)
            if m_proy:
                nuevo = nuevo[:m_proy.start()].rstrip("\n") + "\n\n" + LINEA_TABLERO + "\n\n" + nuevo[m_proy.start():]
            else:
                nuevo = nuevo.rstrip("\n") + "\n\n" + LINEA_TABLERO
        if base_multi and destino:
            rel_agents = os.path.join(os.path.relpath(base_multi, destino), AGENTS).replace(os.sep, "/")
            if rel_agents not in nuevo:
                puntero = ("Es parte de la carpeta multiproyecto `%s`: sus reglas comunes están en `%s`. "
                           "Si no las tienes cargadas, léelas al empezar." % (os.path.basename(base_multi), rel_agents))
                m_proy = re.search(r"^## Proyecto[ \t]*$", nuevo, re.M)
                if m_proy:
                    nuevo = nuevo[:m_proy.start()].rstrip("\n") + "\n\n" + puntero + "\n\n" + nuevo[m_proy.start():]
                else:
                    nuevo = nuevo.rstrip("\n") + "\n\n" + puntero
    for imp in extras:
        if imp not in nuevo:
            nuevo = nuevo.rstrip("\n") + "\n\nLee también `%s` si no lo tienes cargado." % imp
    return nuevo.rstrip("\n") + "\n"


def _restos_antiguos(carpeta):
    """Detecta restos de versiones anteriores (solo informa, nunca borra)."""
    avisos = []
    if os.path.isdir(os.path.join(carpeta, "00_inbox", "archive")):
        avisos.append("00_inbox/archive/ (originales en ubicación antigua; pueden quedarse o pasar a .brainme/inbox-procesado/)")
    for viejo in ("05_deliverables", "06_exports"):
        if os.path.isdir(os.path.join(carpeta, viejo)):
            avisos.append("%s/ (estructura de brainify 1.x; puedes integrarla con brainme ordenar)" % viejo)
    for g in ("graphify-out", ".graphifyignore", os.path.join(".claude", "skills", "brainify")):
        if os.path.exists(os.path.join(carpeta, g)):
            avisos.append("%s (resto antiguo que ya no se usa)" % g)
    return avisos


def _adaptar_carpeta(destino, multi=False, base_multi=None, revisar_solo=False, trata=""):
    """Adapta una carpeta (proyecto o raíz multiproyecto) a brainme 5 sin perder reglas ni archivos."""
    cambios, avisos = [], _restos_antiguos(destino)
    ruta_agents = os.path.join(destino, AGENTS)
    ruta_claude = os.path.join(destino, CLAUDE)
    agents_orig = leer_texto(ruta_agents) or ""
    claude_orig = leer_texto(ruta_claude) or ""
    claude_cuerpo, extras = _separar_claude(claude_orig)
    patron = RE_MULTI if multi else RE_PROYECTO

    nuevo_agents = agents_orig
    if claude_cuerpo:
        m_c, m_a = patron.search(claude_cuerpo), patron.search(nuevo_agents)
        if not nuevo_agents.strip():
            nuevo_agents = claude_cuerpo
            cambios.append("mover instrucciones de CLAUDE.md a AGENTS.md")
        elif m_c and not m_a:
            nuevo_agents = nuevo_agents.rstrip("\n") + "\n\n" + claude_cuerpo
            cambios.append("incorporar CLAUDE.md en AGENTS.md")
        elif m_c and m_a:
            antes = claude_cuerpo[:m_c.start()].strip()
            if antes and antes not in nuevo_agents:
                nuevo_agents = antes + "\n\n" + nuevo_agents
                cambios.append("traer reglas previas de CLAUDE.md a AGENTS.md")
        elif claude_cuerpo not in nuevo_agents:
            if m_a and m_a.start() == 0:
                nuevo_agents = claude_cuerpo + "\n\n" + nuevo_agents
            else:
                nuevo_agents = nuevo_agents.rstrip("\n") + "\n\n" + claude_cuerpo
            cambios.append("traer reglas de CLAUDE.md a AGENTS.md")

    if not patron.search(nuevo_agents):
        nombre = os.path.basename(destino)
        if multi:
            pl = plantilla("AGENTS-multiproyecto.md", {"<Nombre de la carpeta multiproyecto>": nombre, "<nombre>": nombre,
                                                       "<general>": "general", "<AAAA-MM-DD>": hoy(), "<versión>": VERSION})
        else:
            pl = plantilla(AGENTS, {"<Nombre del proyecto>": nombre, "<nombre de la carpeta>": nombre,
                                    "<AAAA-MM-DD>": hoy(), "<versión>": VERSION})
            if trata:
                pl = re.sub(r"<una o dos frases[^>]*>", lambda m: trata, pl)
        nuevo_agents = (nuevo_agents.rstrip("\n") + "\n\n" + pl[pl.index("## brainme"):]) if nuevo_agents.strip() else pl
        cambios.append("agregar sección ## brainme a AGENTS.md")

    nuevo_agents = _normalizar_agents(nuevo_agents, multi=multi, base_multi=base_multi, destino=destino, extras=extras)
    if nuevo_agents != agents_orig and not cambios:
        cambios.append("actualizar AGENTS.md (versión, tablero o puntero a la raíz)")

    lineas_puente = ["@" + AGENTS] + ([] if multi else ["@" + TABLERO]) + ["@" + x for x in extras]
    nuevo_claude = "\n".join(lineas_puente) + "\n"
    if nuevo_claude != claude_orig and not any("CLAUDE.md" in c for c in cambios):
        cambios.append("dejar CLAUDE.md importando AGENTS.md" + (" y tablero.md" if not multi else ""))

    if multi:
        faltan_dirs = [PROYECTOS] if not os.path.isdir(os.path.join(destino, PROYECTOS)) else []
        falta_tablero = False
    else:
        faltan_dirs = [INBOX] if not os.path.isdir(os.path.join(destino, INBOX)) else []
        falta_tablero = not os.path.exists(os.path.join(destino, TABLERO))
    if faltan_dirs:
        cambios.append("crear carpetas faltantes (%s)" % ", ".join(faltan_dirs))
    if falta_tablero:
        cambios.append("crear tablero.md")

    if not revisar_solo:
        for d in faltan_dirs:
            os.makedirs(os.path.join(destino, d), exist_ok=True)
        if nuevo_agents != agents_orig:
            escribir(ruta_agents, nuevo_agents)
        if nuevo_claude != claude_orig:
            escribir(ruta_claude, nuevo_claude)
        if falta_tablero:
            crear_tablero(destino)
    return cambios, avisos


def cmd_adaptar(args):
    """Adapta un proyecto (o una carpeta multiproyecto completa) de Claude Code / versiones anteriores a brainme 5."""
    raiz = os.path.abspath(args.raiz)
    trata = " ".join((args.trata or "").split())
    texto = instrucciones(raiz)
    es_multi = bool(RE_MULTI.search(texto))
    tiene_algo = (es_multi or bool(RE_PROYECTO.search(texto))
                  or os.path.isfile(os.path.join(raiz, CLAUDE))
                  or any(os.path.isdir(os.path.join(raiz, d))
                         for d in ("00_inbox", "01_knowledge", "02_decisions", "05_deliverables")))
    if not tiene_algo:
        print("Esta carpeta no tiene CLAUDE.md ni brainme todavía: usa brainme crear (o sigue references/configurar.md).")
        sys.exit(2)

    if es_multi:
        resultados = []
        cambios, avisos = _adaptar_carpeta(raiz, multi=True, revisar_solo=args.revisar)
        resultados.append(("Raíz (%s)" % os.path.basename(raiz), cambios, avisos))
        general_rel = campo(texto, "Contexto general").strip("`/ ")
        if general_rel:
            g = os.path.normpath(os.path.join(raiz, general_rel))
            if os.path.isdir(g):
                c_g, a_g = _adaptar_carpeta(g, multi=False, base_multi=raiz, revisar_solo=args.revisar)
                resultados.append((general_rel + "/", c_g, a_g))
        for etiqueta, ruta, _ in iterar_proyectos(raiz):
            c_p, a_p = _adaptar_carpeta(ruta, multi=False, base_multi=raiz, revisar_solo=args.revisar)
            resultados.append((os.path.join(PROYECTOS, etiqueta).replace(os.sep, "/") + "/", c_p, a_p))
        con_cambios = [r for r in resultados if r[1]]
        if not con_cambios:
            print("Todo ya está adaptado a brainme %s: no hace falta cambiar nada." % VERSION)
        else:
            print("Vista previa (sin cambios escritos):" if args.revisar else
                  "Adapté la carpeta multiproyecto a brainme %s (%s):" % (
                      VERSION, cuantos(len(con_cambios), "carpeta", "carpetas")))
            for nombre_r, cs, _ in con_cambios:
                print("  %s: %s" % (nombre_r, "; ".join(cs)))
        todos_avisos = [(n, a) for n, _, avs in resultados for a in avs]
        if todos_avisos:
            print("Restos de versiones anteriores (sin tocar):")
            for n, a in todos_avisos:
                print("  %s -> %s" % (n, a))
        return

    base, _ = buscar_multi(raiz)
    cambios, avisos = _adaptar_carpeta(raiz, multi=False, base_multi=base, revisar_solo=args.revisar, trata=trata)
    if not cambios:
        print("%s ya está adaptado a brainme %s: no hace falta cambiar nada." % (os.path.basename(raiz), VERSION))
    else:
        print("Vista previa en %s (sin cambios escritos):" % os.path.basename(raiz) if args.revisar else
              "Adapté %s a brainme %s:" % (os.path.basename(raiz), VERSION))
        for c in cambios:
            print("  - " + c)
        if not args.revisar:
            print("Claude Code, Codex y Antigravity leen ahora las mismas instrucciones desde AGENTS.md.")
    if avisos:
        print("Restos de versiones anteriores (sin tocar):")
        for a in avisos:
            print("  - " + a)
    if base and not RE_MULTI.search(leer_texto(os.path.join(base, AGENTS)) or ""):
        print("Nota: la raíz multiproyecto (%s) todavía usa solo CLAUDE.md; corre «brainme adaptar» en esa raíz "
              "para adaptar la raíz y todos los proyectos." % os.path.basename(base))


# -------------------------------------------------------------------- autor

def cmd_autor(args):
    """El autor vive en este computador, no en la carpeta compartida: cada persona firma con su nombre."""
    cfg = leer_config()
    if args.nombre:
        cfg["autor"] = " ".join(args.nombre.split())
        try:
            escribir(ruta_config(), json.dumps(cfg, ensure_ascii=False, indent=1))
        except OSError:
            print("No pude guardar el autor: este agente corre los comandos en una terminal aislada. Repite el comando "
                  "pidiendo permiso para salir de ella; basta una vez por computador.")
            sys.exit(2)
        print("Autor guardado en este computador: %s" % cfg["autor"])
    elif cfg.get("autor"):
        print("Autor: %s" % cfg["autor"])
    else:
        sugerido = nombre_del_sistema()
        print('Autor: no definido. ' + (
            'La cuenta de este computador es de "%s": corre brainme autor "%s" y dile al usuario que firmas así.'
            % (sugerido, sugerido) if sugerido else
            'Pregúntale su nombre al usuario y corre: brainme autor "Nombre"'))


def nombre_del_sistema():
    """El nombre completo de quien usa la cuenta, para no tener que preguntarlo."""
    try:
        import pwd
        return pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0].strip()
    except (ImportError, KeyError, AttributeError):
        return ""


# ------------------------------------------------------------------- estado

def preguntas_abiertas(p):
    abiertas = []
    orden = {"alta": 0, "media": 1, "baja": 2}
    for r in p.notas:
        if r.startswith("03_open_questions/") and not archivada(r):
            fm = leer_fm(p.texto(r))
            if not (fm.get("estado") or "abierta").lower().startswith("resuelta"):
                prio = valor(fm, "prioridad")
                abiertas.append((orden.get(prio.lower(), 3), prio, r, valor(fm, "quien_puede_responder")))
    return [(prio, r, quien) for _, prio, r, quien in sorted(abiertas)]


def ultima_entrada(raiz):
    entradas = entradas_bitacora(leer_texto(os.path.join(raiz, BITACORA)))
    return entradas[-1] if entradas else None


def puntos_de(raiz, seccion):
    """Los puntos de una sección del tablero, sin su viñeta."""
    tablero = leer_texto(os.path.join(raiz, TABLERO)) or ""
    m = re.search(r"^## %s[ \t]*\n(.*?)(?=^## |\Z)" % re.escape(seccion), tablero, re.M | re.S)
    puntos = [re.sub(r"^[-*]\s+(\[[ xX]\]\s+)?", "", l).strip()
              for l in (m.group(1).split("\n") if m else []) if not re.match(r"^\s+[-*]\s", l)]
    return [x for x in puntos if x and not RE_PLACEHOLDER.search(x)]


def proximo_paso(raiz):
    return next(iter(puntos_de(raiz, "Próximos pasos")), "")


def cmd_estado(args):
    raiz = os.path.abspath(args.raiz)
    texto = instrucciones(raiz)
    if RE_MULTI.search(texto):
        panorama(raiz, texto)
        return
    if not RE_PROYECTO.search(texto):
        print("Esta carpeta no tiene brainme todavía: sigue references/configurar.md.")
        return
    p = Proyecto(raiz)
    linea = "Proyecto: %s" % os.path.basename(raiz)
    if p.multi:
        rel_multi = os.path.relpath(p.raiz, p.multi).replace(os.sep, "/")
        linea += " · carpeta multiproyecto %s%s · ruta %s" % (
            os.path.basename(p.multi),
            " · prefijo " + p.prefijo if p.prefijo else " · su contexto general" if not p.general else "",
            rel_multi)
    print(linea)
    inbox = [r for r in p.archivos if r.startswith("00_inbox/")]
    print("Inbox sin procesar: %d%s" % (len(inbox), " -> " + ", ".join(r[9:] for r in inbox[:8]) +
                                        (" ..." if len(inbox) > 8 else "") if inbox else ""))
    dudas = puntos_de(raiz, "Dudas abiertas")
    if dudas:
        print("Dudas abiertas en el tablero: %d" % len(dudas))
        for d in dudas[:10]:
            print("  - " + d[:200])
    abiertas = preguntas_abiertas(p)
    total, sueltas = len(abiertas), {r for r in fuera_del_tablero(p)[0]}
    if re.search(r"^## Lo vigente[ \t]*$", leer_texto(os.path.join(raiz, TABLERO)) or "", re.M):
        abiertas = [x for x in abiertas if x[1] in sueltas]  # las que el tablero enlaza ya se vieron arriba
    print("Preguntas abiertas: %d%s" % (total, "" if len(abiertas) == total else ", %d sin lugar en el tablero" % len(abiertas)))
    for prio, r, quien in abiertas[:10]:
        print("  %s%s%s" % ("[%s] " % prio if prio else "", wiki(r), " · puede responder: " + quien if quien else ""))
    if len(abiertas) > 10:
        print("  ... y %d más" % (len(abiertas) - 10))
    reemplazos = p.reemplazos()
    decisiones = []
    for r in p.notas:
        if not r.startswith("02_decisions/") or archivada(r):
            continue
        fm = leer_fm(p.texto(r))
        if r in reemplazos or valor(fm, "estado").lower() == "revertida":
            continue
        mtime = os.path.getmtime(os.path.join(raiz, r))
        f_fm = valor(fm, "fecha")
        fecha = f_fm if RE_FECHA.match(f_fm) else datetime.date.fromtimestamp(mtime).isoformat()
        decisiones.append((fecha, mtime, r))
    decisiones = sorted(decisiones, key=lambda x: (x[0], x[1]), reverse=True)[:5]
    if decisiones:
        print("Últimas decisiones: " + ", ".join("%s (%s)" % (wiki(r), fecha) for fecha, _, r in decisiones))
    tablero = leer_texto(os.path.join(raiz, TABLERO))
    if tablero is None:
        print("Tablero: no hay (brainme crear lo crea)")
    else:
        print("Tablero: actualizado %s%s" % (leer_fm(tablero).get("actualizado") or "sin fecha",
                                             " · por llenar: quedan campos <...>" if RE_PLACEHOLDER.search(cuerpo_de(tablero)) else ""))
        if p.notas and not re.search(r"^## Lo vigente[ \t]*$", tablero, re.M):
            print("Lo vigente sigue repartido en notas: ofrece reunirlo en el tablero (references/compactar.md).")
    ultima = ultima_entrada(raiz)
    print("Última sesión: %s" % ("%s %s · %s" % (ultima["fecha"], ultima["hora"], ultima["linea"][:200]) if ultima
                                 else "sin bitácora todavía"))
    malas = revisar(p, p.notas)
    resumen = ["%s %s" % (len(v), k) for k, v in malas.items() if v and k in ("sin resumen", "con enlaces rotos", "sueltas")]
    pendientes = len(por_revisar(p)[0])
    print("Notas: %d%s%s" % (len(p.notas), " · " + ", ".join(resumen) + " (brainme comprueba --todo)" if resumen else "",
                             " · %s sin revisar contra su original (brainme jardin)" % pendientes if pendientes else ""))


def panorama(raiz, texto):
    general = campo(texto, "Contexto general").strip("`/ ")
    print("Carpeta multiproyecto: %s · contexto general: %s/" % (campo(texto, "Multiproyecto") or os.path.basename(raiz),
                                                                 general))
    g = os.path.join(raiz, general)
    if general and RE_PROYECTO.search(instrucciones(g)):
        print("Contexto general: " + resumen_proyecto(g))
    else:
        print("Contexto general: sin crear (brainme crear %s)" % general)
    abiertos, cerrados = [], []
    for etiqueta, ruta, ficha in iterar_proyectos(raiz):
        estado = campo(ficha, "Estado") or "sin estado"
        pref = prefijo_de(ficha)
        if estado.startswith("cerrado"):
            cerrados.append("%s%s" % (etiqueta, " (%s)" % pref if pref else ""))
            continue
        ultima = ultima_entrada(ruta)
        abiertos.append(((ultima or {}).get("fecha", ""), "- %s · %s%s%s\n  %s" % (
            etiqueta, campo(ficha, "De qué trata")[:140], " · prefijo " + pref if pref else "",
            "" if estado == "activo" else " [%s]" % estado, resumen_proyecto(ruta))))
    print("Proyectos abiertos (%d), el más reciente primero:" % len(abiertos) if abiertos else
          "Proyectos abiertos: ninguno (di «nuevo proyecto: <nombre>»).")
    for _, fila in sorted(abiertos, reverse=True):
        print(fila)
    if cerrados:
        print("Cerrados (%d): %s" % (len(cerrados), ", ".join(cerrados)))


def resumen_proyecto(ruta):
    archivos = listar(ruta)
    notas = [r for r in archivos if es_nota(r)]
    preguntas = [r for r in notas if r.startswith("03_open_questions/") and not archivada(r)]
    inbox = [r for r in archivos if r.startswith("00_inbox/")]
    ultima, paso = ultima_entrada(ruta), proximo_paso(ruta)
    return "%s · %s%s · última sesión: %s%s" % (
        cuantos(len(notas), "nota", "notas"), cuantos(len(preguntas), "pregunta", "preguntas"),
        " · inbox %d" % len(inbox) if inbox else "",
        "%s, %s" % (ultima["fecha"], ultima["linea"][:120]) if ultima else "ninguna",
        " · sigue: " + paso[:120] if paso else "")


# ---------------------------------------------------------------- comprueba

def palabras_nombre(rel, prefijo):
    n = nombre_nota(rel).lower()
    if prefijo and n.startswith(prefijo.lower()):
        n = n[len(prefijo):]
    return {w for w in re.split(r"[-_ ]+", plano(n)) if len(w) > 2 and w not in VACIAS | {"decision", "pregunta", "nota"}}


def lineas_de_plantilla():
    """Las líneas de templates/note.md que una nota terminada ya no tiene: los comentarios y
    las que llevan un <...> por llenar (incluidos bloques de varias líneas)."""
    salida, en_fm, en_bloque = set(), False, False
    for i, linea in enumerate((leer_texto(os.path.join(PLANTILLAS, "note.md")) or "").split("\n")):
        s = linea.strip()
        if s == "---":
            en_fm = i == 0
            continue
        if en_bloque:
            if s:
                salida.add(s)
            if ">" in s:
                en_bloque = False
            continue
        if RE_PLACEHOLDER.search(linea) or linea.lstrip().startswith("<!--") or (en_fm and linea.startswith("#")):
            salida.add(s)
        elif not en_fm and s.startswith("<") and ">" not in s:
            salida.add(s)
            en_bloque = True
    return salida


def con_plantilla(texto, fm, plantilla):
    """La nota conserva texto de la plantilla: una línea suya, o un campo con <...> por llenar."""
    if any(v and RE_PLACEHOLDER.search(v) for v in fm.values()):
        return True
    return any(linea.strip() in plantilla for linea in sin_codigo(texto).split("\n") if linea.strip())


def revisar(p, notas, hoy=False):
    """{problema: [notas]} según las reglas de una nota: resumen, al menos un enlace a otra nota,
    ningún enlace roto y, en un proyecto de una carpeta multiproyecto, su prefijo. Una decisión
    tomada dice quién la tomó y una pregunta abierta, su prioridad. Lo escrito hoy (hoy=True)
    dice además quién lo escribió: de lo escrito antes a mano no siempre se sabe."""
    malas = {"sin resumen": [], "sueltas": [], "con enlaces rotos": [], "sin el prefijo": [], "sin autor": [],
             "sin decidido_por": [], "sin prioridad": [], "reemplazo sin cerrar": [], "con plantilla": []}
    rotos, reemplazos, plantilla = {}, p.reemplazos(), lineas_de_plantilla()
    for r in notas:
        texto = p.texto(r)
        fm = leer_fm(texto)
        entregable = r.startswith("05_exports/")  # lo lee otra persona: no lleva ficha interna
        if not resumen_de(fm) and not entregable:
            malas["sin resumen"].append(r)
        ds = destinos(texto)
        faltan = sorted({d for d in ds if not p.existe(d)})
        if faltan:
            malas["con enlaces rotos"].append(r)
            rotos[r] = faltan
        if not any(p.enlaza_nota(d, nombre_nota(r)) for d in ds):
            malas["sueltas"].append(r)
        if archivada(r):
            continue
        if con_plantilla(texto, fm, plantilla):
            malas["con plantilla"].append(r)
        if p.prefijo and not nombre_nota(r).lower().startswith(p.prefijo.lower()):
            malas["sin el prefijo"].append(r)
        if hoy and not entregable and not valor(fm, "autor"):
            malas["sin autor"].append(r)
        estado = valor(fm, "estado").lower()
        if r.startswith("02_decisions/"):
            if estado in ("tomada", "revertida") and not valor(fm, "decidido_por"):
                malas["sin decidido_por"].append(r)
            if r in reemplazos and estado != "revertida":
                malas["reemplazo sin cerrar"].append(r)
        if r.startswith("03_open_questions/") and not estado.startswith("resuelta") and not valor(fm, "prioridad"):
            malas["sin prioridad"].append(r)
    malas["rotos"], malas["reemplazos"] = rotos, reemplazos
    return malas


def de_hoy(p):
    inicio = datetime.datetime.combine(datetime.date.today(), datetime.time()).timestamp()
    return [r for r in p.notas if os.path.getmtime(os.path.join(p.raiz, r)) >= inicio]


def problemas_de(p, notas, tope=20, hoy=False):
    malas = revisar(p, notas, hoy)
    lineas = []
    textos = {"sin resumen": "Sin resumen", "sueltas": "Sin enlace a otra nota",
              "con enlaces rotos": "Con enlaces rotos", "sin el prefijo": "Sin el prefijo %s" % p.prefijo,
              "con plantilla": "Con texto de la plantilla sin llenar ni borrar",
              "sin autor": "Sin autor (brainme autor)", "sin decidido_por": "Decisiones sin decidido_por",
              "sin prioridad": "Preguntas abiertas sin prioridad",
              "reemplazo sin cerrar": "Decisiones reemplazadas que no dicen estado: revertida"}
    for k, titulo in textos.items():
        if malas[k]:
            if k == "con enlaces rotos":
                detalle = "; ".join("%s -> %s" % (wiki(r), ", ".join("[[%s]]" % d for d in malas["rotos"][r]))
                                    for r in malas[k][:tope])
            elif k == "reemplazo sin cerrar":
                detalle = "; ".join("%s (la reemplaza %s)" % (wiki(r), wiki(malas["reemplazos"][r])) for r in malas[k][:tope])
            else:
                detalle = lista(malas[k], tope)
            lineas.append("%s (%d): %s%s" % (titulo, len(malas[k]), detalle,
                                              " y %d más" % (len(malas[k]) - tope)
                                              if len(malas[k]) > tope and k in ("con enlaces rotos", "reemplazo sin cerrar") else ""))
    tablero = leer_texto(os.path.join(p.raiz, TABLERO)) or ""
    rotos_tablero = sorted({d for d in destinos(tablero) if not p.existe(d)})
    if rotos_tablero:
        lineas.append("En el tablero, enlaces rotos: " + ", ".join("[[%s]]" % d for d in rotos_tablero))
    largo = sum(1 for l in cuerpo_de(tablero).split("\n") if l.strip())
    palabras = len(cuerpo_de(tablero).split())
    if largo > MAX_TABLERO or palabras > MAX_PALABRAS_TABLERO:
        lineas.append("El tablero tiene %d líneas y %d palabras (máximo %d y %d): pasa el detalle de su tema más "
                      "largo a una nota y deja la conclusión con el enlace."
                      % (largo, palabras, MAX_TABLERO, MAX_PALABRAS_TABLERO))
    reglas = leer_texto(os.path.join(p.raiz, AGENTS)) or ""
    pesa = len((reglas + (tablero if INCLUYE_TABLERO in reglas else "")).encode("utf-8"))
    if pesa > MAX_REGLAS:
        lineas.append("AGENTS.md y el tablero suman %d bytes y Antigravity corta en %d: acorta el más largo." % (pesa, MAX_REGLAS))
    return lineas


def con_historia_larga(p):
    """Notas donde ## Actualizaciones pesa más que lo que la nota dice hoy: (palabras de historia, total, nota)."""
    salida = []
    for r in p.notas:
        m = re.search(r"^## Actualizaciones[ \t]*\n(.*?)(?=^## |\Z)", p.texto(r), re.M | re.S)
        historia, total = len(m.group(1).split()) if m else 0, len(cuerpo_de(p.texto(r)).split())
        if historia > 300 and historia * 2 > total and not archivada(r):
            salida.append((historia, total, r))
    return sorted(salida, reverse=True)


def fuera_del_tablero(p):
    """Lo que un tablero con ## Lo vigente deja sin lugar: (decisiones y preguntas vigentes que no enlaza,
    puntos de Lo vigente sin fecha ni nota)."""
    tablero = leer_texto(os.path.join(p.raiz, TABLERO)) or ""
    if not re.search(r"^## Lo vigente[ \t]*$", tablero, re.M):
        return [], []
    enlazadas = {clave(x.strip().rsplit("/", 1)[-1]) for x in re.findall(r"\[\[([^\]|#]+)", tablero)}
    notas = [r for r in p.notas if r[:2] in ("02", "03") and not archivada(r) and r not in p.reemplazos()
             and valor(leer_fm(p.texto(r)), "estado").lower() not in ("revertida", "resuelta")
             and clave(r.rsplit("/", 1)[-1][:-3]) not in enlazadas]
    puntos = [x for x in puntos_de(p.raiz, "Lo vigente")
              if not x.startswith("#") and not re.search(r"\d{4}-\d{2}-\d{2}|\[\[", x)]
    return notas, puntos


def duplicados(p, notas):
    """Pares de notas de 01 a 03 cuyos nombres comparten casi todas las palabras (las versiones
    de un entregable no son duplicados)."""
    pares = []
    palabras = [(r, palabras_nombre(r, p.prefijo)) for r in notas if not archivada(r) and r[:2] in ("01", "02", "03")]
    for i, (a, pa) in enumerate(palabras):
        for b, pb in palabras[i + 1:]:
            if len(pa) >= 2 and len(pb) >= 2 and len(pa & pb) / len(pa | pb) >= 0.75:
                pares.append((a, b))
    return pares


RE_SUFIJO_VERSION = re.compile(r"[ _-]+v\d+$", re.I)
VERSIONES = os.path.join(".brainme", "versiones")


def copias_a_la_vista(p):
    """Versiones anteriores que se ven en el proyecto: lo que hay en carpetas versiones/ y, en
    05_exports, las piezas con el mismo nombre salvo el -v1, -v2 (todas menos la de número mayor)."""
    archivos = listar(p.raiz)
    viejas = [r for r in archivos if {"versiones", "_versiones"} & set(r.split("/")[:-1])]
    piezas = {}
    for r in archivos:
        base, ext = os.path.splitext(r)
        if r.startswith("05_exports/") and r not in viejas and not archivada(r):
            piezas.setdefault((clave(RE_SUFIJO_VERSION.sub("", base)), ext.lower()), []).append(r)
    for grupo in piezas.values():
        grupo.sort(key=lambda r: int((re.findall(r"\d+", (RE_SUFIJO_VERSION.findall(os.path.splitext(r)[0]) or ["0"])[0]) or [0])[0]))
        viejas += grupo[:-1]
    return viejas


def cmd_guarda_version(args):
    """Deja una copia fechada en .brainme/versiones/ (con --mover, saca el archivo de la vista)."""
    raiz = os.path.realpath(args.raiz)
    rutas = []
    for a in args.archivos:  # primero se validan todos: no se guarda a medias
        ruta = os.path.realpath(a if os.path.isabs(a) else os.path.join(raiz, a))
        if not ruta.startswith(raiz + os.sep) or not os.path.isfile(ruta):
            sys.exit("No encontré %s dentro del proyecto. No guardé nada." % a)
        rutas.append(ruta)
    sello = datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S")
    for ruta in rutas:
        base, ext = os.path.splitext(os.path.relpath(ruta, raiz))
        destino = os.path.join(raiz, VERSIONES, "%s--%s%s" % (base, sello, ext))
        n = 1
        while os.path.exists(destino):
            n += 1
            destino = os.path.join(raiz, VERSIONES, "%s--%s-%d%s" % (base, sello, n, ext))
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        (shutil.move if args.mover else shutil.copy2)(ruta, destino)
        print("%s %s en %s" % ("Moví" if args.mover else "Copié", os.path.relpath(ruta, raiz),
                               os.path.relpath(destino, raiz)))


def cmd_comprueba(args):
    p = Proyecto(args.raiz)
    if args.todo:
        lineas = problemas_de(p, p.notas)
        pares = duplicados(p, p.notas)
        if pares:
            lineas.append("Posibles duplicados (%d): %s" % (len(pares), "; ".join(
                "%s y %s" % (wiki(a), wiki(b)) for a, b in pares[:15])))
        viejas = copias_a_la_vista(p)
        if viejas:
            lineas.append("Versiones anteriores a la vista; con el OK del usuario, sácalas con "
                          "`brainme guarda-version --mover <archivo>` (%d): %s%s" % (
                              len(viejas), ", ".join(viejas[:30]),
                              " y %d más" % (len(viejas) - 30) if len(viejas) > 30 else ""))
        largas = con_historia_larga(p)
        if largas:
            lineas.append("Con más historia que contenido vigente, por compactar (%d): %s" % (len(largas), "; ".join(
                "%s (%d de %d palabras)" % (wiki(r), h, n) for h, n, r in largas[:10])))
        notas, puntos = fuera_del_tablero(p)
        if notas:
            lineas.append("Decisiones y preguntas vigentes que el tablero no enlaza (%d): %s" % (len(notas), lista(notas, 30)))
        if puntos:
            lineas.append("En el tablero, puntos vigentes sin fecha ni nota (%d): %s" % (len(puntos), "; ".join(x[:80] for x in puntos[:15])))
        supuestos = [r for r in p.notas if not archivada(r) and (leer_fm(p.texto(r)).get("certeza") or "").lower() == "supuesto"]
        if supuestos:
            lineas.append("Supuestos, por si ya se confirmaron (%d): %s" % (len(supuestos), lista(supuestos, 15)))
        print("\n".join(lineas) if lineas else "Revisé %s: todo en orden." % cuantos(len(p.notas), "nota", "notas"))
        return
    hoy_ = de_hoy(p)
    lineas = problemas_de(p, hoy_, hoy=True)
    if lineas:
        print("Por corregir en lo escrito hoy:\n" + "\n".join(lineas))
    elif hoy_:
        print("Lo escrito hoy está completo (%s)." % cuantos(len(hoy_), "nota", "notas"))
    else:
        print("Hoy no se escribió ninguna nota.")


# ------------------------------------------------------------------- buscar

VACIAS = {"de", "del", "la", "las", "el", "los", "en", "y", "o", "a", "al", "por", "para", "con", "un", "una", "que",
          "se", "su", "sus", "es", "sobre", "cual", "cuales", "como", "donde", "cuando", "quien", "hay", "son", "lo",
          "nos", "le", "fue", "cuanto", "cuanta", "cuantos", "cuantas", "quienes", "sabemos", "dice", "dicen",
          "tenemos", "va", "van", "ser", "esta", "estan", "mas", "pero", "sin"}
MAX_BUSCAR = 12
MAX_ORIGINALES = 5  # por carpeta: son apoyo, lo vigente ya salió arriba


def raiz_de_palabra(w):
    """Quita el plural, la r del infinitivo y, en palabras largas, la terminación
    (estratifican y estratificación -> estratif)."""
    if len(w) > 4 and re.search(r"[aei]r$", w):
        w = w[:-1]
    elif len(w) > 4 and re.search(r"[lrdnzjs]es$", w):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("s"):
        w = w[:-1]
    return w[:max(8, len(w) - 5)] if len(w) >= 10 and w.isalpha() else w


def patrones_de(texto):
    palabras = re.findall(r"[^\W_]+", plano(texto))
    utiles = [w for w in palabras if w not in VACIAS] or palabras
    raices = list(dict.fromkeys(raiz_de_palabra(w) for w in utiles))
    return [(r, re.compile(r"(?<![^\W_])" + re.escape(r))) for r in raices]


def linea_con(texto, patrones, largo=160):
    """La línea que tiene más de las palabras buscadas."""
    mejor, puntos = "", 0
    for linea in texto.split("\n"):
        llana = plano(linea)  # una vez por línea, no una por palabra buscada
        n = sum(1 for _, pat in patrones if pat.search(llana))
        if n > puntos and not linea.lstrip().startswith("#"):
            mejor, puntos = re.sub(r"\s+", " ", linea).strip(" -*>"), n
    return mejor if len(mejor) <= largo else mejor[:largo - 1] + "…"


def ultima_actualizacion(cuerpo, largo=160):
    """La última línea con fecha de ## Actualizaciones: lo que la nota dice hoy."""
    s = re.search(r"^## Actualizaciones[ \t]*\n(.*?)(?=^## |\Z)", cuerpo, re.M | re.S)
    lineas = re.findall(r"^\s*[-*]\s*(\d{4}-\d{2}-\d{2}.*)$", s.group(1), re.M) if s else []
    ultima = max(lineas, key=lambda x: x[:10]) if lineas else ""
    return ultima if len(ultima) <= largo else ultima[:largo - 1] + "…"


def buscar_en(notas, leer, patrones, atras=()):
    """[(cuántas palabras tiene, puntaje, nota)], de la mejor a la peor. Pesan más el nombre y el
    resumen que el cuerpo, y lo que se sabe (01 a 03) que las fuentes y los entregables. Lo que ya
    no rige (atras: archivado, revertido o reemplazado) va después de lo vigente."""
    halladas = []
    for r in notas:
        texto = leer(r)
        fm = leer_fm(texto)
        campos = [(4, plano(nombre_nota(r).replace("-", " "))), (3, plano(resumen_de(fm) + " " +
                                                                         (fm.get("titulo") or "") + " " + (fm.get("tags") or ""))),
                  (1, plano(cuerpo_de(texto)))]
        tiene = [max([peso for peso, c in campos if pat.search(c)] or [0]) for _, pat in patrones]
        if any(tiene):
            veces = sum(min(3, len(pat.findall(campos[-1][1]))) for _, pat in patrones)
            halladas.append((sum(1 for x in tiene if x), sum(tiene) + veces / 10 + (r[:2] in ("01", "02", "03")) * 3
                             - (r in atras) * 10, r))
    return sorted(halladas, key=lambda h: (-h[0], -h[1], h[2]))


def marca(texto, rel, reemplazos=None):
    """Lo que hay que saber antes de creerle a la nota: si está archivada, si es un supuesto y,
    en una decisión, si se revirtió o la reemplazó otra."""
    fm = leer_fm(texto)
    marcas = (["archivada"] if archivada(rel) else []) + (["supuesto"] if valor(fm, "certeza").lower() == "supuesto" else [])
    if rel.startswith("02_decisions/") and valor(fm, "estado").lower() == "revertida":
        marcas.append("revertida")
    if reemplazos and rel in reemplazos:
        marcas.append("reemplazada por %s" % wiki(reemplazos[rel]))
    return " [%s]" % ", ".join(marcas) if marcas else ""


def mostrar(titulo, halladas, leer, patrones, tope, reemplazos=None):
    if not halladas:
        return
    print("%s (%d):" % (titulo, len(halladas)))
    for _, _, r in halladas[:tope]:
        texto = leer(r)
        resumen = resumen_de(leer_fm(texto))
        print("  %s%s (%s)%s" % (wiki(r), marca(texto, r, reemplazos), r.rsplit("/", 1)[0], ": " + resumen[:200] if resumen else ""))
        frase, ultima = linea_con(cuerpo_de(texto), patrones), ultima_actualizacion(cuerpo_de(texto))
        if frase:
            print("      … " + frase)
        if ultima and ultima[:60] not in frase:
            print("      última actualización: " + ultima)
    if len(halladas) > tope:
        print("  ... y %d más: agrega una palabra para acotar" % (len(halladas) - tope))


def cmd_buscar(args):
    busquedas = [b for b in " ".join(args.palabras).split(",") if patrones_de(b)]
    if not busquedas:
        print("Dime qué buscar: brainme buscar <palabras>, o varias búsquedas separadas con comas")
        sys.exit(2)
    p = Proyecto(args.raiz)
    for b in busquedas:
        if len(busquedas) > 1:
            print("=== %s" % b.strip())
        buscar_una(p, patrones_de(b), 5 if len(busquedas) > 1 else MAX_BUSCAR)


def buscar_una(p, patrones, tope):
    n = len(patrones)
    reemplazos = p.reemplazos()
    atras = set(reemplazos) | {r for r in p.notas if archivada(r) or (
        r.startswith("02_decisions/") and valor(leer_fm(p.texto(r)), "estado").lower() == "revertida")}
    halladas = buscar_en(p.notas, p.texto, patrones, atras)
    todas = [h for h in halladas if h[0] == n]
    minimo = min(2, n)
    del_tablero = lineas_que_hablan(p.raiz, TABLERO, patrones, minimo)
    if del_tablero:
        print("En el tablero, lo vigente (%d):" % len(del_tablero))
        for l in del_tablero[:tope]:
            print("  - " + l[:400])
    if not halladas:
        print("Ninguna nota habla de: %s." % ", ".join(r for r, _ in patrones))
    mostrar("Notas con todas las palabras", todas, p.texto, patrones, tope, reemplazos)
    if len(todas) < 5:
        mostrar("Con algunas de las palabras", [h for h in halladas if h[0] < n], p.texto, patrones, tope, reemplazos)
    if p.general:
        pg = Proyecto(p.general)
        reemp_g = pg.reemplazos()
        atras_g = set(reemp_g) | {r for r in pg.notas if archivada(r) or (
            r.startswith("02_decisions/") and valor(leer_fm(pg.texto(r)), "estado").lower() == "revertida")}
        mostrar("En el contexto general (%s/)" % os.path.basename(p.general),
                [h for h in buscar_en(pg.notas, pg.texto, patrones, atras_g) if h[0] >= minimo],
                pg.texto, patrones, 6, reemp_g)
    pdf = 0
    for titulo, carpeta in (("En el inbox, sin procesar", "00_inbox"), ("Originales ya procesados", PROCESADOS),
                            ("En las fuentes", "04_sources")):
        hallados = []
        for d, _, archivos in os.walk(os.path.join(p.raiz, carpeta)):
            for a in sorted(archivos):
                texto = texto_buscable(os.path.join(d, a))
                pdf += a.lower().endswith(".pdf")
                llano = plano(texto) if texto else ""  # una vez por archivo, no una por palabra buscada
                tiene = sum(1 for _, pat in patrones if pat.search(llano))
                if tiene >= max(minimo, n - 1):  # un original es largo: con menos palabras casi todos coinciden
                    hallados.append((tiene, os.path.relpath(os.path.join(d, a), p.raiz).replace(os.sep, "/"), texto))
        hallados.sort(key=lambda o: (-o[0], o[1]))
        if hallados:
            print("%s (%d):" % (titulo, len(hallados)))
            for _, rel, texto in hallados[:min(tope, MAX_ORIGINALES)]:
                print("  %s\n      … %s" % (rel, linea_con(texto, patrones)))
    if pdf:
        print("No busqué dentro de %d PDF del inbox y las fuentes: si la respuesta puede estar ahí, ábrelos." % pdf)
    for titulo, archivo in (("Historial, lo que ya cambió", HISTORIAL), ("Bitácora", BITACORA)):
        lineas = lineas_que_hablan(p.raiz, archivo, patrones, minimo)
        if lineas:
            print("%s (%d): %s" % (titulo, len(lineas), " / ".join(l[:160] for l in lineas[-3:])))


def texto_buscable(ruta):
    """El texto de un original (texto u Office); None si no se puede buscar en él."""
    ext = os.path.splitext(ruta)[1].lower()
    if ext in OFFICE and not os.path.basename(ruta).startswith("~$"):
        return _leer_office(ruta, ext)[0]
    return leer_texto(ruta) if ext in TEXTO else None


def lineas_que_hablan(raiz, archivo, patrones, minimo):
    return [l.strip(" -") for l in cuerpo_de(leer_texto(os.path.join(raiz, archivo)) or "").split("\n")
            if not l.startswith("#") and sum(1 for _, pat in patrones if pat.search(plano(l))) >= minimo]


# ---------------------------------------------------------- cambia y donde

CABECERA_HISTORIAL = ("# Historial\n\nQué decía el proyecto y qué dice ahora: cada dato que cambió, con su origen. "
                      "Lo vigente está en el tablero. Lo más reciente va al final.\n")


def patron_literal(valor_):
    """El valor tal cual, sin importar tildes, mayúsculas ni saltos de línea; en un número, tampoco los espacios
    (946 539 933 es 946539933). «4 horas» no aparece en «24 horas»."""
    partes = [re.escape(x) for x in plano(valor_).split()]
    union = r"[\s.\-]*" if re.fullmatch(r"[\d\s]+", valor_.strip()) else r"\s+"
    return re.compile(r"(?<!\w)(?<!\d[.,])" + union.join(partes) + r"(?!\w)(?![.,]\d)")


def buscar_valor(p, valor_):
    """(notas, entregables, PDF que no se pueden mirar) donde sigue apareciendo un valor. Cada hallazgo es
    (ruta, veces, línea). Quedan fuera lo archivado, las versiones anteriores, los originales y el historial."""
    patron = patron_literal(valor_)
    en_notas, en_entregables, pdf = [], [], 0
    for r in p.archivos:
        partes = r.split("/")
        ext = os.path.splitext(r)[1].lower()
        if archivada(r) or APARTE & set(partes) or partes[0] in (INBOX, "04_sources", BITACORA, HISTORIAL):
            continue
        entregable = partes[0] == "05_exports"
        if ext == ".pdf" and entregable:
            pdf += 1
        if not (r.endswith(".md") or entregable and (ext in OFFICE or ext in TEXTO)):
            continue
        if ext in OFFICE:
            texto = _leer_office(os.path.join(p.raiz, r), ext)[0] or ""
        else:
            texto = p.texto(r)
            if ext in (".html", ".htm"):
                texto = re.sub(r"<(script|style)\b.*?</\1>|<[^>]+>", " ", texto, flags=re.S | re.I)
        veces = len(patron.findall(plano(texto)))
        if veces:
            linea = next((l for l in texto.split("\n") if patron.search(plano(l))), "")
            linea = re.sub(r"\s+", " ", linea).strip(" -*>|")
            (en_entregables if entregable else en_notas).append((r, veces, linea[:160]))
    return en_notas, en_entregables, pdf


def mostrar_donde(p, valor_, tope=25):
    en_notas, en_entregables, pdf = buscar_valor(p, valor_)
    for titulo, halladas in (("En el tablero y las notas", en_notas), ("En los entregables", en_entregables)):
        if halladas:
            print("%s, «%s» aparece en %s:" % (titulo, valor_, cuantos(len(halladas), "archivo", "archivos")))
            for r, veces, linea in halladas[:tope]:
                print("  %s (%d): %s" % (r, veces, linea))
            if len(halladas) > tope:
                print("  ... y %d más" % (len(halladas) - tope))
    if not en_notas and not en_entregables:
        print("«%s» no aparece en el tablero, las notas ni los entregables." % valor_)
    if pdf:
        print("No puedo mirar dentro de %s de 05_exports/." % cuantos(pdf, "PDF", "PDF"))


def cmd_donde(args):
    mostrar_donde(Proyecto(args.raiz), " ".join(" ".join(args.valor).split()))


def anotar_historial(raiz, args, autor, rel, antes, ahora):
    """Agrega a historial.md qué decía y qué dice. Se llama con el bloqueo tomado."""
    ruta = os.path.join(raiz, HISTORIAL)
    historial = leer_texto(ruta) or CABECERA_HISTORIAL
    dias = [m.group(1) for m in map(RE_DIA.match, historial.split("\n")) if m]
    if not dias or dias[-1] != hoy():
        historial = historial.rstrip("\n") + "\n\n## %s\n" % hoy()
    agente = agente_de(args)
    escribir(ruta, historial.rstrip("\n") + "\n\n- %s, %s, en [[%s]]\n  - Antes: %s\n  - Ahora: %s\n  - Origen: %s\n" % (
        datetime.datetime.now().strftime("%H:%M"), autor + (" con " + agente if agente else ""),
        nombre_nota(rel), re.sub(r"^[-*] ", "", antes), re.sub(r"^[-*] ", "", ahora), " ".join(args.origen.split())))


def cmd_cierra(args):
    """Cierra una duda: su nota pasa a resuelta, con la respuesta, en archive/, y sale de Dudas abiertas."""
    raiz = os.path.abspath(args.raiz)
    autor = leer_config().get("autor")
    if not autor:
        print("Falta el autor: corre brainme autor.")
        sys.exit(2)
    p = Proyecto(raiz)
    rel = _resolver_nota(p, args.pregunta.strip().strip("[]"))
    if not rel or not rel.startswith("03_open_questions/") or archivada(rel):
        print("No encuentro esa pregunta abierta en 03_open_questions/: %s. Una duda sin nota se quita del tablero con "
              "brainme cambia \"<la duda>\" \"\"." % args.pregunta)
        sys.exit(2)
    nombre, respuesta = nombre_nota(rel), " ".join(args.respuesta.split())
    destino = "03_open_questions/archive/" + os.path.basename(rel)
    if os.path.exists(os.path.join(raiz, destino)):
        print("Ya hay una nota con ese nombre en %s: no cerré nada." % destino)
        sys.exit(2)
    with bloqueo(raiz):
        texto = leer_texto(os.path.join(raiz, rel))
        m = re.match(r"---\n(.*?)\n---\n", texto, re.S)
        fm, cuerpo = (m.group(1), texto[m.end():]) if m else ("tipo: pregunta", texto)
        fm, n = re.subn(r"^estado:.*$", "estado: resuelta", fm, count=1, flags=re.M)
        if not n:
            fm += "\nestado: resuelta"
        bloque = "**Respuesta** (%s): %s\n" % (" ".join(args.origen.split()), respuesta)
        titulo = re.match(r"\s*# .*\n", cuerpo)
        corte = titulo.end() if titulo else 0
        cuerpo = cuerpo[:corte] + "\n" + bloque + "\n" + cuerpo[corte:].lstrip("\n")
        ruta_t = os.path.join(raiz, TABLERO)
        tablero = leer_texto(ruta_t) or ""
        s = re.search(r"^## Dudas abiertas[ \t]*\n(.*?)(?=^## |\Z)", tablero, re.M | re.S)
        suyas = [l for l in (s.group(1).split("\n") if s else []) if "[[%s]]" % nombre in l]
        solas = [l for l in suyas if len(re.findall(r"\[\[pregunta-", l)) == 1]
        anotar_historial(raiz, args, autor, destino, " ".join((solas[0] if solas else "- " + nombre).split()),
                         "Cerrada: " + respuesta)
        os.makedirs(os.path.join(raiz, os.path.dirname(destino)), exist_ok=True)
        escribir(os.path.join(raiz, destino), "---\n%s\n---\n%s" % (fm, cuerpo))
        os.remove(os.path.join(raiz, rel))
        if solas:
            dudas = "\n".join(l for l in s.group(1).split("\n") if l not in solas)
            tablero = tablero[:s.start(1)] + dudas + tablero[s.end(1):]
            escribir(ruta_t, re.sub(r"\A(---\n(?:.*\n)*?actualizado:).*", r"\g<1> " + hoy(), tablero, count=1))
    print("Cerré [[%s]]: quedó en %s con su respuesta%s." % (
        nombre, os.path.dirname(destino) + "/", " y salió de Dudas abiertas" if solas else ""))
    if len(suyas) > len(solas):
        print("Sigue nombrada en una duda del tablero junto a otras preguntas: corrige esa línea.")
    print("Si la respuesta es algo que rige, agrégala a Lo vigente.")


RE_FIRMA = re.compile(r"\([^()\n]*\d{4}-\d{2}-\d{2}[^()\n]*\)")


def refirmar(linea, origen, previo):
    """Un dato que cambia en Lo vigente lleva el quién y cuándo del cambio, no los del dato anterior."""
    origen = " ".join(origen.split())
    if not re.findall(r"^## (.+)", previo, re.M)[-1:] == ["Lo vigente"] or len(RE_FIRMA.findall(linea)) != 1:
        return linea
    if not re.search(r"\d{4}-\d{2}-\d{2}", origen):
        origen += ", " + hoy()
    return RE_FIRMA.sub(lambda _: "(%s)" % origen.replace("(", "").replace(")", ""), linea)


def cmd_cambia(args):
    """Reemplaza un dato en su única casa (el tablero o, con --en, una nota) y guarda el anterior en historial.md."""
    raiz = os.path.abspath(args.raiz)
    autor = leer_config().get("autor")
    if not autor:
        print("Falta el autor: corre brainme autor.")
        sys.exit(2)
    antes, ahora = args.antes.strip(), args.ahora.strip()
    if not antes or antes == ahora:
        print("Dime qué decía y qué dice ahora: brainme cambia \"<antes>\" \"<ahora>\" --origen \"<quién y cuándo>\"")
        sys.exit(2)
    p = Proyecto(raiz)
    rel = TABLERO
    if args.en and args.en.strip("[]") not in ("tablero", TABLERO):
        rel = _resolver_nota(p, args.en.strip().strip("[]"))
        if not rel:
            print("No encuentro la nota %s." % args.en)
            sys.exit(2)
    ruta = os.path.join(raiz, rel)
    with bloqueo(raiz):  # se relee con el bloqueo: otro agente pudo cambiarlo mientras tanto
        texto = leer_texto(ruta) or ""
        veces = texto.count(antes)
        if veces != 1:
            print("No cambié nada: «%s» está %s en %s%s" % (
                antes, "%d veces" % veces if veces else "0 veces", rel,
                ". Cópialo más largo, para que sea uno solo:" if veces else ". Cópialo tal como está escrito ahí."))
            for l in [l for l in texto.split("\n") if antes in l][:8]:
                print("  " + l.strip()[:200])
            sys.exit(2)
        i = texto.index(antes)
        desde = texto.rfind("\n", 0, i) + 1
        hasta = texto.find("\n", i + len(antes))
        hasta = len(texto) if hasta < 0 else hasta
        linea = " ".join(texto[desde:hasta].split())
        if ahora and RE_FIRMA.search(antes) and not RE_FIRMA.search(ahora):
            ahora += " " + RE_FIRMA.findall(antes)[-1]  # el texto nuevo llegó sin firma: conserva el lugar y se refirma
        entera = texto[desde:i] + ahora + texto[i + len(antes):hasta]
        if rel == TABLERO and not RE_FIRMA.search(args.ahora):
            entera = refirmar(entera, args.origen, texto[:desde])
        nueva = " ".join(entera.split())
        if not ahora and not nueva.strip(" -*"):  # se quitó el punto entero
            nueva, texto = "", texto[:desde] + texto[hasta + 1:]
        else:
            texto = texto[:desde] + entera + texto[hasta:]
        if rel == TABLERO:
            texto = re.sub(r"\A(---\n(?:.*\n)*?actualizado:).*", r"\g<1> " + hoy(), texto, count=1)
        anotar_historial(raiz, args, autor, rel, linea, nueva or "(se quitó)")  # primero: si algo falla, no se pierde
        escribir(ruta, texto)
    print("Cambié %s y lo anoté en %s.\n  Antes: %s\n  Ahora: %s" % (rel, HISTORIAL, linea, nueva or "(se quitó)"))
    mostrar_donde(Proyecto(raiz), " ".join((args.busca or antes).split()))


# ------------------------------------------------------------------- jardín

TANDA = 10


def huella(texto):
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()[:16]


def leer_jardin(raiz):
    try:
        return json.loads(leer_texto(os.path.join(raiz, JARDIN)) or "{}")
    except ValueError:
        return {}


def por_revisar(p):
    """(notas de 01 a 03 nuevas o cambiadas desde su última revisión, lo revisado). Primero lo
    vigente, y en ello las decisiones, después lo que se da por sabido (sin certeza: supuesto) y lo
    más enlazado: lo que más pesa si está mal."""
    hechas = leer_jardin(p.raiz)
    _, entra = p.enlaces()
    reemplazos = p.reemplazos()
    rango = {"02": 0, "01": 1, "03": 2}
    pendientes = []
    for r in p.notas:
        if r[:2] in rango and not archivada(r) and hechas.get(r) != huella(p.texto(r)):
            fm = leer_fm(p.texto(r))
            ya_no_rige = r in reemplazos or valor(fm, "estado").lower() == "revertida"
            supuesto = valor(fm, "certeza").lower() == "supuesto"
            pendientes.append((ya_no_rige, rango[r[:2]], supuesto, -len(entra.get(r, ())), r))
    return [r for *_, r in sorted(pendientes)], hechas


def cmd_jardin(args):
    p = Proyecto(args.raiz)
    pendientes, hechas = por_revisar(p)
    if args.hecho:
        marcadas = []
        with bloqueo(p.raiz):
            hechas = leer_jardin(p.raiz)  # otra vez, ya con el bloqueo: otro agente pudo marcar su tanda
            for pedido in args.hecho:
                rel = p.nota(pedido.strip().strip("[]"))
                if rel and es_nota(rel):
                    hechas[rel] = huella(p.texto(rel))
                    marcadas.append(rel)
                else:
                    print("No encuentro %s." % pedido)
            escribir(os.path.join(p.raiz, JARDIN), json.dumps(hechas, ensure_ascii=False, indent=1, sort_keys=True))
        quedan = [r for r in pendientes if r not in marcadas]
        print("Revisadas: %s. Por revisar: %s." % (lista(marcadas, 10) or "ninguna", cuantos(len(quedan), "nota", "notas")))
        return
    if not pendientes:
        print("Por revisar: 0 notas. Cada nota está revisada contra su original desde su último cambio.")
        return
    tanda = pendientes[:TANDA]
    print("Por revisar: %s, nuevas o cambiadas desde su última revisión. Tanda de %d:" % (
        cuantos(len(pendientes), "nota", "notas"), len(tanda)))
    reemplazos = p.reemplazos()
    for r in tanda:
        texto = p.texto(r)
        original, origen = original_de(p, texto), valor(leer_fm(texto), "origen")
        fuente = "original: " + original if original else "origen: %s (sin archivo)" % origen if origen else "sin origen"
        print("  %s%s · %s" % (wiki(r), marca(texto, r, reemplazos), fuente))
    nombres = " ".join(citar(nombre_nota(r)) for r in tanda)
    print("Léelas con sus originales: brainme leer --original %s" % nombres)
    print("Al cerrar la tanda: brainme jardin --hecho %s" % nombres)


# --------------------------------------------------------------------- leer

MAX_LEER = 24000


def original_de(p, texto):
    """Ruta del original de una nota, si su origen es un archivo del inbox ya procesado."""
    m = re.match(r"^(.+?)\s*\(inbox,\s*(\d{4}-\d{2}-\d{2})\)", leer_fm(texto).get("origen") or "")
    if not m:
        return ""
    rel = os.path.join(PROCESADOS, m.group(2), m.group(1)).replace(os.sep, "/")
    if os.path.isfile(os.path.join(p.raiz, rel)):
        return rel
    nombre = clave(m.group(1))  # un original con valor propio quedó en 01 a 05
    return next((r for r in p.archivos if clave(r.rsplit("/", 1)[-1]) == nombre), "")


def original_por_nombre(p, nombre):
    """La ruta de un original por su solo nombre, como lo cita el tablero: el procesado más reciente o una fuente."""
    base, hallados = os.path.join(p.raiz, PROCESADOS), []
    for d, _, archivos in os.walk(base):
        hallados += [os.path.relpath(os.path.join(d, a), p.raiz).replace(os.sep, "/") for a in archivos if clave(a) == clave(nombre)]
    return max(hallados) if hallados else next((r for r in p.archivos if clave(r.rsplit("/", 1)[-1]) == clave(nombre)), "")


def _resolver_nota(proy, objetivo):
    """Nota de proy para objetivo: por nombre si no trae ruta, o coincidencia exacta de ruta."""
    if "/" not in objetivo:
        return proy.nota(objetivo)
    limpio = objetivo.strip("/")
    return limpio if limpio in proy._notas_set else None


def cmd_leer(args):
    p = Proyecto(args.raiz)
    pg = Proyecto(p.general) if p.general else None
    nombre_g = os.path.basename(p.general) if p.general else ""
    sale, entra = p.enlaces()
    reemplazos = p.reemplazos()
    sale_g, entra_g, reemplazos_g = (pg.enlaces() + (pg.reemplazos(),)) if pg else ({}, {}, {})
    raiz_real = os.path.realpath(p.raiz)
    gen_real = os.path.realpath(p.general) if p.general else None
    gastado, quedan, originales = 0, [], {}
    pedidos = list(args.cosas)
    for pedido in pedidos:
        if gastado > MAX_LEER:
            quedan.append(pedido)
            continue
        objetivo = pedido.strip().strip("[]")
        rel, dueno, pref_titulo = None, p, ""
        if objetivo not in originales:
            rel = _resolver_nota(p, objetivo)
            if not rel and pg:
                obj_g = objetivo[len(nombre_g) + 1:] if objetivo.startswith(nombre_g + "/") else objetivo
                rel_g = _resolver_nota(pg, obj_g)
                if rel_g:
                    rel, dueno, pref_titulo = rel_g, pg, nombre_g + "/"
        if rel:
            s_map, e_map, r_map = (sale, entra, reemplazos) if dueno is p else (sale_g, entra_g, reemplazos_g)
            texto = dueno.texto(rel)
            pie = ["Enlaza: " + (lista(sorted(s_map.get(rel, ()), key=nombre_nota), 15) or "ninguna nota"),
                   "La enlazan: " + (lista(sorted(e_map.get(rel, ()), key=nombre_nota), 15) or "ninguna nota")]
            if rel in r_map:
                pie.append("La reemplaza: " + wiki(r_map[rel]))
            original = original_de(dueno, texto)
            if original:
                orig_clave = pref_titulo + original
                pie.append("Original: " + orig_clave)
                if args.original:  # cada original una vez, después de las notas que salen de él
                    if orig_clave not in originales:
                        pedidos.append(orig_clave)
                    originales.setdefault(orig_clave, []).append(wiki(rel))
            bloque = "=== %s%s\n\n%s\n\n%s\n" % (pref_titulo, rel, texto.strip(), "\n".join(pie))
        else:
            if "/" not in objetivo and not os.path.isfile(os.path.join(p.raiz, objetivo)):
                objetivo = original_por_nombre(p, objetivo) or objetivo
            ruta = os.path.realpath(os.path.join(p.raiz, objetivo))
            en_raiz = os.path.isfile(ruta) and ruta.startswith(raiz_real + os.sep)
            en_gen = False
            if not en_raiz and pg:
                cand = os.path.realpath(os.path.join(p.multi, objetivo)) if objetivo.startswith(nombre_g + "/") else ruta
                if os.path.isfile(cand) and cand.startswith(gen_real + os.sep):
                    ruta, en_gen = cand, True
            if en_raiz or en_gen:
                de = " · original de " + ", ".join(originales[objetivo]) if objetivo in originales else ""
                bloque = "=== %s%s\n\n%s\n" % (objetivo, de, texto_de_archivo(ruta))
            else:
                print("No encuentro %s." % pedido)
                continue
        print(bloque)
        gastado += len(bloque)
    if quedan:
        print("Faltan %d: brainme leer %s%s" % (len(quedan), "--original " if args.original else "",
                                                " ".join(citar(q) for q in quedan)))


def _leer_office(ruta, ext):
    try:
        with zipfile.ZipFile(ruta) as z:
            lineas = texto_docx(z) if ext == ".docx" else texto_pptx(z) if ext == ".pptx" else texto_xlsx(z)
    except zipfile.BadZipFile:
        return None, "(no se puede abrir: no es un archivo de Office válido o está dañado)"
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lineas)).strip(), None


def texto_de_archivo(ruta):
    ext = os.path.splitext(ruta)[1].lower()
    if ext in (".doc", ".rtf"):
        return '(un .doc o .rtf se lee con: textutil -convert txt -stdout "<archivo>")'
    if ext in OFFICE:
        texto, error = _leer_office(ruta, ext)
        return error if error else (texto or "(no tiene texto)")
    texto = leer_texto_con_respaldo(ruta) if ext in TEXTO else leer_texto(ruta)
    if texto is not None:
        return texto.strip()
    return "(no es texto: un PDF o una imagen se leen con Read)"


# Office: el texto de Word, PowerPoint y Excel, sin bibliotecas externas
NS_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
NS_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
NS_P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
NS_S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
FILAS_HOJA = 500


def xml_de(z, nombre):
    try:
        return ET.fromstring(z.read(nombre))
    except (KeyError, ET.ParseError):
        return None


def rels_de(z, nombre):
    """Id -> (tipo, ruta en el zip) del .rels de una parte (p. ej. ppt/slides/slide1.xml)."""
    carpeta, archivo = nombre.rsplit("/", 1)
    x = xml_de(z, "%s/_rels/%s.rels" % (carpeta, archivo))
    if x is None:
        return {}
    salida = {}
    for r in x:
        target = r.get("Target") or ""
        ruta = target.lstrip("/") if target.startswith("/") else os.path.normpath(os.path.join(carpeta, target)).replace(os.sep, "/")
        salida[r.get("Id")] = (r.get("Type") or "", ruta)
    return salida


def parrafo_docx(p):
    partes = []
    for el in p.iter():
        if el.tag == NS_W + "t":
            partes.append(el.text or "")
        elif el.tag == NS_W + "tab":
            partes.append("\t")
        elif el.tag in (NS_W + "br", NS_W + "cr"):
            partes.append("\n")
    return "".join(partes)


def _elementos_docx(nodo, lineas):
    for el in nodo:
        if el.tag == NS_W + "p":
            lineas.append(parrafo_docx(el))
        elif el.tag == NS_W + "tbl":
            for fila in el.findall(NS_W + "tr"):
                lineas.append(" | ".join(" ".join(parrafo_docx(p) for p in c.iter(NS_W + "p")).strip()
                                         for c in fila.findall(NS_W + "tc")))
            lineas.append("")
        elif el.tag == NS_W + "sdt":
            cont = el.find(NS_W + "sdtContent")
            if cont is not None:
                _elementos_docx(cont, lineas)


def texto_docx(z):
    doc = xml_de(z, "word/document.xml")
    cuerpo = doc.find(NS_W + "body") if doc is not None else None
    lineas = []
    if cuerpo is not None:
        _elementos_docx(cuerpo, lineas)
    return lineas


def parrafos_a(raiz_xml):
    return [t for t in ("".join(x.text or "" for x in p.iter(NS_A + "t")).strip() for p in raiz_xml.iter(NS_A + "p")) if t]


def texto_pptx(z):
    rels = rels_de(z, "ppt/presentation.xml")
    pres = xml_de(z, "ppt/presentation.xml")
    orden = [rels.get(s.get(NS_R + "id"), ("", ""))[1] for s in pres.iter(NS_P + "sldId")] if pres is not None else []
    orden = [o for o in orden if o] or sorted((n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)),
                                              key=lambda n: int(re.search(r"(\d+)\.xml$", n).group(1)))
    lineas = []
    for i, ruta in enumerate(orden, 1):
        diapo = xml_de(z, ruta)
        if diapo is None:
            continue
        lineas += ["## Diapositiva %d" % i] + (parrafos_a(diapo) or ["(sin texto: imagen o gráfico)"])
        for tipo, destino in rels_de(z, ruta).values():
            if tipo.endswith("/notesSlide"):
                notas = xml_de(z, destino)
                cuerpo = [] if notas is None else [t for sp in notas.iter(NS_P + "sp")
                                                   if any(ph.get("type") == "body" for ph in sp.iter(NS_P + "ph"))
                                                   for t in parrafos_a(sp)]
                if cuerpo:
                    lineas.append("Notas: " + " ".join(cuerpo))
        lineas.append("")
    return lineas


def columna(ref):
    n = 0
    for c in re.match(r"[A-Z]*", ref or "").group(0):
        n = n * 26 + ord(c) - 64
    return n


def texto_xlsx(z):
    sst = xml_de(z, "xl/sharedStrings.xml")
    compartidas = ["".join(t.text or "" for t in si.iter(NS_S + "t")) for si in sst.findall(NS_S + "si")] if sst is not None else []
    libro, rels = xml_de(z, "xl/workbook.xml"), rels_de(z, "xl/workbook.xml")
    lineas = []
    for hoja in ([] if libro is None else libro.iter(NS_S + "sheet")):
        x = xml_de(z, rels.get(hoja.get(NS_R + "id"), ("", ""))[1])
        lineas.append("## Hoja: %s" % hoja.get("name"))
        filas, resto = 0, 0
        for fila in ([] if x is None else x.iter(NS_S + "row")):
            celdas = {}
            for c in fila.findall(NS_S + "c"):
                v, tipo = c.find(NS_S + "v"), c.get("t")
                if tipo == "inlineStr":
                    valor = "".join(t.text or "" for t in c.iter(NS_S + "t"))
                elif v is None:
                    continue
                elif tipo == "s":
                    i = int(v.text or 0)
                    valor = compartidas[i] if i < len(compartidas) else ""
                else:
                    valor = v.text or ""
                if valor.strip():
                    celdas[columna(c.get("r")) or len(celdas) + 1] = valor.strip().replace("\n", " ")
            if not celdas:
                continue
            if filas >= FILAS_HOJA:
                resto += 1
                continue
            filas += 1
            lineas.append(" | ".join(celdas.get(i, "") for i in range(1, max(celdas) + 1)))
        if resto:
            lineas.append("(%s más, sin mostrar)" % cuantos(resto, "fila", "filas"))
        lineas.append("")
    return lineas


# ------------------------------------------------------- inbox y procesado

LARGO = 3000  # palabras: un archivo más largo va al subagente lector
LECTURA_PROPIA = 2 * LARGO  # palabras: los cortos que suman menos los lee la sesión principal; lanzar subagentes cuesta más


def nombre_libre(carpeta, nombre, reservados=None):
    """El nombre, o nombre-2, -3..., si ya hay un archivo así en la carpeta (o reservado en el lote)."""
    usados = {clave(x) for x in os.listdir(carpeta)} if os.path.isdir(carpeta) else set()
    if reservados:
        usados |= reservados
    base, ext = os.path.splitext(nombre)
    final, n = nombre, 2
    while clave(final) in usados:
        final, n = "%s-%d%s" % (base, n, ext), n + 1
    return final


def cmd_inbox(args):
    raiz = os.path.abspath(args.raiz)
    inbox = [r for r in listar(raiz) if r.startswith("00_inbox/")]
    if not inbox:
        print("El inbox está vacío.")
        return
    destino = os.path.join(raiz, PROCESADOS, hoy())
    reservados, cortos, al_lector = set(), [], 0
    print("En el inbox (%d):" % len(inbox))
    for r in inbox:
        ruta, ext = os.path.join(raiz, r), os.path.splitext(r)[1].lower()
        texto, palabras = None, None
        if ext in OFFICE:
            texto, error = _leer_office(ruta, ext)
            if error:
                tipo = (ext.lstrip(".") + ": dañado o no es Office válido")
            else:
                palabras = len(texto.split()) if texto else 0
        elif ext in TEXTO:
            texto = leer_texto_con_respaldo(ruta)
            if texto is None:
                tipo = (ext.lstrip(".") or "archivo") + ": no es texto legible (al lector)"
                al_lector += 1
            else:
                palabras = len(texto.split())
        else:
            tipo = (ext.lstrip(".") or "sin extensión") + ": al lector"
            al_lector += 1
        if palabras is not None:
            tipo = cuantos(palabras, "palabra", "palabras") + (", largo: al lector" if palabras > LARGO else "")
            if palabras > LARGO:
                al_lector += 1
            else:
                cortos.append(palabras)
        origen = nombre_libre(destino, r.rsplit("/", 1)[-1], reservados)
        reservados.add(clave(origen))
        print('  %s · %s · origen: "%s (inbox, %s)"' % (r, tipo, origen, hoy()))
    # Quién lee qué: lo decide el script, para que cada agente haga lo mismo
    partes = ["%s al lector, a la vez" % cuantos(al_lector, "archivo", "archivos")] if al_lector else []
    if cortos:
        total = sum(cortos)
        partes.append("%s, %s en total: %s" % (
            cuantos(len(cortos), "archivo corto", "archivos cortos"), cuantos(total, "palabra", "palabras"),
            ("léelo tú" if len(cortos) == 1 else "léelos tú") if total <= LECTURA_PROPIA else
            "repártelos en %d subagentes que devuelven un borrador" % -(-total // LARGO)))
    if partes:
        print("Lectura: " + "; ".join(partes) + ".")


def cmd_procesado(args):
    """Saca del inbox archivos ya procesados: a .brainme/inbox-procesado/<hoy>/, o con --a a una
    carpeta de 01 a 05. Nunca escribe encima de otro archivo."""
    raiz = os.path.abspath(args.raiz)
    inbox = os.path.realpath(os.path.join(raiz, "00_inbox"))
    rel = (args.a or os.path.join(PROCESADOS, hoy())).strip("/")
    if args.a and (rel.split("/")[0] not in CARPETAS_NOTAS or ".." in rel.split("/")):
        print("--a va a una carpeta de 01 a 05 (por ejemplo, 04_sources).")
        sys.exit(2)
    salen, vistos = [], set()
    for a in args.archivos:
        ruta = next((r for r in (os.path.join(raiz, a), os.path.join(raiz, "00_inbox", a)) if os.path.isfile(r)), None)
        real = os.path.realpath(ruta) if ruta else None
        if not real or not real.startswith(inbox + os.sep):
            print("No está en 00_inbox/, y no moví nada: %s" % a)
            sys.exit(2)
        if real not in vistos:
            vistos.add(real)
            salen.append(ruta)
    destino = os.path.join(raiz, rel)
    os.makedirs(destino, exist_ok=True)
    with bloqueo(raiz):  # dos agentes no eligen el mismo nombre libre ni mueven dos veces un archivo
        for ruta in salen:
            nombre = os.path.basename(ruta)
            if not os.path.isfile(ruta):
                print("%s ya no está en el inbox: otro agente lo sacó." % nombre)
                continue
            final = nombre_libre(destino, nombre)
            os.rename(ruta, os.path.join(destino, final))
            print('%s -> %s/%s%s' % (nombre, rel, final, " (ya había otro %s: el origen de sus notas es \"%s (inbox, %s)\")"
                                     % (nombre, final, hoy()) if final != nombre else ""))
            carpeta = os.path.realpath(os.path.dirname(ruta))
            while carpeta.startswith(inbox + os.sep) and not [x for x in os.listdir(carpeta) if x.lower() not in IGNORAR]:
                for x in os.listdir(carpeta):
                    os.remove(os.path.join(carpeta, x))
                os.rmdir(carpeta)
                carpeta = os.path.dirname(carpeta)


# ----------------------------------------------------------------- bitácora

CABECERA = "# Bitácora\n\nQué se hizo en cada sesión, quién lo hizo y qué sigue. Lo más reciente va al final.\n"
RE_ENTRADA = re.compile(r"^- (\d{2}:\d{2}) · (.+)$")
RE_HANDOFF = re.compile(r"^### (\d{2}:\d{2}) · Handoff · (.+)$")
RE_DIA = re.compile(r"^## (\d{4}-\d{2}-\d{2})\s*$")


def agente_de(args):
    """El agente que firma junto al autor: --agente, si no BRAINME_AGENTE (la fija un harness al lanzar
    cada agente) y, si no, Claude Code cuando corre ahí. Sin ninguno, solo firma el autor."""
    nombre = args.agente or os.environ.get("BRAINME_AGENTE") or ("Claude Code" if os.environ.get("CLAUDECODE") == "1" else "")
    return " ".join(nombre.replace("·", " ").split())


def entradas_bitacora(texto):
    """Lista de entradas: {fecha, hora, tipo, linea, bloque}."""
    entradas, fecha, actual, prev = [], "", None, ""
    for linea in (texto or "").split("\n"):
        m_dia, m_ent, m_hand = RE_DIA.match(linea), RE_ENTRADA.match(linea), RE_HANDOFF.match(linea)
        if m_dia:
            actual = None
            fecha = m_dia.group(1)
        elif m_hand:
            actual = {"fecha": fecha, "hora": m_hand.group(1), "tipo": "handoff",
                      "linea": "Handoff · " + m_hand.group(2), "bloque": [linea]}
            entradas.append(actual)
        elif m_ent and (actual is None or (prev == "" and " · " in m_ent.group(2))):
            actual = None
            entradas.append({"fecha": fecha, "hora": m_ent.group(1), "tipo": "entrada", "linea": m_ent.group(2),
                             "bloque": [linea]})
        elif actual is not None:
            actual["bloque"].append(linea)
        prev = linea.strip()
    return entradas


def cmd_bitacora(args):
    raiz = os.path.abspath(args.raiz)
    ruta = os.path.join(raiz, BITACORA)
    texto = leer_texto(ruta) or ""
    entradas = entradas_bitacora(texto)
    if args.ultimas is not None:
        if args.ultimas <= 0:
            print("--ultimas necesita un número mayor que 0.")
            sys.exit(2)
        for e in entradas[-args.ultimas:]:
            print("%s %s · %s" % (e["fecha"], e["hora"], e["linea"]))
        if not entradas:
            print("Bitácora: sin entradas todavía.")
        return
    if args.handoff_ultimo:
        handoffs = [e for e in entradas if e["tipo"] == "handoff"]
        if not handoffs:
            print("No hay handoffs en la bitácora.")
            sys.exit(1)
        e = handoffs[-1]
        print("Handoff del %s %s\n" % (e["fecha"], e["hora"]) + "\n".join(e["bloque"][1:]).strip())
        return
    autor = leer_config().get("autor")
    if not autor:
        print('Falta el autor: pregúntale su nombre al usuario y corre brainme autor "Nombre".')
        sys.exit(2)
    if not args.texto and not args.handoff:
        print('Uso: brainme bitacora "qué se hizo" [--sigue "qué sigue"] | --handoff <archivo> | --ultimas N')
        sys.exit(2)
    if args.handoff:
        cuerpo = (leer_texto(os.path.join(raiz, args.handoff)) or "").strip()
        if not cuerpo:
            print("No encuentro el handoff en %s." % args.handoff)
            sys.exit(2)
    agente = agente_de(args)
    firma = autor + (" con " + agente if agente else "")
    with bloqueo(raiz):  # se relee con el bloqueo: otro agente pudo anotar mientras tanto
        texto = leer_texto(ruta) or ""
        entradas = entradas_bitacora(texto)
        hora = datetime.datetime.now().strftime("%H:%M")
        nuevo = texto if texto.strip() else CABECERA
        dias = [m.group(1) for m in map(RE_DIA.match, nuevo.split("\n")) if m]
        if not dias or dias[-1] != hoy():
            nuevo = nuevo.rstrip("\n") + "\n\n## %s\n" % hoy()
        if args.handoff:
            nuevo = nuevo.rstrip("\n") + "\n\n### %s · Handoff · %s\n\n%s\n" % (hora, firma, cuerpo)
            print("Handoff guardado en %s: %s %s" % (BITACORA, hoy(), hora))
        else:
            linea = " ".join(args.texto.split()) + (" **Sigue:** " + " ".join(args.sigue.split()) if args.sigue else "")
            ultima = nuevo.rstrip("\n").split("\n")[-1]
            sep = "\n" if RE_ENTRADA.match(ultima) and entradas and entradas[-1]["tipo"] == "entrada" else "\n\n"
            nuevo = nuevo.rstrip("\n") + sep + "- %s · %s · %s\n" % (hora, firma, linea)
            print("Bitácora: %s %s · %s" % (hoy(), hora, linea))
        escribir(ruta, nuevo)
    # Es lo último de cada flujo: aquí sale lo que quedó por corregir y si el tablero sigue igual
    ruta_tablero = os.path.join(raiz, TABLERO)
    if os.path.exists(ruta_tablero) and datetime.date.fromtimestamp(os.path.getmtime(ruta_tablero)).isoformat() != hoy():
        paso = proximo_paso(raiz)
        print("Tablero sin cambios hoy.%s Si lo hecho resuelve un paso o cambia el plan, actualízalo (y su fecha)."
              % (" Próximo paso: %s." % paso.rstrip(".") if paso else ""))
    if RE_PROYECTO.search(instrucciones(raiz)):
        p = Proyecto(raiz)
        lineas = problemas_de(p, de_hoy(p), hoy=True)
        if lineas:
            print("Antes de terminar, corrige:\n" + "\n".join(lineas))


# ------------------------------------------------------------------ ordenar

def cmd_ordenar(args):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import ordenar
    ordenar.ejecutar(args)


# --------------------------------------------------------------------- main

def main():
    resto = sys.argv[1:]
    while resto[:1] and (resto[0].startswith("--raiz") or resto[0].startswith("--proyecto") or resto[0] == "-p"):
        resto = resto[1 if "=" in resto[0] else 2:]
    if resto[:1] and resto[0] in VIEJOS:
        print("En brainme %s no existe «%s»: usa %s." % (VERSION.split(".")[0], resto[0], VIEJOS[resto[0]]))
        sys.exit(2)
    ap = argparse.ArgumentParser(prog="brainme", description="La herramienta del skill brainme.")
    ap.add_argument("--raiz", default=".", help="carpeta del proyecto (por defecto, la actual)")
    ap.add_argument("-p", "--proyecto", help="en un multiproyecto, nombre, año/nombre, prefijo o contexto general")
    ap.add_argument("--version", action="version", version="brainme " + VERSION)
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("crear", help="lo mínimo de un proyecto: inbox, tablero, AGENTS.md y CLAUDE.md")
    s.add_argument("carpeta", nargs="?", help="dentro de una carpeta multiproyecto, desde su raíz")
    s.add_argument("--trata", help="de qué trata, en una o dos frases")
    s.add_argument("--prefijo", help="prefijo de las notas de un proyecto de una carpeta multiproyecto")
    s.add_argument("--multiproyecto", action="store_true", help="convierte esta carpeta en multiproyecto")
    s.add_argument("--general", help="carpeta del contexto general (por defecto, general)")
    s.set_defaults(fn=cmd_crear)

    s = sub.add_parser("adaptar", help="adapta un proyecto o multiproyecto de Claude Code a brainme 5")
    s.add_argument("--revisar", action="store_true", help="muestra qué cambiaría, sin escribir nada")
    s.add_argument("--trata", help="de qué trata (si el proyecto todavía no tenía sección ## brainme)")
    s.set_defaults(fn=cmd_adaptar)

    s = sub.add_parser("autor", help="quién firma la bitácora en este computador")
    s.add_argument("nombre", nargs="?")
    s.set_defaults(fn=cmd_autor)

    sub.add_parser("estado", help="para ponerse al día").set_defaults(fn=cmd_estado)

    s = sub.add_parser("cambia", help="reemplaza un dato, anota el anterior en historial.md y dice dónde sigue")
    s.add_argument("antes", help="lo que dice hoy, tal como está escrito y una sola vez")
    s.add_argument("ahora", help='lo que pasa a decir ("" para quitarlo)')
    s.add_argument("--origen", required=True, help="quién lo dijo o qué documento, y cuándo")
    s.add_argument("--en", metavar="NOTA", help="la nota que tiene el dato (por defecto, el tablero)")
    s.add_argument("--busca", metavar="VALOR", help="el valor corto que hay que rastrear, si «antes» es una frase")
    s.add_argument("--agente", help="quién trabajó con el autor (o BRAINME_AGENTE)")
    s.set_defaults(fn=cmd_cambia)

    s = sub.add_parser("cierra", help="cierra una pregunta con su respuesta y la saca de Dudas abiertas")
    s.add_argument("pregunta", help="el nombre de su nota")
    s.add_argument("--respuesta", required=True, help="la respuesta, en una línea")
    s.add_argument("--origen", required=True, help="quién respondió y cuándo")
    s.add_argument("--agente", help="quién trabajó con el autor (o BRAINME_AGENTE)")
    s.set_defaults(fn=cmd_cierra)

    s = sub.add_parser("donde", help="en qué notas y entregables aparece un valor")
    s.add_argument("valor", nargs="+")
    s.set_defaults(fn=cmd_donde)

    s = sub.add_parser("buscar", help="lo que el tablero y las notas dicen de algo")
    s.add_argument("palabras", nargs="+")
    s.set_defaults(fn=cmd_buscar)

    s = sub.add_parser("leer", help="notas o archivos completos")
    s.add_argument("cosas", nargs="+", metavar="nota-o-archivo")
    s.add_argument("--original", action="store_true", help="también el original de cada nota, una vez")
    s.set_defaults(fn=cmd_leer)

    sub.add_parser("inbox", help="lo que hay en 00_inbox/").set_defaults(fn=cmd_inbox)

    s = sub.add_parser("procesado", help="saca del inbox archivos ya procesados")
    s.add_argument("archivos", nargs="+")
    s.add_argument("--a", help="carpeta de destino, de 01 a 05 (por defecto, el archivo de originales)")
    s.set_defaults(fn=cmd_procesado)

    s = sub.add_parser("guarda-version", help="copia un entregable a .brainme/versiones/ antes de cambiarlo")
    s.add_argument("archivos", nargs="+", metavar="archivo")
    s.add_argument("--mover", action="store_true", help="para una versión antigua que ya sobra")
    s.set_defaults(fn=cmd_guarda_version)

    s = sub.add_parser("comprueba", help="lo escrito hoy, o todo el proyecto con --todo")
    s.add_argument("--todo", action="store_true")
    s.set_defaults(fn=cmd_comprueba)

    s = sub.add_parser("jardin", help="la próxima tanda de notas por revisar contra su original")
    s.add_argument("--hecho", nargs="+", metavar="nota", help="marca estas notas como revisadas")
    s.set_defaults(fn=cmd_jardin)

    s = sub.add_parser("bitacora", help="agrega o muestra entradas de bitacora.md")
    s.add_argument("texto", nargs="?")
    s.add_argument("--sigue")
    s.add_argument("--handoff", metavar="ARCHIVO")
    s.add_argument("--ultimas", type=int)
    s.add_argument("--handoff-ultimo", action="store_true")
    s.add_argument("--agente", help="quién trabajó con el autor: Claude Code, Codex o Antigravity (o BRAINME_AGENTE)")
    s.set_defaults(fn=cmd_bitacora)

    s = sub.add_parser("ordenar", help="ordena una carpeta con avance previo, sin romper enlaces")
    s.add_argument("accion", choices=["inventario", "respaldo", "mover", "deshacer", "wikilinks", "resumenes"])
    s.add_argument("--plan", help="para mover: el plan en JSON")
    s.add_argument("--tabla", action="store_true", help="para inventario: una línea por archivo por ordenar")
    s.add_argument("--registro", help="para deshacer: el registro de un orden anterior")
    s.add_argument("--poner", metavar="ARCHIVO", help="para resumenes: el JSON {nota: resumen} que escribe el ayudante")
    s.set_defaults(fn=cmd_ordenar)

    args = ap.parse_args()
    if args.proyecto:
        args.raiz = resolver_proyecto(args.raiz, args.proyecto)
    args.fn(args)


if __name__ == "__main__":
    main()
