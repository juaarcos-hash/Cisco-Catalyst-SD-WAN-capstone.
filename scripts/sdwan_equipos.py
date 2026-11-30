from lab_config import CFG, CML_URL, MANAGER_URL, TRIAL, SLA, VERIFY_TLS, EXPECTED_SESSIONS
import os
import requests
import urllib3
from collections import defaultdict

if not VERIFY_TLS:
    urllib3.disable_warnings()

URL = CML_URL
TOKEN = os.getenv("CML_TOKEN")

if not TOKEN:
    raise SystemExit("ERROR: falta CML_TOKEN")

s = requests.Session()
s.verify = VERIFY_TLS
s.headers["Authorization"] = "Bearer " + TOKEN

def api(path, params=None):
    r = s.get(URL + path, params=params, timeout=20)
    r.raise_for_status()
    return r.json()

def clasificar(nombre):
    n = nombre.lower()

    if "manager" in n:
        return "SD-WAN Manager"
    if "controller" in n:
        return "SD-WAN Controller"
    if "validator" in n:
        return "SD-WAN Validator"
    if n.startswith("edge"):
        return "WAN Edge C8000V"
    if n.startswith("switch") or n == "vpn0":
        return "Switch / Red de control"
    if n == "gateway":
        return "Router Gateway"
    if n in ("inet", "mpls"):
        return "Router de transporte"
    if n in ("santiago", "parral", "arica", "magallanes"):
        return "Host Linux"
    if n in ("external", "internet"):
        return "Nube de conectividad"
    return "Otro equipo"

labs = api("/api/v0/labs")
grupos = defaultdict(list)

for item in labs:
    lab = item["id"] if isinstance(item, dict) else item
    nodos = api(
        f"/api/v0/labs/{lab}/nodes",
        {"data": "true"}
    )

    if isinstance(nodos, dict):
        nodos = list(nodos.values())

    for nodo in nodos:
        if not isinstance(nodo, dict):
            continue

        nombre = nodo.get("label", "Sin nombre")
        categoria = clasificar(nombre)
        grupos[categoria].append(nombre)

print("=" * 65)
print("INVENTARIO DE EQUIPOS - CISCO CATALYST SD-WAN")
print("=" * 65)

orden = [
    "SD-WAN Manager",
    "SD-WAN Controller",
    "SD-WAN Validator",
    "WAN Edge C8000V",
    "Host Linux",
    "Router Gateway",
    "Router de transporte",
    "Switch / Red de control",
    "Otro equipo",
    "Nube de conectividad"
]

total_equipos = 0
total_nubes = 0

for categoria in orden:
    nombres = grupos.get(categoria, [])
    if not nombres:
        continue

    print(f"\n{categoria}: {len(nombres)}")
    for nombre in sorted(nombres):
        print("  -", nombre)

    if categoria == "Nube de conectividad":
        total_nubes += len(nombres)
    else:
        total_equipos += len(nombres)

print("\n" + "=" * 65)
print("RESUMEN GENERAL")
print("=" * 65)
print("Equipos virtuales :", total_equipos)
print("Nubes             :", total_nubes)
print("Total nodos CML   :", total_equipos + total_nubes)
print("=" * 65)
