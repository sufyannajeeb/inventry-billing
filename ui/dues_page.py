"""Payments and outstanding dues for customers and suppliers."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDoubleSpinBox, QHBoxLayout, QLabel, QMessageBox,
    QPushButton, QVBoxLayout, QWidget,
)

from services.party_service import get_parties
from services.payment_service import (
    get_outstanding, get_payment_history, record_payment, set_due,
)
from ui.common import card, center, cell, money, page_header, right, table


class PaymentHistoryDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Payment History")
        self.resize(760, 460)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        self.table = table(
            ["Date", "Type", "Bill / Purchase", "Amount", "Mode", "Note"],
            stretch_column=5,
            row_height=38,
            minimum_height=300,
        )
        layout.addWidget(self.table)
        close_btn = QPushButton("✕  Close")
        close_btn.setObjectName("SecondaryButton")
        close_btn.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(close_btn)
        layout.addLayout(row)
        self.load()

    def load(self):
        rows = get_payment_history()
        self.table.setRowCount(len(rows))
        for index, payment in enumerate(rows):
            created = (
                payment.created_at.strftime("%d-%b-%Y %I:%M %p")
                if payment.created_at
                else "-"
            )
            cell(self.table, index, 0, created, center())
            cell(self.table, index, 1, "Sale" if payment.kind == "sale" else "Purchase")
            cell(self.table, index, 2, payment.reference, center())
            cell(self.table, index, 3, money(payment.amount), right())
            cell(self.table, index, 4, payment.mode, center())
            cell(self.table, index, 5, payment.note or "-")


class DuesPage(QWidget):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.init_ui()

    def init_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.setSpacing(18)
        outer.addLayout(
            page_header(
                "Payments & Dues",
                "Settle customer receivables and supplier stock payables",
            )
        )
        outer.addWidget(self.build_controls_card())
        outer.addWidget(self.build_table_card(), 1)

    def build_controls_card(self):
        card_widget = card()
        layout = QVBoxLayout(card_widget)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        title = QLabel("Outstanding Amounts")
        title.setObjectName("CardTitle")
        layout.addWidget(title)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.kind_combo = QComboBox()
        self.kind_combo.addItem("Customers (money to receive)", "sale")
        self.kind_combo.addItem("Suppliers (stock to pay)", "purchase")
        self.kind_combo.currentIndexChanged.connect(self.kind_changed)

        self.party_combo = QComboBox()
        self.party_combo.setMinimumWidth(200)
        self.party_combo.currentIndexChanged.connect(self.load_outstanding)

        self.amount_input = QDoubleSpinBox()
        self.amount_input.setRange(0, 1_000_000)
        self.amount_input.setPrefix("Rs. ")
        self.amount_input.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.amount_input.setMinimumWidth(150)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["Cash", "UPI", "Card", "Bank", "Credit"])

        row.addWidget(QLabel("Show"))
        row.addWidget(self.kind_combo)
        row.addWidget(QLabel("Party"))
        row.addWidget(self.party_combo, 1)
        row.addWidget(QLabel("Amount / new due"))
        row.addWidget(self.amount_input)
        row.addWidget(QLabel("Mode"))
        row.addWidget(self.mode_combo)
        layout.addLayout(row)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        record_btn = QPushButton("💰  Record Payment")
        record_btn.setObjectName("PrimaryButton")
        record_btn.clicked.connect(self.record)
        due_btn = QPushButton("✏️  Set Due Manually")
        due_btn.setObjectName("SecondaryButton")
        due_btn.clicked.connect(self.set_manual_due)
        history_btn = QPushButton("📜  Payment History")
        history_btn.setObjectName("SecondaryButton")
        history_btn.clicked.connect(self.show_history)
        self.summary_label = QLabel("")
        self.summary_label.setObjectName("HintLabel")
        buttons.addWidget(record_btn)
        buttons.addWidget(due_btn)
        buttons.addWidget(history_btn)
        buttons.addStretch()
        buttons.addWidget(self.summary_label)
        layout.addLayout(buttons)
        return card_widget

    def build_table_card(self):
        card_widget = card()
        layout = QVBoxLayout(card_widget)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        title = QLabel("Bills With a Balance")
        title.setObjectName("CardTitle")
        layout.addWidget(title)
        self.table = table(
            ["Type", "Party", "Bill / Purchase", "Date", "Total", "Paid", "Due"],
            stretch_column=1,
            row_height=42,
            minimum_height=260,
        )
        layout.addWidget(self.table)
        return card_widget

    def kind(self):
        return self.kind_combo.currentData()

    def kind_changed(self):
        self.load_parties()
        self.load_outstanding()

    def reload_data(self):
        self.load_parties()
        self.load_outstanding()

    def load_parties(self):
        kind = "customer" if self.kind() == "sale" else "supplier"
        selected = self.party_combo.currentData()
        self.party_combo.blockSignals(True)
        self.party_combo.clear()
        self.party_combo.addItem("All", None)
        for party in get_parties(kind):
            self.party_combo.addItem(party.name, party.id)
        index = self.party_combo.findData(selected)
        self.party_combo.setCurrentIndex(index if index >= 0 else 0)
        self.party_combo.blockSignals(False)

    def load_outstanding(self):
        party_id = self.party_combo.currentData()
        try:
            self.rows = get_outstanding(self.kind(), party_id)
        except Exception as error:
            QMessageBox.critical(self, "Error", str(error))
            self.rows = []

        self.table.setRowCount(len(self.rows))
        for row, item in enumerate(self.rows):
            cell(
                self.table, row, 0,
                "Sale" if item.kind == "sale" else "Purchase", center(),
            )
            cell(self.table, row, 1, item.party_name)
            cell(self.table, row, 2, item.reference, center())
            created = (
                item.created_at.strftime("%d-%b-%Y") if item.created_at else "-"
            )
            cell(self.table, row, 3, created, center())
            cell(self.table, row, 4, money(item.total), right())
            cell(self.table, row, 5, money(item.paid), right())
            cell(self.table, row, 6, money(item.due), right())

        label = "Receivable" if self.kind() == "sale" else "Payable"
        total = sum(item.due for item in self.rows)
        self.summary_label.setText(
            f"{label}: {money(total)} across {len(self.rows)} bill(s)"
        )

    def selected(self):
        row = self.table.currentRow()
        if 0 <= row < len(self.rows):
            return self.rows[row]
        return None

    def record(self):
        item = self.selected()
        if not item:
            QMessageBox.warning(self, "Select", "Select a bill with a balance first.")
            return
        amount = self.amount_input.value()
        if amount <= 0:
            QMessageBox.warning(self, "Invalid Amount", "Enter a valid payment amount.")
            return
        if amount > item.due + 0.004:
            reply = QMessageBox.question(
                self, "Overpayment",
                f"Only {money(item.due)} is due. Apply {money(amount)} anyway?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return
        try:
            record_payment(
                item.kind, item.id, amount,
                mode=self.mode_combo.currentText(),
            )
        except Exception as error:
            QMessageBox.critical(self, "Error", str(error))
            return
        self.amount_input.setValue(0)
        self.load_outstanding()
        self.load_parties()
        QMessageBox.information(self, "Payment Recorded", f"{money(amount)} recorded.")

    def set_manual_due(self):
        item = self.selected()
        if not item:
            QMessageBox.warning(self, "Select", "Select a bill to adjust first.")
            return
        new_due = self.amount_input.value()
        try:
            set_due(item.kind, item.id, new_due)
        except Exception as error:
            QMessageBox.warning(self, "Cannot Adjust", str(error))
            return
        self.amount_input.setValue(0)
        self.load_outstanding()
        self.load_parties()
        QMessageBox.information(self, "Due Updated", f"Due set to {money(new_due)}.")

    def show_history(self):
        PaymentHistoryDialog(self).exec()
