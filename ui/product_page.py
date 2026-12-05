from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QMessageBox, QInputDialog,
    QDoubleSpinBox, QSpinBox, QLabel, QHeaderView, QFrame, QComboBox,
    QGraphicsDropShadowEffect,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from services.product_service import (
    get_all_products, get_all_categories, add_category,
    add_product, update_product, delete_product,
)
from services.report_service import get_product_sales

UNITS = ["pcs", "kg", "g", "ltr", "ml", "box", "packet", "dozen", "bottle", "bag"]


class ProductPage(QWidget):
    def __init__(self):
        super().__init__()
        self.editing_product_id = None
        self.init_ui()
        # Data loads on first view so app startup stays fast.

    def reload_data(self):
        self.load_categories()
        self.load_products()

    def init_ui(self):
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(24, 24, 24, 24)
        outer_layout.setSpacing(18)

        # ---- Header ----
        header = QLabel("Inventory")
        header.setObjectName("PageTitle")
        subheader = QLabel("Add, edit and manage your product catalog")
        subheader.setObjectName("PageSubtitle")

        header_box = QVBoxLayout()
        header_box.setSpacing(2)
        header_box.addWidget(header)
        header_box.addWidget(subheader)
        outer_layout.addLayout(header_box)

        # ---- Quick summary ----
        outer_layout.addLayout(self.build_summary_cards())

        # ---- Selling insights ----
        outer_layout.addLayout(self.build_rankings())

        # ---- Form Card ----
        form_card = QFrame()
        form_card.setObjectName("Card")
        form_card.setGraphicsEffect(self.make_shadow())

        form_card_layout = QVBoxLayout(form_card)
        form_card_layout.setContentsMargins(20, 20, 20, 20)
        form_card_layout.setSpacing(14)

        form_title = QLabel("Product Details")
        form_title.setObjectName("CardTitle")
        form_card_layout.addWidget(form_title)

        form_layout = QFormLayout()
        form_layout.setSpacing(12)
        form_layout.setLabelAlignment(Qt.AlignRight)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("e.g. Basmati Rice 5kg")

        self.barcode_input = QLineEdit()
        self.barcode_input.setPlaceholderText("Optional")

        self.hsn_input = QLineEdit()
        self.hsn_input.setPlaceholderText("Optional")

        self.price_input = QDoubleSpinBox()
        self.price_input.setMaximum(1_000_000)
        self.price_input.setPrefix("Rs. ")
        self.price_input.setButtonSymbols(QDoubleSpinBox.NoButtons)

        self.purchase_input = QDoubleSpinBox()
        self.purchase_input.setMaximum(1_000_000)
        self.purchase_input.setPrefix("Rs. ")
        self.purchase_input.setButtonSymbols(QDoubleSpinBox.NoButtons)

        self.gst_input = QDoubleSpinBox()
        self.gst_input.setMaximum(100)
        self.gst_input.setSuffix(" %")
        self.gst_input.setButtonSymbols(QDoubleSpinBox.NoButtons)

        self.stock_input = QSpinBox()
        self.stock_input.setMaximum(1_000_000)
        self.stock_input.setButtonSymbols(QSpinBox.NoButtons)

        self.reorder_input = QSpinBox()
        self.reorder_input.setMaximum(1_000_000)
        self.reorder_input.setValue(5)
        self.reorder_input.setButtonSymbols(QSpinBox.NoButtons)

        self.unit_input = QComboBox()
        self.unit_input.setEditable(True)
        self.unit_input.addItems(UNITS)

        # Category row: combo + "Add" button
        category_row = QWidget()
        category_layout = QHBoxLayout(category_row)
        category_layout.setContentsMargins(0, 0, 0, 0)
        category_layout.setSpacing(8)
        self.category_input = QComboBox()
        add_category_btn = QPushButton("＋  Add")
        add_category_btn.setObjectName("EditButton")
        add_category_btn.clicked.connect(self.create_category)
        category_layout.addWidget(self.category_input, 1)
        category_layout.addWidget(add_category_btn)

        form_layout.addRow("Product Name", self.name_input)
        form_layout.addRow("Barcode", self.barcode_input)
        form_layout.addRow("Category", category_row)
        form_layout.addRow("HSN Code", self.hsn_input)
        form_layout.addRow("Selling Price", self.price_input)
        form_layout.addRow("Purchase Price", self.purchase_input)
        form_layout.addRow("GST", self.gst_input)
        form_layout.addRow("Stock Quantity", self.stock_input)
        form_layout.addRow("Reorder Level", self.reorder_input)
        form_layout.addRow("Unit", self.unit_input)

        form_card_layout.addLayout(form_layout)

        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)
        btn_layout.addStretch()

        self.clear_btn = QPushButton("✕  Clear")
        self.clear_btn.setObjectName("SecondaryButton")
        self.clear_btn.clicked.connect(self.clear_form)

        self.save_btn = QPushButton("💾  Add Product")
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.clicked.connect(self.save_product)

        btn_layout.addWidget(self.clear_btn)
        btn_layout.addWidget(self.save_btn)
        form_card_layout.addLayout(btn_layout)

        outer_layout.addWidget(form_card)

        # ---- Table Card ----
        table_card = QFrame()
        table_card.setObjectName("Card")
        table_card.setGraphicsEffect(self.make_shadow())

        table_card_layout = QVBoxLayout(table_card)
        table_card_layout.setContentsMargins(20, 20, 20, 20)
        table_card_layout.setSpacing(12)

        table_title = QLabel("All Products")
        table_title.setObjectName("CardTitle")
        table_card_layout.addWidget(table_title)

        self.table = QTableWidget()
        self.table.setColumnCount(8)
        self.table.setHorizontalHeaderLabels(
            ["ID", "Name", "Barcode", "Category", "Price", "Stock", "Reorder", "Actions"]
        )
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setDefaultSectionSize(44)

        table_card_layout.addWidget(self.table)
        outer_layout.addWidget(table_card)

    def make_shadow(self):
        shadow = QGraphicsDropShadowEffect()
        shadow.setBlurRadius(24)
        shadow.setXOffset(0)
        shadow.setYOffset(4)
        shadow.setColor(QColor(0, 0, 0, 30))
        return shadow

    def build_summary_card(self, title, empty_value, empty_detail):
        card = QFrame()
        card.setObjectName("Card")
        card.setGraphicsEffect(self.make_shadow())
        card.setMinimumHeight(102)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(2)

        title_label = QLabel(title)
        title_label.setStyleSheet(
            "font-size: 13px; font-weight: 600; color: #111827;"
            " background: transparent;"
        )
        value_label = QLabel(empty_value)
        value_label.setStyleSheet(
            "font-size: 17px; font-weight: 700; color: #111827;"
            " background: transparent;"
        )
        detail_label = QLabel(empty_detail)
        detail_label.setStyleSheet(
            "font-size: 11px; color: #6B7280; background: transparent;"
        )

        layout.addWidget(title_label)
        layout.addWidget(value_label)
        layout.addWidget(detail_label)
        return card, value_label, detail_label

    def build_summary_cards(self):
        row = QHBoxLayout()
        row.setSpacing(12)

        top_card, self.most_sold_name, self.most_sold_details = (
            self.build_summary_card(
                "Top Sold Item", "No sales yet",
                "Sell a product to see your top item here.",
            )
        )
        least_card, self.least_sold_name, self.least_sold_details = (
            self.build_summary_card(
                "Least Sold Item", "No sales yet",
                "Products with at least one sale appear here.",
            )
        )
        low_card, self.low_stock_value, self.low_stock_details = (
            self.build_summary_card(
                "Low Stock", "0 item(s)", "All products have healthy stock.",
            )
        )
        returned_card, self.most_returned_name, self.most_returned_details = (
            self.build_summary_card(
                "Most Returned Item", "No returns yet",
                "Returned products will be highlighted here.",
            )
        )

        for card in (top_card, least_card, low_card, returned_card):
            row.addWidget(card, 1)
        return row

    def build_ranking_card(self, title, subtitle, accent):
        card = QFrame()
        card.setObjectName("Card")
        card.setGraphicsEffect(self.make_shadow())

        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(8)

        title_label = QLabel(title)
        title_label.setObjectName("CardTitle")
        hint = QLabel(subtitle)
        hint.setObjectName("HintLabel")
        hint.setStyleSheet(f"color: {accent}; font-size: 12px; background: transparent;")
        layout.addWidget(title_label)
        layout.addWidget(hint)

        table = QTableWidget()
        table.setColumnCount(4)
        table.setHorizontalHeaderLabels(["Product", "Sold", "Revenue", "Stock"])
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QTableWidget.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectRows)
        table.setAlternatingRowColors(True)
        table.setShowGrid(False)
        table.verticalHeader().setDefaultSectionSize(36)
        table.setMinimumHeight(180)
        layout.addWidget(table)
        return card, table

    def build_rankings(self):
        row = QHBoxLayout()
        row.setSpacing(18)

        best_card, self.best_table = self.build_ranking_card(
            "Best Selling Products", "Top products by quantity sold", "#16A34A"
        )
        least_card, self.least_table = self.build_ranking_card(
            "Least Selling Products", "Slow movers and unsold stock", "#DC2626"
        )

        row.addWidget(best_card, 1)
        row.addWidget(least_card, 1)
        return row

    def load_selling_insights(self, products=None):
        if products is None:
            try:
                products = get_all_products()
            except Exception:
                products = []

        try:
            summary = get_product_sales()
        except Exception:
            summary = []

        sold = [row for row in summary if row["net_qty"] > 0]
        best = sorted(
            sold,
            key=lambda row: (row["net_qty"], row["net_revenue"]),
            reverse=True,
        )[:5]
        least = sorted(
            summary, key=lambda row: (row["net_qty"], row["net_revenue"])
        )[:5]
        least_sold = (
            min(sold, key=lambda row: (row["net_qty"], row["net_revenue"]))
            if sold
            else None
        )

        returned = [row for row in summary if row["refunded_qty"] > 0]
        most_returned = (
            max(
                returned,
                key=lambda row: (row["refunded_qty"], row["refund_amount"]),
            )
            if returned
            else None
        )

        low_stock = sorted(
            [
                product for product in products
                if product.is_active
                and (product.stock_quantity or 0)
                <= (product.reorder_level or 5)
            ],
            key=lambda product: (product.stock_quantity or 0, product.name),
        )

        self.fill_ranking(self.best_table, best)
        self.fill_ranking(self.least_table, least)
        self.load_summary(best, least_sold, low_stock, most_returned)

    def load_summary(self, best, least_sold, low_stock, most_returned):
        value_style = (
            "font-size: 17px; font-weight: 700; background: transparent; color: {};"
        )

        # Top sold item
        if best:
            top = best[0]
            self.most_sold_name.setText(top["product_name"])
            self.most_sold_name.setStyleSheet(value_style.format("#16A34A"))
            self.most_sold_details.setText(
                f"{top['net_qty']:g} sold  |  "
                f"Rs. {top['net_revenue']:,.2f} revenue"
            )
        else:
            self.most_sold_name.setText("No sales yet")
            self.most_sold_name.setStyleSheet(value_style.format("#6B7280"))
            self.most_sold_details.setText("Sell a product to see your top item here.")

        # Least sold item (only products that have sold at least once)
        if least_sold:
            self.least_sold_name.setText(least_sold["product_name"])
            self.least_sold_name.setStyleSheet(value_style.format("#D97706"))
            self.least_sold_details.setText(
                f"{least_sold['net_qty']:g} sold  |  "
                f"Rs. {least_sold['net_revenue']:,.2f} revenue"
            )
        else:
            self.least_sold_name.setText("No sales yet")
            self.least_sold_name.setStyleSheet(value_style.format("#6B7280"))
            self.least_sold_details.setText(
                "Products with at least one sale appear here."
            )

        # Low stock
        self.low_stock_value.setText(f"{len(low_stock)} item(s)")
        self.low_stock_value.setStyleSheet(
            value_style.format("#DC2626" if low_stock else "#16A34A")
        )
        if low_stock:
            names = ", ".join(
                f"{item.name} ({item.stock_quantity})" for item in low_stock[:3]
            )
            if len(low_stock) > 3:
                names += f"  +{len(low_stock) - 3} more"
            self.low_stock_details.setText(names)
        else:
            self.low_stock_details.setText("All products have healthy stock.")

        # Most returned item
        if most_returned:
            self.most_returned_name.setText(most_returned["product_name"])
            self.most_returned_name.setStyleSheet(value_style.format("#DC2626"))
            self.most_returned_details.setText(
                f"{most_returned['refunded_qty']:g} returned  |  "
                f"Rs. {most_returned['refund_amount']:,.2f} refunded"
            )
        else:
            self.most_returned_name.setText("No returns yet")
            self.most_returned_name.setStyleSheet(value_style.format("#6B7280"))
            self.most_returned_details.setText(
                "Returned products will be highlighted here."
            )

    def fill_ranking(self, table, rows):
        table.setRowCount(len(rows))
        for row, item in enumerate(rows):
            table.setItem(row, 0, QTableWidgetItem(item["product_name"]))
            qty_item = QTableWidgetItem(f"{item['net_qty']:g}")
            qty_item.setTextAlignment(Qt.AlignCenter)
            table.setItem(row, 1, qty_item)

            revenue_item = QTableWidgetItem(f"Rs. {item['net_revenue']:,.2f}")
            revenue_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            table.setItem(row, 2, revenue_item)

            stock_item = QTableWidgetItem(str(item["stock"]))
            stock_item.setTextAlignment(Qt.AlignCenter)
            if (item["stock"] or 0) <= item.get("reorder_level", 5):
                stock_item.setForeground(QColor("#DC2626"))
            table.setItem(row, 3, stock_item)

    # ------------------------------------------------------------------ #
    # Data loading
    # ------------------------------------------------------------------ #
    def load_categories(self, select_id=None):
        self.category_input.clear()
        self.category_input.addItem("(No Category)", None)
        for category in get_all_categories():
            self.category_input.addItem(category.name, category.id)
        if select_id is not None:
            index = self.category_input.findData(select_id)
            if index >= 0:
                self.category_input.setCurrentIndex(index)

    def load_products(self):
        products = get_all_products()
        self.table.setRowCount(len(products))

        for row, p in enumerate(products):
            self.table.setItem(row, 0, QTableWidgetItem(str(p.id)))
            self.table.setItem(row, 1, QTableWidgetItem(p.name))
            self.table.setItem(row, 2, QTableWidgetItem(p.barcode or "-"))
            self.table.setItem(
                row, 3, QTableWidgetItem(p.category.name if p.category else "-")
            )
            self.table.setItem(row, 4, QTableWidgetItem(f"Rs. {p.price:,.2f}"))

            stock_item = QTableWidgetItem(str(p.stock_quantity))
            if (p.stock_quantity or 0) <= (p.reorder_level or 5):
                stock_item.setForeground(QColor("#DC2626"))
            self.table.setItem(row, 5, stock_item)

            reorder_item = QTableWidgetItem(str(p.reorder_level or 5))
            reorder_item.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(row, 6, reorder_item)

            for col in [0, 4, 5, 6]:
                self.table.item(row, col).setTextAlignment(Qt.AlignCenter)

            action_widget = QWidget()
            action_layout = QHBoxLayout(action_widget)
            action_layout.setContentsMargins(8, 4, 8, 4)
            action_layout.setSpacing(6)

            edit_btn = QPushButton("✏️  Edit")
            edit_btn.setObjectName("EditButton")
            edit_btn.clicked.connect(lambda checked, prod=p: self.load_for_edit(prod))

            delete_btn = QPushButton("🗑  Delete")
            delete_btn.setObjectName("DeleteButton")
            delete_btn.clicked.connect(lambda checked, prod=p: self.confirm_delete(prod))

            action_layout.addWidget(edit_btn)
            action_layout.addWidget(delete_btn)
            self.table.setCellWidget(row, 7, action_widget)

        self.load_selling_insights(products)

    # ------------------------------------------------------------------ #
    # CRUD
    # ------------------------------------------------------------------ #
    def create_category(self):
        name, ok = QInputDialog.getText(self, "New Category", "Category name:")
        if not ok or not name.strip():
            return
        try:
            category_id = add_category(name)
        except Exception as error:
            QMessageBox.critical(self, "Error", str(error))
            return
        self.load_categories(select_id=category_id)

    def save_product(self):
        name = self.name_input.text().strip()
        barcode = self.barcode_input.text().strip()
        hsn = self.hsn_input.text().strip()
        price = self.price_input.value()
        purchase = self.purchase_input.value()
        gst = self.gst_input.value()
        stock = self.stock_input.value()
        reorder = self.reorder_input.value()
        unit = self.unit_input.currentText().strip() or "pcs"
        category_id = self.category_input.currentData()

        if not name:
            QMessageBox.warning(self, "Missing Info", "Product name is required.")
            return

        try:
            if self.editing_product_id:
                update_product(
                    self.editing_product_id, name=name, price=price,
                    stock_quantity=stock, barcode=barcode, category_id=category_id,
                    purchase_price=purchase, gst_percent=gst, unit=unit,
                    hsn_code=hsn, reorder_level=reorder,
                )
                QMessageBox.information(self, "Updated", "Product updated successfully.")
            else:
                add_product(
                    name=name, price=price, stock_quantity=stock, barcode=barcode,
                    category_id=category_id, purchase_price=purchase,
                    gst_percent=gst, unit=unit, hsn_code=hsn,
                    reorder_level=reorder,
                )
                QMessageBox.information(self, "Added", "Product added successfully.")

            self.clear_form()
            self.load_products()

        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))

    def load_for_edit(self, product):
        self.editing_product_id = product.id
        self.name_input.setText(product.name)
        self.barcode_input.setText(product.barcode or "")
        self.hsn_input.setText(product.hsn_code or "")
        self.price_input.setValue(product.price or 0.0)
        self.purchase_input.setValue(product.purchase_price or 0.0)
        self.gst_input.setValue(product.gst_percent or 0.0)
        self.stock_input.setValue(product.stock_quantity or 0)
        self.reorder_input.setValue(product.reorder_level or 5)
        self.unit_input.setCurrentText(product.unit or "pcs")
        index = self.category_input.findData(product.category_id)
        self.category_input.setCurrentIndex(index if index >= 0 else 0)
        self.save_btn.setText("Update Product")

    def confirm_delete(self, product):
        reply = QMessageBox.question(
            self, "Confirm Delete",
            f"Delete '{product.name}'?",
            QMessageBox.Yes | QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            delete_product(product.id)
            self.load_products()

    def clear_form(self):
        self.editing_product_id = None
        self.name_input.clear()
        self.barcode_input.clear()
        self.hsn_input.clear()
        self.price_input.setValue(0)
        self.purchase_input.setValue(0)
        self.gst_input.setValue(0)
        self.stock_input.setValue(0)
        self.reorder_input.setValue(5)
        self.unit_input.setCurrentText("pcs")
        self.category_input.setCurrentIndex(0)
        self.save_btn.setText("Add Product")
