from lab_config import CFG, CML_URL, MANAGER_URL, TRIAL, SLA, VERIFY_TLS, EXPECTED_SESSIONS
import os
import csv
import json
from collections import Counter
from datetime import datetime

import requests
import urllib3

if not VERIFY_TLS:
    urllib3.disable_warnings()

CML = CML_URL

TOKEN = os.getenv("CML_TOKEN")

if not TOKEN:
    raise SystemExit("ERROR: falta CML_TOKEN")

s = requests.Session()
s.verify = VERIFY_TLS
s.headers["Authorization"] = "Bearer " + TOKEN


def consultar(path, params=None):
    r = s.get(
        CML + path,
        params=params,
        timeout=25
    )
    r.raise_for_status()
    return r.json()


def normalizar(datos):
    if isinstance(datos, list):
        return datos
    if isinstance(datos, dict):
        if "id" in datos:
            return [datos]
        return [
            dict(v, id=v.get("id", k))
            for k, v in datos.items()
            if isinstance(v, dict)
        ]
    return []


def clasificar(n):
    nombre = str(n.get("label", "")).lower()
    tipo = str(n.get("node_definition", "")).lower()
    texto = nombre + " " + tipo

    if "manager" in nombre or "vmanage" in nombre:
        return "SD-WAN Manager"

    if "controller" in nombre or "vbond-controller" in nombre:
        return "SD-WAN Controller"

    if "validator" in nombre or "vbond" in nombre:
        return "SD-WAN Validator"

    if (
        "edge" in nombre
        or "c8000v" in tipo
        or "cat8000v" in tipo
    ):
        return "WAN Edge"

    if "gateway" in nombre:
        return "Gateway"

    if nombre == "mpls":
        return "Transporte MPLS"

    if nombre in ("inet", "internet"):
        return "Transporte Internet"

    if "switch" in nombre:
        return "Switch"

    if (
        nombre in ("santiago", "parral", "arica", "magallanes")
        or "ubuntu" in texto
        or "alpine" in texto
        or "linux" in tipo
    ):
        return "Host Linux"

    if "external" in texto or "ext-conn" in tipo:
        return "Conectividad externa"

    if "vpn0" in nombre:
        return "Red de control"

    return "Otro"


def estado_nodo(lab, nodo):
    # Primero consultar estado incluido en el inventario.
    estado = nodo.get("state")

    if estado is not None and str(estado).strip():
        return str(estado).upper()

    # Si no existe, consultar el estado individual.
    try:
        info = consultar(
            f"/api/v0/labs/{lab}/nodes/{nodo['id']}/state"
        )

        if isinstance(info, str):
            return info.upper()

        if isinstance(info, dict):
            for campo in ("state", "node_state"):
                if info.get(campo) is not None:
                    return str(info[campo]).upper()

    except requests.RequestException:
        pass

    return "NO DISPONIBLE"


def imprimir_titulo(texto):
    print("\n" + "=" * 76)
    print(texto)
    print("=" * 76)


def main():
    imprimir_titulo(
        "INVENTARIO DE TOPOLOGIA - CISCO CATALYST SD-WAN"
    )

    labs = consultar("/api/v0/labs")

    if not isinstance(labs, list) or not labs:
        raise RuntimeError("No se encontraron laboratorios CML")

    equipos = []
    enlaces = []

    for item in labs:
        lab = item.get("id") if isinstance(item, dict) else item

        nodos = normalizar(
            consultar(
                f"/api/v0/labs/{lab}/nodes",
                {"data": "true"}
            )
        )

        links = normalizar(
            consultar(
                f"/api/v0/labs/{lab}/links",
                {"data": "true"}
            )
        )

        mapa = {}

        for n in nodos:
            if not n.get("id"):
                continue

            nombre = str(n.get("label", "Sin nombre"))
            categoria = clasificar(n)
            estado = estado_nodo(lab, n)

            equipo = {
                "laboratorio": lab,
                "nombre": nombre,
                "categoria": categoria,
                "tipo_cml": str(
                    n.get("node_definition", "N/D")
                ),
                "estado": estado,
                "node_id": n["id"]
            }

            equipos.append(equipo)
            mapa[n["id"]] = nombre

        for link in links:
            origen = mapa.get(
                link.get("node_a"), "Desconocido"
            )
            destino = mapa.get(
                link.get("node_b"), "Desconocido"
            )

            enlaces.append({
                "laboratorio": lab,
                "origen": origen,
                "destino": destino,
                "etiqueta": link.get("label", ""),
                "estado": link.get("state", "N/D")
            })

    categorias = Counter(
        e["categoria"] for e in equipos
    )

    imprimir_titulo("RESUMEN POR TIPO DE EQUIPO")

    orden = [
        "WAN Edge",
        "Host Linux",
        "SD-WAN Manager",
        "SD-WAN Controller",
        "SD-WAN Validator",
        "Gateway",
        "Transporte MPLS",
        "Transporte Internet",
        "Switch",
        "Red de control",
        "Conectividad externa",
        "Otro"
    ]

    for categoria in orden:
        cantidad = categorias.get(categoria, 0)
        if cantidad:
            print(f"{categoria:25}: {cantidad}")

    imprimir_titulo("INVENTARIO DETALLADO")

    for e in sorted(
        equipos,
        key=lambda x: (x["categoria"], x["nombre"])
    ):
        print(
            f"{e['nombre'][:24]:24} | "
            f"{e['categoria'][:22]:22} | "
            f"{e['estado']}"
        )

    imprimir_titulo("CONEXIONES DE LA TOPOLOGIA")

    for e in enlaces:
        print(
            f"{e['origen'][:24]:24} -> "
            f"{e['destino'][:24]:24} "
            f"[{e['estado']}]"
        )

    imprimir_titulo("RESUMEN GENERAL")

    estados = Counter(
        e["estado"] for e in equipos
    )

    print("Total dispositivos :", len(equipos))
    print("Total enlaces      :", len(enlaces))
    print("WAN Edge           :", categorias["WAN Edge"])
    print("Hosts Linux        :", categorias["Host Linux"])
    print("Control Components :", sum(
        categorias[c] for c in (
            "SD-WAN Manager",
            "SD-WAN Controller",
            "SD-WAN Validator"
        )
    ))

    print("\nEstados reportados por CML:")
    for estado, cantidad in estados.items():
        print(f"  {estado:20}: {cantidad}")

    fecha = datetime.now().astimezone().isoformat()

    with open(
        "sdwan_topologia.csv",
        "w", newline="", encoding="utf-8-sig"
    ) as f:
        w = csv.DictWriter(
            f, fieldnames=list(equipos[0].keys())
        )
        w.writeheader()
        w.writerows(equipos)

    with open(
        "sdwan_conexiones.csv",
        "w", newline="", encoding="utf-8-sig"
    ) as f:
        w = csv.DictWriter(
            f, fieldnames=list(enlaces[0].keys())
        )
        w.writeheader()
        w.writerows(enlaces)

    with open(
        "sdwan_topologia.json",
        "w", encoding="utf-8"
    ) as f:
        json.dump({
            "fecha": fecha,
            "total_dispositivos": len(equipos),
            "total_enlaces": len(enlaces),
            "categorias": dict(categorias),
            "estados": dict(estados),
            "dispositivos": equipos,
            "conexiones": enlaces
        }, f, indent=2, ensure_ascii=False)

    print("\nEVIDENCIAS GENERADAS")
    print(" - sdwan_topologia.csv")
    print(" - sdwan_conexiones.csv")
    print(" - sdwan_topologia.json")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("ERROR:", error)
        raise SystemExit(1)
