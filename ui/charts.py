"""Small custom-painted chart widgets for the dashboard.

No charting dependency is needed: everything is drawn with QPainter so the
dashboard stays lightweight and works inside the packaged build.
"""

import math

from PySide6.QtCore import (
    QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal,
)
from PySide6.QtGui import (
    QColor, QFont, QLinearGradient, QPainter, QPen,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from ui.common import money

DONUT_COLORS = [
    "#2563EB", "#8B5CF6", "#10B981", "#F59E0B", "#EF4444", "#06B6D4",
]

GRID_COLOR = QColor("#EDF1F7")
AXIS_COLOR = QColor("#94A3B8")
TRACK_COLOR = QColor("#EEF2F7")


def _compact_money(value):
    value = float(value or 0.0)
    sign = "-" if value < 0 else ""
    value = abs(value)
    if value >= 1_000_000:
        return f"{sign}Rs {value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"{sign}Rs {value / 1000:.1f}k"
    return f"{sign}Rs {value:.0f}"


def _short_money(value):
    value = float(value or 0.0)
    sign = "-" if value < 0 else ""
    value = abs(value)
    if value >= 1_000_000:
        return f"{sign}Rs {value / 1_000_000:.2f}M"
    if value >= 100_000:
        return f"{sign}Rs {value / 1000:.1f}k"
    return f"{sign}Rs {value:,.0f}"


class SalesBarChart(QWidget):
    """Hoverable daily sales bar chart with an entrance animation."""

    hovered = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ChartCanvas")
        self.setMouseTracking(True)
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._rows = []
        self._hover = -1
        self._progress = 0.0

        self._animation = QVariantAnimation(self)
        self._animation.setDuration(650)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setEasingCurve(QEasingCurve.OutCubic)
        self._animation.valueChanged.connect(self._on_progress)

    def set_data(self, rows):
        self._rows = list(rows or [])
        self._hover = -1
        self._animation.stop()
        self._animation.start()
        self.update()

    def _on_progress(self, value):
        self._progress = float(value)
        self.update()

    # ------------------------------------------------------------------ #
    # Geometry helpers
    # ------------------------------------------------------------------ #
    def _plot_rect(self):
        left, right, top, bottom = 62.0, 10.0, 16.0, 30.0
        return QRectF(
            left,
            top,
            max(1.0, self.width() - left - right),
            max(1.0, self.height() - top - bottom),
        )

    def _bar_geometry(self, index):
        plot = self._plot_rect()
        count = max(1, len(self._rows))
        slot = plot.width() / count
        bar_width = min(36.0, max(3.0, slot * 0.56))
        center_x = plot.left() + slot * (index + 0.5)
        return plot, slot, bar_width, center_x

    def _index_at(self, pos):
        plot = self._plot_rect()
        if not self._rows or not plot.contains(pos):
            return -1
        slot = plot.width() / len(self._rows)
        index = int((pos.x() - plot.left()) / slot)
        if 0 <= index < len(self._rows):
            return index
        return -1

    # ------------------------------------------------------------------ #
    # Events
    # ------------------------------------------------------------------ #
    def mouseMoveEvent(self, event):
        index = self._index_at(event.position())
        if index != self._hover:
            self._hover = index
            self.hovered.emit(index)
            self.update()
        if index >= 0 and self._rows[index]["total"] > 0:
            self.setCursor(Qt.PointingHandCursor)
        else:
            self.unsetCursor()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._hover != -1:
            self._hover = -1
            self.hovered.emit(-1)
            self.update()
        self.unsetCursor()
        super().leaveEvent(event)

    # ------------------------------------------------------------------ #
    # Painting
    # ------------------------------------------------------------------ #
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        plot = self._plot_rect()

        if not self._rows:
            self._paint_empty(painter, "No sales recorded in this period")
            return

        max_value = max(row["total"] for row in self._rows)
        safe_max = max(max_value, 1.0)

        # Horizontal grid + value labels.
        small_font = QFont("Segoe UI", 8)
        painter.setFont(small_font)
        steps = 3
        for step in range(steps + 1):
            value = safe_max * step / steps
            y = plot.bottom() - plot.height() * step / steps
            painter.setPen(QPen(GRID_COLOR, 1))
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(AXIS_COLOR)
            painter.drawText(
                QRectF(0, y - 8, plot.left() - 10, 16),
                Qt.AlignRight | Qt.AlignVCenter,
                _compact_money(value),
            )

        self._paint_bars(painter, plot, safe_max, max_value)
        self._paint_labels(painter, plot)
        if self._hover >= 0:
            self._paint_tooltip(painter, plot, safe_max, max_value)

    def _paint_bars(self, painter, plot, safe_max, max_value):
        count = len(self._rows)
        for index, row in enumerate(self._rows):
            plot, slot, bar_width, center_x = self._bar_geometry(index)
            value = max(0.0, float(row["total"]))
            height = plot.height() * (value / safe_max) * self._progress

            if index == self._hover:
                highlight = QRectF(
                    center_x - slot * 0.46,
                    plot.top(),
                    slot * 0.92,
                    plot.height(),
                )
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#F4F7FB"))
                painter.drawRoundedRect(highlight, 8, 8)

            if value <= 0:
                # A small stub keeps empty days visible without stealing focus.
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#E5E9F0"))
                painter.drawRoundedRect(
                    QRectF(center_x - bar_width / 2, plot.bottom() - 3,
                           bar_width, 3),
                    1.5, 1.5,
                )
                continue

            height = min(plot.height(), max(2.0, height))
            bar = QRectF(
                center_x - bar_width / 2,
                plot.bottom() - height,
                bar_width,
                height,
            )
            gradient = QLinearGradient(bar.topLeft(), bar.bottomLeft())
            if index == self._hover:
                gradient.setColorAt(0.0, QColor("#1D4ED8"))
                gradient.setColorAt(1.0, QColor("#60A5FA"))
            else:
                gradient.setColorAt(0.0, QColor("#3B82F6"))
                gradient.setColorAt(1.0, QColor("#BFDBFE"))
            painter.setPen(Qt.NoPen)
            painter.setBrush(gradient)
            radius = min(6.0, bar_width / 2)
            painter.drawRoundedRect(bar, radius, radius)

    def _paint_labels(self, painter, plot):
        count = len(self._rows)
        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(QColor("#7B8794"))
        step = 1 if count <= 7 else (2 if count <= 14 else 5)
        for index, row in enumerate(self._rows):
            if index % step != 0 and index != count - 1:
                continue
            _plot, slot, _width, center_x = self._bar_geometry(index)
            painter.drawText(
                QRectF(center_x - slot / 2, plot.bottom() + 7, slot, 18),
                Qt.AlignCenter,
                row.get("short") or "",
            )

    def _paint_tooltip(self, painter, plot, safe_max, max_value):
        row = self._rows[self._hover]
        plot, slot, bar_width, center_x = self._bar_geometry(self._hover)

        line_one = row.get("label", "")
        line_two = f"{_short_money(row['total'])}  ·  {row['bills']} bill"
        line_two += "" if row["bills"] == 1 else "s"

        font = QFont("Segoe UI", 8)
        painter.setFont(font)
        metrics = painter.fontMetrics()
        width = max(metrics.horizontalAdvance(line_one),
                    metrics.horizontalAdvance(line_two)) + 24
        height = 40.0

        bar_height = plot.height() * (row["total"] / safe_max) * self._progress
        top = plot.bottom() - bar_height - height - 8
        if top < plot.top() + 2:
            top = plot.top() + 2
        left = min(max(plot.left(), center_x - width / 2),
                   plot.right() - width)

        bubble = QRectF(left, top, width, height)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(15, 23, 42, 238))
        painter.drawRoundedRect(bubble, 8, 8)

        painter.setPen(QColor("#E2E8F0"))
        painter.drawText(
            bubble.adjusted(12, 5, -12, -20),
            Qt.AlignLeft | Qt.AlignVCenter,
            line_one,
        )
        painter.setPen(QColor("#FFFFFF"))
        bold = QFont("Segoe UI", 8)
        bold.setBold(True)
        painter.setFont(bold)
        painter.drawText(
            bubble.adjusted(12, 19, -12, -5),
            Qt.AlignLeft | Qt.AlignVCenter,
            line_two,
        )

    def _paint_empty(self, painter, text):
        painter.setPen(QColor("#94A3B8"))
        painter.setFont(QFont("Segoe UI", 9))
        painter.drawText(self.rect(), Qt.AlignCenter, text)


class PaymentDonut(QWidget):
    """Animated donut chart for the payment-mode split."""

    hovered = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ChartCanvas")
        self.setMouseTracking(True)
        self.setMinimumSize(170, 170)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._rows = []
        self._total = 0.0
        self._hover = -1
        self._progress = 0.0

        self._animation = QVariantAnimation(self)
        self._animation.setDuration(700)
        self._animation.setStartValue(0.0)
        self._animation.setEndValue(1.0)
        self._animation.setEasingCurve(QEasingCurve.OutCubic)
        self._animation.valueChanged.connect(self._on_progress)

    def set_data(self, rows):
        self._rows = list(rows or [])
        self._total = sum(float(row["total"]) for row in self._rows)
        self._hover = -1
        self._animation.stop()
        self._animation.start()
        self.update()

    def _on_progress(self, value):
        self._progress = float(value)
        self.update()

    def _geometry(self):
        side = max(40.0, min(self.width(), self.height()) - 6.0)
        outer = QRectF(
            (self.width() - side) / 2,
            (self.height() - side) / 2,
            side,
            side,
        )
        thickness = max(14.0, side * 0.135)
        return outer, thickness

    def _index_at(self, pos):
        if not self._rows or self._total <= 0:
            return -1
        outer, thickness = self._geometry()
        center = outer.center()
        dx = pos.x() - center.x()
        dy = pos.y() - center.y()
        distance = math.hypot(dx, dy)
        inner = outer.width() / 2 - thickness - 4
        outer_radius = outer.width() / 2 + 2
        if not inner <= distance <= outer_radius:
            return -1
        angle = (math.degrees(math.atan2(dy, dx)) + 90.0) % 360.0
        accumulated = 0.0
        for index, row in enumerate(self._rows):
            span = float(row["total"]) / self._total * 360.0
            if accumulated <= angle < accumulated + span:
                return index
            accumulated += span
        return -1

    def mouseMoveEvent(self, event):
        index = self._index_at(event.position())
        if index != self._hover:
            self._hover = index
            self.hovered.emit(index)
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._hover != -1:
            self._hover = -1
            self.hovered.emit(-1)
            self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        outer, thickness = self._geometry()
        arc_rect = outer.adjusted(
            thickness / 2, thickness / 2, -thickness / 2, -thickness / 2
        )

        if not self._rows or self._total <= 0:
            painter.setPen(QPen(TRACK_COLOR, thickness))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(arc_rect)
            self._paint_center(painter, outer, "No payments", "yet")
            return

        if self._hover < 0:
            painter.setPen(QPen(TRACK_COLOR, thickness))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(arc_rect)

        start_angle = 90.0
        for index, row in enumerate(self._rows):
            span = float(row["total"]) / self._total * 360.0
            if span <= 0:
                continue
            color = QColor(DONUT_COLORS[index % len(DONUT_COLORS)])
            width = thickness
            if self._hover >= 0 and index != self._hover:
                color.setAlpha(70)
            elif index == self._hover:
                width = thickness + 4
            pen = QPen(color, width)
            pen.setCapStyle(Qt.FlatCap)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawArc(
                arc_rect,
                int(start_angle * 16),
                int(-span * self._progress * 16),
            )
            start_angle -= span

        if self._hover >= 0:
            row = self._rows[self._hover]
            share = float(row["total"]) / self._total * 100.0
            self._paint_center(
                painter, outer, row["mode"], f"{share:.0f}% · {money(row['total'])}"
            )
        else:
            self._paint_center(painter, outer, "Total received", money(self._total))

    def _paint_center(self, painter, outer, caption, value):
        inner = outer.adjusted(
            outer.width() * 0.22, outer.height() * 0.22,
            -outer.width() * 0.22, -outer.height() * 0.22,
        )
        painter.setPen(QColor("#64748B"))
        painter.setFont(QFont("Segoe UI", 8))
        painter.drawText(
            inner.adjusted(0, -8, 0, 0),
            Qt.AlignCenter | Qt.AlignBottom,
            caption,
        )
        painter.setPen(QColor("#0F172A"))
        value_font = QFont("Segoe UI", 10)
        value_font.setBold(True)
        painter.setFont(value_font)
        painter.drawText(
            inner.adjusted(0, 8, 0, 0),
            Qt.AlignCenter | Qt.AlignTop,
            value,
        )
