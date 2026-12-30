# Procesar el inbox

**Terminado cuando:** `00_inbox/` quedó vacío, lo que cambia el proyecto está en el tablero (o
el informe explica por qué un archivo no dejó nada), el usuario resolvió o aplazó cada
contradicción y `brainme comprueba` pasa limpio.

1. `brainme inbox`: lo que hay, el `origen` de cada archivo y, en la línea `Lectura:`, quién
   lee qué. Haz lo que dice: los marcados "al lector" (largo, PDF, imagen) van al subagente
   `lector`, todos a la vez; los cortos los lees tú, salvo que diga repartirlos en
   subagentes que leen y devuelven un borrador. El tablero y las notas los escribes tú, para
   que tengan un solo escritor. Sin subagentes, lee todo tú.
2. Lee cada archivo (`brainme leer <archivo>`) y quédate con lo que cambia algo para el
   proyecto: datos, acuerdos, dudas.
3. Compara con el tablero y sigue Guardar, con el `origen` que dio `brainme inbox`:
   - **Agrega** algo nuevo: una línea en su tema. Nota, solo por las señales de "La
     estructura crece con el proyecto": un acta normal deja varias líneas y ninguna nota.
   - **Contradice** lo vigente: es una duda. Reúnelas y pregúntalas en un solo mensaje, con
     lo que dice el tablero, lo que dice el archivo y quién lo dijo; con la respuesta, `cambia`.
   - Lo que alguien propuso y nadie decidió va a Dudas abiertas.
4. Saca cada archivo del inbox: `brainme procesado <archivo> ...` guarda los de texto con
   los originales. Uno con valor propio (un contrato, un Excel, un PDF) va con
   `--a 04_sources`, y su nota lo enlaza: `[[contrato.pdf]]`.
5. `brainme comprueba`.
6. Informa en pocas líneas: qué entró al tablero, qué cambió (antes y ahora), qué notas
   creaste y por qué, y lo que no dejó nada.
