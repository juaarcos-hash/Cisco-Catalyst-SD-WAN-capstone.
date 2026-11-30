# 04 — Informes automáticos y trazabilidad

Desde la raíz del repositorio, con el entorno virtual activo y tokens cargados según [preparación](01-preparacion-devbox.md):

```bash
python scripts/sdwan_informe_infraestructura.py
python scripts/sdwan_pruebas_informe.py failover
python scripts/sdwan_pruebas_informe.py sla
```

Ejecutar los ensayos de forma secuencial y exclusivamente en el Sandbox autorizado. El generador de pruebas ejecuta el script de ensayo; no es necesario ejecutar la prueba manualmente antes de generar el informe. Verificar línea base, iniciar tráfico, y comprobar restauración tras cada ensayo. El informe de infraestructura es de solo lectura.

## Archivos generados

- Infraestructura: `evidencia_infraestructura_<fecha>/`, Excel con Resumen, Inventario, Graficos, Enlaces, Recomendaciones; CSV de equipos y enlaces (si existen), JSON de inventario.
- Failover/SLA: `evidencia_<modo>_<fecha>/`, Excel con Resumen, Telemetria, Graficos, Eventos y Recomendaciones; CSV/JSON de prueba, telemetría, eventos y salida de consola. Los archivos de prueba se escriben directamente en la carpeta de esta ejecución para evitar mezclar resultados previos.

El informe registra BFD y App-Route, con muestras iniciales, durante la prueba y posteriores. Las muestras son observaciones por sondeo de la API, no mediciones independientes garantizadas ni tiempos exactos de pérdida de paquetes. PASS en BFD/SLA no prueba por sí solo el camino efectivo de un flujo: verificar service-path y tráfico UDP 5201. Si se interrumpe el ensayo, confirmar restauración manual; puede quedar evidencia parcial.

## Evidencia histórica

[Informe real de failover físico](../evidence/examples/failover/README.md), del 22 de noviembre de 2026. El Excel original se conserva intacto. Los informes SLA e infraestructura se agregarán cuando estén disponibles. La evidencia histórica no certifica la versión refactorizada.
