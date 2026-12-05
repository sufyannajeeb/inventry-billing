"""Reports page: profit & loss, product performance and refund history."""

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox, QDateEdit, QFrame, QGraphicsDropShadowEffect, QGridLayout,
    QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from services.refund_service import delete_refund, get_all_refunds
from services.report_service import (
    get_customer_sales, get_product_sales, get_profit_loss,
)


def _money(value):
    value = float(value or 0.0)
    if value < 0:
        return f"- Rs. {abs(value):,.2f}"
    return f"Rs. {value:,.2f}"


class ReportsPage(QWidget):
    def __init__(self):
        super().__init__()
        self.metric_labels = {}
        self.init_ui()
        # The report refreshes when the page is opened.

    # ------------------------------------------------------------------ #
    # UI
    # ------------------------------------------------------------------ #
    def make_shadow(self):
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(24)
        shadow.setXOffset(0)
        shadow.setYOffset(4)
        shadow.setColor(QColor(0, 0, 0, 30))
        return shadow

    def card(self):
        frame = QFrame()
        frame.setObjectName("Card")
        frame.setGraphicsEffect(self.make_shadow())
        return frame

    def init_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.setSpacing(18)

        header = QLabel("Reports")
        header.setObjectName("PageTitle")
        subheader = QLabel(
            "Profit and loss, best-selling products and refunds for any period"
        )
        subheader.setObjectName("PageSubtitle")
        header_box = QVBoxLayout()
        header_box.setSpacing(2)
        header_box.addWidget(header)
        header_box.addWidget(subheader)
        outer.addLayout(header_box)

        outer.addWidget(self.build_filter_card())
        outer.addWidget(self.build_metrics_card())
        outer.addWidget(self.build_top_product_card())
        outer.addWidget(self.build_profit_loss_card())
        outer.addWidget(self.build_product_card())
        outer.addWidget(self.build_customer_card())
        outer.addWidget(self.build_refunds_card())

    def build_filter_card(self):
        card = self.card()
        layout = QHBoxLayout(card)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(10)

        layout.addWidget(QLabel("Period"))
        self.period_combo = QComboBox()
        self.period_combo.addItems(
            ["This Month", "Last 30 Days", "This Year", "All Time", "Custom"]
        )
        layout.addWidget(self.period_combo)

        layout.addSpacing(8)
        layout.addWidget(QLabel("From"))
        self.start_date = QDateEdit()
        self.start_date.setCalendarPopup(True)
        self.start_date.setDisplayFormat("dd-MMM-yyyy")
        layout.addWidget(self.start_date)

        layout.addWidget(QLabel("To"))
        self.end_date = QDateEdit()
        self.end_date.setCalendarPopup(True)
        self.end_date.setDisplayFormat("dd-MMM-yyyy")
        layout.addWidget(self.end_date)

        refresh_btn = QPushButton("⟳  Refresh")
        refresh_btn.setObjectName("PrimaryButton")
        refresh_btn.clicked.connect(self.refresh)
        layout.addWidget(refresh_btn)
        layout.addStretch()

        self.period_combo.currentIndexChanged.connect(
            lambda _index: self.apply_period()
        )
        self.apply_period(refresh=False)
        return card

    def apply_period(self, refresh=True):
        today = QDate.currentDate()
        label = self.period_combo.currentText()
        if label == "This Month":
            start = QDate(today.year(), today.month(), 1)
            end = today
        elif label == "Last 30 Days":
            start = today.addDays(-29)
            end = today
        elif label == "This Year":
            start = QDate(today.year(), 1, 1)
            end = today
        elif label == "All Time":
            start = QDate(2000, 1, 1)
            end = today
        else:
            return
        self.start_date.setDate(start)
        self.end_date.setDate(end)
        if refresh:
            self.refresh()

    def build_metrics_card(self):
        card = self.card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        title = QLabel("Key Figures")
        title.setObjectName("CardTitle")
        layout.addWidget(title)

        grid = QGridLayout()
        grid.setSpacing(12)
        metrics = [
            ("gross_sales", "Gross Sales"),
            ("refunds", "Refunds & Returns"),
            ("net_revenue", "Net Revenue"),
            ("purchases", "Stock Purchases"),
            ("gst", "GST Collected"),
            ("gst_paid", "GST Paid"),
            ("net_gst", "Net GST Payable"),
            ("receivable", "Receivable"),
            ("payable", "Payable"),
            ("cost", "Cost of Goods Sold"),
            ("profit", "Net Profit"),
            ("margin", "Profit Margin"),
        ]
        for index, (key, label) in enumerate(metrics):
            grid.addWidget(self.build_metric(key, label), index // 3, index % 3)
        layout.addLayout(grid)
        return card

    def build_metric(self, key, label):
        frame = QFrame()
        frame.setObjectName("MetricCard")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(2)

        caption = QLabel(label)
        caption.setObjectName("MetricCaption")
        value = QLabel("Rs. 0.00")
        value.setObjectName("MetricValue")

        layout.addWidget(caption)
        layout.addWidget(value)
        self.metric_labels[key] = value
        return frame

    def build_top_product_card(self):
        card = self.card()
        card.setMinimumHeight(110)
        layout = QHBoxLayout(card)
        layout.setContentsMargins(20, 14, 20, 14)
        layout.setSpacing(16)

        left = QVBoxLayout()
        left.setSpacing(2)
        title = QLabel("Most Profitable Item")
        title.setObjectName("CardTitle")
        caption = QLabel("Highest net profit in the selected period")
        caption.setObjectName("HintLabel")
        left.addWidget(title)
        left.addWidget(caption)

        right = QVBoxLayout()
        right.setSpacing(2)
        self.top_product_name = QLabel("No sales yet")
        self.top_product_name.setObjectName("MetricValue")
        self.top_product_name.setAlignment(Qt.AlignRight)
        self.top_product_profit = QLabel(_money(0))
        self.top_product_profit.setObjectName("TotalValue")
        self.top_product_profit.setAlignment(Qt.AlignRight)
        self.top_product_details = QLabel("Sell a product to see your top earner here.")
        self.top_product_details.setObjectName("HintLabel")
        self.top_product_details.setAlignment(Qt.AlignRight)
        right.addWidget(self.top_product_name)
        right.addWidget(self.top_product_profit)
        right.addWidget(self.top_product_details)

        layout.addLayout(left)
        layout.addStretch()
        layout.addLayout(right)
        return card

    def build_profit_loss_card(self):
        card = self.card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        title = QLabel("Profit & Loss Statement")
        title.setObjectName("CardTitle")
        layout.addWidget(title)

        self.pl_table = QTableWidget()
        self.pl_table.setColumnCount(3)
        self.pl_table.setHorizontalHeaderLabels(["Line Item", "Amount", "Details"])
        self.pl_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.pl_table.verticalHeader().setVisible(False)
        self.pl_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.pl_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.pl_table.setAlternatingRowColors(True)
        self.pl_table.setShowGrid(False)
        self.pl_table.verticalHeader().setDefaultSectionSize(38)
        self.pl_table.setMinimumHeight(300)
        layout.addWidget(self.pl_table)

        note = QLabel(
            "Cost of goods sold uses each product's current purchase price, "
            "so profit is an estimate."
        )
        note.setObjectName("HintLabel")
        layout.addWidget(note)
        return card

    def build_product_card(self):
        card = self.card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        title = QLabel("Product Performance")
        title.setObjectName("CardTitle")
        layout.addWidget(title)

        self.product_table = QTableWidget()
        self.product_table.setColumnCount(8)
        self.product_table.setHorizontalHeaderLabels(
            [
                "Product", "Sold", "Returned", "Net Qty",
                "Net Revenue", "Cost", "Profit", "Margin",
            ]
        )
        self.product_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch
        )
        self.product_table.verticalHeader().setVisible(False)
        self.product_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.product_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.product_table.setAlternatingRowColors(True)
        self.product_table.setShowGrid(False)
        self.product_table.verticalHeader().setDefaultSectionSize(38)
        self.product_table.setMinimumHeight(260)
        layout.addWidget(self.product_table)
        return card

    def build_customer_card(self):
        card = self.card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        title = QLabel("Top Customers")
        title.setObjectName("CardTitle")
        layout.addWidget(title)

        self.customer_table = QTableWidget()
        self.customer_table.setColumnCount(3)
        self.customer_table.setHorizontalHeaderLabels(
            ["Customer", "Bills", "Revenue"]
        )
        self.customer_table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch
        )
        self.customer_table.verticalHeader().setVisible(False)
        self.customer_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.customer_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.customer_table.setAlternatingRowColors(True)
        self.customer_table.setShowGrid(False)
        self.customer_table.verticalHeader().setDefaultSectionSize(36)
        self.customer_table.setMinimumHeight(200)
        layout.addWidget(self.customer_table)
        return card

    def build_refunds_card(self):
        card = self.card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        title = QLabel("Refunds & Returns")
        title.setObjectName("CardTitle")
        layout.addWidget(title)

        self.refunds_table = QTableWidget()
        self.refunds_table.setColumnCount(7)
        self.refunds_table.setHorizontalHeaderLabels(
            ["Refund No", "Bill No", "Customer", "Type", "Amount", "Date", "Actions"]
        )
        self.refunds_table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.Stretch
        )
        self.refunds_table.verticalHeader().setVisible(False)
        self.refunds_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.refunds_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.refunds_table.setAlternatingRowColors(True)
        self.refunds_table.setShowGrid(False)
        self.refunds_table.verticalHeader().setDefaultSectionSize(38)
        self.refunds_table.setMinimumHeight(180)
        layout.addWidget(self.refunds_table)
        return card

    # ------------------------------------------------------------------ #
    # Data loading
    # ------------------------------------------------------------------ #
    def refresh(self):
        start = self.start_date.date().toPython()
        end = self.end_date.date().toPython()
        if start > end:
            start, end = end, start
            self.start_date.setDate(QDate(start))
            self.end_date.setDate(QDate(end))

        result = get_profit_loss(start, end)
        summary = get_product_sales(start, end)
        self.load_metrics(result)
        self.load_top_product(summary)
        self.load_profit_loss(result)
        self.load_products(summary)
        self.load_customers(start, end)
        self.load_refunds(start, end)

    def load_top_product(self, rows):
        item = (
            max(rows, key=lambda row: (row["profit"], row["net_revenue"]))
            if rows
            else None
        )
        if not item:
            self.top_product_name.setText("No sales yet")
            self.top_product_name.setStyleSheet("")
            self.top_product_profit.setText(_money(0))
            self.top_product_profit.setStyleSheet("")
            self.top_product_details.setText("Sell a product to see your top earner here.")
            return

        profit = item["profit"]
        margin = (
            (profit / item["net_revenue"] * 100.0) if item["net_revenue"] else 0.0
        )
        self.top_product_name.setText(item["product_name"])
        self.top_product_name.setStyleSheet("")
        self.top_product_profit.setText(_money(profit))
        self.top_product_profit.setStyleSheet(
            f"color: {'#16A34A' if profit >= 0 else '#DC2626'};"
            " font-size: 24px; font-weight: 700; background: transparent;"
        )
        self.top_product_details.setText(
            f"{item['net_qty']:g} sold  |  "
            f"Net revenue {_money(item['net_revenue'])}  |  {margin:.1f}% margin"
        )

    def load_metrics(self, result):
        self.set_metric("gross_sales", _money(result["gross_sales"]))
        self.set_metric(
            "refunds", _money(result["refunds"]),
            color="#DC2626" if result["refunds"] else None,
        )
        self.set_metric("net_revenue", _money(result["net_revenue"]))
        self.set_metric("purchases", _money(result["purchase_total"]))
        self.set_metric("gst", _money(result["gst_collected"]))
        self.set_metric("gst_paid", _money(result["gst_paid"]))
        self.set_metric("net_gst", _money(result["net_gst"]))
        self.set_metric("receivable", _money(result["receivable"]))
        self.set_metric("payable", _money(result["payable"]))
        self.set_metric("cost", _money(result["net_cost"]))
        profit = result["net_profit"]
        self.set_metric(
            "profit", _money(profit), color="#16A34A" if profit >= 0 else "#DC2626"
        )
        self.set_metric(
            "margin", f"{result['margin']:.1f} %",
            color="#16A34A" if result["margin"] >= 0 else "#DC2626",
        )

    def set_metric(self, key, text, color=None):
        label = self.metric_labels.get(key)
        if not label:
            return
        label.setText(text)
        if color:
            label.setStyleSheet(
                f"color: {color}; font-size: 20px; font-weight: 700;"
                " background: transparent;"
            )
        else:
            label.setStyleSheet("")

    def load_profit_loss(self, result):
        rows = [
            ("Gross Sales", result["gross_sales"],
             f"{result['bill_count']} bills", "#111827"),
            ("Less: Refunds & Returns", -result["refunds"],
             f"{result['refund_count']} returns", "#DC2626"),
            ("Net Revenue", result["net_revenue"], "", "#111827"),
            ("Less: Cost of Goods Sold", -result["cost_of_goods"], "", "#374151"),
            ("Add: Returned Goods Cost", result["returned_cost"], "", "#16A34A"),
            ("Net Profit", result["net_profit"],
             f"{result['margin']:.1f}% margin",
             "#16A34A" if result["net_profit"] >= 0 else "#DC2626"),
        ]
        self.pl_table.setRowCount(len(rows))
        for row, (label, amount, detail, color) in enumerate(rows):
            name_item = QTableWidgetItem(label)
            amount_item = QTableWidgetItem(_money(amount))
            detail_item = QTableWidgetItem(detail)
            amount_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)

            if label in ("Net Revenue", "Net Profit"):
                font = name_item.font()
                font.setBold(True)
                name_item.setFont(font)
                amount_item.setFont(font)

            name_item.setForeground(QColor(color))
            amount_item.setForeground(QColor(color))
            self.pl_table.setItem(row, 0, name_item)
            self.pl_table.setItem(row, 1, amount_item)
            self.pl_table.setItem(row, 2, detail_item)

    def load_products(self, summary):
        rows = [
            row for row in summary if row["sold_qty"] or row["refunded_qty"]
        ]
        rows.sort(key=lambda item: item["net_revenue"], reverse=True)

        self.product_table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            margin = (
                (row["profit"] / row["net_revenue"] * 100.0)
                if row["net_revenue"]
                else 0.0
            )
            values = [
                row["product_name"],
                f"{row['sold_qty']:g}",
                f"{row['refunded_qty']:g}",
                f"{row['net_qty']:g}",
                _money(row["net_revenue"]),
                _money(row["cost"]),
                _money(row["profit"]),
                f"{margin:.1f} %",
            ]
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column >= 1:
                    cell.setTextAlignment(Qt.AlignCenter)
                self.product_table.setItem(index, column, cell)

            profit_cell = self.product_table.item(index, 6)
            profit_cell.setForeground(
                QColor("#16A34A" if row["profit"] >= 0 else "#DC2626")
            )

    def load_customers(self, start, end):
        rows = get_customer_sales(start, end)
        self.customer_table.setRowCount(len(rows))
        for index, row in enumerate(rows):
            self.customer_table.setItem(
                index, 0, QTableWidgetItem(row["customer_name"])
            )
            bills_item = QTableWidgetItem(str(row["bills"]))
            bills_item.setTextAlignment(Qt.AlignCenter)
            self.customer_table.setItem(index, 1, bills_item)
            revenue_item = QTableWidgetItem(_money(row["revenue"]))
            revenue_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.customer_table.setItem(index, 2, revenue_item)

    def load_refunds(self, start, end):
        refunds = get_all_refunds(start, end, limit=200)
        self.refunds_table.setRowCount(len(refunds))
        for row, refund in enumerate(refunds):
            self.refunds_table.setItem(
                row, 0, QTableWidgetItem(refund.refund_number)
            )
            self.refunds_table.setItem(
                row, 1, QTableWidgetItem(refund.bill_number)
            )
            self.refunds_table.setItem(
                row, 2, QTableWidgetItem(refund.customer_name)
            )
            self.refunds_table.setItem(
                row, 3, QTableWidgetItem(refund.refund_type)
            )
            amount_item = QTableWidgetItem(_money(refund.amount))
            amount_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            amount_item.setForeground(QColor("#DC2626"))
            self.refunds_table.setItem(row, 4, amount_item)
            created = (
                refund.created_at.strftime("%d-%b-%Y %I:%M %p")
                if refund.created_at
                else "-"
            )
            date_item = QTableWidgetItem(created)
            date_item.setTextAlignment(Qt.AlignCenter)
            self.refunds_table.setItem(row, 5, date_item)

            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(8, 4, 8, 4)
            delete_btn = QPushButton("🗑  Delete")
            delete_btn.setObjectName("DeleteButton")
            delete_btn.clicked.connect(
                lambda checked, item=refund: self.confirm_delete_refund(item)
            )
            action_layout.addWidget(delete_btn)
            self.refunds_table.setCellWidget(row, 6, action_widget)

    def confirm_delete_refund(self, refund):
        reply = QMessageBox.question(
            self,
            "Delete Refund",
            f"Delete {refund.refund_number} for Rs. {refund.amount:,.2f}?\n"
            "The returned quantity will be taken back out of stock.",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        try:
            delete_refund(refund.id)
        except Exception as error:
            QMessageBox.critical(self, "Error", str(error))
            return
        self.refresh()
