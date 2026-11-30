from lab_config import CFG, CML_URL, MANAGER_URL, TRIAL, SLA, VERIFY_TLS, EXPECTED_SESSIONS
import os
import sys
import csv
import json
import time	
import subprocess
from pathlib import Path
from datetime import datetime, timezone

import requests
import urllib3
import xlsxwriter

if not VERIFY_TLS:
    urllib3.disable_warnings()

PRUEBAS = {
    "failover": ("sdwan_failover_auto.py", "failover_test"),
    "sla": ("sdwan_sla_test.py", "sla_degradation_test")
}

MANAGER = MANAGER_URL

TOKEN = os.getenv("SDWAN_TOKEN")
EDGE = TRIAL["source"]
DESTINO = TRIAL["destination"]

UMBRAL = SLA

if len(sys.argv) != 2 or sys.argv[1] not in PRUEBAS:
    sys.exit("Uso: python sdwan_pruebas_informe.py failover|sla")

if not TOKEN:
    sys.exit("ERROR: falta SDWAN_TOKEN")

MODO = sys.argv[1]
SCRIPT, PREFIJO = PRUEBAS[MODO]
SCRIPT = str(Path(__file__).resolve().parent / SCRIPT)

if not Path(SCRIPT).is_file():
    sys.exit("ERROR: falta el archivo " + SCRIPT)

AHORA = datetime.now().astimezone()
CARPETA = Path(
    f"evidencia_{MODO}_{AHORA:%Y%m%d_%H%M%S}"
)
CARPETA.mkdir()
# Ejecutar cada ensayo en su propia carpeta para evitar resultados antiguos.

sesion = requests.Session()
sesion.verify = VERIFY_TLS
sesion.headers["Authorization"] = "Bearer " + TOKEN

muestras = []
eventos = []
inicio = time.monotonic()


def fecha():
    return datetime.now(timezone.utc).isoformat()


def segundos():
    return round(time.monotonic() - inicio, 3)


def evento(texto):
    eventos.append({
        "fecha_utc": fecha(),
        "segundos": segundos(),
        "evento": texto
    })
    print(texto, flush=True)


def consultar(endpoint):
    r = sesion.get(
        MANAGER + endpoint,
        params={"deviceId": EDGE},
        timeout=15
    )
    r.raise_for_status()
    datos = r.json().get("data", [])
    if not isinstance(datos, list):
        raise RuntimeError("Respuesta inesperada de Manager")
    return datos


def numero(valor):
    try:
        return float(valor)
    except (ValueError, TypeError):
        return None


def medir(fase):
    bfd = consultar("/dataservice/device/bfd/sessions")
    stats = consultar("/dataservice/device/app-route/statistics")

    instante = segundos()

    for color in ("mpls", "biz-internet"):
        sesiones = [
            x for x in bfd
            if x.get("system-ip") == DESTINO
            and x.get("local-color") == color
            and x.get("color") == color
        ]

        estado = (
            str(sesiones[0].get("state", "")).lower()
            if sesiones else "missing"
        )

        metricas = []
        for x in stats:
            if (
                x.get("remote-system-ip") == DESTINO
                and x.get("local-color") == color
                and x.get("remote-color") == color
            ):
                valores = [
                    numero(x.get("mean-loss")),
                    numero(x.get("mean-latency")),
                    numero(x.get("mean-jitter"))
                ]
                if all(v is not None for v in valores):
                    metricas.append(valores)

        def maximo(pos):
            return max(
                (x[pos] for x in metricas),
                default=None
            )

        loss = maximo(0)
        lat = maximo(1)
        jit = maximo(2)

        cumple = (
            estado == "up"
            and loss is not None
            and lat is not None
            and jit is not None
            and loss <= UMBRAL["loss"]
            and lat <= UMBRAL["latency"]
            and jit <= UMBRAL["jitter"]
        )

        fila = {
            "fecha_utc": fecha(),
            "segundos": instante,
            "fase": fase,
            "origen": EDGE,
            "destino": DESTINO,
            "transporte": color,
            "bfd": estado,
            "loss": loss,
            "latency": lat,
            "jitter": jit,
            "sla": "PASS" if cumple else "FAIL"
        }

        muestras.append(fila)

        if color == "mpls":
            print(
                f"{instante:7.2f}s | {fase:10} | "
                f"BFD:{estado:7} | "
                f"Loss:{loss} | Lat:{lat} | "
                f"Jit:{jit} | SLA:{fila['sla']}",
                flush=True
            )


def captura(fase):
    try:
        medir(fase)
    except Exception as e:
        evento("ERROR CONSULTA API: " + str(e))


def guardar_csv(nombre, datos):
    if not datos:
        return

    with open(
        CARPETA / nombre, "w",
        newline="", encoding="utf-8-sig"
    ) as f:
        w = csv.DictWriter(
            f, fieldnames=list(datos[0].keys())
        )
        w.writeheader()
        w.writerows(datos)


def obtener_resultado():
    ruta = CARPETA / (PREFIJO + ".json")

    if ruta.exists():
        try:
            with open(ruta, encoding="utf-8") as f:
                return json.load(f).get("summary", {})
        except Exception as e:
            evento("ERROR JSON RESULTADO: " + str(e))

    return {}


def preparar_excel(resultado, codigo):
    archivo = CARPETA / f"Informe_Capstone_{MODO}.xlsx"
    wb = xlsxwriter.Workbook(str(archivo))

    titulo = wb.add_format({
        "bold": True,
        "font_size": 17,
        "font_color": "white",
        "bg_color": "#183B63"
    })

    cabecera = wb.add_format({
        "bold": True,
        "bg_color": "#DCE8F3",
        "border": 1
    })

    texto = wb.add_format({
        "text_wrap": True,
        "valign": "top"
    })

    numerico = wb.add_format({
        "num_format": "0.000"
    })

    resumen = wb.add_worksheet("Resumen")
    telemetria = wb.add_worksheet("Telemetria")
    graficos = wb.add_worksheet("Graficos")
    eventos_ws = wb.add_worksheet("Eventos")
    recomendaciones = wb.add_worksheet("Recomendaciones")

    resumen.set_column("A:A", 30)
    resumen.set_column("B:B", 95)
    resumen.set_row(0, 34)
    resumen.merge_range(
        "A1:B1",
        "INFORME AUTOMATICO CISCO CATALYST SD-WAN",
        titulo
    )

    nombre = (
        "FAILOVER FISICO MPLS"
        if MODO == "failover"
        else "DEGRADACION SLA / AAR"
    )

    estado = resultado.get("final", "NO DISPONIBLE")
    if codigo != 0:
        estado = "FAIL"

    deteccion = resultado.get("detection_seconds")
    recuperacion = resultado.get("recovery_seconds")

    datos_resumen = [
        ("Prueba", nombre),
        ("Resultado script", estado),
        ("Fecha de ejecucion", AHORA.isoformat()),
        ("Origen", f"{CFG['sites'][EDGE]} - {TRIAL['source_edge']} - {EDGE}"),
        ("Destino", f"{CFG['sites'][DESTINO]} - {TRIAL['destination_edge']} - {DESTINO}"),
        ("Deteccion observada (s)", deteccion),
        ("Recuperacion observada (s)", recuperacion),
        ("Transporte afectado", "MPLS"),
        ("Transporte alternativo", "biz-internet")
    ]

    for i, (clave, valor) in enumerate(datos_resumen, 3):
        resumen.write(i, 0, clave, cabecera)
        if isinstance(valor, (int, float)):
            resumen.write_number(i, 1, valor, numerico)
        else:
            resumen.write(i, 1, str(valor), texto)

    mpls = [
        x for x in muestras
        if x["transporte"] == "mpls"
    ]

    validas = [
        x for x in mpls
        if all(x[k] is not None for k in (
            "loss", "latency", "jitter"
        ))
    ]

    max_loss = max(
        (x["loss"] for x in validas), default=None
    )
    max_lat = max(
        (x["latency"] for x in validas), default=None
    )
    max_jit = max(
        (x["jitter"] for x in validas), default=None
    )

    if MODO == "failover":
        descripcion = (
            "Se ejecuto un corte controlado de MPLS "
            "mediante la API de CML. El script verifico "
            "la deteccion BFD y la recuperacion del "
            "transporte. El estado de Internet se "
            "consulto durante la falla. Los tiempos "
            "representan observaciones mediante API."
        )
    else:
        descripcion = (
            "Se aplico degradacion controlada a MPLS "
            "mediante CML. Manager registro metricas "
            "de perdida, latencia y jitter durante el "
            "ensayo. BFD y el cumplimiento del SLA "
            "se analizaron mediante API REST."
        )

    if validas:
        descripcion += (
            f" Maximos observados MPLS: perdida "
            f"{max_loss:.2f}%, latencia {max_lat:.2f} ms "
            f"y jitter {max_jit:.2f} ms."
        )

    if estado != "PASS":
        descripcion += (
            " El script no confirmo todos los criterios "
            "de aceptacion; revisar la salida original."
        )

    resumen.write("A15", "Interpretacion tecnica", cabecera)
    resumen.write("B15", descripcion, texto)
    resumen.set_row(14, 110)

    resumen.write("A17", "Validacion AAR", cabecera)
    resumen.write(
        "B17",
        "La seleccion efectiva del camino debe "
        "comprobarse mediante service-path en Edge1. "
        "BFD UP o SLA PASS por si solos no demuestran "
        "que el flujo cambio de transporte.",
        texto
    )
    resumen.set_row(16, 75)

    resumen.write("A19", "Alcance de medicion", cabecera)
    resumen.write(
        "B19",
        "Los datos proceden de sondeos de las API de "
        "Manager. No representan necesariamente nuevas "
        "mediciones por cada consulta ni la duracion "
        "exacta de perdida de paquetes.",
        texto
    )
    resumen.set_row(18, 75)

    # Datos para graficos editables en Excel.
    columnas = [
        "fecha_utc", "segundos", "fase", "origen",
        "destino", "transporte", "bfd",
        "loss", "latency", "jitter", "sla"
    ]

    telemetria.set_column("A:A", 34)
    telemetria.set_column("B:K", 17)
    telemetria.freeze_panes(1, 0)

    for j, clave in enumerate(columnas):
        telemetria.write(0, j, clave, cabecera)

    for i, fila in enumerate(muestras, 1):
        for j, clave in enumerate(columnas):
            valor = fila[clave]
            if isinstance(valor, (int, float)):
                telemetria.write_number(i, j, valor)
            elif valor is not None:
                telemetria.write(i, j, str(valor))

    if muestras:
        telemetria.autofilter(
            0, 0, len(muestras), len(columnas)-1
        )

    # Serie temporal alineada por transporte.
    graficos.set_column("A:I", 19)
    titulos = [
        "Segundos", "MPLS loss", "INET loss",
        "MPLS latency", "INET latency",
        "MPLS jitter", "INET jitter",
        "MPLS BFD", "INET BFD"
    ]
    graficos.write_row(0, 0, titulos, cabecera)

    pares = {}
    for fila in muestras:
        t = fila["segundos"]
        pares.setdefault(t, {})[fila["transporte"]] = fila

    for i, (t, par) in enumerate(sorted(pares.items()), 1):
        graficos.write_number(i, 0, t)

        for color, offset in (
            ("mpls", 0), ("biz-internet", 1)
        ):
            fila = par.get(color, {})
            for k, campo in enumerate(
                ("loss", "latency", "jitter")
            ):
                valor = fila.get(campo)
                if valor is not None:
                    graficos.write_number(
                        i, 1 + 2*k + offset, valor
                    )

            if fila:
                graficos.write_number(
                    i, 7 + offset,
                    1 if fila["bfd"] == "up" else 0
                )

    series = [
        ("Perdida de paquetes (%)", 1, 2, SLA["loss"]),
        ("Latencia (ms)", 3, 4, SLA["latency"]),
        ("Jitter (ms)", 5, 6, SLA["jitter"]),
        ("Estado BFD (UP=1)", 7, 8, None)
    ]

    cantidad = len(pares)

    for indice, (nombre_grafico, c1, c2, limite) in enumerate(series):
        if not cantidad:
            break

        grafico = wb.add_chart({"type": "line"})

        for col, nombre_color in (
            (c1, "mpls"),
            (c2, "biz-internet")
        ):
            grafico.add_series({
                "name": nombre_color,
                "categories": [
                    "Graficos", 1, 0, cantidad, 0
                ],
                "values": [
                    "Graficos", 1, col, cantidad, col
                ]
            })

        grafico.set_title({"name": nombre_grafico})
        grafico.set_x_axis({
            "name": "Tiempo desde inicio del monitor (s)"
        })
        grafico.set_y_axis({"name": nombre_grafico})
        grafico.set_legend({"position": "bottom"})
        grafico.set_size({
            "width": 690, "height": 340
        })

        fila_grafico = 2 + indice * 19
        graficos.insert_chart(f"K{fila_grafico}", grafico)

        if limite is not None:
            graficos.write(
                fila_grafico - 1, 10,
                f"Umbral SLA: {limite}"
            )

    # Registro de eventos.
    eventos_ws.set_column("A:A", 34)
    eventos_ws.set_column("B:B", 15)
    eventos_ws.set_column("C:C", 85)

    eventos_ws.write_row(
        "A1", ["Fecha UTC", "Segundo", "Evento"],
        cabecera
    )

    for i, e in enumerate(eventos, 1):
        eventos_ws.write(i, 0, e["fecha_utc"])
        eventos_ws.write_number(i, 1, e["segundos"])
        eventos_ws.write(i, 2, e["evento"])

    # Recomendaciones para el informe de ingenieria.
    recomendaciones.set_column("A:A", 9)
    recomendaciones.set_column("B:B", 105)

    consejos = [
        "Verificar las 24 sesiones BFD antes y despues del ensayo.",
        "Confirmar que MPLS quedo restaurado en CML.",
        "Revisar que los dos transportes vuelvan a cumplir el SLA.",
        "Guardar CSV, JSON y Excel antes de terminar el Sandbox.",
        "Validar el flujo UDP 5201 por service-path de Edge1.",
        "Distinguir tiempo de sondeo API de perdida real de trafico.",
        "Adjuntar capturas de Manager y CML como evidencia adicional."
    ]

    recomendaciones.write_row(
        "A1", ["N", "Recomendacion"], cabecera
    )

    for i, consejo in enumerate(consejos, 1):
        recomendaciones.write_number(i, 0, i)
        recomendaciones.write(i, 1, consejo, texto)
        recomendaciones.set_row(i, 36)

    wb.close()
    return archivo


def main():
    print("=" * 70)
    print("AUTOMATIZACION DE EVIDENCIAS - CISCO SD-WAN")
    print("Prueba:", MODO.upper())
    print("Carpeta:", CARPETA)
    print("=" * 70)

    evento("INICIO MONITOREO")

    print("\n>>> ESTADO INICIAL")
    for _ in range(3):
        captura("INICIAL")
        time.sleep(2)

    evento("INICIO PRUEBA")

    salida = CARPETA / "ejecucion_prueba.txt"
    proceso = None
    codigo = 1

    try:
        with open(salida, "w", encoding="utf-8") as f:
            proceso = subprocess.Popen(
                [sys.executable, "-u", SCRIPT],
                stdout=f,
                stderr=subprocess.STDOUT,
                cwd=CARPETA
            )

            while proceso.poll() is None:
                captura("PRUEBA")
                time.sleep(1)

            codigo = proceso.wait()
    except KeyboardInterrupt:
        evento("INTERRUPCION SOLICITADA")
        if proceso and proceso.poll() is None:
            proceso.send_signal(2)
            try:
                proceso.wait(timeout=140)
            except subprocess.TimeoutExpired:
                evento(
                    "ADVERTENCIA: el script no termino; "
                    "verificar restauracion CML manualmente"
                )
        raise

    evento("FIN PRUEBA - CODIGO " + str(codigo))

    print("\n>>> OBSERVACION POSTERIOR")
    for _ in range(10):
        captura("POSTERIOR")
        time.sleep(2)

    # Los resultados originales se guardan directamente en CARPETA.
    resultado = obtener_resultado()

    print("\n>>> RESULTADO DEL SCRIPT")
    print(salida.read_text(encoding="utf-8")[-9000:])

    guardar_csv("telemetria.csv", muestras)
    guardar_csv("eventos.csv", eventos)

    with open(
        CARPETA / "telemetria.json",
        "w", encoding="utf-8"
    ) as f:
        json.dump({
            "prueba": MODO,
            "fecha": AHORA.isoformat(),
            "resultado_script": resultado,
            "codigo_proceso": codigo,
            "eventos": eventos,
            "muestras": muestras
        }, f, ensure_ascii=False, indent=2)

    excel = preparar_excel(resultado, codigo)

    print("\n" + "=" * 70)
    print("EVIDENCIAS GENERADAS")
    print("=" * 70)

    for archivo in sorted(CARPETA.iterdir()):
        print(" -", archivo.name)

    print("\nInforme Excel:", excel)
    print("Carpeta:", CARPETA)
    return 0 if codigo == 0 and resultado.get("final") == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
