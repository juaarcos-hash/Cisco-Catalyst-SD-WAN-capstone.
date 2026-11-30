from lab_config import CFG, CML_URL, MANAGER_URL, TRIAL, SLA, VERIFY_TLS, EXPECTED_SESSIONS
import os
import time
import csv
import json
import sys
from datetime import datetime

import requests
import urllib3

if not VERIFY_TLS:
    urllib3.disable_warnings()

CML = CML_URL
MANAGER = MANAGER_URL
EDGE = TRIAL["source"]
DEST = TRIAL["destination"]
LABEL = TRIAL["link_label"]

if not os.getenv("CML_TOKEN") or not os.getenv("SDWAN_TOKEN"):
    sys.exit("ERROR: faltan CML_TOKEN o SDWAN_TOKEN")

cml = requests.Session()
cml.verify = VERIFY_TLS
cml.headers["Authorization"] = "Bearer " + os.environ["CML_TOKEN"]

sd = requests.Session()
sd.verify = VERIFY_TLS
sd.headers["Authorization"] = "Bearer " + os.environ["SDWAN_TOKEN"]

events = []
condition_url = None
condition_attempted = False

result = {
    "initial": False,
    "bfd_up": False,
    "sla_failed": False,
    "internet_ok": False,
    "restored": False,
    "recovered": False,
    "detection_seconds": None,
    "recovery_seconds": None,
    "final": "FAIL"
}

def log(message):
    events.append({
        "timestamp": datetime.now().astimezone().isoformat(),
        "event": message
    })
    print(message, flush=True)

def heading(title):
    print("\n" + "=" * 68)
    print(title)
    print("=" * 68)

def api(path):
    r = sd.get(
        MANAGER + path,
        params={"deviceId": EDGE},
        timeout=15
    )
    r.raise_for_status()
    return r.json().get("data", [])

def num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None

def bfd():
    records = api("/dataservice/device/bfd/sessions")
    states = {}

    for d in records:
        if d.get("system-ip") != DEST:
            continue
        color = d.get("local-color")
        if color == d.get("color"):
            states[color] = str(d.get("state", "")).lower()

    return {
        "mpls": states.get("mpls", "missing"),
        "biz-internet": states.get("biz-internet", "missing")
    }

def metrics():
    records = api("/dataservice/device/app-route/statistics")
    values = {}

    for color in ("mpls", "biz-internet"):
        matches = [
            d for d in records
            if d.get("remote-system-ip") == DEST
            and d.get("local-color") == color
            and d.get("remote-color") == color
        ]

        samples = []
        for d in matches:
            loss = num(d.get("mean-loss"))
            latency = num(d.get("mean-latency"))
            jitter = num(d.get("mean-jitter"))

            if None not in (loss, latency, jitter):
                samples.append((loss, latency, jitter))

        if not samples:
            raise RuntimeError("Sin metricas App-Route: " + color)

        loss = max(s[0] for s in samples)
        latency = max(s[1] for s in samples)
        jitter = max(s[2] for s in samples)

        values[color] = {
            "loss": loss,
            "latency": latency,
            "jitter": jitter,
            "pass": (
                loss <= SLA["loss"]
                and latency <= SLA["latency"]
                and jitter <= SLA["jitter"]
            )
        }

    return values

def display(values):
    for color in ("mpls", "biz-internet"):
        m = values[color]
        status = "PASS" if m["pass"] else "FAIL"
        print(
            f"{color:14}: "
            f"Loss {m['loss']:.2f}% | "
            f"Latency {m['latency']:.2f} ms | "
            f"Jitter {m['jitter']:.2f} ms | "
            f"SLA {status}",
            flush=True
        )

def condition():
    r = cml.get(condition_url, timeout=15)
    r.raise_for_status()
    return r.json()

def is_condition_active(data):
    op = data.get("operational", {})
    if not isinstance(op, dict):
        return True
    return bool(
        data.get("enabled") is True
        or op.get("enabled") is True
        or any(op.get(k, 0) for k in (
            "loss", "latency", "jitter", "bandwidth"
        ))
    )

def restore():
    global condition_attempted

    if not condition_attempted:
        return

    print("\n>>> RESTAURANDO CONDICIONES MPLS", flush=True)

    try:
        r = cml.delete(condition_url, timeout=20)
        r.raise_for_status()

        state = condition()

        if is_condition_active(state):
            raise RuntimeError(
                "Link Conditioning aun figura activo"
            )

        result["restored"] = True
        condition_attempted = False
        log("Link Conditioning retirado correctamente")

    except Exception as e:
        log("ADVERTENCIA: verificar CML manualmente: " + str(e))

def wait_sla(degraded, timeout):
    start = time.monotonic()
    consecutive = 0

    while time.monotonic() - start < timeout:
        states = bfd()
        values = metrics()

        if states["mpls"] != "up":
            raise RuntimeError("BFD MPLS dejo de estar UP")

        if states["biz-internet"] != "up":
            raise RuntimeError("BFD Internet dejo de estar UP")

        if degraded:
            valid = (
                not values["mpls"]["pass"]
                and values["biz-internet"]["pass"]
            )
        else:
            valid = (
                values["mpls"]["pass"]
                and values["biz-internet"]["pass"]
            )

        consecutive = consecutive + 1 if valid else 0

        if consecutive >= 2:
            return round(
                time.monotonic() - start, 3
            ), values

        time.sleep(0.5)

    raise TimeoutError(
        "No se alcanzo el estado SLA esperado"
    )

def save():
    with open(
        "sla_degradation_test.json", "w",
        encoding="utf-8"
    ) as f:
        json.dump(
            {"summary": result, "events": events},
            f, indent=2, ensure_ascii=False
        )

    with open(
        "sla_degradation_test.csv", "w",
        newline="", encoding="utf-8"
    ) as f:
        writer = csv.DictWriter(
            f, fieldnames=["timestamp", "event"]
        )
        writer.writeheader()
        writer.writerows(events)

    print("\nEvidencias generadas:")
    print(" - sla_degradation_test.csv")
    print(" - sla_degradation_test.json")

def main():
    global condition_url, condition_attempted

    heading("PRUEBA AUTOMATICA AAR - DEGRADACION SLA")

    r = cml.get(CML + "/api/v0/labs", timeout=20)
    r.raise_for_status()
    labs = r.json()

    if not isinstance(labs, list):
        raise RuntimeError("Lista de laboratorios invalida")

    # Buscar el enlace en la reserva actual.
    candidates = []

    for lab in labs:
        r = cml.get(
            f"{CML}/api/v0/labs/{lab}/links",
            params={"data": "true"},
            timeout=20
        )
        r.raise_for_status()

        for link in r.json():
            if link.get("label") == LABEL:
                candidates.append((lab, link))

    if len(candidates) != 1:
        raise RuntimeError(
            f"Enlaces MPLS Edge1 encontrados: "
            f"{len(candidates)}; se requiere uno"
        )

    lab, link = candidates[0]

    if str(link.get("state")).upper() != "STARTED":
        raise RuntimeError("Enlace MPLS no esta STARTED")

    condition_url = (
        f"{CML}/api/v0/labs/{lab}/links/"
        f"{link['id']}/condition"
    )

    if is_condition_active(condition()):
        raise RuntimeError(
            "Existe degradacion previa en CML"
        )

    print("\nESTADO INICIAL")
    states = bfd()
    values = metrics()

    print("BFD MPLS         :", states["mpls"])
    print("BFD biz-internet :", states["biz-internet"])
    display(values)

    result["initial"] = (
        states["mpls"] == "up"
        and states["biz-internet"] == "up"
        and values["mpls"]["pass"]
        and values["biz-internet"]["pass"]
    )

    if not result["initial"]:
        raise RuntimeError(
            "Linea base no saludable; prueba cancelada"
        )

    print("\n>>> APLICANDO DEGRADACION MPLS")
    print("Degradación:", CFG["impairment"])

    start = time.monotonic()
    condition_attempted = True

    r = cml.patch(
        condition_url,
        json=CFG["impairment"],
        timeout=20
    )
    r.raise_for_status()

    if not is_condition_active(condition()):
        raise RuntimeError(
            "CML no confirmo Link Conditioning"
        )

    detection, degraded = wait_sla(True, 90)

    result["sla_failed"] = True
    result["bfd_up"] = True
    result["internet_ok"] = degraded["biz-internet"]["pass"]
    result["detection_seconds"] = round(
        time.monotonic() - start, 3
    )

    print("\nESTADO DEGRADADO")
    states = bfd()
    print("BFD MPLS         :", states["mpls"])
    print("BFD biz-internet :", states["biz-internet"])
    display(degraded)

    log(
        f"Degradacion detectada en "
        f"{result['detection_seconds']:.3f} segundos"
    )

    print("\n>>> VENTANA PARA VERIFICAR AAR EN EDGE1")
    print("Consultar service-path: esperamos biz-internet")
    time.sleep(20)

    states = bfd()
    if states["mpls"] != "up" or states["biz-internet"] != "up":
        raise RuntimeError(
            "BFD no permanecio UP durante degradacion"
        )

    start_recovery = time.monotonic()
    restore()

    if not result["restored"]:
        raise RuntimeError("Restauracion CML no confirmada")

    recovery, recovered = wait_sla(False, 120)

    result["recovered"] = True
    result["recovery_seconds"] = round(
        time.monotonic() - start_recovery, 3
    )

    print("\nESTADO RECUPERADO")
    states = bfd()
    print("BFD MPLS         :", states["mpls"])
    print("BFD biz-internet :", states["biz-internet"])
    display(recovered)

    log(
        f"SLA MPLS recuperado en "
        f"{result['recovery_seconds']:.3f} segundos"
    )

def summary():
    heading("RESULTADO")

    checks = (
        "initial", "bfd_up", "sla_failed",
        "internet_ok", "restored", "recovered"
    )

    for name, label in (
        ("initial", "Estado inicial"),
        ("bfd_up", "BFD permanecio UP"),
        ("sla_failed", "SLA MPLS degradado"),
        ("internet_ok", "Internet cumplio SLA"),
        ("restored", "Restauracion CML"),
        ("recovered", "Recuperacion SLA MPLS")
    ):
        print(
            f"{label:25}: "
            f"{'PASS' if result[name] else 'FAIL'}"
        )

    d = result["detection_seconds"]
    r = result["recovery_seconds"]

    print(
        "Tiempo deteccion         :",
        f"{d:.3f} s" if d is not None else "N/D"
    )
    print(
        "Tiempo recuperacion      :",
        f"{r:.3f} s" if r is not None else "N/D"
    )

    result["final"] = (
        "PASS" if all(result[k] for k in checks)
        and not condition_attempted else "FAIL"
    )

    print("\nRESULTADO FINAL SLA/BFD  :", result["final"])
    print(
        "Validacion AAR           : "
        "comprobar service-path en Edge1"
    )

try:
    main()
except KeyboardInterrupt:
    log("PRUEBA INTERRUMPIDA")
except Exception as e:
    log("ERROR: " + str(e))
finally:
    if condition_attempted:
        restore()
    summary()
    save()

sys.exit(0 if result["final"] == "PASS" else 1)
