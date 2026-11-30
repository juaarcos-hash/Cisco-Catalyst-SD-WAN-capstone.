from lab_config import CFG, CML_URL, MANAGER_URL, TRIAL, SLA, VERIFY_TLS, EXPECTED_SESSIONS
import os
import csv
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

import requests
import urllib3
import xlsxwriter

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
    r = s.get(URL + path, params=params, timeout=25)
    r.raise_for_status()
    return r.json()

def nodos_normalizados(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return [dict(v, id=v.get("id", k))
                for k, v in data.items() if isinstance(v, dict)]
    return []

def categoria(n):
    name = str(n.get("label", "")).lower()
    tipo = str(n.get("node_definition", "")).lower()
    if "manager" in name:
        return "SD-WAN Manager"
    if "controller" in name:
        return "SD-WAN Controller"
    if "validator" in name:
        return "SD-WAN Validator"
    if name.startswith("edge"):
        return "WAN Edge"
    if name == "gateway":
        return "Gateway"
    if name in ("inet", "mpls"):
        return "Router de transporte"
    if name.startswith("switch") or name == "vpn0":
        return "Switch / Control"
    if name in ("external", "internet") or "ext-conn" in tipo:
        return "Nube"
    if name in ("santiago", "parral", "arica", "magallanes"):
        return "Host Linux"
    return "Otro"

def estado(lab, n):
    try:
        d = api(f"/api/v0/labs/{lab}/nodes/{n['id']}/state")
        if isinstance(d, str):
            return d.upper()
        if isinstance(d, dict):
            return str(d.get("state", d.get("node_state", "N/D"))).upper()
    except Exception:
        pass
    return str(n.get("state", "NO DISPONIBLE")).upper()

def main():
    fecha = datetime.now().astimezone()
    sello = fecha.strftime("%Y%m%d_%H%M%S")
    carpeta = Path(f"evidencia_infraestructura_{sello}")
    carpeta.mkdir()

    equipos = []
    enlaces = []

    labs = api("/api/v0/labs")
    if not isinstance(labs, list) or not labs:
        raise RuntimeError("No se encontraron laboratorios CML")

    for item in labs:
        lab = item.get("id") if isinstance(item, dict) else item
        nodes = nodos_normalizados(
            api(f"/api/v0/labs/{lab}/nodes", {"data": "true"})
        )
        links = nodos_normalizados(
            api(f"/api/v0/labs/{lab}/links", {"data": "true"})
        )

        nombres = {n.get("id"): n.get("label", "N/D") for n in nodes}

        for n in nodes:
            equipos.append({
                "nombre": n.get("label", "N/D"),
                "categoria": categoria(n),
                "tipo_cml": n.get("node_definition", "N/D"),
                "estado": estado(lab, n),
                "laboratorio": lab
            })

        for l in links:
            enlaces.append({
                "origen": nombres.get(l.get("node_a"), "N/D"),
                "destino": nombres.get(l.get("node_b"), "N/D"),
                "estado": l.get("state", "N/D"),
                "etiqueta": l.get("label", "")
            })

    if not equipos:
        raise RuntimeError("CML no devolvio dispositivos")

    conteo = Counter(e["categoria"] for e in equipos)
    estados = Counter(e["estado"] for e in equipos)
    total = len(equipos)
    nubes = conteo["Nube"]
    virtuales = total - nubes
    iniciados = sum(v for k, v in estados.items()
                    if k in ("BOOTED", "STARTED"))
    sin_estado = estados.get("NO DISPONIBLE", 0)
    otros_estados = total - iniciados - sin_estado

    if otros_estados:
        conclusion = (
            f"CML identifica {virtuales} equipos y {nubes} nubes, "
            f"con {len(enlaces)} enlaces. Se encontraron "
            f"{otros_estados} nodos fuera de BOOTED/STARTED; "
            "se recomienda revisar sus estados."
        )
    elif sin_estado:
        conclusion = (
            f"Se identificaron {total} nodos y {len(enlaces)} enlaces. "
            "Algunos estados no pudieron consultarse; "
            "deben verificarse antes de cerrar la validacion."
        )
    else:
        conclusion = (
            f"Se identificaron {virtuales} equipos virtuales, "
            f"{nubes} nubes y {len(enlaces)} enlaces. "
            "Todos los nodos reportan BOOTED o STARTED. "
            "Esto valida el arranque en CML, pero no por si solo "
            "el funcionamiento de SD-WAN."
        )

    observaciones = [
        ("Inventario",
         f"CML registro {total} nodos: {virtuales} equipos y {nubes} nubes."),
        ("Control central",
         f"Manager: {conteo['SD-WAN Manager']}; "
         f"Controller: {conteo['SD-WAN Controller']}; "
         f"Validator: {conteo['SD-WAN Validator']}."),
        ("WAN Edge",
         f"Se identificaron {conteo['WAN Edge']} routers de borde."),
        ("Hosts de prueba",
         f"Se identificaron {conteo['Host Linux']} hosts por nombre. "
         "El sistema operativo exacto no se valida con esta consulta."),
        ("Conectividad CML",
         f"Se encontraron {len(enlaces)} enlaces declarados."),
        ("Estado de nodos",
         f"{iniciados} en BOOTED/STARTED; "
         f"{otros_estados} en otros estados; "
         f"{sin_estado} sin estado disponible."),
        ("Alcance",
         "La consulta es de solo lectura; no se modificaron equipos."),
    ]

    recomendaciones = [
        "Validar en Manager que los cuatro WAN Edge esten Reachable.",
        "Confirmar Manager, Controller y Validator operativos e In Sync.",
        "Comprobar las 24 sesiones BFD dirigidas y sus SLA.",
        "Verificar las politicas AAR y QoS aplicadas en los Edge.",
        "Respaldar configuraciones, scripts y evidencias antes de expirar el Sandbox.",
        "No confundir BOOTED de CML con conectividad de aplicaciones o servicios.",
    ]

    # CSV de inventario y enlaces.
    def csv_guardar(nombre, filas):
        with open(carpeta / nombre, "w",
                  newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=list(filas[0].keys()))
            w.writeheader()
            w.writerows(filas)

    csv_guardar("inventario_equipos.csv", equipos)
    if enlaces:
        csv_guardar("inventario_enlaces.csv", enlaces)

    # Evidencia estructurada.
    with open(carpeta / "inventario_completo.json",
              "w", encoding="utf-8") as f:
        json.dump({
            "fecha": fecha.isoformat(),
            "resumen": {
                "equipos": virtuales,
                "nubes": nubes,
                "nodos": total,
                "enlaces": len(enlaces),
                "arrancados": iniciados
            },
            "conclusion": conclusion,
            "equipos": equipos,
            "enlaces": enlaces
        }, f, ensure_ascii=False, indent=2)

    # Crear informe Excel.
    salida = carpeta / "Informe_Infraestructura_SD-WAN.xlsx"
    wb = xlsxwriter.Workbook(str(salida))

    titulo = wb.add_format({
        "bold": True, "font_size": 18,
        "font_color": "white", "bg_color": "#183B63",
        "valign": "vcenter"
    })
    subtitulo = wb.add_format({
        "bold": True, "font_size": 12,
        "font_color": "#183B63", "bottom": 1
    })
    encabezado = wb.add_format({
        "bold": True, "bg_color": "#DCE8F3",
        "border": 1
    })
    dato = wb.add_format({
        "text_wrap": True, "valign": "top",
        "bottom": 1, "bottom_color": "#E0E5EC"
    })
    texto = wb.add_format({
        "text_wrap": True, "valign": "top"
    })
    numero = wb.add_format({
        "bold": True, "font_size": 15,
        "font_color": "#183B63"
    })

    resumen = wb.add_worksheet("Resumen")
    detalle = wb.add_worksheet("Inventario")
    distribucion = wb.add_worksheet("Graficos")
    conexiones = wb.add_worksheet("Enlaces")
    revision = wb.add_worksheet("Recomendaciones")

    resumen.set_column("A:A", 27)
    resumen.set_column("B:B", 85)
    resumen.set_row(0, 33)
    resumen.merge_range("A1:B1",
        "INFORME DE INFRAESTRUCTURA CISCO SD-WAN", titulo)

    resumen.write("A3", "Fecha de consulta", encabezado)
    resumen.write("B3", fecha.strftime("%d-%m-%Y %H:%M:%S %Z"), dato)

    indicadores = [
        ("Equipos virtuales", virtuales),
        ("Nubes de conectividad", nubes),
        ("Total nodos CML", total),
        ("Total enlaces", len(enlaces)),
        ("Nodos BOOTED/STARTED", iniciados)
    ]

    for fila, (nombre, valor) in enumerate(indicadores, 4):
        resumen.write(fila, 0, nombre, encabezado)
        resumen.write_number(fila, 1, valor, numero)

    resumen.write("A11", "OBJETIVO", subtitulo)
    resumen.write("B11",
        "Documentar el inventario virtual y su estado de "
        "arranque mediante consultas API REST de CML.", texto)

    resumen.write("A13", "CONCLUSION AUTOMATICA", subtitulo)
    resumen.write("B13", conclusion, texto)
    resumen.set_row(12, 75)

    resumen.write("A16", "OBSERVACIONES TECNICAS", subtitulo)
    for i, (nombre, descripcion) in enumerate(observaciones, 17):
        resumen.write(i, 0, nombre, encabezado)
        resumen.write(i, 1, descripcion, texto)
        resumen.set_row(i, 37)

    detalle.freeze_panes(1, 0)
    detalle.set_column("A:A", 25)
    detalle.set_column("B:B", 24)
    detalle.set_column("C:C", 25)
    detalle.set_column("D:D", 20)
    detalle.set_column("E:E", 42)
    columnas = list(equipos[0].keys())
    for j, col in enumerate(columnas):
        detalle.write(0, j, col.upper(), encabezado)
    for i, e in enumerate(equipos, 1):
        for j, key in enumerate(columnas):
            detalle.write(i, j, str(e[key]), dato)
    detalle.autofilter(0, 0, len(equipos), len(columnas)-1)

    distribucion.set_column("A:A", 29)
    distribucion.set_column("B:B", 17)
    distribucion.write_row("A1", ["Categoria", "Cantidad"], encabezado)
    for i, (cat, cantidad) in enumerate(sorted(conteo.items()), 1):
        distribucion.write(i, 0, cat)
        distribucion.write_number(i, 1, cantidad)

    grafico = wb.add_chart({"type": "column"})
    grafico.add_series({
        "name": "Dispositivos",
        "categories": ["Graficos", 1, 0, len(conteo), 0],
        "values": ["Graficos", 1, 1, len(conteo), 1],
        "data_labels": {"value": True}
    })
    grafico.set_title({"name": "Distribucion de nodos CML"})
    grafico.set_y_axis({"name": "Cantidad"})
    grafico.set_x_axis({"name": "Categoria"})
    grafico.set_legend({"none": True})
    grafico.set_size({"width": 780, "height": 400})
    distribucion.insert_chart("D3", grafico)

    distribucion.write("A17", "Estado CML", encabezado)
    distribucion.write("B17", "Cantidad", encabezado)
    for i, (est, cantidad) in enumerate(sorted(estados.items()), 17):
        distribucion.write(i, 0, est)
        distribucion.write_number(i, 1, cantidad)

    grafico2 = wb.add_chart({"type": "doughnut"})
    grafico2.add_series({
        "name": "Estado de nodos",
        "categories": ["Graficos", 17, 0, 16+len(estados), 0],
        "values": ["Graficos", 17, 1, 16+len(estados), 1],
        "data_labels": {"percentage": True}
    })
    grafico2.set_title({"name": "Estados reportados por CML"})
    grafico2.set_size({"width": 530, "height": 310})
    distribucion.insert_chart("D25", grafico2)

    conexiones.set_column("A:B", 27)
    conexiones.set_column("C:C", 16)
    conexiones.set_column("D:D", 65)
    for j, col in enumerate(["Origen", "Destino", "Estado", "Etiqueta"]):
        conexiones.write(0, j, col, encabezado)
    for i, e in enumerate(enlaces, 1):
        conexiones.write_row(
            i, 0,
            [str(e[k]) for k in ("origen","destino","estado","etiqueta")],
            dato
        )
    if enlaces:
        conexiones.autofilter(0, 0, len(enlaces), 3)

    revision.set_column("A:A", 8)
    revision.set_column("B:B", 105)
    revision.write_row("A1", ["N°", "Recomendacion"], encabezado)
    for i, recomendacion in enumerate(recomendaciones, 1):
        revision.write_number(i, 0, i)
        revision.write(i, 1, recomendacion, dato)
        revision.set_row(i, 34)

    for sh in (resumen, detalle, distribucion, conexiones, revision):
        sh.set_landscape()
        sh.fit_to_pages(1, 0)

    wb.close()

    print("\n" + "=" * 68)
    print("INFORME AUTOMATICO DE INFRAESTRUCTURA")
    print("=" * 68)
    print("Fecha:", fecha.isoformat())
    print("Equipos virtuales :", virtuales)
    print("Nubes             :", nubes)
    print("Total nodos       :", total)
    print("Total enlaces     :", len(enlaces))
    print("BOOTED / STARTED  :", iniciados)
    print("\nCONCLUSION:")
    print(conclusion)
    print("\nEVIDENCIAS GENERADAS:")
    for archivo in sorted(carpeta.iterdir()):
        print(" -", archivo.name)
    print("\nCarpeta:", carpeta)

if __name__ == "__main__":
    main()
