# Hoja de ruta — POS Almacén

- [x] Fase 0: Cimientos, entorno, estructura y contratos base
- [ ] Fase 1: Dominio (`models.py`, `cart.py`) + SQLite (`database.py`, `repositories.py`, `seed.py`) + tests
- [ ] Fase 2: Formateador de tickets 58 mm (32 cols) + `printer_mock.py` + base `printer_escpos.py` + tests
- [ ] Fase 3: Ventana `1280x720`, `styles.qss`, barra superior y captura global HID (`eventFilter`)
- [ ] Fase 4: Modo Verificador fácil (`verifier_view.py`)
- [ ] Fase 5: Modo Suma / Ticket (`pos_view.py` + teclado numérico + rubros rápidos + impresión simulada)
- [ ] Fase 6: Sincronización Offline-First en segundo plano (`sync_worker.py`)
- [ ] Fase 7: Despliegue en Raspberry Pi 4 (Modo Kiosco + impresora térmica USB real)