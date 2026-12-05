"""Customers and suppliers management."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QVBoxLayout, QWidget,
)

from services.party_service import (
    add_party, delete_party, get_parties, update_party,
)
from ui.common import card, center, cell, money, page_header, right, table


class PartyPage(QWidget):
    kind = "customer"
    title = "Customers"
    subtitle = "People you sell to, with outstanding balances"
    noun = "customer"

    def __init__(self):
        super().__init__()
        self.selected_id = None
        self.rows = []
        self.init_ui()

    def init_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.setSpacing(18)
        outer.addLayout(page_header(self.title, self.subtitle))
        outer.addWidget(self.build_form_card())
        outer.addWidget(self.build_list_card(), 1)

    def build_form_card(self):
        card_widget = card()
        layout = QVBoxLayout(card_widget)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        self.form_title = QLabel(f"Add {self.noun}")
        self.form_title.setObjectName("CardTitle")
        layout.addWidget(self.form_title)

        form = QFormLayout()
        form.setSpacing(12)
        form.setLabelAlignment(Qt.AlignRight)

        self.name_input = QLineEdit()
        self.phone_input = QLineEdit()
        self.address_input = QLineEdit()
        self.gstin_input = QLineEdit()
        form.addRow("Name", self.name_input)
        form.addRow("Phone", self.phone_input)
        form.addRow("Address", self.address_input)
        form.addRow("GSTIN", self.gstin_input)
        layout.addLayout(form)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        save_btn = QPushButton("💾  Save / Update")
        save_btn.setObjectName("PrimaryButton")
        save_btn.clicked.connect(self.save)
        delete_btn = QPushButton("🗑  Delete")
        delete_btn.setObjectName("DeleteButton")
        delete_btn.clicked.connect(self.delete)
        clear_btn = QPushButton("✕  Clear")
        clear_btn.setObjectName("SecondaryButton")
        clear_btn.clicked.connect(self.clear)
        buttons.addWidget(save_btn)
        buttons.addWidget(delete_btn)
        buttons.addWidget(clear_btn)
        buttons.addStretch()
        layout.addLayout(buttons)
        return card_widget

    def build_list_card(self):
        card_widget = card()
        layout = QVBoxLayout(card_widget)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        top = QHBoxLayout()
        title = QLabel(f"All {self.title.lower()}")
        title.setObjectName("CardTitle")
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search name, phone or GSTIN")
        self.search_input.setMaximumWidth(300)
        self.search_input.textChanged.connect(self.load_parties)
        top.addWidget(title)
        top.addStretch()
        top.addWidget(self.search_input)
        layout.addLayout(top)

        self.table = table(
            ["Name", "Phone", "Address", "GSTIN", "Balance Due"],
            stretch_column=2,
        )
        self.table.itemSelectionChanged.connect(self.load_selected)
        layout.addWidget(self.table)
        return card_widget

    def reload_data(self):
        self.load_parties()

    def load_parties(self):
        try:
            self.rows = get_parties(self.kind, self.search_input.text())
        except Exception as error:
            QMessageBox.critical(self, "Error", str(error))
            self.rows = []

        self.table.setRowCount(len(self.rows))
        for row, party in enumerate(self.rows):
            cell(self.table, row, 0, party.name)
            cell(self.table, row, 1, party.phone or "-", center())
            cell(self.table, row, 2, party.address or "-")
            cell(self.table, row, 3, party.gstin or "-", center())
            due_item = cell(self.table, row, 4, money(party.due), right())
            if party.due > 0.004:
                due_item.setForeground(QColor("#DC2626"))

    def load_selected(self):
        selected = self.table.selectedItems()
        if not selected:
            return
        row = selected[0].row()
        if row >= len(self.rows):
            return
        party = self.rows[row]
        self.selected_id = party.id
        self.form_title.setText(f"Edit {self.noun}  ·  {party.name}")
        self.name_input.setText(party.name)
        self.phone_input.setText(party.phone)
        self.address_input.setText(party.address)
        self.gstin_input.setText(party.gstin)

    def clear(self):
        self.selected_id = None
        self.form_title.setText(f"Add {self.noun}")
        self.name_input.clear()
        self.phone_input.clear()
        self.address_input.clear()
        self.gstin_input.clear()
        self.table.clearSelection()

    def save(self):
        values = {
            "name": self.name_input.text().strip(),
            "phone": self.phone_input.text().strip(),
            "address": self.address_input.text().strip(),
            "gstin": self.gstin_input.text().strip(),
        }
        try:
            if self.selected_id:
                update_party(self.selected_id, **values)
            else:
                add_party(self.kind, **values)
        except Exception as error:
            QMessageBox.warning(self, "Cannot Save", str(error))
            return
        self.clear()
        self.load_parties()
        QMessageBox.information(self, "Saved", f"{self.noun.capitalize()} saved.")

    def delete(self):
        if not self.selected_id:
            QMessageBox.warning(self, "Select", "Select a record first.")
            return
        reply = QMessageBox.question(
            self, "Delete", "Delete this record?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        try:
            delete_party(self.selected_id)
        except Exception as error:
            QMessageBox.warning(self, "Cannot Delete", str(error))
            return
        self.clear()
        self.load_parties()


class CustomersPage(PartyPage):
    kind = "customer"
    title = "Customers"
    subtitle = "People you sell to, with outstanding balances"
    noun = "customer"


class SuppliersPage(PartyPage):
    kind = "supplier"
    title = "Suppliers"
    subtitle = "People you buy stock from, with amounts payable"
    noun = "supplier"
