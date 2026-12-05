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
from services.settings_service import get_template


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Billing Software")
        self.resize(1280, 840)
        self.setMinimumSize(1000, 640)
        self.accent_color = get_template().get("accent_color", "#2563EB")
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
        self._page_shortcuts = []
        for key, page_index in shortcuts:
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ApplicationShortcut)
            shortcut.activated.connect(
                lambda i=page_index: self.select_page(i)
            )
            self._page_shortcuts.append(shortcut)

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
        sidebar.setFixedWidth(236)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 22, 14, 18)
        layout.setSpacing(4)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        brand_icon = QLabel("◈")
        brand_icon.setStyleSheet(
            "color: #60A5FA; font-size: 26px; font-weight: 700; background: transparent;"
        )
        brand_icon.setFixedWidth(28)
        brand_row.addWidget(brand_icon, 0, Qt.AlignTop)

        brand_text = QVBoxLayout()
        brand_text.setSpacing(2)
        brand = QLabel("Billing Software")
        brand.setObjectName("BrandTitle")
        tagline = QLabel("BILLING  /  POS")
        tagline.setObjectName("BrandSubtitle")
        brand_text.addWidget(brand)
        brand_text.addWidget(tagline)
        brand_row.addLayout(brand_text, 1)
        layout.addLayout(brand_row)

        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet("background-color: #1F2937; border: none;")
        layout.addSpacing(14)
        layout.addWidget(divider)
        layout.addSpacing(10)

        nav_sections = [
            ("OVERVIEW", [("📊", "Dashboard")]),
            ("TRANSACTIONS", [
                ("🧾", "Billing"),
                ("📦", "Stock Purchase"),
                ("📚", "Sales History"),
                ("💳", "Payments & Dues"),
            ]),
            ("MASTER DATA", [
                ("🏷️", "Inventory"),
                ("👥", "Customers"),
                ("🚚", "Suppliers"),
            ]),
            ("INSIGHTS", [
                ("📈", "Reports"),
                ("⚙️", "Bill Template"),
            ]),
        ]

        self.nav_buttons = []
        for section_name, items in nav_sections:
            section_label = QLabel(section_name)
            section_label.setObjectName("NavSection")
            layout.addWidget(section_label)
            for icon, label in items:
                button = QPushButton(f"{icon}    {label}")
                button.setObjectName("NavButton")
                button.setCheckable(True)
                button.setCursor(Qt.PointingHandCursor)
                button.clicked.connect(
                    lambda checked, i=len(self.nav_buttons): self.select_page(i)
                )
                layout.addWidget(button)
                self.nav_buttons.append(button)
            layout.addSpacing(6)

        layout.addStretch()

        hint = QLabel("Ctrl+S  Save current form")
        hint.setStyleSheet(
            "color: #6B7280; font-size: 10px; background: transparent; padding-left: 6px;"
        )
        layout.addWidget(hint)
        return sidebar

    def _nav_accent(self):
        color = str(self.accent_color or "#2563EB").strip()
        return color if color.startswith("#") and len(color) in (4, 7) else "#2563EB"

    def select_page(self, index):
        accent = self._nav_accent()
        for i, button in enumerate(self.nav_buttons):
            active = i == index
            button.setChecked(active)
            if active:
                button.setStyleSheet(
                    "QPushButton#NavButton {"
                    f"  border-left: 4px solid {accent};"
                    "  background-color: #172554;"
                    "  color: #FFFFFF;"
                    "  font-weight: 700;"
                    "}"
                    "QPushButton#NavButton:hover {"
                    f"  border-left: 4px solid {accent};"
                    "  background-color: #1E3A8A;"
                    "  color: #FFFFFF;"
                    "}"
                )
            else:
                button.setStyleSheet("")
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
            # Template may have changed the accent colour; refresh nav highlight.
            self.accent_color = get_template().get("accent_color", self.accent_color)
            accent = self._nav_accent()
            for i, button in enumerate(self.nav_buttons):
                if i == index:
                    button.setStyleSheet(
                        "QPushButton#NavButton {"
                        f"  border-left: 4px solid {accent};"
                        "  background-color: #172554;"
                        "  color: #FFFFFF;"
                        "  font-weight: 700;"
                        "}"
                        "QPushButton#NavButton:hover {"
                        f"  border-left: 4px solid {accent};"
                        "  background-color: #1E3A8A;"
                        "  color: #FFFFFF;"
                        "}"
                    )
