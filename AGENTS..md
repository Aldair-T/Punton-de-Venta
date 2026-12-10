# AGENTS.md — POS Almacén de Barrio

## Contexto del proyecto
Sistema POS nativo de escritorio para un almacén de barrio en Argentina (~800 productos en 4 rubros: verdulería, lácteos, almacén y fiambrería). Convive con dos balanzas Systel y corre 24/7.

- **Stack:** Python 3.11+, PyQt6, SQLite (modo WAL), `python-escpos`, `pytest`, `ruff`. **Prohibido usar navegador/web/Electron.**
- **Producción:** Raspberry Pi 4 (4 GB), Raspberry Pi OS, pantalla táctil 10.1" (`1280x720`), Modo Kiosco (`showFullScreen()`), lector USB HID (dígitos + Enter), impresora térmica USB 58 mm (~32 caracteres por línea, soporte de acentos y `ñ`).
- **Desarrollo (v1 en PC):** Ventana fija `1280x720`, lector simulado con teclado, impresora simulada (consola / vista previa).

## Estructura del proyecto
```text
pos-almacen/
├── config.py                # ENV=dev|prod, resolución, rutas DB, modo impresora
├── main.py                  # Composition root: instancia dependencias y lanza la app
├── src/
│   ├── domain/              # Lógica pura (SIN PyQt ni SQLite)
│   │   ├── models.py        # Product, CartItem, Sale
│   │   └── cart.py          # Reglas del carrito, cantidades, rubros rápidos, totales
│   ├── data/                # Persistencia local SQLite Offline-First
│   │   ├── database.py      # Conexión SQLite (WAL, foreign_keys) e init de esquema
│   │   ├── schema.sql       # Tablas products, sales, sale_items + índices
│   │   ├── repositories.py  # ProductRepository, SaleRepository
│   │   └── seed.py          # Carga de datos de prueba
│   ├── hardware/            # Adaptadores de periféricos (simulado y real)
│   │   ├── printer_base.py  # Protocol/ABC común
│   │   ├── printer_mock.py  # Vista previa 58 mm (32 cols) en consola/diálogo
│   │   ├── printer_escpos.py# Implementación real ESC/POS (CP858/CP850)
│   │   └── ticket_format.py # Formateador puro de líneas <= 32 chars
│   ├── sync/                # Sincronización en segundo plano con Micro-ERP
│   │   └── sync_worker.py   # QThread periódico con actualización atómica en SQLite
│   └── ui/                  # Solo PyQt6 (diseñado para 1280x720 táctil)
│       ├── styles.qss       # Estilos globales, botones >= 60-80px, alto contraste
│       ├── main_window.py   # Barra superior, cambio de modo, eventFilter HID global
│       ├── verifier_view.py # Modo 1: Verificador fácil (por defecto)
│       ├── pos_view.py      # Modo 2: Suma / Ticket + teclado numérico + rubros Systel
│       └── widgets/         # Teclado táctil, modales grandes de confirmación
└── tests/                   # Tests unitarios (domain, data, ticket_format)