"""Carga y valida parámetros compartidos; sin acceso a la red."""
import os
from pathlib import Path
import yaml

PATH = Path(os.environ.get("SDWAN_CONFIG", Path(__file__).resolve().parents[1] / "config.yaml"))

def load_config(path=PATH):
    with Path(path).open(encoding="utf-8") as stream:
        cfg = yaml.safe_load(stream)
    for key in ("api", "sites", "colors", "trial", "sla", "impairment", "ping"):
        if key not in cfg:
            raise ValueError(f"Falta sección: {key}")
    trial = cfg["trial"]
    if trial["source"] == trial["destination"] or not all(trial[k] in cfg["sites"] for k in ("source", "destination")):
        raise ValueError("Origen/destino inválidos")
    if set(cfg["colors"]) != {"mpls", "biz-internet"} or len(cfg["colors"]) != 2:
        raise ValueError("Estas pruebas requieren MPLS y biz-internet")
    for key in ("loss", "latency", "jitter"):
        if not 0 <= cfg["sla"][key] < cfg["impairment"][key]:
            raise ValueError(f"Degradación debe superar umbral: {key}")
    if cfg["impairment"]["loss"] > 100:
        raise ValueError("Pérdida superior a 100%")
    if type(cfg["api"]["verify_tls"]) is not bool:
        raise ValueError("verify_tls debe ser booleano")
    return cfg

CFG = load_config()
CML_URL = os.getenv("CML_URL", CFG["api"]["cml_url"]).rstrip("/")
MANAGER_URL = os.getenv("SDWAN_URL", CFG["api"]["manager_url"]).rstrip("/")
SITES = CFG["sites"]
TRIAL = CFG["trial"]
SLA = CFG["sla"]
VERIFY_TLS = CFG["api"]["verify_tls"]
EXPECTED_SESSIONS = len(SITES) * (len(SITES) - 1) * len(CFG["colors"])
