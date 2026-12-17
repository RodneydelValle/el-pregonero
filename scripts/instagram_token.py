#!/usr/bin/env python3
"""Deja configurada la lectura de Instagram del robot (API oficial de Meta, gratis).

Se corre UNA vez, en una terminal, desde la carpeta del repo:
    python scripts/instagram_token.py

Pide el token que te da el Explorador de la API Graph de Meta (se escribe sin que se vea) y:
  1. si das el id y la clave secreta de la app, lo cambia por uno de 60 días (si no, usa el que pegues);
  2. busca tu página de Facebook conectada a la cuenta de Instagram de IMP TRAVEL y saca el token de la página,
     que no vence mientras no cambies tu contraseña de Facebook ni quites los permisos;
  3. prueba leer @ragnarokfest.cl;
  4. guarda IG_TOKEN e IG_USER_ID como secretos del repo en GitHub (con gh). Los tokens nunca se muestran.
"""
from __future__ import annotations

import getpass
import json
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

GRAPH = "https://graph.facebook.com"
PRUEBA = "ragnarokfest.cl"


def pedir(ruta: str, **params) -> dict:
    url = f"{GRAPH}/{ruta}?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read().decode("utf-8")).get("error", {})
        except Exception:  # noqa: BLE001
            err = {}
        sys.exit(f"\nMeta respondió con un error ({e.code}): {err.get('message', 'sin detalle')}")


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    args = sys.argv[1:]
    del_portapapeles = "--portapapeles" in args
    cuenta = args[args.index("--cuenta") + 1].lstrip("@").lower() if "--cuenta" in args else ""
    if del_portapapeles:
        # Lee el token copiado (por ejemplo, el ampliado del depurador de tokens) sin mostrarlo y vacía el portapapeles.
        leer = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard"], capture_output=True, text=True)
        token = (leer.stdout or "").strip()
        subprocess.run(["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value ' '"], capture_output=True)
        if not token or " " in token or len(token) < 50:
            sys.exit("En el portapapeles no hay un token (copia el token con el botón de copiar y vuelve a correr).")
        info = pedir("debug_token", input_token=token, access_token=token).get("data", {})
        vence = info.get("expires_at") or 0
        print("✓ Token leído del portapapeles"
              + (" (no vence)." if not vence else f" (vence {__import__('datetime').datetime.fromtimestamp(vence):%d-%m-%Y %H:%M})."))
        if vence and vence - __import__("time").time() < 7 * 86400:
            sys.exit("Ese token es el corto (vence en horas): amplíalo en el depurador de tokens y copia el nuevo.")
        app_id = ""
    else:
        print(__doc__)
        token = getpass.getpass("Pega el token del Explorador de la API Graph (no se verá) y presiona Enter: ").strip()
        if not token:
            sys.exit("No pegaste nada.")
        app_id = input("Id de la app (opcional, Enter para saltar): ").strip()
    if app_id:
        secreto = getpass.getpass("Clave secreta de la app (no se verá): ").strip()
        r = pedir("oauth/access_token", grant_type="fb_exchange_token", client_id=app_id,
                  client_secret=secreto, fb_exchange_token=token)
        token = r["access_token"]
        print("✓ Token cambiado por uno de larga duración.")

    paginas = pedir("me/accounts", fields="name,access_token,instagram_business_account{id,username}",
                    access_token=token).get("data", [])
    con_ig = [p for p in paginas if p.get("instagram_business_account")]
    if not con_ig:
        nombres = ", ".join(p.get("name", "?") for p in paginas) or "ninguna"
        sys.exit(f"\nNo encontré una página de Facebook con Instagram conectado (páginas que veo: {nombres}).\n"
                 "Revisa que la cuenta de Instagram sea profesional, que esté conectada a la página y que el token "
                 "tenga los permisos pages_show_list, instagram_basic y business_management.")
    if cuenta:
        elegidas = [p for p in con_ig if (p["instagram_business_account"].get("username") or "").lower() == cuenta]
        if not elegidas:
            sys.exit(f"\nNinguna página tiene conectada la cuenta @{cuenta} (veo: "
                     + ", ".join("@" + (p["instagram_business_account"].get("username") or "?") for p in con_ig) + ").")
        pagina = elegidas[0]
    elif len(con_ig) > 1:
        for i, p in enumerate(con_ig, 1):
            print(f"  {i}. {p['name']} → @{p['instagram_business_account'].get('username')}")
        pagina = con_ig[int(input("¿Cuál uso? (número): ").strip()) - 1]
    else:
        pagina = con_ig[0]
    ig = pagina["instagram_business_account"]
    token_pagina = pagina["access_token"]
    print(f"✓ Página «{pagina['name']}» con Instagram @{ig.get('username')} (id {ig['id']}).")

    r = pedir(ig["id"], fields=f"business_discovery.username({PRUEBA}){{username,media.limit(3){{timestamp,caption}}}}",
              access_token=token_pagina)
    media = ((r.get("business_discovery") or {}).get("media") or {}).get("data") or []
    print(f"✓ Prueba: leí {len(media)} publicaciones de @{PRUEBA}"
          + (f" (la última del {media[0]['timestamp'][:10]})." if media else "."))

    for nombre, valor in (("IG_TOKEN", token_pagina), ("IG_USER_ID", ig["id"])):
        res = subprocess.run(["gh", "secret", "set", nombre], input=valor, text=True, capture_output=True)
        if res.returncode:
            sys.exit(f"\nNo pude guardar {nombre} en GitHub: {res.stderr.strip()}")
        print(f"✓ Secreto {nombre} guardado en GitHub.")
    print("\nListo. Desde la próxima vuelta (cada hora) el robot lee las cuentas de comunidades de Instagram.")


if __name__ == "__main__":
    main()
