from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QPushButton, QLabel,
    QStackedWidget, QFrame, QScrollArea,
)

from ui.billing_page import BillingPage
from ui.dashboard_page import DashboardPage
from ui.dues_page import DuesPage
from ui.history_page import HistoryPage
from ui.party_page import CustomersPage, SuppliersPage
from ui.product_page import ProductPage
from ui.purchase_page import PurchasePage
from ui.reports_page import ReportsPage
from ui.template_page import TemplatePage


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Billing Software")
        self.resize(1280, 840)
        self.setMinimumSize(1000, 640)
        self.init_ui()

    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)

        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        layout.addWidget(self.build_sidebar())

        self.stack = QStackedWidget()
        self.dashboard_page = DashboardPage()
        self.billing_page = BillingPage()
        self.purchase_page = PurchasePage()
        self.history_page = HistoryPage()
        self.dues_page = DuesPage()
        self.inventory_page = ProductPage()
        self.customers_page = CustomersPage()
        self.suppliers_page = SuppliersPage()
        self.reports_page = ReportsPage()
        self.template_page = TemplatePage()

        self.pages = [
            self.dashboard_page,
            self.billing_page,
            self.purchase_page,
            self.history_page,
            self.dues_page,
            self.inventory_page,
            self.customers_page,
            self.suppliers_page,
            self.reports_page,
            self.template_page,
        ]
        for page in self.pages:
            self.stack.addWidget(self.scrollable(page))
        layout.addWidget(self.stack, 1)

        # Dashboard cards and quick actions jump to the matching page.
        self.dashboard_page.navigateRequested.connect(self.select_page)
        self._setup_page_shortcuts()

        self.select_page(0)

    def _setup_page_shortcuts(self):
        # Quick navigation between the main pages.
        shortcuts = (
            ("Ctrl+1", 0), ("Ctrl+2", 1), ("Ctrl+3", 2), ("Ctrl+4", 3),
            ("Ctrl+5", 4), ("Ctrl+6", 5), ("Ctrl+7", 6), ("Ctrl+8", 7),
            ("Ctrl+9", 8), ("Ctrl+0", 9), ("Ctrl+B", 1), ("Ctrl+H", 3),
        )
        for key, page_index in shortcuts:
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(
                lambda i=page_index: self.select_page(i)
            )

    def scrollable(self, page):
        """Wrap a page in a scroll area so content never overlaps or clips."""
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setWidget(page)
        return area

    def build_sidebar(self):
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(220)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 24, 16, 24)
        layout.setSpacing(6)

        brand = QLabel("Billing Software")
        brand.setObjectName("BrandTitle")
        tagline = QLabel("Point of Sale")
        tagline.setObjectName("BrandSubtitle")
        layout.addWidget(brand)
        layout.addWidget(tagline)
        layout.addSpacing(24)

        nav_items = [
            ("📊", "Dashboard"),
            ("🧾", "Billing"),
            ("📦", "Stock Purchase"),
            ("📚", "Sales History"),
            ("💳", "Payments & Dues"),
            ("🏷️", "Inventory"),
            ("👥", "Customers"),
            ("🚚", "Suppliers"),
            ("📈", "Reports"),
            ("⚙️", "Bill Template"),
        ]
        self.nav_buttons = []
        for icon, label in nav_items:
            button = QPushButton(f"{icon}  {label}")
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            self.nav_buttons.append(button)
        for index, button in enumerate(self.nav_buttons):
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda checked, i=index: self.select_page(i))
            layout.addWidget(button)

        layout.addStretch()
        return sidebar

    def select_page(self, index):
        for i, button in enumerate(self.nav_buttons):
            button.setChecked(i == index)
        self.stack.setCurrentIndex(index)

        # Refresh the page being shown so stock, bills and template stay in sync.
        if index == 0:
            self.dashboard_page.reload_data()
        elif index == 1:
            self.billing_page.reload_data()
        elif index == 2:
            self.purchase_page.reload_data()
        elif index == 3:
            self.history_page.reload_data()
        elif index == 4:
            self.dues_page.reload_data()
        elif index == 5:
            self.inventory_page.reload_data()
        elif index == 6:
            self.customers_page.reload_data()
        elif index == 7:
            self.suppliers_page.reload_data()
        elif index == 8:
            self.reports_page.refresh()
        else:
            self.template_page.load_template()
