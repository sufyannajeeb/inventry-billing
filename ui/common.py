"""Small widget helpers shared by the newer pages."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QGraphicsDropShadowEffect, QHeaderView, QLabel,
    QTableWidget, QVBoxLayout,
)


def money(value):
    value = float(value or 0.0)
    if value < 0:
        return f"- Rs. {abs(value):,.2f}"
    return f"Rs. {value:,.2f}"


def add_shadow(widget):
    shadow = QGraphicsDropShadowEffect()
    shadow.setBlurRadius(24)
    shadow.setXOffset(0)
    shadow.setYOffset(4)
    shadow.setColor(QColor(0, 0, 0, 30))
    widget.setGraphicsEffect(shadow)
    return shadow


def card():
    frame = QFrame()
    frame.setObjectName("Card")
    add_shadow(frame)
    return frame


def page_header(title, subtitle):
    layout = QVBoxLayout()
    layout.setSpacing(2)
    heading = QLabel(title)
    heading.setObjectName("PageTitle")
    caption = QLabel(subtitle)
    caption.setObjectName("PageSubtitle")
    layout.addWidget(heading)
    layout.addWidget(caption)
    return layout


def table(headers, stretch_column=0, row_height=42, minimum_height=160):
    widget = QTableWidget()
    widget.setColumnCount(len(headers))
    widget.setHorizontalHeaderLabels(headers)
    if 0 <= stretch_column < len(headers):
        widget.horizontalHeader().setSectionResizeMode(
            stretch_column, QHeaderView.Stretch
        )
    widget.verticalHeader().setVisible(False)
    widget.setEditTriggers(QAbstractItemView.NoEditTriggers)
    widget.setSelectionBehavior(QAbstractItemView.SelectRows)
    widget.setSelectionMode(QAbstractItemView.SingleSelection)
    widget.setAlternatingRowColors(True)
    widget.setShowGrid(False)
    widget.verticalHeader().setDefaultSectionSize(row_height)
    widget.setMinimumHeight(minimum_height)
    return widget


def cell(table_widget, row, column, text, align=None):
    from PySide6.QtWidgets import QTableWidgetItem

    item = QTableWidgetItem(str(text))
    if align is not None:
        item.setTextAlignment(align)
    table_widget.setItem(row, column, item)
    return item


def center():
    return Qt.AlignCenter


def right():
    return Qt.AlignRight | Qt.AlignVCenter
