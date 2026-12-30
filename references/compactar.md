# Compactar: reunir lo vigente en el tablero

Para un proyecto donde lo vigente está repartido entre un documento de contexto, notas y
decisiones que se contradicen o repiten.

**Terminado cuando:** cada dato vigente está una sola vez en `tablero.md` con quién lo dijo y
cuándo, cada decisión y pregunta con nota está enlazada desde el tablero o archivada, el usuario
resolvió o aplazó cada contradicción, `brainme comprueba --todo` no nombra el tablero y ningún
otro documento dice ser el que manda.

1. **Respaldo:** `brainme ordenar respaldo`.
2. **Lee en orden de fecha** el tablero, el documento de contexto con sus `## Actualizaciones`,
   las decisiones y las preguntas abiertas, cada una completa: su resumen puede haber quedado
   viejo. Rige lo último que alguien con autoridad sostuvo,
   aunque la sección de arriba diga otra cosa o la entrada diga que falta un OK.
3. **Escribe el borrador** en `.brainme/tablero-propuesto.md`, con las secciones de
   `templates/tablero.md` y `### <tema>` dentro de Lo vigente. Un punto por dato o decisión:
   `- <qué rige> (<quién>, <AAAA-MM-DD>, <archivo>) [[nota]]`, con el archivo si salió de uno y el enlace solo si la nota agrega
   detalle. Lo que ya pasó y las reglas de estilo que ya están en `AGENTS.md` quedan fuera.
4. **Contradicciones que la fecha no resuelve:** pregúntale al usuario, en un solo mensaje, las
   que él puede responder, con lo que dice cada fuente. Las demás y las que aplace van a Dudas
   abiertas.
5. **Recorre la lista** de notas de `02_decisions/` y `03_open_questions/`, una por una. Cada
   una se enlaza en el borrador o se propone para archivar, con el motivo (superada,
   respondida, ya pasó). Si no sabes si una pregunta sigue viva, va a
   Dudas abiertas: el usuario las revisa cuando quiera, sin frenar el OK.
6. **Un OK:** muestra el borrador y una tabla de lo que cambia respecto de lo que hoy dice el
   documento de contexto, más las notas que propones archivar.
7. **Con el OK:** el borrador pasa a `tablero.md`; el tablero y el documento de contexto
   anteriores, a `01_knowledge/archive/` (el tablero, como `tablero-anterior.md`). En
   `AGENTS.md`, quita lo que llame canon a otro documento; en `CLAUDE.md`, la línea que lo
   importa. Archiva las notas acordadas (las
   preguntas, con `brainme cierra`) y corre `brainme comprueba --todo`: lo que nombre del
   tablero se corrige aquí.
8. **Valores superados:** `brainme donde "<valor anterior>"` por cada dato que cambió. Corrige
   las notas con `brainme cambia --en`; de los entregables, muestra la lista y pregunta cuáles
   actualizar.
