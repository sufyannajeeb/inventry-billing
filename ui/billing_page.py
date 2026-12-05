from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit, QComboBox,
    QPushButton, QTableWidget, QTableWidgetItem, QMessageBox, QSpinBox,
    QDoubleSpinBox, QLabel, QHeaderView, QFrame, QGraphicsDropShadowEffect,
)

from services.product_service import get_all_products
from services.party_service import get_parties, resolve_party
from services.bill_service import (
    BillDTO, BillItemDTO, create_bill, delete_bill,
)
from ui import bill_document
from ui.refund_dialog import RefundDialog


class BillingPage(QWidget):
    def __init__(self):
        super().__init__()
        self.cart = []              # list of {product_id, product_name, quantity, price, gst_percent}
        self.current_bill = None    # BillDTO that the action buttons operate on
        self.bills = []             # currently displayed recent bills
        self._products = []
        self._customers = []
        self._auto_paid = True
        self._updating_paid = False
        self.init_ui()
        self.reload_data()

    # ------------------------------------------------------------------ #
    # UI construction
    # ------------------------------------------------------------------ #
    def init_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.setSpacing(18)

        header = QLabel("Billing")
        header.setObjectName("PageTitle")
        subheader = QLabel("Create a bill, then send it on WhatsApp, download or print it")
        subheader.setObjectName("PageSubtitle")
        header_box = QVBoxLayout()
        header_box.setSpacing(2)
        header_box.addWidget(header)
        header_box.addWidget(subheader)
        outer.addLayout(header_box)

        outer.addWidget(self._build_customer_card())
        outer.addWidget(self._build_items_card())
        outer.addWidget(self._build_actions_card())

        self._setup_shortcuts()

    def make_shadow(self):
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(24)
        shadow.setXOffset(0)
        shadow.setYOffset(4)
        shadow.setColor(QColor(0, 0, 0, 30))
        return shadow

    def _card(self):
        card = QFrame()
        card.setObjectName("Card")
        card.setGraphicsEffect(self.make_shadow())
        return card

    def _build_customer_card(self):
        card = self._card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel("Customer Details")
        title.setObjectName("CardTitle")
        layout.addWidget(title)

        form = QFormLayout()
        form.setSpacing(12)
        form.setLabelAlignment(Qt.AlignRight)

        self.customer_combo = QComboBox()
        self.customer_combo.setEditable(True)
        self.customer_combo.setMinimumWidth(300)
        self.customer_combo.lineEdit().setPlaceholderText("Walk-in Customer")
        self.customer_combo.activated.connect(self.on_customer_selected)
        self.customer_phone_input = QLineEdit()
        self.customer_phone_input.setPlaceholderText("e.g. 9876543210 (used for WhatsApp)")

        form.addRow("Customer", self.customer_combo)
        form.addRow("Phone Number", self.customer_phone_input)
        layout.addLayout(form)
        return card

    def _build_items_card(self):
        card = self._card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel("Bill Items")
        title.setObjectName("CardTitle")
        layout.addWidget(title)

        add_row = QHBoxLayout()
        add_row.setSpacing(10)

        self.product_combo = QComboBox()
        self.product_combo.setMinimumWidth(240)
        self.product_combo.currentIndexChanged.connect(self.on_product_changed)

        self.qty_minus_btn = QPushButton("-")
        self.qty_minus_btn.setFixedSize(30, 30)
        self.qty_minus_btn.setStyleSheet(
            "border-radius: 15px; font-weight: 700; padding: 0;"
        )
        self.qty_minus_btn.clicked.connect(
            lambda: self.qty_input.setValue(max(1, self.qty_input.value() - 1))
        )

        self.qty_input = QSpinBox()
        self.qty_input.setRange(1, 1_000_000)
        self.qty_input.setButtonSymbols(QSpinBox.NoButtons)
        self.qty_input.setPrefix("Qty  ")

        self.qty_plus_btn = QPushButton("+")
        self.qty_plus_btn.setFixedSize(30, 30)
        self.qty_plus_btn.setStyleSheet(
            "border-radius: 15px; font-weight: 700; padding: 0;"
        )
        self.qty_plus_btn.clicked.connect(
            lambda: self.qty_input.setValue(self.qty_input.value() + 1)
        )

        self.price_input = QDoubleSpinBox()
        self.price_input.setRange(0, 1_000_000)
        self.price_input.setPrefix("Rs. ")
        self.price_input.setButtonSymbols(QDoubleSpinBox.NoButtons)

        self.gst_input = QDoubleSpinBox()
        self.gst_input.setRange(0, 100)
        self.gst_input.setDecimals(2)
        self.gst_input.setSuffix(" %")
        self.gst_input.setButtonSymbols(QDoubleSpinBox.NoButtons)

        add_btn = QPushButton("＋  Add Item")
        add_btn.setObjectName("PrimaryButton")
        add_btn.clicked.connect(self.add_item)

        add_row.addWidget(self.product_combo, 3)
        add_row.addWidget(self.qty_minus_btn)
        add_row.addWidget(self.qty_input, 1)
        add_row.addWidget(self.qty_plus_btn)
        add_row.addWidget(self.price_input, 1)
        add_row.addWidget(self.gst_input, 1)
        add_row.addWidget(add_btn)
        layout.addLayout(add_row)

        self.stock_hint = QLabel("")
        self.stock_hint.setObjectName("HintLabel")
        layout.addWidget(self.stock_hint)

        self.cart_table = QTableWidget()
        self.cart_table.setColumnCount(6)
        self.cart_table.setHorizontalHeaderLabels(
            ["Item", "Qty", "Price", "GST %", "Line Total", "Actions"]
        )
        self.cart_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.cart_table.verticalHeader().setVisible(False)
        self.cart_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.cart_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.cart_table.setAlternatingRowColors(True)
        self.cart_table.setShowGrid(False)
        self.cart_table.verticalHeader().setDefaultSectionSize(42)
        self.cart_table.setMinimumHeight(150)
        self.cart_table.keyPressEvent = self._cart_key_press
        layout.addWidget(self.cart_table)

        summary_row = QHBoxLayout()
        summary_row.setSpacing(18)
        self.subtotal_value = QLabel("Rs. 0.00")
        self.tax_value = QLabel("Rs. 0.00")
        self.total_value = QLabel("Rs. 0.00")
        self.total_value.setObjectName("TotalValue")
        summary_row.addWidget(QLabel("Subtotal"))
        summary_row.addWidget(self.subtotal_value)
        summary_row.addWidget(QLabel("GST"))
        summary_row.addWidget(self.tax_value)
        summary_row.addStretch()
        summary_row.addWidget(QLabel("Total"))
        summary_row.addWidget(self.total_value)
        layout.addLayout(summary_row)

        payment_row = QHBoxLayout()
        payment_row.setSpacing(10)
        self.discount_input = QDoubleSpinBox()
        self.discount_input.setRange(0, 1_000_000)
        self.discount_input.setPrefix("Discount Rs. ")
        self.discount_input.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.discount_input.valueChanged.connect(self.refresh_cart)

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

        payment_row.addWidget(self.discount_input)
        payment_row.addWidget(self.paid_input)
        payment_row.addWidget(QLabel("Mode"))
        payment_row.addWidget(self.mode_combo)
        payment_row.addWidget(self.balance_label)
        payment_row.addStretch()
        layout.addLayout(payment_row)

        return card

    def _build_actions_card(self):
        card = self._card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)

        self.save_btn = QPushButton("💾  Save Bill")
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.clicked.connect(self.save_bill)

        self.new_btn = QPushButton("✨  New Bill")
        self.new_btn.setObjectName("SecondaryButton")
        self.new_btn.clicked.connect(self.new_bill)

        self.whatsapp_btn = QPushButton("💬  Send PDF on WhatsApp")
        self.whatsapp_btn.setObjectName("WhatsAppButton")
        self.whatsapp_btn.clicked.connect(self.send_whatsapp)

        self.open_whatsapp_btn = QPushButton("🟢  Open WhatsApp")
        self.open_whatsapp_btn.setObjectName("SecondaryButton")
        self.open_whatsapp_btn.clicked.connect(self.open_whatsapp)

        self.download_btn = QPushButton("⬇️  Download PDF")
        self.download_btn.setObjectName("SecondaryButton")
        self.download_btn.clicked.connect(self.download_pdf)

        self.print_btn = QPushButton("🖨️  Print")
        self.print_btn.setObjectName("SecondaryButton")
        self.print_btn.clicked.connect(self.print_bill)

        self.preview_btn = QPushButton("👁️  Preview PDF")
        self.preview_btn.setObjectName("SecondaryButton")
        self.preview_btn.clicked.connect(self.preview_pdf)

        self.return_btn = QPushButton("↩️  Return / Refund")
        self.return_btn.setObjectName("SecondaryButton")
        self.return_btn.clicked.connect(self.return_current_bill)

        # Two tidy rows so the buttons never get squeezed together.
        row_one = QHBoxLayout()
        row_one.setSpacing(10)
        row_one.addWidget(self.save_btn)
        row_one.addWidget(self.new_btn)
        row_one.addWidget(self.preview_btn)
        row_one.addStretch()

        row_two = QHBoxLayout()
        row_two.setSpacing(10)
        row_two.addWidget(self.whatsapp_btn)
        row_two.addWidget(self.download_btn)
        row_two.addWidget(self.print_btn)
        row_two.addWidget(self.open_whatsapp_btn)
        row_two.addWidget(self.return_btn)
        row_two.addStretch()

        layout.addLayout(row_one)
        layout.addLayout(row_two)

        hint = QLabel(
            "<span style='color:#94A3B8;'>Shortcuts:&nbsp; </span>"
            "<span style='color:#CBD5E1;'>F2</span> <span style='color:#9CA3AF;'>Product</span>"
            "<span style='color:#CBD5E1;'>  ·  </span>"
            "<span style='color:#CBD5E1;'>F3</span> <span style='color:#9CA3AF;'>Qty</span>"
            "<span style='color:#CBD5E1;'>  ·  </span>"
            "<span style='color:#CBD5E1;'>F4</span> <span style='color:#9CA3AF;'>Price</span>"
            "<span style='color:#CBD5E1;'>  ·  </span>"
            "<span style='color:#CBD5E1;'>F5</span> <span style='color:#9CA3AF;'>Save</span>"
            "<span style='color:#CBD5E1;'>  ·  </span>"
            "<span style='color:#CBD5E1;'>F6</span> <span style='color:#9CA3AF;'>New</span>"
            "<span style='color:#CBD5E1;'>  ·  </span>"
            "<span style='color:#CBD5E1;'>F7</span> <span style='color:#9CA3AF;'>Preview</span>"
            "<span style='color:#CBD5E1;'>  ·  </span>"
            "<span style='color:#CBD5E1;'>F8</span> <span style='color:#9CA3AF;'>Print</span>"
            "<span style='color:#CBD5E1;'>  ·  </span>"
            "<span style='color:#CBD5E1;'>F9</span> <span style='color:#9CA3AF;'>WhatsApp</span>"
            "<span style='color:#CBD5E1;'>  ·  </span>"
            "<span style='color:#CBD5E1;'>Del</span> <span style='color:#9CA3AF;'>Remove item</span>"
        )
        hint.setObjectName("HintLabel")
        hint.setTextFormat(Qt.RichText)
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return card

    # ------------------------------------------------------------------ #
    # Data loading
    # ------------------------------------------------------------------ #
    def reload_data(self):
        self.load_customers()
        self.load_products()

    def _setup_shortcuts(self):
        shortcuts = (
            ("F2", lambda: self.product_combo.setFocus()),
            ("F3", lambda: self.qty_input.setFocus()),
            ("F4", lambda: self.price_input.setFocus()),
            ("F5", self.save_bill),
            ("F6", self.new_bill),
            ("F7", self.preview_pdf),
            ("F8", self.print_bill),
            ("F9", self.send_whatsapp),
            ("Ctrl+S", self.save_bill),
            ("Ctrl+N", self.new_bill),
            ("Ctrl+P", self.print_bill),
        )
        self._shortcuts = []
        for key, callback in shortcuts:
            def guarded(cb=callback):
                if not self.isVisible():
                    return
                cb()
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ApplicationShortcut)
            shortcut.activated.connect(guarded)
            self._shortcuts.append(shortcut)

    def load_customers(self):
        current = self.customer_combo.currentText().strip()
        try:
            self._customers = get_parties("customer")
        except Exception:
            self._customers = []
        self.customer_combo.blockSignals(True)
        self.customer_combo.clear()
        self.customer_combo.addItem("Walk-in Customer", None)
        for party in self._customers:
            self.customer_combo.addItem(party.name, party.id)
        if current:
            self.customer_combo.setCurrentText(current)
        else:
            self.customer_combo.setCurrentIndex(0)
        self.customer_combo.blockSignals(False)

    def on_customer_selected(self, _index):
        party_id = self.customer_combo.currentData()
        party = next(
            (item for item in self._customers if item.id == party_id), None
        )
        self.customer_phone_input.setText(party.phone if party else "")

    def load_products(self):
        self._products = get_all_products()
        self.product_combo.blockSignals(True)
        self.product_combo.clear()
        for product in self._products:
            self.product_combo.addItem(product.name, product.id)
        self.product_combo.blockSignals(False)
        self.on_product_changed()

    # ------------------------------------------------------------------ #
    # Cart handling
    # ------------------------------------------------------------------ #
    def on_product_changed(self):
        product = self.selected_product()
        if not product:
            self.stock_hint.setText("")
            return
        self.price_input.setValue(product.price or 0.0)
        self.gst_input.setValue(float(product.gst_percent or 0.0))
        self.qty_input.setValue(1)
        self.stock_hint.setText(
            f"In stock: {product.stock_quantity} {product.unit or 'pcs'}"
        )

    def selected_product(self):
        product_id = self.product_combo.currentData()
        for product in self._products:
            if product.id == product_id:
                return product
        return None

    def add_item(self):
        product = self.selected_product()
        if not product:
            QMessageBox.warning(self, "No Product", "Add products in Inventory first.")
            return

        quantity = self.qty_input.value()
        price = self.price_input.value()
        gst_percent = self.gst_input.value()

        if quantity > (product.stock_quantity or 0):
            QMessageBox.warning(
                self, "Not Enough Stock",
                f"Only {product.stock_quantity} {product.unit or 'pcs'} of "
                f"'{product.name}' available.",
            )
            return

        for item in self.cart:
            if item["product_id"] == product.id and item["price"] == price:
                item["quantity"] += quantity
                item["gst_percent"] = gst_percent
                break
        else:
            self.cart.append({
                "product_id": product.id,
                "product_name": product.name,
                "quantity": quantity,
                "price": price,
                "gst_percent": gst_percent,
            })

        self.current_bill = None
        self.refresh_cart()

    def refresh_cart(self):
        self.cart_table.setRowCount(len(self.cart))
        subtotal = 0.0
        tax = 0.0
        for row, item in enumerate(self.cart):
            line_total = item["quantity"] * item["price"]
            subtotal += line_total
            tax += line_total * (item.get("gst_percent") or 0.0) / 100.0

            self.cart_table.setItem(row, 0, QTableWidgetItem(item["product_name"]))
            qty_item = QTableWidgetItem(str(item["quantity"]))
            qty_item.setTextAlignment(Qt.AlignCenter)
            self.cart_table.setItem(row, 1, qty_item)
            price_item = QTableWidgetItem(f"Rs. {item['price']:,.2f}")
            price_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.cart_table.setItem(row, 2, price_item)
            gst_item = QTableWidgetItem(f"{item.get('gst_percent', 0):g}")
            gst_item.setTextAlignment(Qt.AlignCenter)
            self.cart_table.setItem(row, 3, gst_item)
            total_item = QTableWidgetItem(f"Rs. {line_total:,.2f}")
            total_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.cart_table.setItem(row, 4, total_item)

            remove_btn = QPushButton("🗑  Remove")
            remove_btn.setObjectName("DeleteButton")
            remove_btn.clicked.connect(
                lambda checked, index=row: self.remove_item(index)
            )
            wrapper = QWidget()
            wrapper_layout = QHBoxLayout(wrapper)
            wrapper_layout.setContentsMargins(8, 4, 8, 4)
            wrapper_layout.addWidget(remove_btn)
            self.cart_table.setCellWidget(row, 5, wrapper)

        discount = self.discount_input.value()
        total = max(0.0, subtotal + tax - discount)
        self.subtotal_value.setText(f"Rs. {subtotal:,.2f}")
        self.tax_value.setText(f"Rs. {tax:,.2f}")
        self.total_value.setText(f"Rs. {total:,.2f}")
        if self._auto_paid:
            self._updating_paid = True
            self.paid_input.setValue(0 if self.mode_combo.currentText() == "Credit" else total)
            self._updating_paid = False
        self._update_balance(total)

    def _update_balance(self, total=None):
        if total is None:
            subtotal = sum(i["quantity"] * i["price"] for i in self.cart)
            tax = sum(
                i["quantity"] * i["price"] * (i.get("gst_percent") or 0.0) / 100.0
                for i in self.cart
            )
            total = max(0.0, subtotal + tax - self.discount_input.value())
        due = max(0.0, total - self.paid_input.value())
        self.balance_label.setText(f"Balance due  Rs. {due:,.2f}")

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
            self.refresh_cart()

    def remove_item(self, index):
        if 0 <= index < len(self.cart):
            del self.cart[index]
            self.current_bill = None
            self.refresh_cart()

    def _cart_key_press(self, event):
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            row = self.cart_table.currentRow()
            if 0 <= row < len(self.cart):
                self.remove_item(row)
                return
        QTableWidget.keyPressEvent(self.cart_table, event)

    # ------------------------------------------------------------------ #
    # Actions
    # ------------------------------------------------------------------ #
    def save_bill(self):
        if not self.cart:
            QMessageBox.warning(self, "Empty Bill", "Add at least one item.")
            return
        customer_name = self.customer_combo.currentText().strip()
        customer_phone = self.customer_phone_input.text().strip()
        subtotal = sum(i["quantity"] * i["price"] for i in self.cart)
        tax = sum(
            i["quantity"] * i["price"] * (i.get("gst_percent") or 0.0) / 100.0
            for i in self.cart
        )
        discount = self.discount_input.value()
        total = max(0.0, subtotal + tax - discount)
        paid = self.paid_input.value()
        mode = self.mode_combo.currentText()
        if paid > total + 0.004:
            QMessageBox.warning(
                self, "Invalid Paid Amount",
                "Paid amount cannot be more than the bill total.",
            )
            return
        try:
            party_id = None
            if customer_name and customer_name.casefold() != "walk-in":
                party_id = resolve_party(
                    "customer", customer_name, customer_phone
                )
            bill = create_bill(
                customer_name,
                customer_phone,
                self.cart,
                party_id=party_id,
                discount=discount,
                tax=tax,
                paid=paid,
                payment_mode=mode,
            )
        except Exception as error:
            QMessageBox.critical(self, "Error", str(error))
            return

        self.current_bill = bill
        self.cart = []
        self.discount_input.setValue(0)
        self._auto_paid = True
        self.refresh_cart()
        self.load_customers()
        self.load_products()
        QMessageBox.information(
            self, "Bill Saved", f"Bill {bill.bill_number} saved successfully."
        )

    def _bill_for_action(self):
        """The saved/opened bill, or a temporary one built from the cart."""
        if self.current_bill:
            return self.current_bill
        if not self.cart:
            return None
        subtotal = sum(i["quantity"] * i["price"] for i in self.cart)
        tax = sum(
            i["quantity"] * i["price"] * (i.get("gst_percent") or 0.0) / 100.0
            for i in self.cart
        )
        discount = self.discount_input.value()
        total = max(0.0, subtotal + tax - discount)
        return BillDTO(
            id=None,
            bill_number="DRAFT",
            customer_name=(
                self.customer_combo.currentText().strip() or "Walk-in Customer"
            ),
            customer_phone=self.customer_phone_input.text().strip(),
            created_at=None,
            subtotal=subtotal,
            total=total,
            tax=tax,
            discount=discount,
            paid=self.paid_input.value(),
            payment_mode=self.mode_combo.currentText(),
            items=[
                BillItemDTO(
                    product_id=i["product_id"],
                    product_name=i["product_name"],
                    quantity=i["quantity"],
                    price=i["price"],
                    line_total=i["quantity"] * i["price"],
                )
                for i in self.cart
            ],
        )

    def send_whatsapp(self):
        bill = self._bill_for_action()
        if not bill:
            QMessageBox.warning(self, "Nothing to Send", "Add items to the bill first.")
            return
        bill_document.send_bill_pdf_to_whatsapp(bill, self)

    def open_whatsapp(self):
        bill_document.open_whatsapp(self)

    def download_pdf(self):
        bill = self._bill_for_action()
        if not bill:
            QMessageBox.warning(self, "Nothing to Save", "Add items to the bill first.")
            return
        bill_document.save_bill_pdf(bill, self)

    def preview_pdf(self):
        bill = self._bill_for_action()
        if not bill:
            QMessageBox.warning(self, "Nothing to Preview", "Add items to the bill first.")
            return
        bill_document.preview_bill_pdf(bill, self)

    def print_bill(self):
        bill = self._bill_for_action()
        if not bill:
            QMessageBox.warning(self, "Nothing to Print", "Add items to the bill first.")
            return
        bill_document.print_bill(bill, self)

    def open_bill(self, bill):
        self.current_bill = bill
        QMessageBox.information(
            self, "Bill Selected",
            f"Bill {bill.bill_number} selected.\n\n"
            "Use Send to WhatsApp, Download PDF or Print to share it.",
        )

    def return_current_bill(self):
        bill = self.current_bill
        if not bill or not bill.id:
            QMessageBox.information(
                self, "Select a Bill",
                "Open or save a bill first, then use Return / Refund.\n"
                "You can also open a return from Sales History by double-clicking a bill.",
            )
            return
        self.open_refund(bill)

    def open_refund(self, bill):
        if not bill.id:
            QMessageBox.warning(
                self, "Save Bill First",
                "Save the bill before recording a refund or return.",
            )
            return
        dialog = RefundDialog(bill, self)
        if not dialog.exec():
            return
        refund = dialog.created_refund
        self.load_products()
        if refund:
            QMessageBox.information(
                self, "Refund Saved",
                f"{refund.refund_type} {refund.refund_number} of "
                f"Rs. {refund.amount:,.2f} saved. Stock has been updated.",
            )

    def confirm_delete(self, bill):
        reply = QMessageBox.question(
            self, "Confirm Delete",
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
        if self.current_bill and self.current_bill.id == bill.id:
            self.current_bill = None
        self.load_products()

    def new_bill(self):
        self.cart = []
        self.current_bill = None
        self.customer_combo.setCurrentIndex(0)
        self.customer_phone_input.clear()
        self.discount_input.setValue(0)
        self._auto_paid = True
        self.mode_combo.setCurrentText("Cash")
        self.refresh_cart()
