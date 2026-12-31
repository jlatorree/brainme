# brainme

Un skill para agentes de IA que convierte cada proyecto en un **segundo cerebro**: una
carpeta de notas markdown conectadas entre sí, que puedes abrir en Obsidian. Le sueltas
apuntes, actas y documentos, y después le preguntas qué sabe, qué decidiste y qué falta.

## Cómo funciona

- **Inbox:** sueltas ahí lo que llega (apuntes, reuniones, PDFs, Word). brainme lo
  lleva al tablero (o a una nota, si necesita más espacio) y deja el original guardado.
- **Tablero:** el documento madre. Cada dato y cada decisión vigente está ahí una sola vez,
  con quién lo dijo y cuándo, junto con las dudas y los próximos pasos. Se carga en cada
  sesión.
- **Historial:** cuando un dato cambia, se reemplaza en el tablero y lo anterior queda en
  `historial.md`. brainme te dice en qué notas y entregables sigue el valor viejo.
- **Notas:** solo para lo que necesita más espacio, como un análisis, un hallazgo o el porqué
  de una decisión.
- **Dudas:** te pregunta en el momento las que frenan lo que pediste; las demás quedan anotadas en el tablero.
- **Crece con el proyecto:** empieza con el tablero y el inbox, y agrega carpetas cuando
  hacen falta.
- **Bitácora:** qué se hizo en cada sesión, quién y qué sigue.
- **Tú no programas:** el agente corre los comandos y te cuenta en simple qué hizo.

Con el **modo multiproyecto**, varios proyectos comparten un contexto general y sus
reglas.

## Qué le puedes pedir

| Dile | Qué hace |
| --- | --- |
| "brainme" | Te pone al día: dónde estamos y qué sigue. |
| "¿qué decidimos sobre…?" | Responde con enlaces a las notas de las que sale. |
| "procesa el inbox" | Lleva lo que hay en el inbox al tablero o a sus notas, y te pregunta lo que se contradice. |
| "guarda esto", "ahora es…" | Lo cambia en el tablero, guarda lo anterior y te dice dónde sigue el valor viejo. |
| "junta todo en un solo documento" | Reúne en el tablero lo vigente de un proyecto que lo tenía repartido. |
| "haz un informe de…" | Lo arma con las notas y dice qué es supuesto. |
| "revisa las notas" | Relee las notas contra sus originales, por tandas, y te propone cómo arreglar lo que cambió, lo suelto y lo duplicado. |
| "ordena esta carpeta" | Si ya tenías trabajo, lo pone en la estructura sin romper los enlaces, con respaldo y deshacer. |
| "adapta este proyecto" | Migra un proyecto (o multiproyecto completo) de Claude Code / versiones anteriores a `AGENTS.md` sin perder reglas ni archivos. |
| "ayúdame con un handoff" | Guarda lo pendiente y abre una sesión nueva que sigue desde ahí. |
| "nuevo proyecto: …" | En una carpeta multiproyecto, abre un proyecto con su ficha. |
| "trabaja en …" | En una carpeta multiproyecto, entra a un proyecto (o al contexto general) desde la raíz, sin abrir otra ventana. |

## Requisitos

- Mac con uno de estos agentes: **Claude Code**, **Codex** (de OpenAI) o **Antigravity** (de
  Google, con Gemini). Tienen que poder leer tu carpeta y correr comandos; las apps de chat en
  el navegador no pueden.
- Python 3, que viene con las herramientas de línea de comandos de Apple. Si faltan,
  brainme abre el instalador de macOS y tú aceptas. No hay que instalar nada más.
- Opcional: [Obsidian](https://obsidian.md), para ver y editar las notas.

## Instalación

**Claude Code**, en el chat (no en la terminal):

    /plugin marketplace add jlatorree/brainme
    /plugin install brainme@brainme

**Codex y Antigravity:** descarga este repositorio y, desde su carpeta, pide a tu agente que
corra:

    python3 scripts/instalar.py

Deja un enlace a esta carpeta en `~/.agents/skills/` (Codex) y en `~/.gemini/config/skills/`
(Antigravity), y el comando `brainme` en `~/.local/bin/`, para que los agentes lo corran sin
buscar el script. Si `~/.local/bin` no está en tu `PATH`, te dice cómo agregarlo. Abre una
sesión nueva para que el agente lo vea.

En Antigravity los comandos corren en una terminal aislada que bloquea la carpeta
donde brainme guarda tu nombre y, según tu configuración, quizá el propio script. Si te pide permiso para
`brainme`, permítelo siempre: Ajustes > Permisos > Comandos de terminal > Permitir, `brainme`.

## Actualizar

- **Claude Code:** `/plugin marketplace update brainme` y `/plugin update brainme@brainme`.
- **Codex y Antigravity:** `git pull` en la carpeta del repositorio; los enlaces ya apuntan ahí.
- Si usas varios agentes, actualiza los dos lados a la vez: el comando `brainme` de
  `~/.local/bin` sale del repositorio y también lo encuentra Claude Code.

## Qué cambia según el agente

- Las instrucciones de cada proyecto van en `AGENTS.md`, que leen Codex y Antigravity.
  `CLAUDE.md` tiene solo dos líneas que lo importan, con el tablero, para Claude Code.
- Un proyecto que solo funcionaba con Claude Code (brainme 2–4, multiproyecto antiguo o una
  carpeta con `CLAUDE.md`) se adapta en un paso diciendo **"adapta este proyecto"** (o
  corriendo `brainme adaptar`): pasa las instrucciones a `AGENTS.md` y deja `CLAUDE.md`
  importándolas, para que Claude Code, Codex y Antigravity trabajen igual.
- Los ayudantes que leen documentos largos y escriben resúmenes son subagentes. Si tu agente
  no los lanza, la sesión principal hace ese trabajo.
- `/brainme:handoff` existe solo en Claude Code. En los otros, pide "ayúdame con un handoff".

## Varios agentes en el mismo proyecto

Puedes pasar de un agente a otro, o tener varios trabajando a la vez (por ejemplo, desde un
harness que los lanza):

- Todo lo compartido vive en la carpeta: notas, `tablero.md`, `bitacora.md` y el handoff. Una
  sesión de Codex retoma lo que dejó Claude Code, y al revés.
- La bitácora firma quién trabajó: `Ana P. con Codex`. Cada agente lo dice con `--agente`; un
  harness puede fijarlo con la variable `BRAINME_AGENTE` al lanzar cada agente, y en Claude
  Code se detecta solo.
- Los comandos que reescriben archivos compartidos (bitácora, jardín, salida del inbox) se
  turnan con un bloqueo en `.brainme/bloqueo` y escriben de una vez, así dos agentes a la vez
  no pierden lo que anotó el otro.
- Dos agentes no deberían editar la misma nota al mismo tiempo: reparte el trabajo por
  archivos del inbox, tandas del jardín o proyectos.

## La estructura

Un proyecto nace con `00_inbox/`, `tablero.md`, `AGENTS.md` y `CLAUDE.md`. Lo demás aparece
cuando se necesita:

```
00_inbox/            lo que llega; se vacía al procesarse
01_knowledge/        análisis y hallazgos con su evidencia
02_decisions/        decisiones que hay que poder defender: por qué y qué se descartó
03_open_questions/   dudas que hay que investigar (archive/: las resueltas)
04_sources/          originales con valor propio: contratos, PDFs, Excel
05_exports/          entregables
AGENTS.md            instrucciones del proyecto: hacen que cada sesión arranque con brainme
CLAUDE.md            importa AGENTS.md y el tablero, para Claude Code
tablero.md           lo vigente, una sola vez: objetivo, datos, decisiones, dudas y próximos pasos
historial.md         qué decía cada dato antes de cambiar, y de dónde salió el cambio
bitacora.md          qué se hizo en cada sesión, quién y qué sigue
.brainme/            originales ya procesados (oculto)
```

## Qué incluye

| Archivo | Rol |
| --- | --- |
| `SKILL.md` | El skill: flujos y cómo se escriben las notas. |
| `references/` | Configurar, adaptar, compactar, inbox, jardín, ordenar, handoff, multiproyecto y redacción. |
| `templates/` | Nota, tablero e instrucciones (`AGENTS.md`) de proyecto y de carpeta multiproyecto. |
| `scripts/brainme.py` | Dieciséis comandos: estado, cambia, cierra, donde, buscar, leer, inbox, procesado, comprueba, guarda-version, jardín, bitácora, autor, crear, adaptar y ordenar. Python 3, sin dependencias. Lee el proyecto y no mueve notas; solo `cambia` reemplaza un dato, y guarda el anterior, `cierra` archiva una pregunta respondida y `guarda-version` deja las versiones anteriores de un entregable en `.brainme/versiones/`, donde no estorban. |
| `scripts/instalar.py` | Instala el skill en Codex y Antigravity. |
| `scripts/ordenar.py` | Lo único que mueve archivos o les escribe: ordena una carpeta con avance previo según un plan aprobado, corrige los enlaces, permite deshacer y pone los resúmenes que faltan. |
| `agents/lector.md` | Ayudante que lee documentos largos. |
| `agents/resumidor.md` | Ayudante que escribe los resúmenes que faltan, por lotes. |
| `commands/handoff.md` | El comando `/brainme:handoff` (solo Claude Code). |
| `tests/` | Pruebas del script, sin gastar tokens: `python3 -m unittest discover tests`. |
| `evals/` | Un proyecto de prueba con 10 preguntas de respuesta conocida, para comparar versiones. |
| `.claude-plugin/` | Manifiestos del plugin de Claude Code. |
