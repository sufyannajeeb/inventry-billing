"""Store overview dashboard."""

from datetime import datetime

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QProgressBar,
    QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from datetime import date

from services.dashboard_service import get_dashboard_summary
from services.purchase_service import get_all_purchases
from services.refund_service import get_all_refunds
from services.report_service import get_customer_sales, get_profit_loss
from ui import bill_document
from ui.charts import DONUT_COLORS, PaymentDonut, SalesBarChart
from ui.common import card, center, cell, money, right, table

RANK_COLORS = ["#2563EB", "#8B5CF6", "#10B981", "#F59E0B", "#EF4444"]


def _clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.deleteLater()
            continue
        child = item.layout()
        if child is not None:
            _clear_layout(child)


def _link_button(text, target, parent_page):
    button = QPushButton(text)
    button.setObjectName("LinkButton")
    button.setCursor(Qt.PointingHandCursor)
    button.clicked.connect(
        lambda checked=False, page=target: parent_page.navigateRequested.emit(page)
    )
    return button


class MetricCard(QFrame):
    """A clickable KPI tile with an optional period-over-period delta."""

    clicked = Signal()

    def __init__(self, title, icon, accent, tint, parent=None):
        super().__init__(parent)
        self.setObjectName("MetricCard")
        self.setAttribute(Qt.WA_Hover, True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(118)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(9)
        icon_label = QLabel(icon)
        icon_label.setFixedSize(32, 32)
        icon_label.setAlignment(Qt.AlignCenter)
        icon_label.setStyleSheet(
            f"background-color: {tint}; color: {accent}; border-radius: 10px;"
            " font-size: 16px; font-weight: 700;"
        )
        title_label = QLabel(title)
        title_label.setObjectName("MetricCaption")
        title_label.setSizePolicy(
            QSizePolicy.Ignored, QSizePolicy.Preferred
        )
        top.addWidget(icon_label)
        top.addWidget(title_label, 1)

        self.value_label = QLabel("—")
        self.value_label.setObjectName("MetricValue")
        self.value_label.setSizePolicy(
            QSizePolicy.Ignored, QSizePolicy.Preferred
        )
        self.caption_label = QLabel("")
        self.caption_label.setObjectName("MetricCaption")
        self.caption_label.setSizePolicy(
            QSizePolicy.Ignored, QSizePolicy.Preferred
        )
        self.delta_label = QLabel("")
        self.delta_label.setVisible(False)
        self.delta_label.setSizePolicy(
            QSizePolicy.Ignored, QSizePolicy.Preferred
        )

        bottom = QHBoxLayout()
        bottom.setSpacing(6)
        bottom.addWidget(self.caption_label, 1)
        bottom.addWidget(self.delta_label)

        layout.addLayout(top)
        layout.addWidget(self.value_label)
        layout.addLayout(bottom)

    def set_value(self, value, caption, delta=None, tooltip=""):
        self.value_label.setText(value)
        self.caption_label.setText(caption)
        if delta is None:
            self.delta_label.setVisible(False)
        else:
            self.delta_label.setVisible(True)
            if delta > 0.05:
                text, background, color = f"▲ {delta:.1f}%", "#DCFCE7", "#15803D"
            elif delta < -0.05:
                text, background, color = f"▼ {abs(delta):.1f}%", "#FEE2E2", "#B91C1C"
            else:
                text, background, color = "— 0.0%", "#F1F5F9", "#64748B"
            self.delta_label.setText(text)
            self.delta_label.setStyleSheet(
                f"background-color: {background}; color: {color};"
                " border-radius: 8px; padding: 2px 7px;"
                " font-size: 10.5px; font-weight: 600;"
            )
        self.setToolTip(tooltip)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class DashboardPage(QWidget):
    navigateRequested = Signal(int)

    def __init__(self):
        super().__init__()
        self.metric_cards = {}
        self.snapshot_labels = {}
        self.recent_bills = []
        self._trend_rows = []
        self._trend_default = ""
        self._mode_legend_rows = []
        self.init_ui()

        self._auto_timer = QTimer(self)
        self._auto_timer.setInterval(60_000)
        self._auto_timer.timeout.connect(self._auto_refresh)
        self._auto_timer.start()

    # ------------------------------------------------------------------ #
    # UI
    # ------------------------------------------------------------------ #
    def init_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.setSpacing(16)
        outer.addLayout(self.build_header())
        outer.addLayout(self.build_metric_row())
        outer.addLayout(self.build_charts_row())
        outer.addLayout(self.build_recent_row())
        outer.addLayout(self.build_bottom_row())
        outer.addLayout(self.build_business_row())
        outer.addLayout(self.build_activity_row())

    def build_header(self):
        row = QHBoxLayout()
        row.setSpacing(12)

        heading = QLabel("Dashboard")
        heading.setObjectName("PageTitle")
        self.subtitle_label = QLabel(self._greeting())
        self.subtitle_label.setObjectName("PageSubtitle")
        self.subtitle_label.setWordWrap(True)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title_box.addWidget(heading)
        title_box.addWidget(self.subtitle_label)

        self.updated_label = QLabel("")
        self.updated_label.setObjectName("HintLabel")

        refresh_btn = QPushButton("⟳  Refresh")
        refresh_btn.setObjectName("SecondaryButton")
        refresh_btn.setCursor(Qt.PointingHandCursor)
        refresh_btn.clicked.connect(self.reload_data)

        new_sale_btn = QPushButton("＋  New Sale")
        new_sale_btn.setObjectName("PrimaryButton")
        new_sale_btn.setCursor(Qt.PointingHandCursor)
        new_sale_btn.clicked.connect(lambda: self.navigateRequested.emit(1))

        actions = QHBoxLayout()
        actions.setSpacing(8)
        actions.addWidget(self.updated_label)
        actions.addWidget(refresh_btn)
        actions.addWidget(new_sale_btn)

        row.addLayout(title_box)
        row.addStretch()
        row.addLayout(actions)
        return row

    def build_metric_row(self):
        row = QHBoxLayout()
        row.setSpacing(12)
        definitions = (
            ("today", "Today's Sales", "🛒", "#2563EB", "#EFF6FF", 3),
            ("month", "This Month", "📈", "#7C3AED", "#F5F3FF", 8),
            ("stock", "Stock Value", "📦", "#0D9488", "#F0FDFA", 5),
            ("low", "Low Stock", "⚠", "#D97706", "#FFFBEB", 5),
            ("due", "Customer Dues", "💳", "#DC2626", "#FEF2F2", 4),
        )
        for key, title, icon, accent, tint, target in definitions:
            tile = MetricCard(title, icon, accent, tint)
            tile.clicked.connect(
                lambda checked=False, page=target: self.navigateRequested.emit(page)
            )
            self.metric_cards[key] = tile
            row.addWidget(tile, 1)
        return row

    def build_charts_row(self):
        row = QHBoxLayout()
        row.setSpacing(12)

        # ---- Sales trend ------------------------------------------------ #
        trend_card = card()
        trend_layout = QVBoxLayout(trend_card)
        trend_layout.setContentsMargins(20, 18, 20, 16)
        trend_layout.setSpacing(10)

        trend_head = QHBoxLayout()
        trend_heading = QLabel("Sales Trend")
        trend_heading.setObjectName("CardTitle")
        self.trend_subtitle = QLabel("Daily revenue for the selected period")
        self.trend_subtitle.setObjectName("HintLabel")
        self.trend_subtitle.setWordWrap(True)
        trend_titles = QVBoxLayout()
        trend_titles.setSpacing(1)
        trend_titles.addWidget(trend_heading)
        trend_titles.addWidget(self.trend_subtitle)

        self.period_combo = QComboBox()
        self.period_combo.setFixedWidth(126)
        for days, label in ((7, "Last 7 days"), (14, "Last 14 days"),
                            (30, "Last 30 days")):
            self.period_combo.addItem(label, days)
        self.period_combo.currentIndexChanged.connect(self.reload_data)

        trend_head.addLayout(trend_titles)
        trend_head.addStretch()
        trend_head.addWidget(self.period_combo)
        trend_layout.addLayout(trend_head)

        self.trend_chart = SalesBarChart()
        self.trend_chart.hovered.connect(self._on_trend_hover)
        self.trend_chart.setToolTip("Hover over a bar to see that day's sales")
        trend_layout.addWidget(self.trend_chart, 1)

        self.trend_detail = QLabel("")
        self.trend_detail.setObjectName("HintLabel")
        self.trend_detail.setWordWrap(True)
        trend_layout.addWidget(self.trend_detail)
        row.addWidget(trend_card, 2)

        # ---- Payment mix ------------------------------------------------ #
        mix_card = card()
        mix_layout = QVBoxLayout(mix_card)
        mix_layout.setContentsMargins(20, 18, 20, 16)
        mix_layout.setSpacing(6)

        mix_title = QLabel("Payment Mix")
        mix_title.setObjectName("CardTitle")
        self.mix_subtitle = QLabel("How customers paid in this period")
        self.mix_subtitle.setObjectName("HintLabel")
        self.mix_subtitle.setWordWrap(True)
        mix_layout.addWidget(mix_title)
        mix_layout.addWidget(self.mix_subtitle)

        self.mode_donut = PaymentDonut()
        self.mode_donut.hovered.connect(self._on_mode_hover)
        mix_layout.addWidget(self.mode_donut, 1)

        self.mode_legend = QVBoxLayout()
        self.mode_legend.setSpacing(3)
        mix_layout.addLayout(self.mode_legend)
        row.addWidget(mix_card, 1)
        return row

    def build_recent_row(self):
        row = QHBoxLayout()
        row.setSpacing(12)

        # ---- Recent sales ---------------------------------------------- #
        recent_card = card()
        recent_layout = QVBoxLayout(recent_card)
        recent_layout.setContentsMargins(20, 18, 20, 16)
        recent_layout.setSpacing(10)

        recent_head = QHBoxLayout()
        recent_titles = QVBoxLayout()
        recent_titles.setSpacing(1)
        recent_title = QLabel("Recent Sales")
        recent_title.setObjectName("CardTitle")
        recent_subtitle = QLabel("Double-click a row to open the invoice")
        recent_subtitle.setObjectName("HintLabel")
        recent_subtitle.setWordWrap(True)
        recent_titles.addWidget(recent_title)
        recent_titles.addWidget(recent_subtitle)
        recent_head.addLayout(recent_titles)
        recent_head.addStretch()
        recent_head.addWidget(_link_button("View all  →", 3, self))
        recent_layout.addLayout(recent_head)

        self.recent_table = table(
            ["Invoice", "Customer", "Date", "Total", "Status"],
            stretch_column=1,
            row_height=37,
            minimum_height=214,
        )
        self.recent_table.cellDoubleClicked.connect(self._open_recent_bill)
        recent_layout.addWidget(self.recent_table)
        row.addWidget(recent_card, 2)

        # ---- Top sellers ----------------------------------------------- #
        top_card = card()
        top_layout = QVBoxLayout(top_card)
        top_layout.setContentsMargins(20, 18, 20, 16)
        top_layout.setSpacing(10)

        top_head = QHBoxLayout()
        top_titles = QVBoxLayout()
        top_titles.setSpacing(1)
        top_title = QLabel("Top Sellers")
        top_title.setObjectName("CardTitle")
        top_subtitle = QLabel("This month · by revenue")
        top_subtitle.setObjectName("HintLabel")
        top_subtitle.setWordWrap(True)
        top_titles.addWidget(top_title)
        top_titles.addWidget(top_subtitle)
        top_head.addLayout(top_titles)
        top_head.addStretch()
        top_head.addWidget(_link_button("Reports  →", 8, self))
        top_layout.addLayout(top_head)

        self.top_products_layout = QVBoxLayout()
        self.top_products_layout.setSpacing(12)
        top_layout.addLayout(self.top_products_layout)
        top_layout.addStretch()
        row.addWidget(top_card, 1)
        return row

    def build_bottom_row(self):
        row = QHBoxLayout()
        row.setSpacing(12)

        # ---- Low stock ------------------------------------------------- #
        low_card = card()
        low_layout = QVBoxLayout(low_card)
        low_layout.setContentsMargins(20, 18, 20, 16)
        low_layout.setSpacing(10)

        low_head = QHBoxLayout()
        low_titles = QVBoxLayout()
        low_titles.setSpacing(1)
        low_title = QLabel("Low Stock Alerts")
        low_title.setObjectName("CardTitle")
        low_subtitle = QLabel("Items at or below their reorder level")
        low_subtitle.setObjectName("HintLabel")
        low_subtitle.setWordWrap(True)
        low_titles.addWidget(low_title)
        low_titles.addWidget(low_subtitle)
        low_head.addLayout(low_titles)
        low_head.addStretch()
        low_head.addWidget(_link_button("Manage  →", 5, self))
        low_layout.addLayout(low_head)

        self.low_table = table(
            ["Item", "Stock", "Reorder", "Unit", "Value", "Status"],
            stretch_column=0,
            row_height=35,
            minimum_height=190,
        )
        self.low_table.cellDoubleClicked.connect(
            lambda _row, _column: self.navigateRequested.emit(5)
        )
        low_layout.addWidget(self.low_table)

        self.low_footer = QLabel("")
        self.low_footer.setObjectName("HintLabel")
        self.low_footer.setWordWrap(True)
        low_layout.addWidget(self.low_footer)
        row.addWidget(low_card, 2)

        # ---- Quick actions + snapshot ---------------------------------- #
        quick_card = card()
        quick_layout = QVBoxLayout(quick_card)
        quick_layout.setContentsMargins(20, 18, 20, 16)
        quick_layout.setSpacing(10)

        quick_title = QLabel("Quick Actions")
        quick_title.setObjectName("CardTitle")
        quick_subtitle = QLabel("Jump straight into the day's work")
        quick_subtitle.setObjectName("HintLabel")
        quick_subtitle.setWordWrap(True)
        quick_layout.addWidget(quick_title)
        quick_layout.addWidget(quick_subtitle)

        grid = QGridLayout()
        grid.setSpacing(8)
        actions = (
            ("＋  New Sale", 1),
            ("＋  Purchase", 2),
            ("＋  Product", 5),
            ("◈  Record Payment", 4),
        )
        for index, (text, target) in enumerate(actions):
            button = QPushButton(text)
            button.setObjectName("QuickAction")
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(
                lambda checked=False, page=target:
                self.navigateRequested.emit(page)
            )
            grid.addWidget(button, index // 2, index % 2)
        quick_layout.addLayout(grid)

        divider = QFrame()
        divider.setFrameShape(QFrame.HLine)
        divider.setStyleSheet("color: #E5E7EB; background: #E5E7EB; max-height: 1px;")
        quick_layout.addWidget(divider)

        section = QLabel("THIS MONTH")
        section.setObjectName("SectionLabel")
        quick_layout.addWidget(section)

        for key, label in (
            ("average_bill", "Average bill"),
            ("purchases", "Stock purchases"),
            ("payables", "Supplier payables"),
        ):
            item_row = QHBoxLayout()
            item_row.setSpacing(8)
            caption = QLabel(label)
            caption.setObjectName("HintLabel")
            value = QLabel("—")
            value.setObjectName("SnapshotValue")
            value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            item_row.addWidget(caption)
            item_row.addStretch()
            item_row.addWidget(value)
            self.snapshot_labels[key] = value
            quick_layout.addLayout(item_row)

        self.snapshot_caption = QLabel("")
        self.snapshot_caption.setObjectName("HintLabel")
        self.snapshot_caption.setWordWrap(True)
        quick_layout.addWidget(self.snapshot_caption)
        quick_layout.addStretch()

        reports_row = QHBoxLayout()
        reports_row.addStretch()
        reports_row.addWidget(_link_button("Open full reports  →", 8, self))
        quick_layout.addLayout(reports_row)
        row.addWidget(quick_card, 1)
        return row

    def build_business_row(self):
        row = QHBoxLayout()
        row.setSpacing(12)

        # ---- Financial snapshot ---------------------------------------- #
        snap_card = card()
        snap_layout = QVBoxLayout(snap_card)
        snap_layout.setContentsMargins(20, 18, 20, 16)
        snap_layout.setSpacing(10)
        snap_title = QLabel("Business Snapshot")
        snap_title.setObjectName("CardTitle")
        snap_sub = QLabel("This month at a glance")
        snap_sub.setObjectName("HintLabel")
        snap_sub.setWordWrap(True)
        snap_layout.addWidget(snap_title)
        snap_layout.addWidget(snap_sub)

        self.business_labels = {}
        for key, label in (
            ("profit", "Net profit"),
            ("gross", "Gross sales"),
            ("refunds", "Refunds & returns"),
            ("gst", "Net GST payable"),
            ("receivable", "Receivable"),
            ("payable", "Payable"),
        ):
            item_row = QHBoxLayout()
            item_row.setSpacing(8)
            caption = QLabel(label)
            caption.setObjectName("HintLabel")
            value = QLabel("—")
            value.setObjectName("SnapshotValue")
            value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            item_row.addWidget(caption)
            item_row.addStretch()
            item_row.addWidget(value)
            self.business_labels[key] = value
            snap_layout.addLayout(item_row)
        snap_layout.addStretch()
        snap_layout.addWidget(_link_button("Open reports  →", 8, self))
        row.addWidget(snap_card, 1)

        # ---- Top customers -------------------------------------------- #
        cust_card = card()
        cust_layout = QVBoxLayout(cust_card)
        cust_layout.setContentsMargins(20, 18, 20, 16)
        cust_layout.setSpacing(10)
        cust_head = QHBoxLayout()
        cust_titles = QVBoxLayout()
        cust_titles.setSpacing(1)
        cust_title = QLabel("Top Customers")
        cust_title.setObjectName("CardTitle")
        cust_sub = QLabel("This month · by revenue")
        cust_sub.setObjectName("HintLabel")
        cust_sub.setWordWrap(True)
        cust_titles.addWidget(cust_title)
        cust_titles.addWidget(cust_sub)
        cust_head.addLayout(cust_titles)
        cust_head.addStretch()
        cust_head.addWidget(_link_button("Customers  →", 6, self))
        cust_layout.addLayout(cust_head)

        self.top_customers_layout = QVBoxLayout()
        self.top_customers_layout.setSpacing(8)
        cust_layout.addLayout(self.top_customers_layout)
        cust_layout.addStretch()
        row.addWidget(cust_card, 1)
        return row

    def build_activity_row(self):
        row = QHBoxLayout()
        row.setSpacing(12)

        # ---- Recent purchases ------------------------------------------ #
        purch_card = card()
        purch_layout = QVBoxLayout(purch_card)
        purch_layout.setContentsMargins(20, 18, 20, 16)
        purch_layout.setSpacing(10)
        purch_head = QHBoxLayout()
        purch_titles = QVBoxLayout()
        purch_titles.setSpacing(1)
        purch_title = QLabel("Recent Purchases")
        purch_title.setObjectName("CardTitle")
        purch_sub = QLabel("Latest stock purchases from suppliers")
        purch_sub.setObjectName("HintLabel")
        purch_sub.setWordWrap(True)
        purch_titles.addWidget(purch_title)
        purch_titles.addWidget(purch_sub)
        purch_head.addLayout(purch_titles)
        purch_head.addStretch()
        purch_head.addWidget(_link_button("View all  →", 2, self))
        purch_layout.addLayout(purch_head)

        self.recent_purchases_table = table(
            ["Purchase", "Supplier", "Total", "Due", "Date"],
            stretch_column=1,
            row_height=35,
            minimum_height=170,
        )
        purch_layout.addWidget(self.recent_purchases_table)
        row.addWidget(purch_card, 2)

        # ---- Refunds & returns ----------------------------------------- #
        refund_card = card()
        refund_layout = QVBoxLayout(refund_card)
        refund_layout.setContentsMargins(20, 18, 20, 16)
        refund_layout.setSpacing(10)
        refund_head = QHBoxLayout()
        refund_titles = QVBoxLayout()
        refund_titles.setSpacing(1)
        refund_title = QLabel("Refunds & Returns")
        refund_title.setObjectName("CardTitle")
        refund_sub = QLabel("Latest customer returns")
        refund_sub.setObjectName("HintLabel")
        refund_sub.setWordWrap(True)
        refund_titles.addWidget(refund_title)
        refund_titles.addWidget(refund_sub)
        refund_head.addLayout(refund_titles)
        refund_head.addStretch()
        refund_head.addWidget(_link_button("Reports  →", 8, self))
        refund_layout.addLayout(refund_head)

        self.refunds_table = table(
            ["Refund No", "Customer", "Amount", "Date"],
            stretch_column=1,
            row_height=35,
            minimum_height=170,
        )
        refund_layout.addWidget(self.refunds_table)
        row.addWidget(refund_card, 1)
        return row

    # ------------------------------------------------------------------ #
    # Data loading
    # ------------------------------------------------------------------ #
    def reload_data(self):
        days = self.period_combo.currentData() or 7
        try:
            summary = get_dashboard_summary(days)
        except Exception:
            self.updated_label.setText("Could not refresh — check the database")
            return

        self._update_metrics(summary)
        self._update_trend(summary)
        self._update_payment_modes(summary)
        self._update_recent(summary["recent_bills"])
        self._update_top_products(summary)
        self._update_low_stock(summary)
        self._update_snapshot(summary)
        self._update_business()
        self._update_top_customers()
        self._update_recent_purchases()
        self._update_refunds()

        self.subtitle_label.setText(self._greeting())
        self.updated_label.setText(
            f"Updated {summary['generated_at']:%I:%M %p}"
        )

    def _auto_refresh(self):
        if self.isVisible():
            self.reload_data()

    def _update_metrics(self, summary):
        today = summary["today_sales"]
        yesterday = summary["yesterday_sales"]
        self.metric_cards["today"].set_value(
            money(today),
            f"{summary['today_bills']} bills today",
            summary["today_change"],
            f"Yesterday: {money(yesterday)} from "
            f"{summary['yesterday_bills']} bills",
        )

        self.metric_cards["month"].set_value(
            money(summary["month_sales"]),
            f"{summary['month_bills']} bills this month",
            summary["month_change"],
            f"Same period last month: "
            f"{money(summary['previous_month_sales'])} from "
            f"{summary['previous_month_bills']} bills",
        )

        self.metric_cards["stock"].set_value(
            money(summary["stock_value"]),
            f"{summary['product_count']} active products",
            None,
            "Current stock valued at each product's purchase price",
        )

        low_count = summary["low_stock_count"]
        self.metric_cards["low"].set_value(
            str(low_count),
            "all items stocked" if low_count == 0
            else f"of {summary['product_count']} products",
            None,
            "Products at or below their reorder level",
        )

        self.metric_cards["due"].set_value(
            money(summary["customer_dues"]),
            f"{summary['customer_due_count']} unpaid customer bills",
            None,
            "Outstanding amount on customer invoices",
        )

    def _update_trend(self, summary):
        rows = summary["sales_by_day"]
        self._trend_rows = rows
        self.trend_subtitle.setText(
            f"Daily revenue · last {summary['days']} days"
        )
        self.trend_chart.set_data(rows)

        total = sum(row["total"] for row in rows)
        average = total / len(rows) if rows else 0.0
        best = max(rows, key=lambda row: row["total"]) if rows else None
        if total <= 0:
            self._trend_default = "No sales recorded in this period yet."
        else:
            self._trend_default = (
                f"Total {money(total)}  ·  Avg {money(average)}/day  ·  "
                f"Best {best['label']} ({money(best['total'])})"
            )
        self.trend_detail.setText(self._trend_default)

    def _on_trend_hover(self, index):
        if index < 0 or index >= len(self._trend_rows):
            self.trend_detail.setText(self._trend_default)
            return
        row = self._trend_rows[index]
        bills = row["bills"]
        self.trend_detail.setText(
            f"{row['label']}  ·  {money(row['total'])}  ·  "
            f"{bills} bill{'' if bills == 1 else 's'}"
        )

    def _update_payment_modes(self, summary):
        modes = summary["payment_modes"]
        self.mode_donut.set_data(modes)
        self.mix_subtitle.setText(
            f"How customers paid · last {summary['days']} days"
        )
        _clear_layout(self.mode_legend)
        self._mode_legend_rows = []

        total = sum(item["total"] for item in modes)
        if not modes or total <= 0:
            empty = QLabel("No payments recorded in this period.")
            empty.setObjectName("HintLabel")
            self.mode_legend.addWidget(empty)
            return

        for index, item in enumerate(modes):
            color = DONUT_COLORS[index % len(DONUT_COLORS)]
            share = item["total"] / total * 100.0
            legend = QWidget()
            layout = QHBoxLayout(legend)
            layout.setContentsMargins(2, 0, 2, 0)
            layout.setSpacing(7)

            dot = QLabel("●")
            dot.setStyleSheet(
                f"color: {color}; font-size: 13px; background: transparent;"
            )
            name = QLabel(item["mode"])
            name.setStyleSheet("font-size: 12px; background: transparent;")
            percent = QLabel(f"{share:.0f}%")
            percent.setObjectName("HintLabel")
            amount = QLabel(money(item["total"]))
            amount.setStyleSheet(
                "font-size: 12px; font-weight: 600; background: transparent;"
            )
            layout.addWidget(dot)
            layout.addWidget(name)
            layout.addStretch()
            layout.addWidget(percent)
            layout.addWidget(amount)
            self.mode_legend.addWidget(legend)
            self._mode_legend_rows.append((name, legend))

    def _on_mode_hover(self, index):
        for row_index, (name, _legend) in enumerate(self._mode_legend_rows):
            if row_index == index:
                name.setStyleSheet(
                    "font-size: 12px; font-weight: 600; color: #0F172A;"
                    " background: transparent;"
                )
            else:
                name.setStyleSheet(
                    "font-size: 12px; background: transparent;"
                )

    def _update_recent(self, bills):
        self.recent_bills = bills
        self.recent_table.setRowCount(len(bills))
        for row, bill in enumerate(bills):
            due = bill.due
            status = "Paid" if due <= 0.004 else (
                "Partial" if bill.paid > 0 else "Due"
            )
            created = (
                bill.created_at.strftime("%d %b") if bill.created_at else "-"
            )
            invoice = cell(self.recent_table, row, 0, bill.bill_number, center())
            customer = cell(self.recent_table, row, 1, bill.customer_name)
            cell(self.recent_table, row, 2, created, center())
            total_item = cell(self.recent_table, row, 3, money(bill.total), right())
            font = total_item.font()
            font.setBold(True)
            total_item.setFont(font)

            detail = f"Paid {money(bill.paid)}  ·  Due {money(due)}"
            customer.setToolTip(detail)
            invoice.setToolTip(detail)
            total_item.setToolTip(detail)
            self.recent_table.setCellWidget(
                row, 4, self._status_pill(status)
            )

    def _update_top_products(self, summary):
        _clear_layout(self.top_products_layout)
        products = summary["top_products"]
        if not products:
            empty = QLabel("No sales yet this month.")
            empty.setObjectName("HintLabel")
            self.top_products_layout.addWidget(empty)
            return

        best = max(product["revenue"] for product in products) or 1.0
        month_sales = summary["month_sales"] or 1.0
        for index, product in enumerate(products):
            bar_value = product["revenue"] / best * 100.0
            share = product["revenue"] / month_sales * 100.0
            color = RANK_COLORS[index % len(RANK_COLORS)]

            item = QWidget()
            item_layout = QVBoxLayout(item)
            item_layout.setContentsMargins(0, 0, 0, 0)
            item_layout.setSpacing(3)

            head = QHBoxLayout()
            head.setSpacing(7)
            rank = QLabel(f"{index + 1}")
            rank.setFixedSize(20, 20)
            rank.setAlignment(Qt.AlignCenter)
            rank.setStyleSheet(
                f"background-color: {color}; color: white; border-radius: 6px;"
                " font-size: 10px; font-weight: 700;"
            )
            name = QLabel(product["name"])
            name.setStyleSheet(
                "font-size: 12px; font-weight: 600; background: transparent;"
            )
            name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            name.setToolTip(product["name"])
            revenue = QLabel(money(product["revenue"]))
            revenue.setStyleSheet(
                "font-size: 12px; font-weight: 600; background: transparent;"
            )
            head.addWidget(rank)
            head.addWidget(name, 1)
            head.addWidget(revenue)
            item_layout.addLayout(head)

            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(int(bar_value))
            bar.setTextVisible(False)
            bar.setFixedHeight(6)
            bar.setStyleSheet(
                "QProgressBar { background-color: #EEF2F7; border: none;"
                " border-radius: 3px; }"
                f" QProgressBar::chunk {{ background-color: {color};"
                " border-radius: 3px; }"
            )
            item_layout.addWidget(bar)

            caption = QLabel(
                f"{product['quantity']:g} sold  ·  {share:.0f}% of sales"
            )
            caption.setObjectName("HintLabel")
            item_layout.addWidget(caption)
            self.top_products_layout.addWidget(item)

    def _update_low_stock(self, summary):
        total_low = summary["low_stock_count"]
        products = summary["low_stock_products"][:6]
        self.low_table.setRowCount(len(products))
        for row, product in enumerate(products):
            stock = product.stock_quantity or 0
            reorder = product.reorder_level or 5
            cell(self.low_table, row, 0, product.name)
            cell(self.low_table, row, 1, stock, center())
            cell(self.low_table, row, 2, reorder, center())
            cell(self.low_table, row, 3, product.unit or "pcs", center())
            cell(
                self.low_table, row, 4,
                money(stock * (product.purchase_price or 0)), right(),
            )
            status = "Out" if stock <= 0 else "Low"
            self.low_table.setCellWidget(
                row, 5, self._status_pill(status)
            )

        if total_low == 0:
            self.low_footer.setText("Everything is above its reorder level.")
        elif total_low > len(products):
            self.low_footer.setText(
                f"{total_low} items need attention  ·  "
                f"showing {len(products)}  ·  double-click to manage"
            )
        else:
            self.low_footer.setText(
                f"{total_low} item{'s' if total_low != 1 else ''} need "
                "reorder  ·  double-click a row to manage"
            )

    def _update_snapshot(self, summary):
        self.snapshot_labels["average_bill"].setText(
            money(summary["average_bill"])
        )
        self.snapshot_labels["purchases"].setText(
            money(summary["month_purchases"])
        )
        self.snapshot_labels["payables"].setText(
            money(summary["supplier_payables"])
        )
        self.snapshot_caption.setText(
            f"{summary['month_bills']} sales and "
            f"{summary['month_purchase_count']} stock purchases this month"
        )

    def _update_business(self):
        try:
            today = date.today()
            month_start = today.replace(day=1)
            result = get_profit_loss(month_start, today)
        except Exception:
            return
        self.business_labels["profit"].setText(money(result["net_profit"]))
        self.business_labels["gross"].setText(money(result["gross_sales"]))
        self.business_labels["refunds"].setText(money(result["refunds"]))
        self.business_labels["gst"].setText(money(result["net_gst"]))
        self.business_labels["receivable"].setText(money(result["receivable"]))
        self.business_labels["payable"].setText(money(result["payable"]))

    def _update_top_customers(self):
        _clear_layout(self.top_customers_layout)
        try:
            today = date.today()
            month_start = today.replace(day=1)
            rows = get_customer_sales(month_start, today, limit=5)
        except Exception:
            rows = []
        if not rows:
            empty = QLabel("No customer sales this month.")
            empty.setObjectName("HintLabel")
            self.top_customers_layout.addWidget(empty)
            return
        best = max(row["revenue"] for row in rows) or 1.0
        for index, row in enumerate(rows):
            color = RANK_COLORS[index % len(RANK_COLORS)]
            item = QWidget()
            item_layout = QHBoxLayout(item)
            item_layout.setContentsMargins(0, 0, 0, 0)
            item_layout.setSpacing(8)
            rank = QLabel(f"{index + 1}")
            rank.setFixedSize(20, 20)
            rank.setAlignment(Qt.AlignCenter)
            rank.setStyleSheet(
                f"background-color: {color}; color: white; border-radius: 6px;"
                " font-size: 10px; font-weight: 700;"
            )
            name = QLabel(row["customer_name"])
            name.setStyleSheet(
                "font-size: 12px; font-weight: 600; background: transparent;"
            )
            name.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            name.setToolTip(row["customer_name"])
            revenue = QLabel(money(row["revenue"]))
            revenue.setStyleSheet(
                "font-size: 12px; font-weight: 600; background: transparent;"
            )
            item_layout.addWidget(rank)
            item_layout.addWidget(name, 1)
            item_layout.addWidget(revenue)
            self.top_customers_layout.addWidget(item)

    def _update_recent_purchases(self):
        try:
            purchases = get_all_purchases(limit=6)
        except Exception:
            purchases = []
        self.recent_purchases_table.setRowCount(len(purchases))
        for row, purchase in enumerate(purchases):
            cell(self.recent_purchases_table, row, 0, purchase.purchase_number, center())
            cell(self.recent_purchases_table, row, 1, purchase.supplier_name)
            cell(
                self.recent_purchases_table, row, 2,
                money(purchase.total), right(),
            )
            due_item = cell(
                self.recent_purchases_table, row, 3,
                money(purchase.due), right(),
            )
            if purchase.due > 0.004:
                due_item.setForeground(QColor("#DC2626"))
            created = (
                purchase.created_at.strftime("%d %b")
                if purchase.created_at else "-"
            )
            cell(self.recent_purchases_table, row, 4, created, center())

    def _update_refunds(self):
        try:
            today = date.today()
            month_start = today.replace(day=1)
            refunds = get_all_refunds(month_start, today, limit=6)
        except Exception:
            refunds = []
        self.refunds_table.setRowCount(len(refunds))
        for row, refund in enumerate(refunds):
            cell(self.refunds_table, row, 0, refund.refund_number, center())
            cell(self.refunds_table, row, 1, refund.customer_name)
            amount_item = cell(
                self.refunds_table, row, 2, money(refund.amount), right()
            )
            amount_item.setForeground(QColor("#DC2626"))
            created = (
                refund.created_at.strftime("%d %b") if refund.created_at else "-"
            )
            cell(self.refunds_table, row, 3, created, center())

    # ------------------------------------------------------------------ #
    # Small helpers
    # ------------------------------------------------------------------ #
    def _open_recent_bill(self, row, _column):
        if 0 <= row < len(self.recent_bills):
            bill_document.preview_bill_pdf(self.recent_bills[row], self)

    def _status_pill(self, status):
        colors = {
            "Paid": ("#DCFCE7", "#15803D"),
            "Partial": ("#FEF3C7", "#B45309"),
            "Due": ("#FEE2E2", "#B91C1C"),
            "Low": ("#FEF3C7", "#B45309"),
            "Out": ("#FEE2E2", "#B91C1C"),
        }
        background, foreground = colors.get(status, ("#F1F5F9", "#475569"))
        wrapper = QWidget()
        wrapper.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(wrapper)
        layout.setContentsMargins(8, 2, 8, 2)
        layout.setSpacing(0)
        pill = QLabel(status)
        pill.setAlignment(Qt.AlignCenter)
        pill.setStyleSheet(
            f"background-color: {background}; color: {foreground};"
            " border-radius: 8px; padding: 2px 8px;"
            " font-size: 10.5px; font-weight: 600;"
        )
        layout.addWidget(pill)
        return wrapper

    def _greeting(self):
        hour = datetime.now().hour
        if hour < 12:
            part = "Good morning"
        elif hour < 17:
            part = "Good afternoon"
        else:
            part = "Good evening"
        return (
            f"{part} — here is your store at a glance for "
            f"{datetime.now():%A, %d %B %Y}"
        )
