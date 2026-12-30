# Configurar un proyecto

**Terminado cuando:** la carpeta tiene `00_inbox/`, `tablero.md`, `AGENTS.md` con la sección
`## brainme` y `CLAUDE.md` que lo importa, el usuario vio qué creaste y cómo va a crecer, y lo
que contó del proyecto ya está en el tablero.

Primero instala lo mínimo y después conversa. Una carpeta vacía se configura igual: lo que
falte saber se llena cuando el usuario lo cuente.

1. **Carpeta:** el proyecto es la carpeta donde se abrió la sesión. Solo si es la carpeta
   personal, el Escritorio o Documentos, pregunta antes en qué carpeta vive.
2. **Python 3:** `xcode-select -p`. Si falla, corre `xcode-select --install` y pide al
   usuario que acepte el aviso de macOS y te avise cuando termine.
3. **¿Varios proyectos?** Si el usuario pidió llevar varios con un contexto general, sigue
   "Configurar" en `references/multiproyecto.md`. Si la carpeta está dentro de una carpeta
   multiproyecto, es un proyecto nuevo: sigue ahí "Nuevo proyecto".
4. **Instala:** `brainme crear`, con `--trata "<de qué trata>"` si ya lo sabes por la
   conversación. Si `brainme autor` no tiene nombre, haz lo que propone.
5. **Lee lo que ya había** en la carpeta (nombres y, si son pocos, contenido) y lleva al
   tablero lo que se entienda, dicho como propuesta. Los archivos se quedan donde están; si
   hay trabajo previo, ofrece ordenarlo (`references/ordenar.md`).
6. **Mensaje final**, en pocas líneas: qué creaste, cómo crece (según lo que viste en la
   carpeta) y una sola pregunta abierta. Por ejemplo:

   ```
   Listo, brainme ya funciona en esta carpeta. Empieza con lo mínimo:
   - tablero.md: lo vigente del proyecto, en un solo lugar.
   - 00_inbox: donde dejas actas, apuntes o documentos.
   Las demás carpetas (fuentes, entregables, notas) las agrego cuando el proyecto las necesite,
   y te aviso. Firmas como Ana Pérez.
   ¿De qué trata el proyecto y qué buscas ahora? Cuéntamelo como quieras, o deja algo en el inbox.
   ```

7. Con lo que cuente, llena `De qué trata` en `AGENTS.md` y el tablero.
