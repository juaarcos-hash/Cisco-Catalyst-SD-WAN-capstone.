from lab_config import CFG, CML_URL, MANAGER_URL, TRIAL, SLA, VERIFY_TLS, EXPECTED_SESSIONS
import os
import csv
import json
import requests
import urllib3
from datetime import datetime

if not VERIFY_TLS:
    urllib3.disable_warnings()

URL = MANAGER_URL

TOKEN = os.environ.get("SDWAN_TOKEN")

if not TOKEN:
    raise SystemExit("ERROR: Falta SDWAN_TOKEN")

SITES = CFG["sites"]

COLORS = tuple(CFG["colors"])
RESULTS = []

session = requests.Session()
session.verify = VERIFY_TLS
session.headers.update({
    "Authorization": f"Bearer {TOKEN}"
})

def api(path, edge):
    r = session.get(
        URL + path,
        params={"deviceId": edge},
        timeout=20
    )
    r.raise_for_status()
    data = r.json().get("data", [])
    if not isinstance(data, list):
        raise ValueError("Respuesta API inesperada")
    return data

def number(value):
    try:
        return float(value)
    except (ValueError, TypeError):
        return None

def main():
    print("=" * 75)
    print("MONITOREO AUTOMATICO - CISCO CATALYST SD-WAN")
    print("=" * 75)

    for edge, origen in SITES.items():
        print(
            f"\n>>> Analizando Edge - {origen} ({edge})"
        )

        bfd = api(
            "/dataservice/device/bfd/sessions", edge
        )

        stats = api(
            "/dataservice/device/app-route/statistics", edge
        )

        for destino, sitio in SITES.items():
            if destino == edge:
                continue

            for color in COLORS:
                sessions = [
                    d for d in bfd
                    if d.get("system-ip") == destino
                    and d.get("local-color") == color
                    and d.get("color") == color
                ]

                state = (
                    str(sessions[0].get("state", "")).lower()
                    if sessions else "missing"
                )

                metrics = [
                    d for d in stats
                    if d.get("remote-system-ip") == destino
                    and d.get("local-color") == color
                    and d.get("remote-color") == color
                ]

                values = []

                for d in metrics:
                    loss = number(d.get("mean-loss"))
                    lat = number(d.get("mean-latency"))
                    jit = number(d.get("mean-jitter"))

                    if None not in (loss, lat, jit):
                        values.append(
                            (loss, lat, jit)
                        )

                if values:
                    loss = max(v[0] for v in values)
                    latency = max(v[1] for v in values)
                    jitter = max(v[2] for v in values)
                else:
                    loss = latency = jitter = None

                healthy = (
                    state == "up"
                    and bool(values)
                    and loss <= SLA["loss"]
                    and latency <= SLA["latency"]
                    and jitter <= SLA["jitter"]
                )

                status = (
                    "PASS" if healthy else "FAIL"
                )

                row = {
                    "origen": origen,
                    "destino": sitio,
                    "transporte": color,
                    "bfd": state,
                    "loss": loss,
                    "latency": latency,
                    "jitter": jitter,
                    "sla": status
                }

                RESULTS.append(row)

                def fmt(v):
                    return (
                        f"{v:.2f}"
                        if v is not None else "N/D"
                    )

                print(
                    f"{origen:11} -> {sitio:11} "
                    f"{color:13} "
                    f"BFD:{state:7} "
                    f"LOSS:{fmt(loss)}% "
                    f"Lat:{fmt(latency)}ms "
                    f"Jit:{fmt(jitter)}ms "
                    f"SLA:{status}"
                )

    with open(
        "sdwan_health.csv", "w", newline=""
    ) as f:
        writer = csv.DictWriter(
            f, fieldnames=RESULTS[0].keys()
        )
        writer.writeheader()
        writer.writerows(RESULTS)

    with open("sdwan_health.json", "w") as f:
        json.dump({
            "fecha": datetime.now().isoformat(),
            "resultados": RESULTS
        }, f, indent=2, ensure_ascii=False)

    passed = sum(
        r["sla"] == "PASS" for r in RESULTS
    )
    failed = len(RESULTS) - passed

    print("\nCSV generado: sdwan_health.csv")
    print("JSON generado: sdwan_health.json")

    print("\n" + "=" * 75)
    print("RESUMEN")
    print("=" * 75)
    print(f"Rutas analizadas : {len(RESULTS)}")
    print(f"SLA PASS         : {passed}")
    print(f"SLA FAIL         : {failed}")
    print("=" * 75)

    print(
        "RESULTADO FINAL:",
        "PASS" if passed == EXPECTED_SESSIONS else "FAIL"
    )

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("RESULTADO FINAL: FAIL -", e)
        raise SystemExit(1)
