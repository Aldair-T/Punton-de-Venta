#!/usr/bin/env bash
set -e

echo "=== Instalacion POS Almacen en Raspberry Pi OS ==="

# 1. Actualizar repositorios e instalar paquetes del sistema
echo "Instalando paquetes de sistema..."
sudo apt-get update -y
sudo apt-get install -y python3 python3-venv python3-pip libusb-1.0-0 libgl1-mesa-glx libegl1-mesa

# 2. Definir directorio raiz del proyecto
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$SCRIPT_DIR"

# 3. Crear entorno virtual .venv si no existe
if [ ! -d ".venv" ]; then
    echo "Creando entorno virtual .venv..."
    python3 -m venv .venv
else
    echo "Entorno virtual .venv ya existe."
fi

# 4. Instalar / actualizar dependencias de Python
echo "Instalando dependencias de Python en .venv..."
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

echo "=== Instalacion completada con exito ==="
