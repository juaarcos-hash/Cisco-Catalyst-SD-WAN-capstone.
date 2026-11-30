from lab_config import CFG, CML_URL, MANAGER_URL, TRIAL, SLA, VERIFY_TLS, EXPECTED_SESSIONS
import re
import time
import getpass
import threading
import subprocess
from datetime import datetime

import paramiko

EDGE = CFG["ping"]["edge_ip"]
USUARIO = CFG["ping"]["username"]
DESTINO = CFG["ping"]["destination_ip"]
INTERVALO_CONSULTA = CFG["ping"]["poll_seconds"]

COMANDO = (
    f"show sdwan policy service-path vpn {CFG['ping']['vpn']} "
    f"interface {CFG['ping']['interface']} "
    f"source-ip {CFG['ping']['source_ip']} "
    f"dest-ip {DESTINO} protocol 1"
)

estado = {"transporte": "consultando"}
detener = threading.Event()
pantalla = threading.Lock()

def fecha():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def mostrar(mensaje):
    with pantalla:
        print(mensaje, flush=True)

def leer_shell(shell, espera=8):
    texto = ""
    inicio = time.monotonic()

    while time.monotonic() - inicio < espera:
        if shell.recv_ready():
            datos = shell.recv(65535).decode(
                "utf-8", errors="ignore"
            )
            texto += datos

            limpio = texto.replace("\r", "")

            if re.search(rf"(?m)^{re.escape(TRIAL['source_edge'])}[>#]\s*$", limpio):
                return limpio

        time.sleep(0.05)

    return texto.replace("\r", "")

def consultar_transportes(password):
    cliente = None

    try:
        cliente = paramiko.SSHClient()
        cliente.load_system_host_keys()
        cliente.set_missing_host_key_policy(
            paramiko.AutoAddPolicy() if CFG["ping"]["trust_unknown_ssh_host"] else paramiko.RejectPolicy()
        )

        cliente.connect(
            EDGE,
            username=USUARIO,
            password=password,
            look_for_keys=False,
            allow_agent=False,
            timeout=10,
            auth_timeout=10
        )

        shell = cliente.invoke_shell(
            width=200, height=1000
        )

        leer_shell(shell)
        shell.send("terminal length 0\n")
        leer_shell(shell, 3)

        mostrar("SSH conectado a Edge1")
        mostrar("Monitoreando seleccion AAR...\n")

        while not detener.is_set():
            try:
                shell.send(COMANDO + "\n")
                salida = leer_shell(shell, 8)

                resultado = re.search(
                    r"Local Color:\s*(mpls|biz-internet)",
                    salida,
                    re.IGNORECASE
                )

                if resultado:
                    nuevo = resultado.group(1).lower()
                    anterior = estado["transporte"]

                    estado["transporte"] = nuevo

                    if anterior not in (
                        "consultando", "sin-datos", nuevo
                    ):
                        mostrar(
                            "\n>>> CAMBIO DE TRANSPORTE: "
                            + anterior + " -> " + nuevo + "\n"
                        )
                else:
                    estado["transporte"] = "sin-datos"

            except Exception as error:
                estado["transporte"] = "sin-datos"
                mostrar("Error consultando Edge1: " + str(error))

            detener.wait(INTERVALO_CONSULTA)

    except Exception as error:
        estado["transporte"] = "sin-datos"
        mostrar("ERROR SSH: " + str(error))

    finally:
        if cliente:
            cliente.close()

def monitor_ping():
    proceso = subprocess.Popen(
        ["ping", "-n", "-O", "-i", "1", DESTINO],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1
    )

    mostrar("PING CONTINUO SANTIAGO -> PARRAL")
    mostrar("Destino: " + DESTINO)
    mostrar("Presiona Ctrl+C para finalizar\n")

    try:
        for linea in proceso.stdout:
            if detener.is_set():
                break

            linea = linea.strip()

            secuencia = re.search(
                r"icmp_seq=(\d+)", linea
            )

            if not secuencia:
                continue

            seq = secuencia.group(1)

            latencia = re.search(
                r"time[=<]([\d.]+)\s*ms", linea
            )

            if latencia:
                respuesta = (
                    "time=" + latencia.group(1) + " ms"
                )
            elif "no answer yet" in linea.lower():
                respuesta = "SIN RESPUESTA"
            else:
                respuesta = "SIN RESPUESTA"

            transporte = estado["transporte"]

            mostrar(
                f"[{fecha()}] "
                f"[{transporte:<12}] "
                f"seq={seq:<6} {respuesta}"
            )

    finally:
        proceso.terminate()

        try:
            proceso.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proceso.kill()

def main():
    password = getpass.getpass(
        "Password SSH Edge1 (admin): "
    )

    hilo = threading.Thread(
        target=consultar_transportes,
        args=(password,),
        daemon=True
    )

    hilo.start()

    try:
        monitor_ping()
    except KeyboardInterrupt:
        mostrar("\nMONITOREO FINALIZADO")
    finally:
        detener.set()
        hilo.join(timeout=3)

if __name__ == "__main__":
    main()
