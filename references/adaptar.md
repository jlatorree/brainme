# Adaptar un proyecto de Claude Code a brainme 5

Para proyectos que antes funcionaban solo con Claude Code (brainme 2, 3 o 4, multiproyecto o
`espacio` antiguo, o una carpeta con su propio `CLAUDE.md`). El objetivo es que nada cambie en
cómo trabaja el proyecto: Claude Code, Codex y Antigravity leen exactamente las mismas
instrucciones, sin mover ni borrar notas.

**Terminado cuando:** `AGENTS.md` tiene todas las instrucciones del proyecto (y, en un
multiproyecto, la raíz, `general/` y todos los proyectos en `proyectos/` quedaron adaptados),
`CLAUDE.md` importa `@AGENTS.md` (y `@tablero.md` en cada proyecto) y `brainme estado` corre
sin errores.

1. **Vista previa:** corre `brainme adaptar --revisar` para ver qué va a cambiar sin tocar
   nada. Si todo ya está adaptado, díselo en una línea y termina.
2. **Aplica:** si el usuario ya pidió adaptar (o al abrir un proyecto viejo de brainme en
   Claude Code, Codex o Antigravity), corre `brainme adaptar`:
   - pasa las reglas de `CLAUDE.md` a `AGENTS.md` (conservando cualquier `@archivo.md` extra
     en `CLAUDE.md` y anotándolo en `AGENTS.md` para que Codex y Antigravity también lo lean);
   - deja `CLAUDE.md` importando `@AGENTS.md` y `@tablero.md`, de modo que Claude Code sigue
     leyendo exactamente lo mismo;
   - actualiza la versión, agrega la referencia a `tablero.md` si venía de v2/v3 y normaliza
     `## brainme · espacio` a `## brainme · multiproyecto`;
   - en una carpeta multiproyecto, adapta en un solo paso la raíz, `general/` y todos los
     proyectos de `proyectos/`, agregando en cada uno el puntero al `AGENTS.md` de la raíz;
   - crea `tablero.md` y las carpetas `00_inbox`–`05_exports` que falten, sin mover ni borrar
     ningún archivo existente.
3. **Si era un proyecto de Claude Code sin `## brainme`:** llena `De qué trata` en `AGENTS.md`
   (o pídeselo en una frase) y el objetivo actual en `tablero.md`. Si hay carpetas o notas
   sueltas, ofrece `references/ordenar.md` solo como opción aparte.
4. **Comprueba y cierra:** corre `brainme estado` (y `brainme autor` si falta el nombre).
   Informa en 2 o 3 líneas qué se adaptó y, si `adaptar` avisó de restos antiguos
   (`00_inbox/archive/`, `05_deliverables/`, `06_exports/`, `graphify-out/`), aclara que no se
   tocaron y pregunta si prefiere dejarlos así u ordenarlos.
