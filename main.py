import sys
from PySide6.QtWidgets import QApplication

from database.database import Base, engine
from database import models  # noqa: F401  (registers every table on Base)
from database.schema import ensure_schema
from ui.styles import APP_STYLESHEET
from ui.main_window import MainWindow

if __name__ == "__main__":
    # Idempotent: creates any table added after the database was first built
    # and adds new columns to existing tables.
    Base.metadata.create_all(engine)
    ensure_schema(engine)

    app = QApplication(sys.argv)
    app.setStyleSheet(APP_STYLESHEET)

    window = MainWindow()
    window.show()

    sys.exit(app.exec())
