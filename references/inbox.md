# Procesar el inbox

**Terminado cuando:** `00_inbox/` quedó vacío, cada archivo dejó sus notas (o el informe
explica por qué no dejó nada) y `brainme comprueba` pasa limpio.

1. `brainme inbox`: lo que hay, el `origen` de cada archivo y, en la línea `Lectura:`, quién
   lee qué. Haz lo que dice: los marcados "al lector" (largo, PDF, imagen) van al subagente
   `lector`, todos a la vez; los cortos los lees tú, salvo que diga repartirlos en
   subagentes que leen y devuelven las notas propuestas. Las notas las escribes tú, para que
   cada una tenga un solo escritor. Sin subagentes, lee todo tú.
2. Lee cada archivo (`brainme leer <archivo>`) y quédate con lo que cambia algo para el
   proyecto: datos, acuerdos, dudas.
3. Cada idea va a su nota (flujo Guardar), con el `origen` que dio `brainme inbox`; si ya
   tiene nota, se amplía ahí con ese mismo origen. Lo que alguien propuso y nadie decidió es
   una pregunta abierta o un supuesto.
4. Saca cada archivo del inbox: `brainme procesado <archivo> ...` guarda los de texto con
   los originales. Uno con valor propio (un contrato, un Excel, un PDF) va con
   `--a 04_sources`, y su nota lo enlaza: `[[contrato.pdf]]`.
5. `brainme comprueba`.
6. Informa con una tabla corta (nota, carpeta, enlazada a) y, aparte, lo ambiguo y lo
   que no dejó notas.
