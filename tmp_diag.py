import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.getcwd())

from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtGui import QShortcut

from database.database import Base, engine
from database import models  # noqa
from database.schema import ensure_schema

Base.metadata.create_all(engine)
ensure_schema(engine)

app = QApplication(sys.argv)

from ui.billing_page import BillingPage
from ui.main_window import MainWindow

page = BillingPage()
host = QWidget()
host.setLayout(QVBoxLayout())
host.layout().addWidget(page)
page.resize(900, 700)
page.show()

shorts = page.findChildren(QShortcut)
print("=== BillingPage shortcuts ===")
for s in shorts:
    print("  seq:", s.sequence().toString(), "ctx:", s.context(), "parentVisible:", s.parent().isVisible() if s.parent() else None)

# Send F2 to the host widget (focus it first)
host.setFocus()
QTest.keyClick(host, Qt.Key_F2)
app.processEvents()
print("after F2, product_combo has focus:", page.product_combo.hasFocus())
print("after F2, qty_input has focus:", page.qty_input.hasFocus())

# Also check a shortcut activation counter via direct activation
fired = []
for s in shorts:
    s.activated.connect(lambda: fired.append(s.sequence().toString()))
for key in ["F2", "F5", "F8"]:
    QTest.keyClick(host, Qt.Key_F5 if False else {"F2": Qt.Key_F2, "F5": Qt.Key_F5, "F8": Qt.Key_F8}[key])
    app.processEvents()
print("fired:", fired)
