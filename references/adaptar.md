# Adaptar un proyecto de Claude Code a brainme 5

**Terminado cuando:** `AGENTS.md` tiene todas las instrucciones del proyecto (y, en un
multiproyecto, la raíz, `general/` y todos los proyectos en `proyectos/` quedaron adaptados),
`CLAUDE.md` importa `@AGENTS.md` (y `@tablero.md` en cada proyecto) y `brainme estado` corre
sin errores.

1. **Vista previa (si el usuario pidió adaptar manualmente):** corre `brainme adaptar --revisar`
   para ver qué va a cambiar. Si todo ya está adaptado, díselo en una línea y termina.
2. **Aplica:** corre `brainme adaptar` (el script migra `CLAUDE.md` a `AGENTS.md`, actualiza
   versiones/multiproyecto y crea la estructura faltante sin mover ni borrar archivos).
3. **Si era un proyecto de Claude Code sin `## brainme`:** llena `De qué trata` en `AGENTS.md`
   (o pídeselo en una frase) y el objetivo actual en `tablero.md`. Si hay carpetas o notas
   sueltas, ofrece `references/ordenar.md` solo como opción aparte.
4. **Comprueba y cierra:** corre `brainme estado` (y `brainme autor` si falta el nombre). Si
   avisa que lo vigente sigue repartido en notas, ofrece `references/compactar.md`.
   Informa en 2 o 3 líneas qué se adaptó (en una línea si fue adaptación automática al abrir
   un proyecto brainme 2–4) y, si `adaptar` avisó de restos antiguos (`00_inbox/archive/`,
   `05_deliverables/`, `06_exports/`, `graphify-out/`), aclara que siguen intactos y pregunta
   si prefiere dejarlos así u ordenarlos.
