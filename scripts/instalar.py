#!/usr/bin/env python3
"""Instala brainme como skill de Codex y de Antigravity: un enlace a esta carpeta en la carpeta de
skills de cada uno. Con un enlace, actualizar el repo (git pull) actualiza el skill. En Claude Code
se instala como plugin (ver README).

    python3 scripts/instalar.py            instala o revisa
    python3 scripts/instalar.py --quitar   quita los enlaces
"""

import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESTINOS = {"Codex": "~/.agents/skills/brainme", "Antigravity": "~/.gemini/config/skills/brainme"}


def main():
    quitar = "--quitar" in sys.argv[1:]
    for agente, destino in DESTINOS.items():
        ruta = os.path.expanduser(destino)
        if os.path.islink(ruta):
            if quitar or os.path.realpath(ruta) != REPO:
                os.remove(ruta)
            else:
                print("%s: ya estaba instalado (%s)." % (agente, destino))
                continue
        elif os.path.exists(ruta):
            print("%s: %s ya existe y no es un enlace de brainme; lo dejé como estaba." % (agente, destino))
            continue
        if quitar:
            print("%s: quitado." % agente)
            continue
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        os.symlink(REPO, ruta)
        print("%s: instalado en %s. Abre una sesión nueva para que lo vea." % (agente, destino))


if __name__ == "__main__":
    main()
