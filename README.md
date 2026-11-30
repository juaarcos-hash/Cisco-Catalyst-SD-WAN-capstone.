# Cisco Catalyst SD-WAN — Guía Metodológica de Implementación
[![Python Syntax Check](https://github.com/juaarcos-hash/Cisco-Catalyst-SD-WAN-capstone./actions/workflows/syntax-check.yml/badge.svg)](https://github.com/juaarcos-hash/Cisco-Catalyst-SD-WAN-capstone./actions/workflows/syntax-check.yml)

![Python](https://img.shields.io/badge/Python-3.12-blue)
![Cisco](https://img.shields.io/badge/Cisco-SD--WAN%2020.18-049FD9)
![API](https://img.shields.io/badge/API-REST-orange)
![Project](https://img.shields.io/badge/Project-Capstone-purple)

Guía metodológica de implementación Cisco Catalyst SD-WAN con automatización Python y validación en Cisco DevNet Sandbox.

**Proyecto Capstone | Ingeniería en Conectividad y Redes**

Proyecto de diseño, implementación y validación de una infraestructura Cisco Catalyst SD-WAN multisede, utilizando Cisco DevNet Sandbox 20.18 y automatización mediante Python.

## Objetivo

Desarrollar una metodología reproducible para implementar Cisco Catalyst SD-WAN, incorporando conectividad redundante, políticas de selección inteligente de rutas, calidad de servicio y monitoreo automatizado.

## Arquitectura del laboratorio
<img width="622" height="716" alt="image" src="https://github.com/user-attachments/assets/6ae57d7e-daf4-4f55-955a-44548b0db133" />

*Figura 1. Topología multisede Cisco Catalyst SD-WAN implementada en Cisco Modeling Labs (CML), mediante Cisco DevNet Sandbox 20.18.*

La arquitectura contempla cuatro sedes interconectadas mediante dos transportes WAN independientes (MPLS y Business Internet), proporcionando redundancia y selección dinámica de caminos.

### Componentes de la topología

| Componente | Función |
|---|---|
| SD-WAN Manager | Administración centralizada, configuración, monitoreo y automatización mediante API REST. |
| SD-WAN Validator | Autenticación y establecimiento inicial de conexiones de control. |
| SD-WAN Controller | Distribución de rutas OMP y políticas centralizadas. |
| Gateway | Interconexión de las redes de transporte y control. |
| INET | Simulación del transporte Business Internet. |
| MPLS | Simulación del transporte WAN MPLS. |
| WAN Edge C8000V | Enrutamiento, túneles IPsec, BFD, AAR y QoS. |
| Switches | Conectividad LAN de cada sede. |
| Hosts Linux | Generación de tráfico y pruebas de conectividad. |
| Nubes External e Internet | Conectividad externa del entorno virtual. |


- **4 sedes:** Santiago, Parral, Arica y Magallanes.
- **2 transportes WAN:** MPLS y Business Internet.
- **Plano de control:** SD-WAN Manager, Controller y Validator.
- **Seguridad:** túneles IPsec entre dispositivos WAN Edge.
- **Políticas:** Application-Aware Routing (AAR), SLA y QoS.
- **Automatización:** Python y API REST de Cisco SD-WAN Manager y CML.

## Validación experimental

El proyecto contempla monitoreo de 24 sesiones BFD dirigidas, pruebas de interrupción física de MPLS, degradación controlada del SLA, recuperación de conectividad y generación automática de evidencias en CSV, JSON y Excel.

## Documentación

La guía metodológica presenta los procedimientos de implementación, configuración, validación y recuperación del laboratorio.

**Entorno de validación:** Cisco DevNet Sandbox — Catalyst SD-WAN 20.18.

*Proyecto académico desarrollado con fines educativos y de investigación aplicada.*


---

## Automatización mediante Python y API REST

La solución incorpora ocho scripts funcionales y un módulo de configuración centralizada, desarrollados para automatizar la validación, monitoreo y documentación de la infraestructura Cisco Catalyst SD-WAN.

| Script | Funcionalidad |
|---|---|
| [Health Check](scripts/sdwan_health_check.py) | Monitoreo de las 24 sesiones BFD dirigidas y cumplimiento de SLA. |
| [Failover físico](scripts/sdwan_failover_auto.py) | Simulación de falla física MPLS y recuperación automática. |
| [Degradación SLA/AAR](scripts/sdwan_sla_test.py) | Simulación de pérdida, latencia y jitter. |
| [Topología](scripts/sdwan_topologia.py) | Inventario automático de nodos y enlaces CML. |
| [Equipos](scripts/sdwan_equipos.py) | Resumen de dispositivos y componentes virtuales. |
| [Informe de infraestructura](scripts/sdwan_informe_infraestructura.py) | Generación automática de informes Excel, CSV y JSON. |
| [Informe de pruebas](scripts/sdwan_pruebas_informe.py) | Generación de evidencias, telemetría y gráficos. |
| [Monitor AAR](scripts/ping_aar_monitor.py) | Ping continuo con indicación del transporte consultado mediante SSH. |
| [Configuración centralizada](scripts/lab_config.py) | Carga y validación de parámetros YAML. |

## Documentación técnica

- [01 - Preparación de Devbox](docs/01-preparacion-devbox.md)
- [02 - Configuración de pruebas BFD, SLA, AAR y QoS](docs/02-configuracion-pruebas.md)
- [03 - Ejecución de pruebas y evidencias](docs/03-ejecucion-y-evidencias.md)
- [04 - Generación automática de informes](docs/04-informes-automaticos.md)

## Parámetros del laboratorio

| Parámetro | Valor |
|---|---|
| Sedes | Santiago, Parral, Arica y Magallanes |
| WAN Edge | 4 Cisco Catalyst C8000V |
| Transportes | MPLS y Business Internet |
| Sesiones BFD dirigidas esperadas | 24 |
| Intervalo BFD Hello | 100 ms |
| Multiplicador BFD | 3 |
| Pérdida máxima SLA | 1 % |
| Latencia máxima SLA | 150 ms |
| Jitter máximo SLA | 30 ms |

Los parámetros de automatización se administran mediante el archivo [config.yaml](config.yaml).

## Pruebas de validación

### Prueba 1 - Failover físico MPLS

Simulación de una interrupción física del enlace MPLS mediante la API REST de Cisco Modeling Labs.

- Detección de la caída mediante BFD.
- Verificación del transporte alternativo.
- Restauración automática del enlace.
- Registro de tiempos observados de detección y recuperación.

### Prueba 2 - Degradación SLA/AAR

Simulación de degradación controlada del enlace MPLS:

- Pérdida de paquetes: 5 %.
- Latencia: 200 ms.
- Jitter: 40 ms.
- Verificación de BFD y métricas App-Route.
- Validación del camino seleccionado mediante service-path.

## Evidencias e informes automáticos

Los scripts permiten generar informes técnicos en formato Excel, CSV y JSON, incluyendo:

- Resumen ejecutivo.
- Telemetría de ambos transportes.
- Gráficos de pérdida, latencia, jitter y BFD.
- Registro cronológico de eventos.
- Resultados y recomendaciones técnicas.

### Evidencia disponible

[Descargar informe Excel de failover físico MPLS](Informe_Capstone_failover.xlsx)

## Instalación y ejecución

Crear un entorno virtual de Python:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Configurar las variables de entorno siguiendo la documentación de preparación de Devbox.

Monitoreo BFD y SLA:

```bash
python scripts/sdwan_health_check.py
```

Informe de infraestructura:

```bash
python scripts/sdwan_informe_infraestructura.py
```

Prueba de failover físico con informe:

```bash
python scripts/sdwan_pruebas_informe.py failover
```

Prueba de degradación SLA/AAR con informe:

```bash
python scripts/sdwan_pruebas_informe.py sla
```

## Seguridad y buenas prácticas

- Autenticación API mediante tokens.
- Credenciales administradas mediante variables de entorno.
- Configuración centralizada mediante YAML.
- Exclusión de archivos sensibles mediante .gitignore.
- Restauración de enlaces después de las pruebas.
- Validación automática de sintaxis mediante GitHub Actions.

Las pruebas que modifican enlaces deben ejecutarse exclusivamente en un laboratorio autorizado.

## Estado de validación

Las pruebas originales fueron realizadas en Cisco DevNet Sandbox SD-WAN 20.18.

La versión refactorizada del repositorio cuenta con validación automática de sintaxis mediante GitHub Actions. Su revalidación funcional completa en el Sandbox permanece pendiente.

Los tiempos obtenidos mediante API REST corresponden a tiempos observados de detección y recuperación, no necesariamente a la duración exacta de interrupción del tráfico.

## Tecnologías utilizadas

- Cisco Catalyst SD-WAN 20.18
- Cisco Catalyst C8000V
- Cisco Modeling Labs (CML)
- Cisco DevNet Sandbox
- Python
- REST API
- BFD
- IPsec
- Application-Aware Routing
- Quality of Service
- Ubuntu Linux
- iPerf3
- XlsxWriter
- Paramiko
- YAML
- GitHub Actions

---

**Proyecto Capstone | Ingeniería en Conectividad y Redes | Duoc UC | 2026**

