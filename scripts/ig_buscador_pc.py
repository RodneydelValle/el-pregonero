#!/usr/bin/env python3
"""Instagram de las comunidades visto desde el buscador, buscado desde tu PC.

DuckDuckGo no responde a los servidores de GitHub, así que esta parte corre en tu computador (la tarea programada
«El Pregonero - Instagram» de Windows, cada 6 horas). Para cada cuenta de Instagram de config/gustos.json
(comunidades.cuentas) busca «site:instagram.com <cuenta>» con calma (una consulta cada ~20 segundos), guarda el
texto que muestra el buscador en data/ig_buscador.json y lo sube a GitHub. No abre Instagram ni usa tu sesión.
El robot de GitHub lee ese archivo con la IA en cada vuelta y agrega los eventos.

Uso:  python scripts/ig_buscador_pc.py            (busca, guarda y sube)
      python scripts/ig_buscador_pc.py --sin-subir (solo busca y guarda)
"""
from __future__ import annotations

import datetime as dt
import json
import random
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import actualizar as A  # noqa: E402

ARCHIVO = A.DATA / "ig_buscador.json"
REGISTRO = RAIZ / "herramientas" / "ig_buscador.log"   # no se sube (ver .gitignore)
DIAS_GUARDADO = 45   # lo encontrado hace más de esto se borra del archivo
PAUSA_S = (18, 28)   # segundos entre consultas (al azar), para no molestar al buscador


def anotar(*partes):
    linea = f"{dt.datetime.now():%Y-%m-%d %H:%M} " + " ".join(str(p) for p in partes)
    try:
        print(linea, flush=True)
    except Exception:  # noqa: BLE001  (sin consola: pythonw)
        pass
    REGISTRO.parent.mkdir(parents=True, exist_ok=True)
    with REGISTRO.open("a", encoding="utf-8") as f:
        f.write(linea + "\n")


def git(*args) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(RAIZ), *args], capture_output=True, text=True, timeout=120,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def buscar(cfg: dict, previas: dict) -> tuple[dict, int, bool]:
    """Devuelve (publicaciones por url, nuevas, bloqueado)."""
    dias = int((cfg.get("instagram") or {}).get("dias_atras", 30))
    desde = A.HOY - dt.timedelta(days=dias)
    hoy = A.HOY.isoformat()
    nuevas = 0
    cuentas = A.cuentas_instagram(cfg)
    for k, (usuario, c) in enumerate(cuentas):
        if k:
            time.sleep(random.uniform(*PAUSA_S))
        try:
            resultados = A.buscar_ddg(f"site:instagram.com {usuario}")
        except Exception as e:  # noqa: BLE001
            anotar(f"@{usuario}: el buscador no respondió ({e})")
            if A.DDG_FALLAS[0] >= 2:
                anotar("DuckDuckGo no está respondiendo: se deja para la próxima vuelta")
                return previas, nuevas, True
            continue
        encontradas = 0
        for r in resultados:
            url = r["url"].split("?", 1)[0]
            if not A.RE_IG_PUBLICACION.match(url) or not r["resumen"]:
                continue
            publicada = A.fecha_publicacion_ig(r["resumen"])
            if publicada and publicada < desde:
                continue
            if url not in previas:
                nuevas += 1
            previas[url] = {**previas.get(url, {}), "url": url, "cuenta": usuario, "nombre": c.get("nombre", ""),
                            "categoria": c.get("categoria"), "titulo": r["titulo"], "resumen": r["resumen"],
                            "publicada": publicada.isoformat() if publicada else None,
                            "encontrada": previas.get(url, {}).get("encontrada", hoy), "vista": hoy}
            encontradas += 1
        anotar(f"@{usuario}: {encontradas} publicaciones recientes")
    return previas, nuevas, False


def main():
    subir = "--sin-subir" not in sys.argv
    if subir:
        r = git("pull", "--rebase", "--autostash", "-q")
        if r.returncode:
            anotar("no pude traer los cambios de GitHub:", (r.stderr or r.stdout).strip()[:300])
            return
    cfg = A.cargar_json(A.CONFIG, None)
    if not cfg:
        anotar("no encuentro config/gustos.json")
        return
    datos = A.cargar_json(ARCHIVO, {})
    previas = {p["url"]: p for p in datos.get("publicaciones", [])}
    antes = json.dumps(previas, sort_keys=True, ensure_ascii=False)
    previas, nuevas, bloqueado = buscar(cfg, previas)
    corte = (A.HOY - dt.timedelta(days=DIAS_GUARDADO)).isoformat()
    previas = {u: p for u, p in previas.items() if p.get("vista", p.get("encontrada", "")) >= corte}
    if json.dumps(previas, sort_keys=True, ensure_ascii=False) == antes:
        anotar("sin publicaciones nuevas")
        return
    lista = sorted(previas.values(), key=lambda p: (p.get("publicada") or "", p["url"]), reverse=True)
    A.guardar_json(ARCHIVO, {"_nota": __doc__.strip().split("\n\n")[1].replace("\n", " "),
                             "actualizado": dt.datetime.now(A.TZ).isoformat(timespec="minutes"),
                             "publicaciones": lista})
    anotar(f"{nuevas} publicaciones nuevas, {len(lista)} en total" + (" (búsqueda incompleta)" if bloqueado else ""))
    if not subir:
        return
    git("add", str(ARCHIVO))
    r = git("commit", "-q", "-m", f"Instagram desde el buscador: {nuevas} publicaciones nuevas")
    if r.returncode:
        anotar("no pude guardar el cambio:", (r.stderr or r.stdout).strip()[:300])
        return
    for _ in range(3):
        if git("push", "-q").returncode == 0:
            anotar("subido a GitHub")
            return
        git("pull", "--rebase", "--autostash", "-q")
        time.sleep(10)
    anotar("no pude subirlo a GitHub (queda para la próxima vuelta)")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        anotar("error:", repr(e))
        raise
