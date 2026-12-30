# Revisar el jardín

**Terminado cuando:** `brainme jardin` dice "Por revisar: 0 notas" y cada cosa que listó
`brainme comprueba --todo` quedó resuelta o el usuario decidió dejarla así. Se puede parar
después de cualquier tanda: lo marcado queda hecho; anota en la bitácora cuántas faltan.

## Verificar, por tandas

1. `brainme jardin` da la próxima tanda.
2. `brainme leer --original <las notas de la tanda>` y compara cada nota con su original:
   - **Dice lo mismo:** queda como está.
   - **Dice otra cosa:** corrige la nota con `brainme cambia --en <nota>`. Un dato crítico se
     compara palabra por palabra con su `## Texto exacto`.
   - **El original duda o no alcanza:** `certeza: supuesto`; en una decisión, una pregunta
     abierta.
   - **Sin archivo** (salió de una conversación): vale el `origen` si dice quién y cuándo; si
     no lo dice, pregúntale al usuario.
3. **Un OK por tanda:** una tabla corta con cada cambio (nota, qué cambia, por qué). Con el
   OK, aplícalo y marca la tanda entera, también las que quedaron igual:
   `brainme jardin --hecho <las notas de la tanda>`. Sigue con la próxima.

## Consolidar

4. `brainme comprueba --todo`, y lee las notas que nombra. En cada duplicado, y entre las
   notas de un mismo tema, mira si cuentan distinto un mismo hecho: rige el tablero y, si no lo
   dice, lo más reciente que alguien sostiene; la otra se corrige con `brainme cambia --en`. Si
   no se sabe cuál rige, es una duda (`SKILL.md`, Dudas). Una nota "con más historia que
   contenido vigente" se reescribe con lo que rige, y su `## Actualizaciones` pasa a
   `historial.md`.
5. **Un OK para todo:** una tabla corta con qué harás con cada cosa que listó. Un par de
   duplicados se fusiona: la que queda recibe cada dato vigente de la otra,
   que pasa al `archive/` de su carpeta. El resumen y el enlace que faltan salen de la nota
   (si faltan muchos resúmenes, usa el flujo de resúmenes en lotes de `references/ordenar.md`);
   quién decidió o cuánto pesa una pregunta, de la nota, su original o el usuario.
6. Con el OK, aplícalo y corre otra vez `brainme comprueba --todo`. Las notas que cambiaste
   vuelven a `brainme jardin`: reléelas y márcalas.
