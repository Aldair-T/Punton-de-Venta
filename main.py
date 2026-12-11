import sys

from PyQt6.QtWidgets import QApplication

from config import BASE_DIR, settings
from src.data.database import init_db
from src.data.repositories import ProductRepository, SaleRepository
from src.hardware.printer_base import TicketPrinter
from src.hardware.printer_escpos import EscPosPrinter
from src.hardware.printer_mock import MockPrinter
from src.ui.main_window import MainWindow


def create_printer() -> TicketPrinter:
    """Instancia la impresora adecuada según configuración."""
    if settings.printer_mode == "escpos":
        return EscPosPrinter(width=settings.ticket_width)
    return MockPrinter(width=settings.ticket_width)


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

    window = MainWindow(
        product_repo=product_repo,
        sale_repo=sale_repo,
        printer=printer,
    )
    window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
