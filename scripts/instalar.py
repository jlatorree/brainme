#!/usr/bin/env python3
"""Instala brainme en Codex y en Antigravity, y el comando `brainme` para cualquier agente: enlaces a
esta carpeta. Con enlaces, actualizar el repo (git pull) actualiza todo. En Claude Code se instala
como plugin (ver README); el comando también sirve ahí.

    python3 scripts/instalar.py            instala o revisa
    python3 scripts/instalar.py --quitar   quita los enlaces
"""

import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMANDO = os.path.join(REPO, "bin", "brainme")
BIN = "~/.local/bin"
# (qué, dónde, a qué apunta). Codex lee los skills de ~/.agents/skills; Antigravity (app, IDE y CLI),
# de ~/.gemini/config/skills. Los dos siguen enlaces.
ENLACES = [("Codex", "~/.agents/skills/brainme", REPO),
           ("Antigravity", "~/.gemini/config/skills/brainme", REPO),
           ("Comando brainme", BIN + "/brainme", COMANDO)]


def enlazar(nombre, destino, objetivo, quitar):
    ruta = os.path.expanduser(destino)
    if os.path.islink(ruta):
        if quitar or os.path.realpath(ruta) != os.path.realpath(objetivo):
            os.remove(ruta)
        else:
            print("%s: ya estaba instalado (%s)." % (nombre, destino))
            return
    elif os.path.exists(ruta):
        print("%s: %s ya existe y no es un enlace de brainme; lo dejé como estaba." % (nombre, destino))
        return
    if quitar:
        print("%s: quitado." % nombre)
        return
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    os.symlink(objetivo, ruta)
    print("%s: instalado en %s." % (nombre, destino))


def en_path(carpeta):
    real = os.path.realpath(os.path.expanduser(carpeta))
    return any(os.path.realpath(os.path.expanduser(d)) == real for d in os.environ.get("PATH", "").split(os.pathsep) if d)


def main():
    quitar = "--quitar" in sys.argv[1:]
    for nombre, destino, objetivo in ENLACES:
        enlazar(nombre, destino, objetivo, quitar)
    if quitar:
        return
    if not en_path(BIN):
        print("%s no está en tu PATH, y sin eso los agentes no encuentran el comando brainme. Corre:\n"
              "    echo 'export PATH=\"$HOME/.local/bin:$PATH\"' >> ~/.zprofile\n"
              "y abre una terminal nueva." % BIN)
    print("Abre una sesión nueva en cada agente para que lo vea.")


if __name__ == "__main__":
    main()
