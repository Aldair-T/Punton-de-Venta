# Guia de Despliegue en Raspberry Pi 4 (Modo Kiosco y Hardware Real)

Esta guia detalla los pasos para instalar y configurar **POS Almacen** en una Raspberry Pi 4 con Raspberry Pi OS Desktop, impresora termica USB de 58 mm y lector de codigo de barras USB HID.

---

## 1. Obtener Vendor ID y Product ID de la Impresora USB

1. Conectar la impresora termica al puerto USB de la Raspberry Pi.
2. Abrir una terminal y ejecutar:
   ```bash
   lsusb
   ```
3. Identificar la linea de la impresora, por ejemplo:
   ```text
   Bus 001 Device 004: ID 0416:5011 Winbond Electronics Corp. Virtual Com Port
   ```
   En este ejemplo:
   - **Vendor ID**: `0416` (`0x0416`)
   - **Product ID**: `5011` (`0x5011`)

---

## 2. Configurar Regla `udev` para Permisos USB sin Root

1. Copiar la plantilla de reglas a la carpeta de `udev`:
   ```bash
   sudo cp deploy/99-escpos-printer.rules /etc/udev/rules.d/
   ```
2. Editar el archivo en `/etc/udev/rules.d/99-escpos-printer.rules` reemplazando `XXXX` y `YYYY` con los IDs obtenidos (ej. `0416` y `5011`):
   ```bash
   sudo nano /etc/udev/rules.d/99-escpos-printer.rules
   ```
3. Recargar las reglas de `udev`:
   ```bash
   sudo udevadm control --reload-rules
   sudo udevadm trigger
   ```

---

## 3. Instalacion de Dependencias del Sistema y Entorno Python

Ejecutar el script de instalacion idempotente:
```bash
chmod +x deploy/install_rpi.sh
./deploy/install_rpi.sh
```

---

## 4. Configurar e Instalar el Servicio Autoarranque (`systemd`)

1. Copiar el archivo del servicio systemd:
   ```bash
   sudo cp deploy/pos-almacen.service /etc/systemd/system/
   ```
2. Editar las variables de entorno en `/etc/systemd/system/pos-almacen.service` (como `PRINTER_VENDOR_ID`, `PRINTER_PRODUCT_ID`, `SUPABASE_URL` y `SUPABASE_KEY`):
   ```bash
   sudo nano /etc/systemd/system/pos-almacen.service
   ```
3. Recargar systemd y habilitar el servicio para autoarranque al prender la Raspberry Pi:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable pos-almacen.service
   sudo systemctl start pos-almacen.service
   ```
4. Verificar el estado del servicio:
   ```bash
   sudo systemctl status pos-almacen.service
   ```

---

## 5. Prueba Manual y Verificacion de Ticket

Para probar manualmente en modo produccion con la impresora real:
```bash
export APP_ENV=prod
export POS_PRINTER_MODE=escpos
export PRINTER_VENDOR_ID=0x0416
export PRINTER_PRODUCT_ID=0x5011
export PRINTER_CODEPAGE=CP858

.venv/bin/python main.py
```

Al cobrar una venta en el Modo Suma / Ticket, el ticket debe imprimirse en el rollo de 58 mm con acentos y `ñ` formateados a 32 columnas.
