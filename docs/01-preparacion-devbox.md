# 01 — Preparación de Devbox

## 1. Verificar Python y workspace

```bash
cd ~/devbox-workspace
python3 --version
python3 -c "import requests; print('Requests:', requests.__version__)"
ls -la
```

## 2. Crear entorno virtual

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

> En Linux el comando correcto es `activate`, sin tilde.

## 3. Configurar URLs

```bash
export CML_URL="https://10.10.20.161"
export SDWAN_URL="https://10.10.20.90"
```

## 4. Cargar tokens sin dejarlos en el historial

```bash
read -rsp "Pega el JWT de CML: " CML_TOKEN
echo
export CML_TOKEN

read -rsp "Pega el token de SD-WAN Manager: " SDWAN_TOKEN
echo
export SDWAN_TOKEN
```

## 5. Probar conectividad API

```bash
curl -sk -o /dev/null \
  -w "CML HTTP: %{http_code}\n" \
  -H "Authorization: Bearer $CML_TOKEN" \
  "$CML_URL/api/v0/labs"

curl -sk -o /dev/null \
  -w "Manager HTTP: %{http_code}\n" \
  -H "Authorization: Bearer $SDWAN_TOKEN" \
  "$SDWAN_URL/dataservice/device"
```

Un código HTTP exitoso confirma conectividad y autenticación básica; no reemplaza la validación funcional de SD-WAN.
