# 02 — Configuración de pruebas

## Hosts Ubuntu

En Parral:

```bash
sudo hostnamectl set-hostname parral
exec bash
ip addr
ip route
cat /etc/resolv.conf

sudo apt update
sudo apt install -y iperf3
iperf3 -s
```

Desde Santiago, tráfico UDP de prueba:

```bash
iperf3 -c 192.168.2.2 -u -b 10M -t 120 -i 1
```

## Verificaciones en Edge

```text
show sdwan bfd sessions
show sdwan control local-properties
show sdwan omp routes vpn 1
show sdwan app-route stats remote-system-ip 10.0.0.2
show sdwan policy from-vsmart
```

Para el flujo UDP/5201:

```text
show sdwan policy service-path vpn 1 interface GigabitEthernet3 source-ip 192.168.1.2 dest-ip 192.168.2.2 protocol 17 dest-port 5201
```

## BFD del laboratorio

CLI Add-On utilizado:

```text
platform console serial

bfd app-route poll-interval 1000
bfd app-route multiplier 3

bfd color biz-internet
 hello-interval 100
 multiplier 3
 pmtu-discovery
 exit

bfd color mpls
 hello-interval 100
 multiplier 3
 pmtu-discovery
 exit
```

Después del despliegue, esperar que los cuatro Edge vuelvan a **In Sync** y validar `show sdwan bfd sessions`.

## SLA Class

Nombre:

```text
VOICE_VIDEO_LAB
```

Valores:

```text
Loss:     1 %
Latency:  150 ms
Jitter:   30 ms
Fallback Best Tunnel: habilitado
```

## Política AAR Santiago → Parral

```text
Policy Name: AAR_SANTIAGO_PARRAL
VPN: edge_basic_vpn1
Direction: From Service
Default action: Accept

Regla: UDP_VIDEO_TEST
Source: 192.168.1.0/24
Destination: 192.168.2.0/24
Destination Port: 5201
Protocol: 17 (UDP)
SLA Class: VOICE_VIDEO_LAB
Preferred Color: mpls
When SLA not met: Fallback to best path
```

Policy Group:

```text
PG_AAR_VIDEO_LAB
```

## QoS documentado

| Queue | Forwarding Class | BW | Drops | Scheduling |
|---|---|---:|---|---|
| Q0 | VOICE_VIDEO | 30% | Tail | LLQ |
| Q1 | CRITICAL_DATA | 5% | Random Early | WRR |
| Q2 | DEFAULT | 20% | Random Early | WRR |
| Q3 | BUSINESS_DATA | 10% | Random Early | WRR |
| Q4 | BULK_DATA | 10% | Random Early | WRR |
| Q5 | LOW_PRIORITY | 4% | Random Early | WRR |
| Q6 | GENERAL_DATA | 20% | Random Early | WRR |
| Q7 | SCAVENGER | 1% | Random Early | WRR |

Shaping MPLS documentado: `20000 Kbps`.
