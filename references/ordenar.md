# Ordenar una carpeta con avance previo

**Terminado cuando:** `brainme ordenar inventario` marca 0 archivos por ordenar (salvo los que
el usuario decidió dejar), la salida de `mover` dice "Enlaces rotos: X antes, Y después" con
Y igual o menor que X, no quedan nombres repetidos y `brainme comprueba --todo` no lista nada
de lo que se movió a `01_knowledge/` a `05_exports/`.

Usa siempre `brainme ordenar mover` para mover archivos (nunca `mv`).

1. **Inventario:** `brainme ordenar inventario --tabla`. Clasifica con la tabla y la vista
   previa; abre una nota completa (`brainme leer`) solo si la vista previa no alcanza. Si
   avisa de archivos no descargados de iCloud, pide al usuario que los abra antes de seguir.
2. **Clasifica** cada archivo:

   | Qué es | Destino |
   |---|---|
   | Nota clara de un solo tipo (una idea, una decisión o una pregunta) | `01_knowledge/`, `02_decisions/` o `03_open_questions/`, con `tipo` (y `estado` si aplica) |
   | Notas de reunión, notas largas con varias ideas, borradores, apuntes | `00_inbox/`: después se procesan |
   | Informe, presentación u otro entregable que hizo el equipo, también ya enviado | `05_exports/` |
   | Canvas de Obsidian (`.canvas`) | `05_exports/` |
   | Adjunto que una nota incrusta o enlaza ("usado por" mayor que 0) | La misma carpeta que la nota que lo usa |
   | Documento que mandó otro (contrato, brief, Excel, PDF) que ninguna nota usa | `00_inbox/`: al procesarlo, va a `04_sources/` si tiene valor propio |
   | Algo que no sabes qué es (código, zips, formatos raros) | Se queda donde está; pregunta |

   - Los archivos conservan su nombre. Si dos se llaman igual (el inventario los lista), uno
     recibe un sufijo que los distinga (`ideas-cliente-a.md`).
   - La carpeta de origen se conserva como tag (`Cliente A/` agrega `cliente-a`), para no
     perder la agrupación que tenía el usuario.
   - `docs/`, y `AGENTS.md`, `CLAUDE.md`, `README.md`, `tablero.md`, `historial.md` y `bitacora.md` de la raíz,
     se quedan.
3. **Plan con un solo OK:** muestra una tabla por destino (cuántos archivos y ejemplos), los
   dudosos y los renombres por nombre repetido. Es la única confirmación que pides para mover.
4. **Mover:** escribe el plan en `.brainme/plan-orden.json` y corre
   `brainme ordenar mover --plan .brainme/plan-orden.json`. Un `a` que termina en `/`
   conserva el nombre del archivo:

   ```json
   {
     "movimientos": [
       {"de": "Reuniones/2024-05-02 Kickoff.md", "a": "00_inbox/", "tags": ["reuniones"]},
       {"de": "Ideas/precio por uso.md", "a": "01_knowledge/", "frontmatter": {"tipo": "conocimiento"}, "tags": ["ideas"]},
       {"de": "Cliente A/ideas.md", "a": "00_inbox/ideas-cliente-a.md", "tags": ["cliente-a"]},
       {"de": "diagrama journey.png", "a": "00_inbox/"}
     ]
   }
   ```

   Si `mover` reporta errores en el plan, corrígelos y reintenta (el script respalda en
   `.brainme/respaldos/` y registra el movimiento antes de mover).
5. **Wikilinks:** `brainme ordenar wikilinks` convierte los links markdown internos entre
   notas en wikilinks.
6. **Completa las notas que quedaron en 01 a 05:** `brainme comprueba --todo` dice cuáles no
   tienen resumen, enlace a otra nota o los campos de su tipo.
   - **Resúmenes:** hasta 10, escríbelos tú con lo que dice cada nota (`brainme leer`). Más
     de 10: `brainme ordenar resumenes` los reparte en lotes; lanza un subagente `resumidor`
     por lote, todos a la vez, con las instrucciones de `agents/resumidor.md` y la ruta del
     script (en Claude Code, `brainme:resumidor`; si no puedes lanzar subagentes, hazlo tú
     con esas instrucciones). Después lee 5 resúmenes al azar contra su nota; si alguno no
     dice la idea, reescribe los de su lote.
   - **Campos:** si una tenía otro `tipo` (`idea`, `nota`), corrígelo. `autor`, solo si
     consta quién la escribió. Lo deducido va con `certeza: supuesto`.
7. **Cuéntale en simple:** cuántos archivos ordenó y dónde, cuántos enlaces corrigió, qué
   quedó en `00_inbox/` para procesar y qué dejó sin tocar. Ofrece procesar el inbox, por
   tandas si son muchos.
8. **Deshacer:** si algo no le gusta, `brainme ordenar deshacer` devuelve cada archivo a su
   lugar y vuelve a corregir los enlaces (el frontmatter agregado se conserva). Último
   recurso: el zip de `.brainme/respaldos/`.
