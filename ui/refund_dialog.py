"""Dialog for recording a refund or product return against a saved bill."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFormLayout, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QPushButton, QSpinBox, QTableWidget,
    QTableWidgetItem, QVBoxLayout,
)

from services.refund_service import REFUND_TYPES, create_refund, get_refundable_items


class RefundDialog(QDialog):
    def __init__(self, bill, parent=None):
        super().__init__(parent)
        self.bill = bill
        self.created_refund = None
        self.spinboxes = []
        self.items = get_refundable_items(bill.id) if bill.id else []
        self.setWindowTitle(f"Refund / Return - {bill.bill_number}")
        self.resize(780, 540)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        title = QLabel(f"Refund / Return for {self.bill.bill_number}")
        title.setObjectName("CardTitle")
        layout.addWidget(title)

        info = QLabel(
            f"Customer: {self.bill.customer_name}    "
            f"Bill total: Rs. {self.bill.total:,.2f}"
        )
        info.setObjectName("HintLabel")
        layout.addWidget(info)

        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(
            ["Item", "Sold", "Returned", "Available", "Price", "Return Qty"]
        )
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setDefaultSectionSize(42)
        layout.addWidget(self.table, 1)

        self.table.setRowCount(len(self.items))
        for row, item in enumerate(self.items):
            self.table.setItem(row, 0, QTableWidgetItem(item["product_name"]))
            for col, value in (
                (1, item["sold_quantity"]),
                (2, item["already_returned"]),
                (3, item["remaining_quantity"]),
            ):
                cell = QTableWidgetItem(str(value))
                cell.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row, col, cell)

            price_item = QTableWidgetItem(f"Rs. {item['price']:,.2f}")
            price_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table.setItem(row, 4, price_item)

            spin = QSpinBox()
            spin.setRange(0, item["remaining_quantity"])
            spin.setValue(0)
            spin.setButtonSymbols(QSpinBox.NoButtons)
            spin.valueChanged.connect(self.update_total)
            self.spinboxes.append(spin)
            self.table.setCellWidget(row, 5, spin)

        if not self.items:
            empty = QLabel("Every item on this bill has already been returned.")
            empty.setObjectName("HintLabel")
            layout.addWidget(empty)

        form = QFormLayout()
        form.setSpacing(10)
        self.type_combo = QComboBox()
        self.type_combo.addItems(REFUND_TYPES)
        self.reason_input = QLineEdit()
        self.reason_input.setPlaceholderText("Optional - e.g. damaged product, wrong item")
        form.addRow("Type", self.type_combo)
        form.addRow("Reason", self.reason_input)
        layout.addLayout(form)

        total_row = QHBoxLayout()
        total_row.addStretch()
        caption = QLabel("Refund Amount")
        caption.setObjectName("TotalCaption")
        self.total_value = QLabel("Rs. 0.00")
        self.total_value.setObjectName("TotalValue")
        total_row.addWidget(caption)
        total_row.addWidget(self.total_value)
        layout.addLayout(total_row)

        button_row = QHBoxLayout()
        button_row.addStretch()
        cancel_btn = QPushButton("✕  Cancel")
        cancel_btn.setObjectName("SecondaryButton")
        cancel_btn.clicked.connect(self.reject)
        self.create_btn = QPushButton("↩️  Create Refund")
        self.create_btn.setObjectName("PrimaryButton")
        self.create_btn.clicked.connect(self.save)
        self.create_btn.setEnabled(bool(self.items))
        button_row.addWidget(cancel_btn)
        button_row.addWidget(self.create_btn)
        layout.addLayout(button_row)

    def update_total(self):
        total = 0.0
        for index, spin in enumerate(self.spinboxes):
            total += spin.value() * self.items[index]["price"]
        self.total_value.setText(f"Rs. {total:,.2f}")

    def save(self):
        selection = [
            {
                "bill_item_id": self.items[index]["bill_item_id"],
                "quantity": spin.value(),
            }
            for index, spin in enumerate(self.spinboxes)
            if spin.value() > 0
        ]
        if not selection:
            QMessageBox.warning(
                self, "Nothing Selected", "Enter a return quantity for at least one item."
            )
            return
        try:
            self.created_refund = create_refund(
                self.bill.id,
                selection,
                refund_type=self.type_combo.currentText(),
                reason=self.reason_input.text(),
            )
        except Exception as error:
            QMessageBox.critical(self, "Error", str(error))
            return
        self.accept()
