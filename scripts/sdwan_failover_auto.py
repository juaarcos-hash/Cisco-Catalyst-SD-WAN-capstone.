from lab_config import CFG, CML_URL, MANAGER_URL, TRIAL, SLA, VERIFY_TLS, EXPECTED_SESSIONS
import os
import time
import csv
import json
import requests
import urllib3
from datetime import datetime

if not VERIFY_TLS:
    urllib3.disable_warnings()

CML = CML_URL

MANAGER = MANAGER_URL

EDGE = TRIAL["source"]
DEST = TRIAL["destination"]
LABEL = TRIAL["link_label"]

if not os.getenv("CML_TOKEN") or not os.getenv("SDWAN_TOKEN"):
    raise SystemExit("ERROR: faltan CML_TOKEN o SDWAN_TOKEN")

cml = requests.Session()
cml.verify = VERIFY_TLS
cml.headers["Authorization"] = (
    "Bearer " + os.environ["CML_TOKEN"]
)

sdwan = requests.Session()
sdwan.verify = VERIFY_TLS
sdwan.headers["Authorization"] = (
    "Bearer " + os.environ["SDWAN_TOKEN"]
)

events = []
changed = []
restoration_errors = []

result = {
    "initial_mpls": False,
    "initial_internet": False,
    "mpls_down": False,
    "internet_during_failure": False,
    "mpls_recovered": False,
    "detection_seconds": None,
    "recovery_seconds": None,
    "final": "FAIL"
}

def record(event, value=None):
    events.append({
        "timestamp": datetime.now().isoformat(),
        "event": event,
        "value": value
    })

def heading(text):
    print("\n" + "=" * 68)
    print(text)
    print("=" * 68)

def api_state(kind, ident, action):
    url = f"{CML}/api/v0/labs/{LAB}/{kind}/{ident}/state/{action}"
    r = cml.put(url, timeout=20)
    if not r.ok:
        raise RuntimeError(
            f"CML {action}: HTTP {r.status_code} {r.text[:200]}"
        )

def bfd():
    r = sdwan.get(
        MANAGER + "/dataservice/device/bfd/sessions",
        params={"deviceId": EDGE},
        timeout=15
    )
    r.raise_for_status()

    states = {}
    for d in r.json().get("data", []):
        if d.get("system-ip") != DEST:
            continue
        color = d.get("local-color")
        if color == d.get("color") and color in ("mpls", "biz-internet"):
            states[color] = str(d.get("state", "")).lower()

    return {
        "mpls": states.get("mpls", "missing"),
        "biz-internet": states.get("biz-internet", "missing")
    }

def wait_bfd(target, timeout=90):
    start = time.monotonic()
    consecutive = 0

    while time.monotonic() - start < timeout:
        state = bfd()
        internet_ok = state["biz-internet"] == "up"

        if target == "down":
            mpls_ok = state["mpls"] in ("down", "missing")
        else:
            mpls_ok = state["mpls"] == "up"

        consecutive = consecutive + 1 if internet_ok and mpls_ok else 0

        if consecutive >= 2:
            return state

        time.sleep(0.4)

    raise TimeoutError("BFD MPLS no alcanzó estado " + target)

def restore():
    if not changed:
        return

    print("\n>>> RESTAURANDO MPLS", flush=True)

    for kind, ident in reversed(changed[:]):
        try:
            api_state(kind, ident, "start")
            changed.remove((kind, ident))
            print("Restaurado:", kind, ident, flush=True)
        except Exception as e:
            restoration_errors.append(str(e))
            print("ADVERTENCIA:", e, flush=True)

def save():
    with open("failover_test.json", "w") as f:
        json.dump({
            "summary": result,
            "events": events,
            "restoration_errors": restoration_errors
        }, f, indent=2, ensure_ascii=False)

    with open("failover_test.csv", "w", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["timestamp", "event", "value"]
        )
        writer.writeheader()
        writer.writerows(events)

    print("\nEvidencias generadas:")
    print(" - failover_test.csv")
    print(" - failover_test.json")

def main():
    global LAB

    heading("PRUEBA AUTOMATICA 1 - FAILOVER FISICO MPLS")

    # Identificar laboratorio de esta reserva.
    r = cml.get(CML + "/api/v0/labs", timeout=20)
    r.raise_for_status()
    labs = r.json()

    if len(labs) != 1:
        raise RuntimeError(
            "Se esperaba un laboratorio CML unico"
        )

    LAB = labs[0]

    # Buscar enlace por etiqueta, no por ID antiguo.
    r = cml.get(
        f"{CML}/api/v0/labs/{LAB}/links",
        params={"data": "true"},
        timeout=20
    )
    r.raise_for_status()

    links = [
        x for x in r.json()
        if x.get("label") == LABEL
    ]

    if len(links) != 1:
        raise RuntimeError("No se identifico el enlace MPLS Edge1")

    link = links[0]

    if str(link.get("state")).upper() != "STARTED":
        raise RuntimeError("Enlace MPLS no esta STARTED")

    print("Enlace confirmado:", link["label"])

    print("\nESTADO INICIAL")
    initial = bfd()

    print("BFD MPLS         :", initial["mpls"])
    print("BFD biz-internet :", initial["biz-internet"])

    result["initial_mpls"] = initial["mpls"] == "up"
    result["initial_internet"] = initial["biz-internet"] == "up"

    if not all((
        result["initial_mpls"],
        result["initial_internet"]
    )):
        raise RuntimeError("Los transportes no estan UP")

    print("\n>>> DETENIENDO ENLACE MPLS", flush=True)
    start = time.monotonic()

    changed.append(("links", link["id"]))
    api_state("links", link["id"], "stop")

    for ident in (link["interface_a"], link["interface_b"]):
        changed.append(("interfaces", ident))
        api_state("interfaces", ident, "stop")

    state = wait_bfd("down")

    result["mpls_down"] = True
    result["internet_during_failure"] = (
        state["biz-internet"] == "up"
    )
    result["detection_seconds"] = round(
        time.monotonic() - start, 3
    )

    record("MPLS DOWN", result["detection_seconds"])

    print("\nESTADO DURANTE FALLA")
    print("BFD MPLS         :", state["mpls"])
    print("BFD biz-internet :", state["biz-internet"])
    print(
        "MPLS DOWN detectado en",
        f'{result["detection_seconds"]:.3f} segundos'
    )

    start_recovery = time.monotonic()
    restore()

    if changed:
        raise RuntimeError("Restauracion CML incompleta")

    recovered = wait_bfd("up", 120)

    result["mpls_recovered"] = True
    result["recovery_seconds"] = round(
        time.monotonic() - start_recovery, 3
    )

    record("MPLS UP", result["recovery_seconds"])

    print("\nESTADO RECUPERADO")
    print("BFD MPLS         :", recovered["mpls"])
    print("BFD biz-internet :", recovered["biz-internet"])
    print(
        "MPLS UP nuevamente en",
        f'{result["recovery_seconds"]:.3f} segundos'
    )

def summary():
    heading("RESULTADO")

    def status(value):
        return "PASS" if value else "FAIL"

    print("Estado inicial MPLS       :", status(result["initial_mpls"]))
    print("Estado inicial Internet   :", status(result["initial_internet"]))
    print("Falla MPLS detectada      :", status(result["mpls_down"]))
    print("Tiempo deteccion          :", result["detection_seconds"], "s")
    print("Internet durante falla    :", status(result["internet_during_failure"]))
    print("Recuperacion MPLS         :", status(result["mpls_recovered"]))
    print("Tiempo recuperacion       :", result["recovery_seconds"], "s")

    checks = [
        result["initial_mpls"],
        result["initial_internet"],
        result["mpls_down"],
        result["internet_during_failure"],
        result["mpls_recovered"]
    ]

    result["final"] = (
        "PASS" if all(checks)
        and not changed
        and not restoration_errors
        else "FAIL"
    )

    print("\nRESULTADO FINAL           :", result["final"])

try:
    main()
except KeyboardInterrupt:
    print("\nPRUEBA INTERRUMPIDA")
    record("Prueba interrumpida")
except Exception as e:
    print("\nERROR:", e)
    record("ERROR", str(e))
finally:
    if changed:
        restore()
    summary()
    save()

raise SystemExit(0 if result["final"] == "PASS" else 1)
