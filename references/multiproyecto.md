# Multiproyecto: un contexto general y varios proyectos

```
<carpeta multiproyecto>/
  AGENTS.md                                        sección ## brainme · multiproyecto: reglas comunes
  general/                                         contexto general: un proyecto brainme con lo que sirve a todos
  proyectos/<proyecto>/  o  proyectos/<año>/<p>/   un proyecto brainme por carpeta, con su ficha y su prefijo
```

El `AGENTS.md` de la raíz tiene las reglas comunes, y el de cada proyecto dice dónde está,
para los agentes que no leen la carpeta de arriba. Lo nuevo se integra en la sección de su
tema y el archivo queda bajo 200 líneas. El texto del usuario fuera de la
sección de brainme se cambia solo con su OK.

## Configurar ("quiero llevar varios proyectos")

**Terminado cuando:** el `AGENTS.md` de la carpeta tiene la sección
`## brainme · multiproyecto`, existe el contexto general y `brainme autor` tiene nombre.

1. Carpeta y Python, como en `references/configurar.md`.
2. Pregunta en un solo mensaje de qué trata la carpeta, si el contexto general se llama
   `general` y qué campos quiere en la ficha de cada proyecto además de estado y prefijo
   (por ejemplo objetivo, personas a cargo, fechas clave). Si tiene reglas propias (una
   revisión antes de entregar, de dónde llegan las notas de reunión), anótalas.
3. `brainme crear --multiproyecto --trata "<de qué trata>"` (con `--general <nombre>` si
   no es `general`). Agrega a la ficha de la raíz los campos y reglas que pidió.
4. Autor, como en `references/configurar.md`.
5. Cuéntale en pocas líneas cómo queda, y que para empezar diga "nuevo proyecto: <nombre>".

## Nuevo proyecto ("nuevo proyecto: ...")

**Terminado cuando:** `proyectos/<carpeta>/` (o `proyectos/<año>/<carpeta>/`) tiene su
`AGENTS.md` con la ficha llena con lo que se sabe hoy, y quedó listo para seguir ahí (en esta
sesión con `-p` o en una sesión nueva en su carpeta).

1. Acuerda con el usuario el nombre de la carpeta (minúsculas, guiones, sin tildes) y un
   prefijo corto para sus notas, distinto de los que ya se usan (`brainme estado` en la
   raíz los muestra). Si la carpeta ya agrupa proyectos por año (o el usuario lo prefiere),
   usa `proyectos/<año>/<carpeta>`; si no, `proyectos/<carpeta>`.
2. `brainme crear proyectos/<carpeta> --prefijo <prefijo> --trata "<de qué trata>"` (o
   `proyectos/<año>/<carpeta>`), desde la raíz de la carpeta multiproyecto.
3. Llena la ficha (`## Proyecto` de su `AGENTS.md`) con lo que el usuario sabe hoy, y en
   su tablero el objetivo y el primer paso.
4. Sigue en él desde esta misma sesión (`brainme -p <carpeta> ...`, ver "Trabajar desde la
   raíz"), o abre una sesión nueva en su carpeta si el usuario prefiere sesiones separadas.

## Trabajar desde la raíz ("trabaja en <proyecto>", "en <proyecto> ...")

Permite trabajar en cualquier proyecto (o en el contexto general) sin cambiar de ventana ni
reabrir el agente en otra carpeta.

1. Corre `brainme -p <proyecto> estado` (acepta nombre de carpeta, `<año>/<carpeta>`,
   prefijo o `general`). La primera línea indica la ruta del proyecto (`ruta ...`).
2. Lee `<ruta>/AGENTS.md` y `<ruta>/tablero.md`: al estar abierto en la raíz, no vienen
   cargados.
3. Corre todos los comandos de la sesión con `-p <proyecto>` (`brainme -p <proyecto> buscar`,
   `leer`, `inbox`, `procesado`, `comprueba`, `jardin`, `bitacora`, `ordenar`) y escribe las
   notas dentro de `<ruta>/`.
4. Mantén **una sesión, un proyecto**: si el usuario pide cambiar a otro proyecto en la misma
   sesión, cierra primero el actual en su bitácora (y si la sesión ya va larga, sugiere abrir
   una nueva).

## Panorama ("cómo van los proyectos")

`brainme estado` en la raíz. Resume en hasta 10 líneas, solo con esa salida: una por
proyecto abierto (en qué está y qué sigue) y lo que pide atención (inbox pendiente,
proyectos sin sesiones hace más de dos semanas).

## Llevar algo al contexto general ("lleva esto al contexto general")

**Terminado cuando:** el inbox del contexto general tiene una versión sin datos del
proyecto, aprobada por el usuario.

1. Escribe la versión general: la idea, el aprendizaje o el método, sin nombres de
   organizaciones ni personas, cifras, fechas ni detalles que identifiquen al proyecto.
2. Muéstrasela junto con lo que quitaste y pide un OK.
3. Con el OK, guárdala como archivo `.md` en el `00_inbox/` del contexto general, y anota
   en la nota de origen que se llevó. Se procesa en la próxima sesión del contexto general.

## Cerrar un proyecto ("cierra el proyecto")

**Terminado cuando:** el proyecto tiene su nota de cierre, lo que sirve a otros quedó en el
inbox del contexto general con OK y su ficha dice `cerrado`.

1. `brainme estado`. Si hay inbox sin procesar o preguntas abiertas, muéstralo; el usuario
   decide qué queda así.
2. **Nota de cierre** en `01_knowledge/<prefijo>cierre.md`: qué se logró, qué aprendimos,
   qué haríamos distinto y qué quedó abierto, solo con lo que consta, enlazada a las
   decisiones clave. Si la raíz pide otra nota de cierre, esa.
3. Lo que sirve a otros proyectos va al contexto general ("Llevar"), con un solo OK para
   toda la lista.
4. En la ficha, `Estado: cerrado AAAA-MM-DD`. El proyecto se queda en su carpeta; para
   reabrirlo, vuelve a `activo`.
