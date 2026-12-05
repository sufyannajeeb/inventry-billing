"""Stock purchase entry: buying products from suppliers."""

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

from services.party_service import get_parties, resolve_party
from services.product_service import get_all_products
from services.purchase_service import (
    create_purchase, delete_purchase, get_all_purchases,
)
from ui.common import card, center, cell, money, page_header, right, table


class PurchasePage(QWidget):
    def __init__(self):
        super().__init__()
        self.cart = []
        self._products = []
        self._suppliers = []
        self._auto_paid = True
        self._updating_paid = False
        self.init_ui()

    # ------------------------------------------------------------------ #
    # UI
    # ------------------------------------------------------------------ #
    def init_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.setSpacing(18)
        outer.addLayout(
            page_header(
                "Stock Purchase",
                "Record supplier purchases, add stock and update cost prices",
            )
        )
        outer.addWidget(self.build_details_card())
        outer.addWidget(self.build_items_card())
        outer.addWidget(self.build_history_card(), 1)

    def build_details_card(self):
        card_widget = card()
        layout = QVBoxLayout(card_widget)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)

        title = QLabel("Purchase Details")
        title.setObjectName("CardTitle")
        layout.addWidget(title)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.supplier_combo = QComboBox()
        self.supplier_combo.setEditable(True)
        self.supplier_combo.setMinimumWidth(220)
        self.supplier_combo.lineEdit().setPlaceholderText("Type or select supplier")
        self.reference_input = QLineEdit()
        self.reference_input.setPlaceholderText("Supplier bill / reference")
        row.addWidget(QLabel("Supplier"))
        row.addWidget(self.supplier_combo, 2)
        row.addWidget(QLabel("Reference"))
        row.addWidget(self.reference_input, 2)
        layout.addLayout(row)

        add_row = QHBoxLayout()
        add_row.setSpacing(10)
        self.product_combo = QComboBox()
        self.product_combo.setMinimumWidth(260)
        self.product_combo.currentIndexChanged.connect(self.on_product_changed)
        self.qty_input = QSpinBox()
        self.qty_input.setRange(1, 1_000_000)
        self.qty_input.setButtonSymbols(QSpinBox.NoButtons)
        self.qty_input.setPrefix("Qty  ")
        self.cost_input = QDoubleSpinBox()
        self.cost_input.setRange(0, 1_000_000)
        self.cost_input.setPrefix("Rs. ")
        self.cost_input.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.gst_input = QDoubleSpinBox()
        self.gst_input.setRange(0, 100)
        self.gst_input.setDecimals(2)
        self.gst_input.setSuffix(" %")
        self.gst_input.setButtonSymbols(QDoubleSpinBox.NoButtons)
        add_btn = QPushButton("＋  Add Item")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self.add_item)

        add_row.addWidget(self.product_combo, 3)
        add_row.addWidget(self.qty_input, 1)
        add_row.addWidget(self.cost_input, 1)
        add_row.addWidget(self.gst_input, 1)
        add_row.addWidget(add_btn)
        layout.addLayout(add_row)

        self.stock_hint = QLabel("")
        self.stock_hint.setObjectName("HintLabel")
        layout.addWidget(self.stock_hint)
        return card_widget

    def build_items_card(self):
        card_widget = card()
        layout = QVBoxLayout(card_widget)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        title = QLabel("Purchase Items")
        title.setObjectName("CardTitle")
        layout.addWidget(title)

        self.cart_table = table(
            ["Item", "Qty", "Cost", "GST %", "Amount", "Actions"],
            stretch_column=0,
            row_height=40,
            minimum_height=140,
        )
        layout.addWidget(self.cart_table)

        summary = QHBoxLayout()
        summary.setSpacing(24)
        self.subtotal_value = QLabel(money(0))
        self.tax_value = QLabel(money(0))
        self.total_value = QLabel(money(0))
        self.total_value.setObjectName("TotalValue")
        summary.addWidget(QLabel("Subtotal"))
        summary.addWidget(self.subtotal_value)
        summary.addWidget(QLabel("GST"))
        summary.addWidget(self.tax_value)
        summary.addStretch()
        summary.addWidget(QLabel("Total"))
        summary.addWidget(self.total_value)
        layout.addLayout(summary)

        controls = QHBoxLayout()
        controls.setSpacing(10)
        self.discount_input = QDoubleSpinBox()
        self.discount_input.setRange(0, 1_000_000)
        self.discount_input.setPrefix("Discount Rs. ")
        self.discount_input.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.discount_input.valueChanged.connect(self.recalculate)

        self.paid_input = QDoubleSpinBox()
        self.paid_input.setRange(0, 1_000_000)
        self.paid_input.setPrefix("Paid Rs. ")
        self.paid_input.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.paid_input.valueChanged.connect(self._paid_changed)

        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["Cash", "UPI", "Card", "Bank", "Credit"])
        self.mode_combo.currentTextChanged.connect(self._mode_changed)

        self.balance_label = QLabel("Balance due  Rs. 0.00")
        self.balance_label.setObjectName("HintLabel")

        save_btn = QPushButton("💾  Save Purchase")
        save_btn.setObjectName("PrimaryButton")
        save_btn.clicked.connect(self.save_purchase)
        remove_btn = QPushButton("🗑  Remove Selected")
        remove_btn.setObjectName("SecondaryButton")
        remove_btn.clicked.connect(self.remove_selected)
        clear_btn = QPushButton("✕  Clear")
        clear_btn.setObjectName("DeleteButton")
        clear_btn.clicked.connect(self.clear)

        controls.addWidget(self.discount_input)
        controls.addWidget(self.paid_input)
        controls.addWidget(QLabel("Mode"))
        controls.addWidget(self.mode_combo)
        controls.addWidget(self.balance_label)
        controls.addStretch()
        controls.addWidget(save_btn)
        controls.addWidget(remove_btn)
        controls.addWidget(clear_btn)
        layout.addLayout(controls)
        return card_widget

    def build_history_card(self):
        card_widget = card()
        layout = QVBoxLayout(card_widget)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        title = QLabel("Recent Purchases")
        title.setObjectName("CardTitle")
        layout.addWidget(title)
        self.history_table = table(
            ["Purchase No", "Supplier", "Reference", "Total", "Paid", "Due", "Date", "Actions"],
            stretch_column=1,
            row_height=44,
            minimum_height=150,
        )
        layout.addWidget(self.history_table)
        return card_widget

    # ------------------------------------------------------------------ #
    # Data loading
    # ------------------------------------------------------------------ #
    def reload_data(self):
        self.load_suppliers()
        self.load_products()
        self.load_history()

    def load_suppliers(self):
        current = self.supplier_combo.currentText().strip()
        try:
            self._suppliers = get_parties("supplier")
        except Exception:
            self._suppliers = []
        self.supplier_combo.blockSignals(True)
        self.supplier_combo.clear()
        for party in self._suppliers:
            self.supplier_combo.addItem(party.name, party.id)
        self.supplier_combo.setCurrentText(current)
        self.supplier_combo.blockSignals(False)

    def load_products(self):
        self._products = get_all_products()
        self.product_combo.blockSignals(True)
        self.product_combo.clear()
        for product in self._products:
            self.product_combo.addItem(product.name, product.id)
        self.product_combo.blockSignals(False)
        self.on_product_changed()

    def load_history(self):
        try:
            purchases = get_all_purchases(limit=50)
        except Exception:
            purchases = []
        self.history_table.setRowCount(len(purchases))
        for row, purchase in enumerate(purchases):
            cell(self.history_table, row, 0, purchase.purchase_number, center())
            cell(self.history_table, row, 1, purchase.supplier_name)
            cell(self.history_table, row, 2, purchase.reference or "-")
            cell(self.history_table, row, 3, money(purchase.total), right())
            cell(self.history_table, row, 4, money(purchase.paid), right())
            due_item = cell(self.history_table, row, 5, money(purchase.due), right())
            if purchase.due > 0.004:
                due_item.setForeground(QColor("#DC2626"))
            created = (
                purchase.created_at.strftime("%d-%b-%Y")
                if purchase.created_at
                else "-"
            )
            cell(self.history_table, row, 6, created, center())

            action = QWidget()
            action_layout = QHBoxLayout(action)
            action_layout.setContentsMargins(6, 4, 6, 4)
            delete_btn = QPushButton("🗑  Delete")
            delete_btn.setObjectName("DeleteButton")
            delete_btn.clicked.connect(
                lambda checked, p=purchase: self.confirm_delete(p)
            )
            action_layout.addWidget(delete_btn)
            self.history_table.setCellWidget(row, 7, action)

    # ------------------------------------------------------------------ #
    # Cart
    # ------------------------------------------------------------------ #
    def selected_product(self):
        product_id = self.product_combo.currentData()
        for product in self._products:
            if product.id == product_id:
                return product
        return None

    def on_product_changed(self):
        product = self.selected_product()
        if not product:
            self.stock_hint.setText("")
            return
        self.cost_input.setValue(float(product.purchase_price or 0.0))
        self.gst_input.setValue(float(product.gst_percent or 0.0))
        self.stock_hint.setText(
            f"In stock: {product.stock_quantity or 0} {product.unit or 'pcs'}"
        )

    def add_item(self):
        product = self.selected_product()
        if not product:
            QMessageBox.warning(self, "No Product", "Add products in Inventory first.")
            return
        quantity = self.qty_input.value()
        cost = self.cost_input.value()
        gst = self.gst_input.value()
        if quantity <= 0:
            QMessageBox.warning(self, "Invalid Qty", "Enter a valid quantity.")
            return

        for item in self.cart:
            if item["product_id"] == product.id and item["cost"] == cost:
                item["quantity"] += quantity
                item["gst_percent"] = gst
                break
        else:
            self.cart.append({
                "product_id": product.id,
                "product_name": product.name,
                "quantity": quantity,
                "cost": cost,
                "gst_percent": gst,
            })
        self.qty_input.setValue(1)
        self.refresh_cart()

    def remove_selected(self):
        row = self.cart_table.currentRow()
        if 0 <= row < len(self.cart):
            del self.cart[row]
            self.refresh_cart()

    def clear(self):
        self.cart = []
        self.reference_input.clear()
        self.discount_input.setValue(0)
        self._auto_paid = True
        self.mode_combo.setCurrentText("Cash")
        self.refresh_cart()

    def refresh_cart(self):
        self.cart_table.setRowCount(len(self.cart))
        for row, item in enumerate(self.cart):
            amount = item["quantity"] * item["cost"]
            cell(self.cart_table, row, 0, item["product_name"])
            cell(self.cart_table, row, 1, item["quantity"], center())
            cell(self.cart_table, row, 2, money(item["cost"]), right())
            cell(self.cart_table, row, 3, f"{item['gst_percent']:g}", center())
            cell(self.cart_table, row, 4, money(amount), right())
            remove_btn = QPushButton("🗑  Remove")
            remove_btn.setObjectName("DeleteButton")
            remove_btn.clicked.connect(
                lambda checked, index=row: self._remove_row(index)
            )
            wrapper = QWidget()
            wrapper_layout = QHBoxLayout(wrapper)
            wrapper_layout.setContentsMargins(6, 4, 6, 4)
            wrapper_layout.addWidget(remove_btn)
            self.cart_table.setCellWidget(row, 5, wrapper)
        self.recalculate()

    def _remove_row(self, index):
        if 0 <= index < len(self.cart):
            del self.cart[index]
            self.refresh_cart()

    def totals(self):
        subtotal = sum(item["quantity"] * item["cost"] for item in self.cart)
        tax = sum(
            item["quantity"] * item["cost"] * item["gst_percent"] / 100.0
            for item in self.cart
        )
        discount = self.discount_input.value()
        total = max(0.0, subtotal + tax - discount)
        return subtotal, tax, discount, total

    def recalculate(self):
        subtotal, tax, _discount, total = self.totals()
        self.subtotal_value.setText(money(subtotal))
        self.tax_value.setText(money(tax))
        self.total_value.setText(money(total))
        if self._auto_paid:
            self._updating_paid = True
            self.paid_input.setValue(0 if self.mode_combo.currentText() == "Credit" else total)
            self._updating_paid = False
        self._update_balance(total)

    def _update_balance(self, total=None):
        if total is None:
            total = self.totals()[3]
        due = max(0.0, total - self.paid_input.value())
        self.balance_label.setText(f"Balance due  {money(due)}")

    def _paid_changed(self):
        if self._updating_paid:
            return
        self._auto_paid = False
        self._update_balance()

    def _mode_changed(self, mode):
        if mode == "Credit":
            self._auto_paid = True
            self._updating_paid = True
            self.paid_input.setValue(0)
            self._updating_paid = False
            self._update_balance()
        elif self._auto_paid:
            self.recalculate()

    # ------------------------------------------------------------------ #
    # Save / delete
    # ------------------------------------------------------------------ #
    def save_purchase(self):
        if not self.cart:
            QMessageBox.warning(self, "Empty Purchase", "Add at least one item.")
            return
        supplier_name = self.supplier_combo.currentText().strip()
        if not supplier_name:
            QMessageBox.warning(self, "Supplier Required", "Select or type a supplier.")
            return
        _subtotal, _tax, _discount, total = self.totals()
        paid = self.paid_input.value()
        if paid > total + 0.004:
            QMessageBox.warning(
                self, "Invalid Paid Amount",
                "Paid amount cannot be more than the purchase total.",
            )
            return
        try:
            supplier_id = resolve_party("supplier", supplier_name)
            purchase = create_purchase(
                supplier_id,
                self.reference_input.text(),
                self.cart,
                discount=self.discount_input.value(),
                paid=paid,
                payment_mode=self.mode_combo.currentText(),
            )
        except Exception as error:
            QMessageBox.critical(self, "Error", str(error))
            return

        self.clear()
        self.reload_data()
        QMessageBox.information(
            self, "Purchase Saved",
            f"Purchase {purchase.purchase_number} saved and stock updated.",
        )

    def confirm_delete(self, purchase):
        reply = QMessageBox.question(
            self, "Delete Purchase",
            f"Delete purchase {purchase.purchase_number}? Stock will be reduced.",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        try:
            delete_purchase(purchase.id)
        except Exception as error:
            QMessageBox.critical(self, "Error", str(error))
            return
        self.reload_data()
