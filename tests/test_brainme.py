"""Pruebas de scripts/brainme.py. No usan Claude: corren el script sobre proyectos de ejemplo
armados en una carpeta temporal.

    python3 -m unittest discover tests
"""

import datetime
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "brainme.py")
HOY = datetime.date.today().isoformat()
with open(SCRIPT, encoding="utf-8") as _f:
    VERSION = _f.read().split('VERSION = "', 1)[1].split('"', 1)[0]


def nota(tipo, resumen, cuerpo, **campos):
    fm = "".join("%s: %s\n" % kv for kv in campos.items())
    return '---\ntipo: %s\nfecha: 2026-01-10\nresumen: "%s"\n%s---\n\n%s\n' % (tipo, resumen, fm, cuerpo) if resumen else \
        "---\ntipo: %s\nfecha: 2026-01-10\n%s---\n\n%s\n" % (tipo, fm, cuerpo)


NOTAS = {
    "01_knowledge/aforo-del-taller.md": nota("conocimiento", "El taller admite 35 personas.",
                                             "Admite 35 personas. Ver [[decision-sala]].",
                                             origen='"acta-octubre.md (inbox, 2026-01-10)"'),
    "01_knowledge/publico-jubilado.md": nota("conocimiento", "Vendrían más jubilados que niños.",
                                             "Sospecha sin comprobar. Ver [[aforo-del-taller]].", certeza="supuesto"),
    "02_decisions/decision-sala.md": nota("decision", "Se usa la sala azul.", "Se usa la sala azul. [[aforo-del-taller]]",
                                          estado="tomada", decidido_por='"la administradora"'),
    "03_open_questions/pregunta-precio.md": nota("pregunta", "¿Cuánto cobrar?", "Falta decidir. [[aforo-del-taller]]",
                                                 estado="abierta", prioridad="alta", quien_puede_responder='"Rosa"'),
    "03_open_questions/pregunta-horario.md": nota("pregunta", "¿Qué horario?", "Sin decidir. [[decision-sala]]",
                                                  estado="abierta", prioridad="baja"),
    "03_open_questions/archive/pregunta-sala.md": nota("pregunta", "¿Qué sala?", "Resuelta en [[decision-sala]].",
                                                       estado="resuelta"),
    ".brainme/inbox-procesado/2026-01-10/acta-octubre.md": "Reunión de octubre.\n- El taller admite 35 personas en la sala azul.\n",
}


def docx(ruta, parrafos):
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("word/document.xml", "<w:document %s><w:body>%s</w:body></w:document>" % (
            w, "".join("<w:p><w:r><w:t>%s</w:t></w:r></w:p>" % p for p in parrafos)))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.raiz = os.path.join(self.tmp.name, "taller")
        os.makedirs(self.raiz)
        self.env = dict(os.environ, XDG_CONFIG_HOME=os.path.join(self.tmp.name, "config"))
        for agente in ("CLAUDECODE", "BRAINME_AGENTE"):  # las pruebas no dependen del agente que las corre
            self.env.pop(agente, None)

    def tearDown(self):
        self.tmp.cleanup()

    def brain(self, *args, codigo=0, raiz=None):
        r = subprocess.run([sys.executable, SCRIPT, "--raiz", raiz or self.raiz] + list(args),
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, codigo, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return r.stdout

    def escribir(self, rel, texto, viejo=True, raiz=None):
        ruta = os.path.join(raiz or self.raiz, rel)
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(texto)
        if viejo:  # escrito antes de hoy
            ayer = time.time() - 3 * 86400
            os.utime(ruta, (ayer, ayer))

    def leer(self, rel, raiz=None):
        with open(os.path.join(raiz or self.raiz, rel), encoding="utf-8") as f:
            return f.read()

    def huellas(self):
        datos = {}
        for d, _, archivos in os.walk(self.raiz):
            for a in archivos:
                with open(os.path.join(d, a), "rb") as f:
                    datos[os.path.relpath(os.path.join(d, a), self.raiz)] = hashlib.sha1(f.read()).hexdigest()
        return datos


class Proyecto(Base):
    def setUp(self):
        super().setUp()
        self.brain("crear", "--trata", "Un taller de lectura inventado")
        self.brain("autor", "Ana P.")
        for rel, texto in NOTAS.items():
            self.escribir(rel, texto)

    def test_crear(self):
        # En una carpeta vacía crea solo lo mínimo, sin pedir nada
        vacia = os.path.join(self.tmp.name, "vacia")
        os.makedirs(vacia)
        self.assertIn("nacen con su primer archivo", self.brain("crear", raiz=vacia))
        self.assertEqual(sorted(x for x in os.listdir(vacia) if x != ".brainme"),
                         ["00_inbox", "AGENTS.md", "CLAUDE.md", "tablero.md"])
        self.assertIn("Notas: 0", self.brain("estado", raiz=vacia))
        self.assertIn("todo en orden", self.brain("comprueba", "--todo", raiz=vacia))
        agents = self.leer("AGENTS.md")
        self.assertIn("## brainme", agents)
        self.assertIn("**De qué trata:** Un taller de lectura inventado", agents)
        self.assertIn("**Versión:** 5.", agents)
        self.assertIn("`tablero.md`: si no lo tienes cargado", agents)
        self.assertEqual(self.leer("CLAUDE.md"), "@AGENTS.md\n@tablero.md\n")  # Claude Code lo importa
        self.assertIn("actualizado: " + HOY, self.leer("tablero.md"))
        # Un AGENTS.md y un CLAUDE.md que ya existían conservan el texto del usuario
        otra = os.path.join(self.tmp.name, "otra")
        self.escribir("AGENTS.md", "# Mío\n\nMis reglas.\n", raiz=otra)
        self.escribir("CLAUDE.md", "Reglas de Claude.\n", raiz=otra)
        self.brain("crear", raiz=otra)
        self.assertTrue(self.leer("AGENTS.md", otra).startswith("# Mío\n\nMis reglas.\n\n## brainme"))
        self.assertEqual(self.leer("CLAUDE.md", otra), "Reglas de Claude.\n\n@AGENTS.md\n@tablero.md\n")
        self.assertIn("lo dejé como estaba", self.brain("crear", raiz=otra))
        self.assertEqual(self.leer("CLAUDE.md", otra).count("@AGENTS.md"), 1)

    def test_proyecto_de_brainme_4(self):
        vieja = os.path.join(self.tmp.name, "vieja")
        self.escribir("CLAUDE.md", "# vieja\n\nMis reglas.\n\n## brainme\n\n**Proyecto:** vieja · **De qué trata:** "
                      "algo\n\nLo vigente del proyecto está en su tablero: @tablero.md\n", raiz=vieja)
        self.assertIn("Proyecto: vieja", self.brain("estado", raiz=vieja))  # se sigue leyendo sin migrar
        self.assertIn("pasé su sección de CLAUDE.md a AGENTS.md", self.brain("crear", raiz=vieja))
        agents = self.leer("AGENTS.md", vieja)
        self.assertTrue(agents.startswith("## brainme\n"))
        self.assertIn("`tablero.md`: si no lo tienes cargado", agents)
        self.assertNotIn("@tablero.md", agents)
        self.assertEqual(self.leer("CLAUDE.md", vieja), "# vieja\n\nMis reglas.\n\n@AGENTS.md\n@tablero.md\n")
        self.assertIn("Proyecto: vieja", self.brain("estado", raiz=vieja))

    def test_autor(self):
        self.assertIn("Autor: Ana P.", self.brain("autor"))
        self.env["XDG_CONFIG_HOME"] = os.path.join(self.tmp.name, "otro")
        self.assertIn("no definido", self.brain("autor"))

    def test_estado(self):
        self.escribir("00_inbox/apuntes.md", "Algo.\n")
        self.brain("bitacora", "Abrí el taller", "--sigue", "Fijar el precio")
        salida = self.brain("estado")
        self.assertIn("Inbox sin procesar: 1 -> apuntes.md", salida)
        self.assertIn("Preguntas abiertas: 2\n  [alta] [[pregunta-precio]] · puede responder: Rosa\n"
                      "  [baja] [[pregunta-horario]]\n", salida)
        self.assertNotIn("pregunta-sala", salida)
        self.assertIn("Últimas decisiones: [[decision-sala]]", salida)
        self.assertIn("por llenar", salida)
        self.assertIn("Última sesión: %s" % HOY, salida)
        self.assertIn("Abrí el taller **Sigue:** Fijar el precio", salida)
        self.assertIn("Notas: 6", salida)
        self.assertIn("no tiene brainme", self.brain("estado", raiz=self.tmp.name))

    def test_buscar(self):
        salida = self.brain("buscar", "salas", "azules")
        self.assertIn("[[decision-sala]]", salida)
        self.assertIn("acta-octubre.md", salida)  # el original ya procesado
        salida = self.brain("buscar", "jubilados")
        self.assertIn("[[publico-jubilado]] [supuesto]", salida)
        self.assertIn("[[pregunta-sala]] [archivada]", self.brain("buscar", "qué sala"))
        self.brain("bitacora", "Hablé con la administradora sobre el aforo")
        self.assertIn("Bitácora (1)", self.brain("buscar", "administradora aforo"))
        varias = self.brain("buscar", "sala, precio")
        self.assertIn("=== sala", varias)
        self.assertIn("=== precio", varias)
        self.assertIn("Dime qué buscar", self.brain("buscar", ",", codigo=2))

    def test_leer(self):
        salida = self.brain("leer", "aforo-del-taller", "[[decision-sala]]", "no-existe")
        self.assertIn("=== 01_knowledge/aforo-del-taller.md", salida)
        self.assertIn("Enlaza: [[decision-sala]]", salida)
        self.assertIn("La enlazan: [[decision-sala]], [[pregunta-precio]], [[publico-jubilado]]", salida)
        self.assertIn("Original: .brainme/inbox-procesado/2026-01-10/acta-octubre.md", salida)
        self.assertIn("No encuentro no-existe", salida)
        self.assertIn("admite 35 personas en la sala azul",
                      self.brain("leer", ".brainme/inbox-procesado/2026-01-10/acta-octubre.md"))
        docx(os.path.join(self.raiz, "04_sources", "contrato.docx"), ["Contrato", "La renta es de 2,350 soles."])
        self.assertIn("La renta es de 2,350 soles.", self.brain("leer", "04_sources/contrato.docx"))

    def test_inbox_muchos_cortos_van_a_subagentes(self):
        for i in range(5):
            self.escribir("00_inbox/acta-%d.md" % i, "palabra " * 2000)
        self.assertIn("Lectura: 5 archivos cortos, 10000 palabras en total: repártelos en 4 subagentes",
                      self.brain("inbox"))
        for i in range(2, 5):
            os.remove(os.path.join(self.raiz, "00_inbox/acta-%d.md" % i))
        self.assertIn("2 archivos cortos, 4000 palabras en total: léelos tú.", self.brain("inbox"))

    def test_inbox_y_procesado(self):
        self.escribir("00_inbox/acta.md", "Reunión.\n")
        self.escribir("00_inbox/largo.txt", "palabra " * 3100)
        self.escribir("00_inbox/plano.pdf", "%PDF")
        docx(os.path.join(self.raiz, "00_inbox", "sub", "estudio.docx"), ["El plazo es el 15 de marzo."])
        salida = self.brain("inbox")
        self.assertIn('00_inbox/acta.md · 1 palabra · origen: "acta.md (inbox, %s)"' % HOY, salida)
        self.assertIn("largo: al lector", salida)
        self.assertIn("pdf: al lector", salida)
        self.assertIn("00_inbox/sub/estudio.docx · 7 palabras", salida)
        # Quién lee qué lo dice el script: pocos cortos los lee la sesión principal
        self.assertIn("Lectura: 2 archivos al lector, a la vez; 2 archivos cortos, 8 palabras en total: léelos tú.",
                      salida)
        self.brain("procesado", "acta.md", "largo.txt")
        self.assertTrue(os.path.isfile(os.path.join(self.raiz, ".brainme/inbox-procesado", HOY, "acta.md")))
        # Otro con el mismo nombre no escribe encima: sale con otro nombre y lo dice
        self.escribir("00_inbox/acta.md", "Otra reunión.\n")
        self.assertIn('origen: "acta-2.md (inbox, %s)"' % HOY, self.brain("inbox"))
        self.assertIn("ya había otro acta.md", self.brain("procesado", "acta.md"))
        self.assertEqual(self.leer(".brainme/inbox-procesado/%s/acta.md" % HOY), "Reunión.\n")
        self.brain("procesado", "plano.pdf", "sub/estudio.docx", "--a", "04_sources")
        self.assertTrue(os.path.isfile(os.path.join(self.raiz, "04_sources/estudio.docx")))
        self.assertFalse(os.path.exists(os.path.join(self.raiz, "00_inbox/sub")))
        self.assertIn("El inbox está vacío", self.brain("inbox"))
        self.assertIn("No está en 00_inbox", self.brain("procesado", "01_knowledge/aforo-del-taller.md", codigo=2))
        self.escribir("00_inbox/x.md", "x\n")
        self.assertIn("--a va a una carpeta", self.brain("procesado", "x.md", "--a", "..", codigo=2))

    def test_comprueba_lo_de_hoy(self):
        self.assertIn("Hoy no se escribió ninguna nota", self.brain("comprueba"))
        self.escribir("01_knowledge/buena.md", nota("conocimiento", "Buena.", "Ver [[aforo-del-taller]] y [[contrato.pdf]].",
                                                    autor='"Ana P."'), viejo=False)
        self.escribir("04_sources/contrato.pdf", "%PDF")
        self.assertIn("Lo escrito hoy está completo (1 nota)", self.brain("comprueba"))
        self.escribir("01_knowledge/sin-resumen.md", nota("conocimiento", "", "Ver [[buena]]."), viejo=False)
        self.escribir("01_knowledge/suelta.md", nota("conocimiento", "Suelta.", "Solo un [[contrato.pdf]] y `[[nada]]`."),
                      viejo=False)
        self.escribir("01_knowledge/rota.md", nota("conocimiento", "Rota.", "Ver [[no-existe]] y [[buena|alias]]."), viejo=False)
        salida = self.brain("comprueba")
        self.assertIn("Sin resumen (1): [[sin-resumen]]", salida)
        self.assertIn("Sin enlace a otra nota (1): [[suelta]]", salida)
        self.assertIn("Con enlaces rotos (1): [[rota]] -> [[no-existe]]", salida)
        self.assertIn("Sin autor (brainme autor) (3): [[rota]], [[sin-resumen]], [[suelta]]", salida)
        self.assertNotIn("aforo-del-taller", salida)  # lo de otros días no se revisa
        # La bitácora lo recuerda al final de cada flujo
        self.assertIn("Antes de terminar, corrige:", self.brain("bitacora", "Guardé notas"))

    def test_comprueba_todo(self):
        self.escribir("01_knowledge/aforo-taller.md", nota("conocimiento", "Aforo.", "[[decision-sala]]"))
        self.escribir("01_knowledge/vieja.md", nota("conocimiento", "", "Sin enlaces."))
        self.escribir("01_knowledge/antigua.md", nota("conocimiento", "", "[[decision-sala]]", description='"Resumen antiguo."'))
        for n in (1, 2):
            self.escribir("05_exports/informe-precios-v%d.md" % n, nota("entregable", "Informe.", "[[decision-sala]]"))
        self.escribir("tablero.md", "---\nactualizado: 2026-01-01\n---\n\n## Objetivo actual\nVer [[no-esta]].\n")
        salida = self.brain("comprueba", "--todo")
        self.assertIn("Sin resumen (1): [[vieja]]", salida)
        self.assertIn("Sin enlace a otra nota (1): [[vieja]]", salida)
        self.assertIn("En el tablero, enlaces rotos: [[no-esta]]", salida)
        self.assertIn("Posibles duplicados (1): [[aforo-del-taller]] y [[aforo-taller]]", salida)
        self.assertIn("Supuestos, por si ya se confirmaron (1): [[publico-jubilado]]", salida)

    def test_campos_de_decisiones_y_preguntas(self):
        self.escribir("02_decisions/decision-precio.md", nota("decision", "Se cobra 20 soles.", "[[pregunta-precio]]",
                                                               estado="tomada", decidido_por='"<persona o instancia>"'))
        self.escribir("02_decisions/decision-horario.md", nota("decision", "Quizá de noche.", "[[pregunta-horario]]",
                                                                estado="propuesta"))
        self.escribir("03_open_questions/pregunta-cupo.md", nota("pregunta", "¿Hay cupo?", "[[aforo-del-taller]]",
                                                                  estado="abierta"))
        salida = self.brain("comprueba", "--todo")
        self.assertIn("Decisiones sin decidido_por (1): [[decision-precio]]", salida)  # el <...> no cuenta
        self.assertIn("Preguntas abiertas sin prioridad (1): [[pregunta-cupo]]", salida)  # la resuelta no
        self.assertNotIn("Sin autor", salida)  # de lo escrito antes no siempre se sabe

    def test_decisiones_que_cambian(self):
        self.escribir("02_decisions/decision-sala-roja.md", nota(
            "decision", "Se usa la sala roja.", "Cambia la sala. [[aforo-del-taller]]", estado="tomada",
            decidido_por='"la administradora"', reemplaza_a='"[[decision-sala]]"'))
        self.assertIn("Decisiones reemplazadas que no dicen estado: revertida (1): [[decision-sala]] (la reemplaza "
                      "[[decision-sala-roja]])", self.brain("comprueba", "--todo"))
        self.assertIn("[[decision-sala]] [reemplazada por [[decision-sala-roja]]]", self.brain("buscar", "sala azul"))
        self.assertIn("La reemplaza: [[decision-sala-roja]]", self.brain("leer", "decision-sala"))
        self.escribir("02_decisions/decision-sala.md", NOTAS["02_decisions/decision-sala.md"].replace(
            "estado: tomada", "estado: revertida"))
        self.assertNotIn("reemplazadas", self.brain("comprueba", "--todo"))
        self.assertIn("[[decision-sala]] [revertida, reemplazada por [[decision-sala-roja]]]",
                      self.brain("buscar", "sala azul"))

    def test_jardin_por_tandas(self):
        salida = self.brain("jardin")
        self.assertIn("Por revisar: 5 notas", salida)  # 01 a 03, sin la archivada
        self.assertLess(salida.index("[[decision-sala]]"), salida.index("[[aforo-del-taller]]"))  # decisiones primero
        self.assertLess(salida.index("[[aforo-del-taller]]"), salida.index("[[publico-jubilado]]"))  # supuestos después
        self.assertIn("[[aforo-del-taller]] · original: .brainme/inbox-procesado/2026-01-10/acta-octubre.md", salida)
        self.assertIn("[[decision-sala]] · sin origen", salida)
        self.assertIn("Notas: 6 · 5 sin revisar contra su original", self.brain("estado"))
        self.assertIn("Por revisar: 3 notas", self.brain("jardin", "--hecho", "decision-sala", "[[aforo-del-taller]]"))
        self.assertNotIn("[[decision-sala]]", self.brain("jardin"))
        # Una nota que cambia vuelve a la lista
        self.escribir("02_decisions/decision-sala.md", NOTAS["02_decisions/decision-sala.md"] + "Otra línea.\n")
        self.assertIn("[[decision-sala]]", self.brain("jardin"))
        self.brain("jardin", "--hecho", "decision-sala", "aforo-del-taller", "publico-jubilado", "pregunta-precio",
                   "pregunta-horario")
        self.assertIn("Por revisar: 0 notas", self.brain("jardin"))
        self.assertNotIn("sin revisar", self.brain("estado"))

    def test_leer_con_original(self):
        salida = self.brain("leer", "--original", "aforo-del-taller", "aforo-del-taller")
        self.assertEqual(salida.count("=== .brainme/inbox-procesado/2026-01-10/acta-octubre.md"), 1)
        self.assertIn("· original de [[aforo-del-taller]]", salida)
        self.assertIn("admite 35 personas en la sala azul", salida)
        self.assertNotIn("sala azul.\n", self.brain("leer", "aforo-del-taller"))  # sin --original, solo la ruta

    def test_texto_de_la_plantilla(self):
        plantilla = self.leer(os.path.join(os.path.dirname(SCRIPT), "..", "templates", "note.md"))
        a_medias = plantilla.replace("<conocimiento | decision | pregunta>", "conocimiento").replace(
            "<AAAA-MM-DD>", HOY).replace("<la idea en una o dos frases>", "Algo.") + "Ver [[aforo-del-taller]].\n"
        self.escribir("01_knowledge/a-medias.md", a_medias, viejo=False)
        self.escribir("01_knowledge/con-signos.md", nota("conocimiento", "Mide <3 metros> de alto.",
                                                          "Ver [[aforo-del-taller]]. Escribe a <ana@correo.pe>.",
                                                          autor='"Ana P."'), viejo=False)
        salida = self.brain("comprueba")
        self.assertIn("Con texto de la plantilla sin llenar ni borrar (2): [[a-medias]], [[con-signos]]", salida)
        self.escribir("01_knowledge/con-signos.md", nota("conocimiento", "Mide 3 metros de alto.",
                                                          "Ver [[aforo-del-taller]]. Escribe a <ana@correo.pe>.",
                                                          autor='"Ana P."'), viejo=False)
        self.assertIn("(1): [[a-medias]]", self.brain("comprueba"))  # el <...> del cuerpo no es plantilla

    def test_tablero_largo(self):
        self.escribir("tablero.md", "---\nactualizado: 2026-01-01\n---\n\n" + "".join("- paso %d\n" % i for i in range(205)))
        self.assertIn("El tablero tiene 205 líneas y 615 palabras (máximo 200 y 2500)", self.brain("comprueba", "--todo"))

    TABLERO = ("---\ntipo: tablero\nactualizado: 2026-01-01\n---\n\n# Tablero\n\n## Lo vigente\n"
               "- WhatsApp de inscripción: 933 197 191 (Rosa, 2026-01-01)\n- La sesión dura 4 horas\n"
               "- El local abre 24 horas\n\n## Dudas abiertas\n- ¿Quién paga el local? · frena: el presupuesto\n\n"
               "## Próximos pasos\n- Llamar a Rosa\n")

    def test_cambia_un_dato_en_su_casa(self):
        self.escribir("tablero.md", self.TABLERO)
        self.escribir("01_knowledge/inscripcion.md", nota("conocimiento", "Cómo inscribirse.",
                                                           "Escribe al 933197191. [[tablero]]", autor='"Ana P."'))
        self.escribir("05_exports/versiones/afiche-v1.md", "933 197 191\n")
        self.escribir("05_exports/afiche.html", "<style>x</style><b>933 197</b> 191\n")
        docx(os.path.join(self.raiz, "05_exports", "carta.docx"), ["Escribe al 933 197 191."])
        self.escribir("05_exports/carta.pdf", "x")
        salida = self.brain("cambia", "933 197 191", "946 539 933", "--origen", "Rosa, 2026-12-10")
        tablero = self.leer("tablero.md")
        self.assertIn("- WhatsApp de inscripción: 946 539 933 (Rosa, 2026-12-10)\n", tablero)  # firma quien lo cambió
        self.assertNotIn("933 197 191", tablero)
        self.assertIn("actualizado: " + HOY, tablero)
        historial = self.leer("historial.md")
        self.assertIn("Antes: WhatsApp de inscripción: 933 197 191", historial)
        self.assertIn("Ahora: WhatsApp de inscripción: 946 539 933", historial)
        self.assertIn("Origen: Rosa, 2026-12-10", historial)
        for sigue in ("01_knowledge/inscripcion.md (1)", "05_exports/afiche.html (1)", "05_exports/carta.docx (1)", "1 PDF"):
            self.assertIn(sigue, salida)
        self.assertNotIn("versiones", salida)
        self.assertNotIn("  tablero.md", salida)
        # En una nota, y el historial conserva los dos cambios bajo un solo día
        self.brain("cambia", "933197191", "946 539 933", "--en", "[[inscripcion]]", "--origen", "Rosa, 2026-12-10")
        self.assertIn("946 539 933", self.leer("01_knowledge/inscripcion.md"))
        self.assertEqual(self.leer("historial.md").count("## " + HOY), 1)
        # El texto nuevo llega sin firma: la pone el origen
        self.brain("cambia", "946 539 933 (Rosa, 2026-12-10)", "911 111 111", "--origen", "Luis, 2026-12-12")
        self.assertIn("- WhatsApp de inscripción: 911 111 111 (Luis, 2026-12-12)\n", self.leer("tablero.md"))
        # Quitar un punto entero
        self.brain("cambia", "- El local abre 24 horas", "", "--origen", "Rosa, hoy")
        self.assertIn("- La sesión dura 4 horas\n\n## Dudas", self.leer("tablero.md"))
        self.assertIn("Ahora: (se quitó)", self.leer("historial.md"))

    def test_un_entregable_no_lleva_ficha(self):
        self.escribir("05_exports/propuesta-v1.md", "# Propuesta\n\nTexto.\n\n%% Sustento: [[tablero]] %%\n")
        self.assertNotIn("propuesta-v1", self.brain("comprueba"))

    def test_cambia_no_adivina(self):
        self.escribir("tablero.md", self.TABLERO)
        antes = self.huellas()
        self.assertIn("está 2 veces", self.brain("cambia", "4 horas", "5 horas", "--origen", "x", codigo=2))
        self.assertIn("está 0 veces", self.brain("cambia", "no está", "algo", "--origen", "x", codigo=2))
        self.brain("cambia", "4 horas", "5 horas", codigo=2)  # sin origen no hay cambio
        self.assertIn("No encuentro la nota", self.brain("cambia", "a", "b", "--en", "nada", "--origen", "x", codigo=2))
        despues = self.huellas()
        despues.pop(os.path.join(".brainme", "bloqueo"), None)
        self.assertEqual(antes, despues)

    def test_donde_y_buscar_miran_el_tablero(self):
        self.escribir("tablero.md", self.TABLERO)
        salida = self.brain("donde", "4 horas")
        self.assertIn("tablero.md (1)", salida)  # 24 horas no cuenta
        self.assertIn("no aparece", self.brain("donde", "999"))
        self.assertIn("En el tablero, lo vigente (1):\n  - WhatsApp de inscripción", self.brain("buscar", "whatsapp"))
        estado = self.brain("estado")
        self.assertIn("Dudas abiertas en el tablero: 1\n  - ¿Quién paga el local?", estado)
        self.assertNotIn("sigue repartido", estado)

    def test_busca_y_lee_los_originales(self):
        os.makedirs(os.path.join(self.raiz, "04_sources"), exist_ok=True)
        docx(os.path.join(self.raiz, "04_sources", "contrato.docx"), ["El arriendo del quiosco vence en marzo."])
        self.escribir("04_sources/plano.pdf", "x")
        salida = self.brain("buscar", "arriendo quiosco")
        self.assertIn("En las fuentes (1):\n  04_sources/contrato.docx", salida)
        self.assertIn("No busqué dentro de 1 PDF", salida)
        self.assertIn("El arriendo del quiosco", self.brain("leer", "contrato.docx"))  # por su solo nombre
        self.assertIn(".brainme/inbox-procesado/2026-01-10/acta-octubre.md", self.brain("leer", "acta-octubre.md"))

    def test_antigravity_recibe_el_tablero(self):
        self.assertEqual(self.leer("AGENTS.md").count("@[tablero](tablero.md)"), 1)
        # Un proyecto 5.1, sin la línea que lo incluye, la gana al adaptarse, y una sola vez
        self.escribir("AGENTS.md", self.leer("AGENTS.md").replace("\n\n@[tablero](tablero.md)", ""))
        self.brain("adaptar")
        self.brain("adaptar")
        self.assertEqual(self.leer("AGENTS.md").count("@[tablero](tablero.md)"), 1)
        self.assertNotIn("Antigravity corta", self.brain("comprueba"))
        self.escribir("AGENTS.md", self.leer("AGENTS.md") + "ñ" * 12000)
        self.assertIn("Antigravity corta en 24000", self.brain("comprueba"))

    def test_cierra_una_pregunta(self):
        self.escribir("tablero.md", self.TABLERO.replace("## Dudas abiertas\n", "## Dudas abiertas\n- ¿Precio? [[pregunta-precio]]\n"
                      "- ¿Y estas? [[pregunta-horario]], [[pregunta-cupo]]\n", 1))
        self.assertIn("Preguntas abiertas: 2, 0 sin lugar en el tablero\n", self.brain("estado"))
        salida = self.brain("cierra", "[[pregunta-precio]]", "--respuesta", "Es gratis", "--origen", "Rosa, 2026-12-10")
        self.assertIn("salió de Dudas abiertas", salida)
        self.assertFalse(os.path.exists(os.path.join(self.raiz, "03_open_questions/pregunta-precio.md")))
        cerrada = self.leer("03_open_questions/archive/pregunta-precio.md")
        self.assertIn("estado: resuelta", cerrada)
        self.assertIn("**Respuesta** (Rosa, 2026-12-10): Es gratis", cerrada)
        self.assertNotIn("¿Precio?", self.leer("tablero.md"))
        self.assertIn("¿Quién paga el local?", self.leer("tablero.md"))
        self.assertIn("Ahora: Cerrada: Es gratis", self.leer("historial.md"))
        # Una línea con varias preguntas no se borra; una nota que no es pregunta no se cierra
        self.assertIn("corrige esa línea", self.brain("cierra", "pregunta-horario", "--respuesta", "x", "--origen", "x"))
        self.assertIn("¿Y estas?", self.leer("tablero.md"))
        self.brain("cierra", "decision-sala", "--respuesta", "x", "--origen", "x", codigo=2)

    def test_avisa_lo_que_quedo_fuera_del_tablero(self):
        self.escribir("tablero.md", self.TABLERO)
        self.escribir("03_open_questions/pregunta-local.md", nota("pregunta", "¿Quién paga?", "[[aforo-del-taller]]", estado="abierta"))
        self.escribir("03_open_questions/pregunta-vieja.md", nota("pregunta", "¿Ya?", "[[aforo-del-taller]]", estado="resuelta"))
        fuera = [l for l in self.brain("comprueba", "--todo").split("\n") if "que el tablero no enlaza" in l][0]
        self.assertIn("[[pregunta-local]]", fuera)
        self.assertIn("[[decision-sala]]", fuera)
        self.assertNotIn("pregunta-vieja", fuera)
        self.escribir("tablero.md", self.TABLERO.replace("## Lo vigente\n", "## Lo vigente\n- Sin fuente alguna\n- Local [[pregunta-local]]\n", 1))
        salida = self.brain("comprueba", "--todo")
        fuera = [l for l in salida.split("\n") if "que el tablero no enlaza" in l][0]
        self.assertNotIn("pregunta-local", fuera)
        self.assertIn("puntos vigentes sin fecha ni nota (3): Sin fuente alguna; La sesión dura 4 horas", salida)

    def test_avisa_lo_repartido_y_la_historia_larga(self):
        self.escribir("tablero.md", "---\nactualizado: 2026-01-01\n---\n\n## Objetivo actual\nAlgo.\n")
        self.assertIn("references/compactar.md", self.brain("estado"))
        self.escribir("01_knowledge/contexto.md", nota("conocimiento", "Contexto.", "Corto. [[tablero]]\n\n"
                                                        "## Actualizaciones\n- 2026-01-01: " + "algo " * 400))
        self.assertIn("por compactar (1): [[contexto]] (402 de 406 palabras)", self.brain("comprueba", "--todo"))

    def test_buscar_pone_lo_vigente_primero(self):
        self.escribir("02_decisions/decision-sala-roja.md", nota(
            "decision", "Se usa la sala roja.", "Cambia la sala. [[aforo-del-taller]]", estado="tomada",
            decidido_por='"la administradora"', reemplaza_a='"[[decision-sala]]"'))
        salida = self.brain("buscar", "sala")
        self.assertLess(salida.index("[[decision-sala-roja]]"), salida.index("[[decision-sala]] [reemplazada"))

    def test_bitacora(self):
        self.env["XDG_CONFIG_HOME"] = os.path.join(self.tmp.name, "sin-autor")
        self.assertIn("Falta el autor", self.brain("bitacora", "Algo", codigo=2))
        self.env["XDG_CONFIG_HOME"] = os.path.join(self.tmp.name, "config")
        ayer = time.time() - 86400
        os.utime(os.path.join(self.raiz, "tablero.md"), (ayer, ayer))
        salida = self.brain("bitacora", "Procesé el inbox", "--sigue", "Llamar a Rosa")
        self.assertIn("Tablero sin cambios hoy", salida)
        os.utime(os.path.join(self.raiz, "tablero.md"))
        self.assertNotIn("Tablero", self.brain("bitacora", "Otra cosa"))
        texto = self.leer("bitacora.md")
        self.assertIn("## %s\n\n- " % HOY, texto)
        self.assertIn("· Ana P. · Procesé el inbox **Sigue:** Llamar a Rosa\n- ", texto)
        self.escribir(".brainme/handoff.md", "**Objetivo:** probar.\n**Siguiente paso:** uno.")
        self.assertIn("Handoff guardado", self.brain("bitacora", "--handoff", ".brainme/handoff.md"))
        self.assertIn("**Siguiente paso:** uno.", self.brain("bitacora", "--handoff-ultimo"))
        self.assertIn("Handoff · Ana P.", self.brain("bitacora", "--ultimas", "1"))
        self.assertEqual(self.leer("bitacora.md").count("## %s" % HOY), 1)

    def test_bitacora_firma_el_agente(self):
        self.brain("bitacora", "Sin agente")
        self.env["BRAINME_AGENTE"] = "Codex"  # lo fija un harness al lanzar cada agente
        self.brain("bitacora", "Desde un harness")
        self.brain("bitacora", "Con la opción", "--agente", "Antigravity")
        self.env.pop("BRAINME_AGENTE")
        self.env["CLAUDECODE"] = "1"
        self.escribir(".brainme/handoff.md", "**Siguiente paso:** uno.")
        self.brain("bitacora", "--handoff", ".brainme/handoff.md")
        texto = self.leer("bitacora.md")
        self.assertIn("· Ana P. · Sin agente", texto)
        self.assertIn("· Ana P. con Codex · Desde un harness", texto)
        self.assertIn("· Ana P. con Antigravity · Con la opción", texto)
        self.assertIn("· Handoff · Ana P. con Claude Code", texto)
        self.assertIn("Ana P. con Codex · Desde un harness", self.brain("bitacora", "--ultimas", "3"))

    def test_varios_agentes_a_la_vez(self):
        # Claude Code, Codex y Antigravity anotan al mismo tiempo: no se pierde ninguna entrada
        procesos = [subprocess.Popen([sys.executable, SCRIPT, "--raiz", self.raiz, "bitacora", "Entrada %d" % i,
                                      "--agente", "agente-%d" % i], stdout=subprocess.DEVNULL, env=self.env)
                    for i in range(12)]
        self.assertEqual([p.wait() for p in procesos], [0] * 12)
        texto = self.leer("bitacora.md")
        for i in range(12):
            self.assertIn("con agente-%d · Entrada %d" % (i, i), texto)
        self.assertEqual(texto.count("## %s" % HOY), 1)
        self.assertEqual([a for a in os.listdir(self.raiz) if a.endswith(".tmp")], [])
        # Dos agentes sacan del inbox archivos con el mismo nombre: ninguno pisa al otro
        for i in range(6):
            self.escribir("00_inbox/c%d/acta.md" % i, "Acta %d.\n" % i)
        procesos = [subprocess.Popen([sys.executable, SCRIPT, "--raiz", self.raiz, "procesado", "c%d/acta.md" % i],
                                     stdout=subprocess.DEVNULL, env=self.env) for i in range(6)]
        self.assertEqual([p.wait() for p in procesos], [0] * 6)
        salieron = os.listdir(os.path.join(self.raiz, ".brainme/inbox-procesado", HOY))
        self.assertEqual(len([a for a in salieron if a.startswith("acta")]), 6)

    def test_leer_y_revisar_no_cambian_nada(self):
        self.escribir("00_inbox/acta.md", "Reunión.\n")
        antes = self.huellas()
        for args in (["estado"], ["buscar", "sala"], ["leer", "aforo-del-taller"], ["comprueba"], ["comprueba", "--todo"],
                     ["inbox"], ["bitacora", "--ultimas", "3"], ["autor"]):
            self.brain(*args)
        self.assertEqual(self.huellas(), antes)

    def test_comandos_viejos(self):
        for viejo, nuevo in (("texto", "brainme leer"), ("verificar", "comprueba --todo"), ("guia", "references/"),
                             ("inventario", "brainme ordenar inventario"), ("mover", "brainme ordenar mover")):
            salida = self.brain(viejo, "x", codigo=2)
            self.assertIn("En brainme 5", salida)
            self.assertIn(nuevo, salida)

    def test_regresiones_proyecto(self):
        # 1) Colisión entre 00_inbox/ y 01_knowledge/: leer y jardin apuntan a la nota, no al inbox
        self.escribir("00_inbox/aforo-del-taller.md", "Borrador viejo en el inbox.\n")
        self.assertIn("=== 01_knowledge/aforo-del-taller.md", self.brain("leer", "aforo-del-taller"))
        self.brain("jardin", "--hecho", "aforo-del-taller")
        self.assertNotIn("[[aforo-del-taller]]", self.brain("jardin"))
        os.remove(os.path.join(self.raiz, "00_inbox/aforo-del-taller.md"))

        # 2) Últimas decisiones omite revertidas y usa fecha del frontmatter
        self.escribir("02_decisions/decision-sala-roja.md", nota(
            "decision", "Se usa la sala roja.", "[[aforo-del-taller]]", estado="tomada",
            decidido_por='"la administradora"', reemplaza_a='"[[decision-sala]]"').replace("2026-01-10", "2026-02-20"))
        self.escribir("02_decisions/decision-sala.md", NOTAS["02_decisions/decision-sala.md"].replace(
            "estado: tomada", "estado: revertida"), viejo=False)
        estado = self.brain("estado")
        self.assertIn("Últimas decisiones: [[decision-sala-roja]] (2026-02-20)", estado)
        self.assertNotIn("[[decision-sala]]", estado.split("Últimas decisiones:")[1].split("\n")[0])

        # 3) jardin cita entre comillas los nombres con espacios
        self.escribir("01_knowledge/precio por uso.md", nota("conocimiento", "Precio.", "[[decision-sala-roja]]"))
        salida_jardin = self.brain("jardin")
        self.assertIn("'precio por uso'", salida_jardin)

        # 4) procesado deduplica argumentos repetidos e inbox distingue homónimos en subcarpetas
        self.escribir("00_inbox/dup.md", "hola\n")
        self.assertIn("dup.md -> .brainme/inbox-procesado/", self.brain("procesado", "dup.md", "00_inbox/dup.md"))
        self.escribir("00_inbox/s1/acta.md", "uno\n")
        self.escribir("00_inbox/s2/acta.md", "dos\n")
        salida_inbox = self.brain("inbox")
        self.assertIn('00_inbox/s1/acta.md · 1 palabra · origen: "acta.md (inbox, %s)"' % HOY, salida_inbox)
        self.assertIn('00_inbox/s2/acta.md · 1 palabra · origen: "acta-2.md (inbox, %s)"' % HOY, salida_inbox)

        # 5) .docx con <w:sdt>, .rtf con aviso de textutil y .txt en Windows-1252 / binario
        w_ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        doc_sdt = os.path.join(self.raiz, "04_sources", "sdt.docx")
        os.makedirs(os.path.dirname(doc_sdt), exist_ok=True)
        with zipfile.ZipFile(doc_sdt, "w") as z:
            z.writestr("word/document.xml",
                       '<w:document %s><w:body><w:sdt><w:sdtContent><w:p><w:r><w:t>Plazo 15 mayo</w:t></w:r></w:p>'
                       '</w:sdtContent></w:sdt></w:body></w:document>' % w_ns)
        self.assertIn("Plazo 15 mayo", self.brain("leer", "04_sources/sdt.docx"))
        self.escribir("00_inbox/nota.rtf", r"{\rtf1\ansi Hola\par}")
        with open(os.path.join(self.raiz, "00_inbox", "latin.txt"), "wb") as f:
            f.write("Reunión de planificación: año 2026.\n".encode("cp1252"))
        with open(os.path.join(self.raiz, "00_inbox", "binario.txt"), "wb") as f:
            f.write(b"\xff\xfe\x00\x00binario")
        inbox_fmt = self.brain("inbox")
        self.assertIn("00_inbox/nota.rtf · rtf: al lector", inbox_fmt)
        self.assertIn("00_inbox/latin.txt · 5 palabras", inbox_fmt)
        self.assertIn("00_inbox/binario.txt · txt: no es texto legible", inbox_fmt)
        self.assertIn("textutil", self.brain("leer", "00_inbox/nota.rtf"))
        self.assertIn("Reunión de planificación", self.brain("leer", "00_inbox/latin.txt"))

        # 6) Placeholder multilínea del cuerpo de templates/note.md detectado por comprueba
        self.escribir("01_knowledge/wikilinks.md", nota("conocimiento", "W.", "[[decision-sala-roja]]", autor='"Ana P."'),
                      viejo=False)
        self.escribir("01_knowledge/cuerpo-plantilla.md",
                      nota("conocimiento", "Resumen.",
                           "<La idea, con lo necesario para entenderla sin abrir el original, enlazada a otras notas\n"
                           "con [[wikilinks]]. En una decisión, también por qué y qué se descartó. En una pregunta,\n"
                           "por qué importa y qué la resolvería.>", autor='"Ana P."'), viejo=False)
        self.assertIn("Con texto de la plantilla sin llenar ni borrar (1): [[cuerpo-plantilla]]", self.brain("comprueba"))

        # 7) Bitácora: --ultimas 0 se valida y el handoff no se trunca por viñetas '- HH:MM · ...'
        self.assertIn("mayor que 0", self.brain("bitacora", "--ultimas", "0", codigo=2))
        self.escribir(".brainme/handoff.md", "**Objetivo:** seguir.\n- 10:00 · Reunión\n**Siguiente paso:** enviar.\n")
        self.brain("bitacora", "--handoff", ".brainme/handoff.md")
        self.assertIn("**Siguiente paso:** enviar.", self.brain("bitacora", "--handoff-ultimo"))
        self.brain("bitacora", "Retomé el trabajo")
        self.assertIn("**Siguiente paso:** enviar.", self.brain("bitacora", "--handoff-ultimo"))
        self.assertIn("Retomé el trabajo", self.brain("bitacora", "--ultimas", "1"))


class Multiproyecto(Base):
    def setUp(self):
        super().setUp()
        self.brain("crear", "--multiproyecto", "--trata", "Un estudio inventado")
        self.brain("autor", "Ana P.")

    def test_crear(self):
        agents = self.leer("AGENTS.md")
        self.assertIn("## brainme · multiproyecto", agents)
        self.assertIn("**Contexto general:** `general/`", agents)
        self.assertIn("**De qué trata:** Un estudio inventado", agents)
        self.assertEqual(self.leer("CLAUDE.md"), "@AGENTS.md\n")
        self.assertIn("## brainme\n", self.leer("general/AGENTS.md"))
        self.assertIn("sus reglas comunes están en `../AGENTS.md`", self.leer("general/AGENTS.md"))
        self.assertIn("Un proyecto de una carpeta multiproyecto necesita --prefijo",
                      self.brain("crear", "proyectos/2026/acme", codigo=2))
        self.assertIn("cada proyecto va en proyectos/<proyecto> o proyectos/<año>/<proyecto>",
                      self.brain("crear", "acme", codigo=2))
        self.assertIn("cada proyecto va en proyectos/<proyecto>", self.brain("crear", "proyectos/2026", codigo=2))
        self.brain("crear", "proyectos/2026/acme", "--prefijo", "acme", "--trata", "Precios de Acme")
        ficha = self.leer("proyectos/2026/acme/AGENTS.md")
        self.assertIn("- **Estado:** activo\n- **Prefijo de notas:** `acme-`", ficha)
        self.assertIn("están en `../../../AGENTS.md`", ficha)  # Codex y Antigravity no leen la carpeta de arriba
        # También sin subcarpeta de año: proyectos/<proyecto>/
        self.brain("crear", "proyectos/beta", "--prefijo", "bet", "--trata", "Producto Beta")
        ficha_beta = self.leer("proyectos/beta/AGENTS.md")
        self.assertIn("- **Estado:** activo\n- **Prefijo de notas:** `bet-`", ficha_beta)
        self.assertIn("están en `../../AGENTS.md`", ficha_beta)
        self.assertIn("ya es multiproyecto", self.brain("crear", "--multiproyecto"))

    def test_panorama_y_proyecto(self):
        self.brain("crear", "proyectos/2026/acme", "--prefijo", "acme-", "--trata", "Precios de Acme")
        self.brain("crear", "proyectos/2025/viejo", "--prefijo", "viejo-")
        p = os.path.join(self.raiz, "proyectos/2026/acme")
        ficha = self.leer("proyectos/2025/viejo/AGENTS.md").replace("**Estado:** activo", "**Estado:** cerrado 2025-12-01")
        self.escribir("proyectos/2025/viejo/AGENTS.md", ficha)
        self.brain("bitacora", "Abrí el proyecto", "--sigue", "Llamar al cliente", raiz=p)
        panorama = self.brain("estado")
        self.assertIn("Carpeta multiproyecto: taller · contexto general: general/", panorama)
        self.assertIn("- 2026/acme · Precios de Acme", panorama)
        self.assertIn("prefijo acme-", panorama)
        self.assertIn("Abrí el proyecto", panorama)
        self.assertIn("Cerrados (1): 2025/viejo (viejo-)", panorama)
        # En el proyecto: los enlaces al contexto general funcionan, y las notas llevan el prefijo
        self.escribir("general/01_knowledge/metodo-de-entrevistas.md", nota("conocimiento", "Método.", "Cinco preguntas."))
        self.escribir("01_knowledge/acme-cliente.md", nota("conocimiento", "Paga 3,400.", "Usa [[metodo-de-entrevistas]]."),
                      viejo=False, raiz=p)
        self.escribir("01_knowledge/sin-prefijo.md", nota("conocimiento", "Algo.", "[[acme-cliente]]"), viejo=False, raiz=p)
        salida = self.brain("comprueba", raiz=p)
        self.assertNotIn("rotos", salida)
        self.assertIn("Sin el prefijo acme- (1): [[sin-prefijo]]", salida)
        self.assertIn("prefijo acme-", self.brain("estado", raiz=p))
        self.assertIn("En el contexto general (general/)", self.brain("buscar", "metodo entrevistas", raiz=p))
        # crear rechaza prefijos inválidos o duplicados y leer abre notas del contexto general
        self.assertIn("sin espacios", self.brain("crear", "proyectos/2026/malo", "--prefijo", "mi proj", codigo=2))
        self.assertIn("ya lo usa 2026/acme", self.brain("crear", "proyectos/2026/otro", "--prefijo", "acme", codigo=2))
        self.escribir("general/01_knowledge/metodo-de-entrevistas.md",
                      nota("conocimiento", "Método.", "Cinco preguntas.", origen='"guia.md (inbox, 2026-01-10)"'))
        self.escribir("general/.brainme/inbox-procesado/2026-01-10/guia.md", "Original de la guía.\n")
        leido = self.brain("leer", "--original", "metodo-de-entrevistas", raiz=p)
        self.assertIn("=== general/01_knowledge/metodo-de-entrevistas.md", leido)
        self.assertIn("Original de la guía.", leido)
        self.escribir("general/02_decisions/decision-v1.md",
                      nota("decision", "Formato viejo.", "Formato Word. [[metodo-de-entrevistas]]",
                           estado="revertida", decidido_por='"equipo"'))
        self.escribir("general/02_decisions/decision-v2.md",
                      nota("decision", "Formato nuevo.", "Formato Markdown. [[metodo-de-entrevistas]]",
                           estado="tomada", decidido_por='"equipo"', reemplaza_a='"[[decision-v1]]"'))
        busq_g = self.brain("buscar", "formato", raiz=p)
        self.assertIn("[[decision-v1]] [revertida, reemplazada por [[decision-v2]]]", busq_g)
        self.assertLess(busq_g.index("[[decision-v2]]"), busq_g.index("[[decision-v1]]"))

    def test_proyecto_plano_y_selector(self):
        self.brain("crear", "proyectos/beta", "--prefijo", "bet-", "--trata", "Proyecto continuo")
        self.brain("crear", "proyectos/2026/acme", "--prefijo", "acm-", "--trata", "Precios de Acme")
        self.brain("crear", "proyectos/2025/dup", "--prefijo", "d25-")
        self.brain("crear", "proyectos/2026/dup", "--prefijo", "d26-")

        # El panorama lista proyectos planos y por año juntos, y rechaza prefijo repetido con un proyecto plano
        pan = self.brain("estado")
        self.assertIn("- beta · Proyecto continuo · prefijo bet-", pan)
        self.assertIn("- 2026/acme · Precios de Acme · prefijo acm-", pan)
        self.assertIn("ya lo usa beta", self.brain("crear", "proyectos/otro", "--prefijo", "bet", codigo=2))

        # Desde la raíz, -p selecciona por nombre, año/nombre, prefijo o general
        est_beta = self.brain("-p", "beta", "estado")
        self.assertIn("Proyecto: beta · carpeta multiproyecto taller · prefijo bet- · ruta proyectos/beta", est_beta)
        self.assertIn("ruta proyectos/2026/acme", self.brain("-p", "acm", "estado"))
        self.assertIn("ruta proyectos/2026/acme", self.brain("-p", "acm-", "estado"))
        self.assertIn("ruta proyectos/2026/acme", self.brain("-p", "2026/acme", "estado"))
        self.assertIn("su contexto general · ruta general", self.brain("-p", "general", "estado"))

        # Flujo real desde la raíz con -p: bitácora, notas, leer y ordenar inventario
        self.escribir("proyectos/beta/01_knowledge/bet-tarifa.md",
                      nota("conocimiento", "Tarifa base.", "Cuesta 100. [[bet-otra]]", autor='"Ana P."'), viejo=False)
        self.escribir("proyectos/beta/01_knowledge/bet-otra.md",
                      nota("conocimiento", "Otra.", "Ver [[bet-tarifa]].", autor='"Ana P."'), viejo=False)
        self.assertIn("[[bet-tarifa]]", self.brain("-p", "beta", "buscar", "tarifa"))
        self.assertIn("=== 01_knowledge/bet-tarifa.md", self.brain("-p", "beta", "leer", "bet-tarifa"))
        self.brain("-p", "beta", "bitacora", "Avancé desde la raíz", "--sigue", "Enviar propuesta")
        self.assertIn("Avancé desde la raíz", self.leer("proyectos/beta/bitacora.md"))
        self.escribir("proyectos/beta/suelta.md", "# Suelta\n")
        self.assertIn("1 por ordenar", self.brain("-p", "beta", "ordenar", "inventario"))

        # Ambigüedad, proyecto inexistente y uso fuera de multiproyecto
        self.assertIn("Varios proyectos coinciden", self.brain("-p", "dup", "estado", codigo=2))
        self.assertIn("ruta proyectos/2026/dup", self.brain("-p", "2026/dup", "estado"))
        self.assertIn("No encuentro el proyecto", self.brain("-p", "fantasma", "estado", codigo=2))
        solo = os.path.join(self.tmp.name, "solo")
        os.makedirs(solo)
        self.brain("crear", "--trata", "Solo", raiz=solo)
        self.assertIn("solo se usa dentro de una carpeta multiproyecto", self.brain("-p", "beta", "estado", raiz=solo, codigo=2))


class Ordenar(Base):
    """Una carpeta con avance previo: notas en carpetas propias, wikilinks con ruta, un link
    markdown relativo, una imagen incrustada, un canvas y dos notas con el mismo nombre."""

    ANTES = {
        "Reuniones/2024-05-02 Kickoff.md": "# Kickoff\nSe habló de [[Ideas/precio por uso]] y ver "
                                           "[notas](../Cliente%20A/ideas.md).\n![[diagrama.png]]\n`[[Ideas/precio por uso]]`\n",
        "Ideas/precio por uso.md": "---\ntipo: idea\n---\n# Precio por uso\nVer [[Reuniones/2024-05-02 Kickoff|el kickoff]].\n",
        "Cliente A/ideas.md": "# Ideas A\nNada [[precio por uso]].\n",
        "Ideas/ideas.md": "# Ideas\n",
        "Reuniones/diagrama.png": "PNG",
        "mapa.canvas": '{"nodes": [{"id": "1", "type": "file", "file": "Ideas/precio por uso.md"}], "edges": []}',
    }
    PLAN = {"movimientos": [
        {"de": "Reuniones/2024-05-02 Kickoff.md", "a": "00_inbox/", "tags": ["reuniones"]},
        {"de": "Reuniones/diagrama.png", "a": "00_inbox/"},
        {"de": "Ideas/precio por uso.md", "a": "01_knowledge/precio-por-uso.md", "frontmatter": {"resumen": "Cobrar por uso."},
         "tags": ["ideas"]},
        {"de": "Cliente A/ideas.md", "a": "00_inbox/ideas-cliente-a.md", "tags": ["cliente-a"]},
        {"de": "Ideas/ideas.md", "a": "00_inbox/"},
        {"de": "mapa.canvas", "a": "05_exports/"},
    ]}

    def setUp(self):
        super().setUp()
        self.brain("crear", "--trata", "Un proyecto que ya tenía notas")
        for rel, texto in self.ANTES.items():
            self.escribir(rel, texto)
        os.makedirs(os.path.join(self.raiz, ".obsidian"))

    def plan(self, plan):
        self.escribir(".brainme/plan-orden.json", json.dumps(plan))
        return self.brain("ordenar", "mover", "--plan", ".brainme/plan-orden.json")

    def test_inventario_no_cambia_nada(self):
        antes = self.huellas()
        salida = self.brain("ordenar", "inventario", "--tabla")
        self.assertIn("6 por ordenar", salida)
        self.assertIn("ideas: Cliente A/ideas.md, Ideas/ideas.md", salida)  # mismo nombre
        self.assertIn("Ideas/precio por uso.md | nota | Precio por uso", salida)
        despues = self.huellas()
        self.assertEqual({k: v for k, v in despues.items() if not k.startswith(".brainme")}, antes)

    def test_mover_corrige_enlaces_y_deshacer_los_devuelve(self):
        salida = self.plan(self.PLAN)
        self.assertIn("Respaldo creado: .brainme/respaldos/", salida)  # mover respalda solo
        self.assertIn("Archivos movidos: 6", salida)
        self.assertIn("Enlaces rotos: 0 antes, 0 después", salida)
        kickoff = self.leer("00_inbox/2024-05-02 Kickoff.md")
        self.assertIn("[[precio-por-uso]]", kickoff)
        self.assertIn("[notas](ideas-cliente-a.md)", kickoff)
        self.assertIn("`[[Ideas/precio por uso]]`", kickoff)  # el código no se toca
        self.assertIn("tags: [reuniones]", kickoff)
        precio = self.leer("01_knowledge/precio-por-uso.md")
        self.assertIn("tipo: idea", precio)  # lo que el usuario tenía se conserva
        self.assertIn("resumen: Cobrar por uso.", precio)
        self.assertIn("[[2024-05-02 Kickoff|el kickoff]]", precio)
        self.assertIn("01_knowledge/precio-por-uso.md", self.leer("05_exports/mapa.canvas"))
        for carpeta in ("Ideas", "Reuniones", "Cliente A"):
            self.assertFalse(os.path.exists(os.path.join(self.raiz, carpeta)), carpeta)
        self.assertIn("Archivos movidos: 6", self.brain("ordenar", "deshacer"))
        self.assertIn("[notas](../Cliente%20A/ideas.md)", self.leer("Reuniones/2024-05-02 Kickoff.md"))
        self.assertIn('"file": "Ideas/precio por uso.md"', self.leer("mapa.canvas"))
        self.assertIn("No hay ningún orden que deshacer", self.brain("ordenar", "deshacer"))

    def test_plan_con_error_no_mueve_nada(self):
        antes = self.huellas()
        self.escribir(".brainme/plan-orden.json", json.dumps({"movimientos": [
            {"de": "Ideas/ideas.md", "a": "00_inbox/x.md"}, {"de": "Cliente A/ideas.md", "a": "00_inbox/x.md"},
            {"de": "no-existe.md", "a": "00_inbox/"}, {"de": "mapa.canvas", "a": ".obsidian/"}]}))
        salida = self.brain("ordenar", "mover", "--plan", ".brainme/plan-orden.json", codigo=2)
        self.assertIn("No se movió nada", salida)
        self.assertIn("Varios archivos irían a 00_inbox/x.md", salida)
        self.assertIn("No existe: no-existe.md", salida)
        self.assertIn("Destino no permitido", salida)
        self.assertFalse(os.path.exists(os.path.join(self.raiz, ".brainme", "respaldos")))  # sin plan válido, sin respaldo
        self.assertEqual({k: v for k, v in self.huellas().items() if not k.startswith(".brainme")}, antes)

    def test_wikilinks(self):
        salida = self.brain("ordenar", "wikilinks")
        self.assertIn("Respaldo creado", salida)
        self.assertIn("convertidos a wikilinks: 1", salida)
        self.assertNotIn("Respaldo creado", self.brain("ordenar", "wikilinks"))  # sin cambios, sin respaldo
        self.assertIn("[[Cliente A/ideas|notas]]", self.leer("Reuniones/2024-05-02 Kickoff.md"))

    def test_resumenes(self):
        self.plan(self.PLAN)
        self.assertIn("Todas las notas tienen resumen", self.brain("ordenar", "resumenes"))  # lo del inbox no cuenta
        self.escribir("01_knowledge/vacia.md", '---\ntipo: conocimiento\nresumen: "<la idea>"\n---\n\nVacía.\n')
        self.escribir("01_knowledge/sin-frontmatter.md", "Solo texto.\n")
        salida = self.brain("ordenar", "resumenes")
        self.assertIn("Sin resumen: 2 notas, en 1 lote de hasta 25", salida)
        self.assertIn('"01_knowledge/vacia.md"', self.leer(".brainme/resumenes/lote-01.json"))
        self.escribir(".brainme/resumenes/r.json", json.dumps({
            "05_exports/mapa.canvas": "No es nota.", "01_knowledge/vacia.md": "Una nota: vacía.",
            "01_knowledge/precio-por-uso.md": "Otro resumen.", "../fuera.md": "x", "01_knowledge/larga.md": "x" * 400}))
        salida = self.brain("ordenar", "resumenes", "--poner", ".brainme/resumenes/r.json")
        self.assertIn("Resúmenes escritos: 1. Ya tenían resumen: 1.", salida)
        self.assertIn("Sin escribir (3)", salida)
        vacia = self.leer("01_knowledge/vacia.md")
        self.assertIn('resumen: "Una nota: vacía."', vacia)
        self.assertNotIn("<la idea>", vacia)
        self.assertIn("resumen: Cobrar por uso.", self.leer("01_knowledge/precio-por-uso.md"))  # nunca cambia uno que ya está

    def test_no_ordena_la_raiz_de_un_multiproyecto(self):
        multi = os.path.join(self.tmp.name, "estudio")
        os.makedirs(multi)
        self.brain("crear", "--multiproyecto", raiz=multi)
        self.assertIn("raíz de una carpeta multiproyecto", self.brain("ordenar", "inventario", raiz=multi, codigo=2))

    def test_regresiones_ordenar(self):
        # 1) deshacer funciona aunque la carpeta del proyecto contenga 'orden-'
        con_orden = os.path.join(self.tmp.name, "orden-clientes")
        os.makedirs(con_orden)
        self.brain("crear", "--trata", "Clientes", raiz=con_orden)
        self.escribir("Notas/a.md", "# A\n", raiz=con_orden)
        self.escribir(".brainme/p.json", json.dumps({"movimientos": [{"de": "Notas/a.md", "a": "01_knowledge/a.md"}]}),
                      raiz=con_orden)
        self.brain("ordenar", "mover", "--plan", ".brainme/p.json", raiz=con_orden)
        self.assertIn("Archivos movidos: 1", self.brain("ordenar", "deshacer", raiz=con_orden))
        self.assertTrue(os.path.isfile(os.path.join(con_orden, "Notas/a.md")))

        # 2) deshacer --registro inexistente y JSON con forma inválida dan código 2 sin traceback
        self.assertIn("No pude leer el registro", self.brain("ordenar", "deshacer", "--registro", "no-existe.json", codigo=2))
        self.escribir(".brainme/lista.json", "[]")
        self.assertIn("objeto JSON", self.brain("ordenar", "mover", "--plan", ".brainme/lista.json", codigo=2))
        self.assertIn("objeto JSON", self.brain("ordenar", "resumenes", "--poner", ".brainme/lista.json", codigo=2))

        # 3) plan con mismo 'de' repetido se rechaza
        self.escribir(".brainme/dup.json", json.dumps({"movimientos": [
            {"de": "Ideas/ideas.md", "a": "01_knowledge/a.md"}, {"de": "Ideas/ideas.md", "a": "02_decisions/b.md"}]}))
        self.assertIn("Archivo repetido", self.brain("ordenar", "mover", "--plan", ".brainme/dup.json", codigo=2))

        # 4) respaldo ignora symlinks rotos y node_modules
        os.symlink("/no/existe/jamas", os.path.join(self.raiz, "roto.md"))
        self.escribir("node_modules/pkg/index.js", "x\n")
        salida_resp = self.brain("ordenar", "respaldo")
        self.assertIn("Respaldo creado", salida_resp)
        zips = sorted(os.listdir(os.path.join(self.raiz, ".brainme/respaldos")))
        with zipfile.ZipFile(os.path.join(self.raiz, ".brainme/respaldos", zips[-1])) as z:
            self.assertFalse(any("node_modules" in n for n in z.namelist()))
        os.unlink(os.path.join(self.raiz, "roto.md"))

        # 5) wikilinks reconoce links markdown con paréntesis en el nombre
        self.escribir("Notas/indice.md", "Ver [doc](nota_(2026).md).\n")
        self.escribir("Notas/nota_(2026).md", "# Nota 2026\n")
        self.assertIn("convertidos a wikilinks: 2", self.brain("ordenar", "wikilinks"))
        self.assertIn("[[nota_(2026)|doc]]", self.leer("Notas/indice.md"))


class Adaptar(Base):
    def test_proyecto_claude_code_de_brainme_antiguo(self):
        self.escribir("CLAUDE.md",
                      "# Mi proyecto\n\nReglas propias del cliente.\n\n```python\n@decorator\ndef f(): pass\n```\n\n"
                      "@docs/estilo.md\n\n## brainme\n\n"
                      "**Proyecto:** taller · **De qué trata:** Algo · **Configurado con brainme:** 2026-01-01 · **Versión:** 4.2.1\n\n"
                      "Lo vigente del proyecto está en su tablero: @tablero.md\n")
        self.escribir("00_inbox/archive/acta.md", "Acta vieja.\n")
        self.escribir("graphify-out/GRAPH_REPORT.md", "Grafo viejo.\n")

        # --revisar no toca nada
        antes = self.huellas()
        previa = self.brain("adaptar", "--revisar")
        self.assertIn("Vista previa", previa)
        self.assertIn("00_inbox/archive/", previa)
        self.assertEqual(self.huellas(), antes)

        # adaptar mueve todas las reglas a AGENTS.md y deja CLAUDE.md como puente con @docs/estilo.md
        salida = self.brain("adaptar")
        self.assertIn("Adapté taller a brainme 5.", salida)
        self.assertIn("00_inbox/archive/", salida)
        self.assertIn("graphify-out", salida)
        agents = self.leer("AGENTS.md")
        self.assertIn("Reglas propias del cliente.", agents)
        self.assertIn("@decorator", agents)
        self.assertIn("**Versión:** " + VERSION, agents)
        self.assertIn("`tablero.md`: si no lo tienes cargado", agents)
        self.assertIn("Lee también `docs/estilo.md`", agents)
        self.assertEqual(self.leer("CLAUDE.md"), "@AGENTS.md\n@tablero.md\n@docs/estilo.md\n")
        self.assertTrue(os.path.isfile(os.path.join(self.raiz, "tablero.md")))
        self.assertTrue(os.path.isfile(os.path.join(self.raiz, "00_inbox/archive/acta.md")))  # no borra nada

        # Idempotente: segunda corrida no cambia nada
        despues = self.huellas()
        self.assertIn("no hace falta cambiar nada", self.brain("adaptar"))
        self.assertEqual(self.huellas(), despues)

    def test_multiproyecto_espacio_antiguo_en_cascada(self):
        self.escribir("CLAUDE.md",
                      "# Estudio\n\nReglas del estudio.\n\n## brainme · espacio\n\n"
                      "Espacio gestionado con el skill **brainme** (invócalo al empezar cada sesión): un contexto general.\n\n"
                      "**Espacio:** Estudio · **De qué trata:** Consultoría · **Contexto general:** `general/` · **Versión:** 3.2.0\n\n"
                      "- **Qué manda:** este archivo, luego el `CLAUDE.md` del proyecto, luego el pedido.\n\n"
                      "### Ficha de cada proyecto\n\n- **Estado:** activo\n- **Prefijo de notas:**\n")
        self.escribir("general/CLAUDE.md",
                      "# general\n\n## brainme\n\n**Proyecto:** general · **De qué trata:** Común · **Versión:** 3.2.0\n")
        self.escribir("proyectos/2026/acme/CLAUDE.md",
                      "# acme\n\nRegla de Acme.\n\n## brainme\n\n"
                      "**Proyecto:** acme · **De qué trata:** Precios · **Versión:** 3.2.0\n\n"
                      "## Proyecto\n\n- **Estado:** activo\n- **Prefijo de notas:** `acm-`\n")

        # También verifica que crear dentro de un subproyecto viejo no falle pidiendo --prefijo
        sub = os.path.join(self.raiz, "proyectos/2026/acme")
        self.assertIn("Vista previa", self.brain("adaptar", "--revisar"))

        # Adapta raíz + general + proyectos/2026/acme en un solo paso
        salida = self.brain("adaptar")
        self.assertIn("3 carpetas", salida)
        raiz_agents = self.leer("AGENTS.md")
        self.assertIn("## brainme · multiproyecto", raiz_agents)
        self.assertIn("**Multiproyecto:** Estudio", raiz_agents)
        self.assertIn("luego el `AGENTS.md` del proyecto", raiz_agents)
        self.assertIn("Reglas del estudio.", raiz_agents)
        self.assertEqual(self.leer("CLAUDE.md"), "@AGENTS.md\n")

        gen_agents = self.leer("general/AGENTS.md")
        self.assertIn("../AGENTS.md", gen_agents)
        self.assertIn("tablero.md", gen_agents)
        self.assertEqual(self.leer("general/CLAUDE.md"), "@AGENTS.md\n@tablero.md\n")

        acme_agents = self.leer("proyectos/2026/acme/AGENTS.md")
        self.assertIn("Regla de Acme.", acme_agents)
        self.assertIn("../../../AGENTS.md", acme_agents)
        self.assertIn("tablero.md", acme_agents)
        self.assertIn("- **Prefijo de notas:** `acm-`", acme_agents)
        self.assertEqual(self.leer("proyectos/2026/acme/CLAUDE.md"), "@AGENTS.md\n@tablero.md\n")

        # Todo funciona con estado y -p después de migrar, y repetir adaptar es idempotente
        self.assertIn("- 2026/acme · Precios · prefijo acm-", self.brain("estado"))
        self.assertIn("ruta proyectos/2026/acme", self.brain("-p", "acme", "estado"))
        self.assertIn("no hace falta cambiar nada", self.brain("adaptar"))
        self.assertIn("ya tenía AGENTS.md con brainme", self.brain("crear", raiz=sub))

    def test_proyecto_claude_sin_brainme_y_migracion_parcial_y_vacio(self):
        # 1) Proyecto con CLAUDE.md normal (sin ## brainme)
        self.escribir("CLAUDE.md", "# App\n\nResponder siempre en español.\n")
        self.escribir("notas.md", "# Mis apuntes\n")
        self.brain("adaptar", "--trata", "App móvil")
        agents = self.leer("AGENTS.md")
        self.assertIn("Responder siempre en español.", agents)
        self.assertIn("## brainme", agents)
        self.assertIn("**De qué trata:** App móvil", agents)
        self.assertEqual(self.leer("CLAUDE.md"), "@AGENTS.md\n@tablero.md\n")
        self.assertTrue(os.path.isfile(os.path.join(self.raiz, "notas.md")))

        # 2) Proyecto parcialmente migrado con brainme crear (quedaron reglas en CLAUDE.md)
        parcial = os.path.join(self.tmp.name, "parcial")
        self.escribir("CLAUDE.md", "# Parcial\n\nReglas viejas.\n\n## brainme\n\n**Proyecto:** parcial\n", raiz=parcial)
        self.brain("crear", raiz=parcial)
        self.assertIn("Reglas viejas.", self.leer("CLAUDE.md", parcial))
        self.brain("adaptar", raiz=parcial)
        agents_p = self.leer("AGENTS.md", parcial)
        self.assertIn("Reglas viejas.", agents_p)
        self.assertEqual(agents_p.count("## brainme"), 1)
        self.assertEqual(self.leer("CLAUDE.md", parcial), "@AGENTS.md\n@tablero.md\n")

        # 3) Carpeta vacía
        vacia = os.path.join(self.tmp.name, "vacia")
        os.makedirs(vacia)
        self.assertIn("usa brainme crear", self.brain("adaptar", raiz=vacia, codigo=2))


class Instalar(unittest.TestCase):
    def test_instalar_y_quitar(self):
        with tempfile.TemporaryDirectory() as casa:
            env = dict(os.environ, HOME=casa)
            instalar = os.path.join(os.path.dirname(SCRIPT), "instalar.py")
            correr = lambda *a: subprocess.run([sys.executable, instalar] + list(a), capture_output=True, text=True,
                                               env=env).stdout
            repo = os.path.dirname(os.path.dirname(os.path.realpath(SCRIPT)))
            self.assertEqual(correr().count("instalado en"), 3)
            for destino in (".agents/skills/brainme", ".gemini/config/skills/brainme"):
                self.assertEqual(os.path.realpath(os.path.join(casa, destino)), repo)
            # El comando funciona desde el enlace, como lo correría Codex o Antigravity
            comando = os.path.join(casa, ".local/bin/brainme")
            self.assertEqual(os.path.realpath(comando), os.path.join(repo, "bin", "brainme"))
            version = subprocess.run([comando, "--version"], capture_output=True, text=True, env=env).stdout
            self.assertTrue(version.startswith("brainme 5."), version)
            env["PATH"] = "/usr/bin:/bin"
            self.assertIn("no está en tu PATH", correr())
            env["PATH"] = os.path.join(casa, ".local/bin") + os.pathsep + "/usr/bin:/bin"
            salida = correr()
            self.assertEqual(salida.count("ya estaba instalado"), 3)
            self.assertNotIn("no está en tu PATH", salida)
            os.makedirs(os.path.join(casa, ".agents/skills/otro"))
            self.assertEqual(correr("--quitar").count("quitado"), 3)
            self.assertFalse(os.path.lexists(os.path.join(casa, ".agents/skills/brainme")))
            self.assertFalse(os.path.lexists(comando))
            os.makedirs(os.path.join(casa, ".agents/skills/brainme"))  # una carpeta propia no se toca
            self.assertIn("no es un enlace de brainme", correr())


class Versiones(Base):
    def poner(self, rel, texto):
        ruta = os.path.join(self.raiz, rel)
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(texto)
        return ruta

    def correr(self, *args):
        return subprocess.run([sys.executable, SCRIPT] + list(args), cwd=self.raiz, capture_output=True, text=True)

    def guardadas(self):
        base = os.path.join(self.raiz, ".brainme", "versiones")
        return sorted(os.path.join(d, a) for d, _, archivos in os.walk(base) for a in archivos)

    def test_copia_queda_oculta_y_no_pisa_otra(self):
        ruta = self.poner("05_exports/informe.md", "uno")
        self.assertEqual(self.correr("guarda-version", "05_exports/informe.md").returncode, 0)
        self.assertEqual(self.correr("guarda-version", "05_exports/informe.md").returncode, 0)
        self.assertTrue(os.path.isfile(ruta))
        self.assertEqual(len(self.guardadas()), 2)

    def test_un_archivo_que_no_existe_no_guarda_nada(self):
        self.poner("05_exports/informe.md", "uno")
        r = self.correr("guarda-version", "05_exports/informe.md", "05_exports/otro.md")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.guardadas(), [])

    def test_avisa_versiones_a_la_vista_y_mover_las_saca(self):
        for rel in ("05_exports/carta-v9.docx", "05_exports/carta-v10.docx", "05_exports/versiones/carta-v8.docx"):
            self.poner(rel, "x")
        salida = self.correr("comprueba", "--todo").stdout
        aviso = [l for l in salida.split("\n") if l.startswith("Versiones anteriores")][0]
        self.assertIn("(2)", aviso)
        self.assertNotIn("carta-v10", aviso)
        self.correr("guarda-version", "--mover", "05_exports/carta-v9.docx", "05_exports/versiones/carta-v8.docx")
        self.assertNotIn("Versiones anteriores", self.correr("comprueba", "--todo").stdout)


if __name__ == "__main__":
    unittest.main()
