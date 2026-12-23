import sys

from PyQt6.QtWidgets import QApplication

from config import BASE_DIR, settings
from src.data.database import init_db
from src.data.repositories import ProductRepository, SaleRepository
from src.hardware.label_printer import (
    LabelPrinter,
    MockLabelPrinter,
    NullLabelPrinter,
)
from src.hardware.network import (
    LinuxNetworkController,
    MockNetworkController,
    NetworkController,
)
from src.hardware.power import (
    LinuxPowerController,
    MockPowerController,
    PowerController,
)
from src.hardware.printer_base import TicketPrinter
from src.hardware.printer_escpos import EscPosPrinter
from src.hardware.printer_mock import MockPrinter
from src.hardware.updater import (
    AppUpdater,
    LinuxAppUpdater,
    MockAppUpdater,
)
from src.sync.client import SupabaseRestClient
from src.sync.sync_worker import SyncWorker
from src.ui.main_window import MainWindow


def create_printer() -> TicketPrinter:
    """Instancia la impresora adecuada según configuración."""
    if settings.printer_mode == "escpos":
        return EscPosPrinter(
            vendor_id=settings.printer_vendor_id,
            product_id=settings.printer_product_id,
            width=settings.ticket_width,
            codepage=settings.printer_codepage,
        )
    return MockPrinter(width=settings.ticket_width)


def create_power_controller() -> PowerController:
    """Instancia el controlador de energía adecuado según el entorno."""
    if settings.is_prod:
        return LinuxPowerController()
    return MockPowerController()


def create_network_controller() -> NetworkController:
    """Instancia el controlador de red adecuado según el entorno."""
    if settings.is_prod:
        return LinuxNetworkController()
    return MockNetworkController()


def create_updater() -> AppUpdater:
    """Instancia el actualizador adecuado según el entorno."""
    if settings.is_prod:
        return LinuxAppUpdater()
    return MockAppUpdater()


def create_label_printer() -> LabelPrinter:
    """Instancia la impresora de carteles según el entorno.

    En desarrollo usa una simulada por consola. En producción queda no-op hasta
    conectar la impresora Bluetooth real.
    """
    if settings.is_prod:
        return NullLabelPrinter()
    return MockLabelPrinter()


def load_stylesheet(app: QApplication) -> None:
    qss_path = BASE_DIR / "src" / "ui" / "styles.qss"
    if qss_path.exists():
        with open(qss_path, encoding="utf-8") as f:
            app.setStyleSheet(f.read())


def main() -> int:
    init_db()

    app = QApplication(sys.argv)
    load_stylesheet(app)

    product_repo = ProductRepository()
    sale_repo = SaleRepository()
    printer = create_printer()
    power_controller = create_power_controller()
    network_controller = create_network_controller()
    updater = create_updater()
    label_printer = create_label_printer()

    sync_client = None
    sync_key = settings.supabase_key or settings.supabase_anon_key
    if settings.supabase_url and sync_key:
        sync_client = SupabaseRestClient(
            url=settings.supabase_url,
            key=sync_key,
            timeout=settings.sync_timeout_seconds,
            pos_write_token=settings.pos_write_token,
            anon_key=settings.supabase_anon_key or sync_key,
        )

    sync_worker = SyncWorker(
        client=sync_client,
        product_repo=product_repo,
        interval_seconds=settings.sync_interval_seconds,
    )

    window = MainWindow(
        product_repo=product_repo,
        sale_repo=sale_repo,
        printer=printer,
        sync_worker=sync_worker,
        power_controller=power_controller,
        network_controller=network_controller,
        updater=updater,
        label_printer=label_printer,
    )
    sync_worker.start()
    window.show()

    ret = app.exec()
    if sync_worker.isRunning():
        sync_worker.stop()
    return ret


if __name__ == "__main__":
    sys.exit(main())
