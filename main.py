import sys

from PyQt6.QtWidgets import QApplication

from config import BASE_DIR
from src.data.database import init_db
from src.data.repositories import ProductRepository
from src.ui.main_window import MainWindow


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
    window = MainWindow(product_repo=product_repo)
    window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
