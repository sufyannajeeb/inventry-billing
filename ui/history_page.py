"""Sales history: search, reprint, return or delete past invoices."""

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout,
    QWidget,
)

from services.bill_service import delete_bill, get_all_bills
from ui import bill_document
from ui.common import card, center, cell, money, page_header, right, table
from ui.refund_dialog import RefundDialog


class HistoryPage(QWidget):
    def __init__(self):
        super().__init__()
        self.bills = []
        self.init_ui()

    def init_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.setSpacing(18)
        outer.addLayout(
            page_header(
                "Sales History",
                "Search, reprint, return or delete past invoices",
            )
        )
        outer.addWidget(self.build_search_card())
        outer.addWidget(self.build_table_card(), 1)

    def build_search_card(self):
        card_widget = card()
        layout = QHBoxLayout(card_widget)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)
        title = QLabel("Find a sale")
        title.setObjectName("CardTitle")
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Invoice number or customer name")
        self.search_input.textChanged.connect(self.load_bills)
        layout.addWidget(title)
        layout.addWidget(self.search_input, 1)
        refresh_btn = QPushButton("⟳  Refresh")
        refresh_btn.setObjectName("SecondaryButton")
        refresh_btn.clicked.connect(self.load_bills)
        layout.addWidget(refresh_btn)
        return card_widget

    def build_table_card(self):
        card_widget = card()
        layout = QVBoxLayout(card_widget)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        title = QLabel("All Sales")
        title.setObjectName("CardTitle")
        layout.addWidget(title)
        self.table = table(
            ["Invoice", "Date", "Customer", "Total", "Paid", "Due", "Mode", "Status", "Actions"],
            stretch_column=2,
            row_height=44,
            minimum_height=300,
        )
        layout.addWidget(self.table)
        self.table.cellDoubleClicked.connect(self._table_double_clicked)
        self.summary_label = QLabel("")
        self.summary_label.setObjectName("HintLabel")
        layout.addWidget(self.summary_label)
        return card_widget

    def reload_data(self):
        self.load_bills()

    def load_bills(self):
        text = self.search_input.text().strip().lower()
        try:
            bills = get_all_bills()
        except Exception as error:
            QMessageBox.critical(self, "Error", str(error))
            bills = []
        if text:
            bills = [
                bill for bill in bills
                if text in (bill.bill_number or "").lower()
                or text in (bill.customer_name or "").lower()
                or text in (bill.customer_phone or "").lower()
            ]
        self.bills = bills
        self.table.setRowCount(len(bills))

        for row, bill in enumerate(bills):
            due = bill.due
            status = "Paid" if due <= 0.004 else ("Partial" if bill.paid > 0 else "Due")
            created = (
                bill.created_at.strftime("%d-%b-%Y %I:%M %p")
                if bill.created_at
                else "-"
            )
            cell(self.table, row, 0, bill.bill_number, center())
            cell(self.table, row, 1, created, center())
            cell(self.table, row, 2, bill.customer_name)
            cell(self.table, row, 3, money(bill.total), right())
            cell(self.table, row, 4, money(bill.paid), right())
            due_item = cell(self.table, row, 5, money(due), right())
            cell(self.table, row, 6, bill.payment_mode or "Cash", center())
            status_item = cell(self.table, row, 7, status, center())
            if status != "Paid":
                due_item.setForeground(QColor("#DC2626"))
                status_item.setForeground(QColor("#DC2626"))

            action = QWidget()
            action_layout = QHBoxLayout(action)
            action_layout.setContentsMargins(6, 4, 6, 4)
            action_layout.setSpacing(6)
            open_btn = QPushButton("📄 Open")
            open_btn.setObjectName("EditButton")
            open_btn.clicked.connect(lambda checked, b=bill: self.open_bill(b))
            return_btn = QPushButton("↩ Return")
            return_btn.setObjectName("EditButton")
            return_btn.clicked.connect(lambda checked, b=bill: self.open_refund(b))
            delete_btn = QPushButton("🗑 Delete")
            delete_btn.setObjectName("DeleteButton")
            delete_btn.clicked.connect(lambda checked, b=bill: self.confirm_delete(b))
            action_layout.addWidget(open_btn)
            action_layout.addWidget(return_btn)
            action_layout.addWidget(delete_btn)
            self.table.setCellWidget(row, 8, action)

        total = sum(bill.total for bill in bills)
        outstanding = sum(bill.due for bill in bills)
        self.summary_label.setText(
            f"{len(bills)} sales  ·  total {money(total)}  ·  outstanding {money(outstanding)}"
        )

    def open_bill(self, bill):
        bill_document.preview_bill_pdf(bill, self)

    def _table_double_clicked(self, row, _column):
        if 0 <= row < len(self.bills):
            self.open_refund(self.bills[row])

    def open_refund(self, bill):
        if not bill.id:
            QMessageBox.warning(self, "Not Saved", "Save the bill first.")
            return
        dialog = RefundDialog(bill, self)
        if dialog.exec():
            self.load_bills()

    def confirm_delete(self, bill):
        reply = QMessageBox.question(
            self, "Delete Bill",
            f"Delete bill {bill.bill_number}? Stock will be restored.",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        try:
            delete_bill(bill.id)
        except Exception as error:
            QMessageBox.critical(self, "Error", str(error))
            return
        self.load_bills()
