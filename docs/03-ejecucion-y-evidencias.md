# 03 — Ejecución y evidencias

## Orden sugerido para una demostración

1. Verificar la línea base con `sdwan_health_check.py`.
2. Confirmar que MPLS y `biz-internet` están UP.
3. Iniciar tráfico entre Santiago y Parral.
4. Ejecutar `sdwan_failover_auto.py`.
5. Revisar detección, continuidad por Internet y recuperación.
6. Ejecutar `sdwan_sla_test.py`.
7. Confirmar que BFD permanece UP mientras MPLS incumple el SLA.
8. Validar el cambio efectivo de AAR mediante `service-path`.
9. Ejecutar los generadores de informe y guardar evidencias.

## Línea base

```bash
python scripts/sdwan_health_check.py
```

La matriz revisa cada origen contra los otros tres sitios usando ambos colores WAN.

## Failover físico

```bash
cd scripts
python sdwan_failover_auto.py
```

Salida esperada:

- estado inicial de ambos transportes;
- detección de MPLS DOWN;
- `biz-internet` UP durante la falla;
- restauración del enlace;
- recuperación de BFD MPLS;
- CSV y JSON.

## Degradación SLA / AAR

```bash
cd scripts
python sdwan_sla_test.py
```

La prueba aplica:

```text
Loss = 5 %
Latency = 200 ms
Jitter = 40 ms
```

BFD debe continuar UP. El incumplimiento de SLA se valida con métricas App-Route. El cambio de camino del flujo debe confirmarse con `service-path`.

## Monitor visual de transporte

Instalar Paramiko:

```bash
python -m pip install paramiko
```

Ejecutar en Ubuntu Santiago:

```bash
python scripts/ping_aar_monitor.py
```

El monitor consulta por SSH Edge1 y muestra el transporte al lado de cada respuesta de ping.

## Informes

Failover:

```bash
cd scripts
python sdwan_pruebas_informe.py failover
```

SLA/AAR:

```bash
cd scripts
python sdwan_pruebas_informe.py sla
```

Infraestructura:

```bash
cd scripts
python sdwan_informe_infraestructura.py
```

## Qué conviene subir a GitHub

Sí subir:

- scripts;
- README;
- documentación Markdown;
- diagramas/topología sin credenciales;
- 1 o 2 evidencias representativas por prueba;
- capturas sanitizadas.

No subir:

- tokens;
- contraseñas;
- `.env`;
- cookies;
- archivos temporales;
- decenas de CSV/JSON repetidos de cada reserva.
