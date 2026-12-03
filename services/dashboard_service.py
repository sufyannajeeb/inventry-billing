"""At-a-glance numbers for the dashboard."""

import calendar
from datetime import date, datetime, time, timedelta

from sqlalchemy import func

from database.database import get_session
from database.models import Bill, BillItem, Product, Purchase
from services.bill_service import get_all_bills
from services.payment_service import get_outstanding, total_outstanding


def _percent_change(current, previous):
    """Percentage change between two totals, or ``None`` when it is unstable."""
    current = float(current or 0.0)
    previous = float(previous or 0.0)
    if previous <= 0.004:
        return None if current <= 0.004 else 100.0
    return (current - previous) / previous * 100.0


def _sales_totals(session, start, end=None):
    """Return (total, bill count) for bills created at or after ``start``."""
    query = session.query(
        func.coalesce(func.sum(Bill.total), 0.0),
        func.count(Bill.id),
    ).filter(Bill.created_at >= start)
    if end is not None:
        query = query.filter(Bill.created_at < end)
    total, count = query.one()
    return float(total or 0.0), int(count or 0)


def _day_key(value):
    """Normalise a database date (str on SQLite, date on PostgreSQL)."""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:10]


def get_dashboard_summary(days=7):
    """Collect every figure the dashboard needs in a single database pass."""
    days = max(1, min(int(days or 7), 90))
    today = date.today()
    day_start = datetime.combine(today, time.min)
    tomorrow = day_start + timedelta(days=1)
    yesterday_start = day_start - timedelta(days=1)

    month_start_date = today.replace(day=1)
    month_start = datetime.combine(month_start_date, time.min)
    trend_start_date = today - timedelta(days=days - 1)
    trend_start = datetime.combine(trend_start_date, time.min)

    # Compare month-to-date with the same number of days in the prior month.
    previous_month_end_date = month_start_date - timedelta(days=1)
    previous_month_start_date = previous_month_end_date.replace(day=1)
    previous_month_cutoff_date = previous_month_start_date.replace(
        day=min(
            today.day,
            calendar.monthrange(
                previous_month_start_date.year, previous_month_start_date.month
            )[1],
        )
    ) + timedelta(days=1)

    session = get_session()
    try:
        today_total, today_count = _sales_totals(session, day_start, tomorrow)
        yesterday_total, yesterday_count = _sales_totals(
            session, yesterday_start, day_start
        )
        month_total, month_count = _sales_totals(session, month_start)
        previous_month_total, previous_month_count = _sales_totals(
            session,
            datetime.combine(previous_month_start_date, time.min),
            datetime.combine(previous_month_cutoff_date, time.min),
        )

        stock_value, product_count = (
            session.query(
                func.coalesce(
                    func.sum(
                        Product.stock_quantity
                        * func.coalesce(Product.purchase_price, 0.0)
                    ),
                    0.0,
                ),
                func.count(Product.id),
            )
            .filter(Product.is_active == True)
            .one()
        )
        low_stock = (
            session.query(Product)
            .filter(
                Product.is_active == True,
                Product.stock_quantity
                <= func.coalesce(Product.reorder_level, 5),
            )
            .order_by(Product.stock_quantity.asc(), Product.name.asc())
            .limit(10)
            .all()
        )
        low_count = (
            session.query(func.count(Product.id))
            .filter(
                Product.is_active == True,
                Product.stock_quantity
                <= func.coalesce(Product.reorder_level, 5),
            )
            .scalar()
        )

        trend_rows = (
            session.query(
                func.date(Bill.created_at),
                func.coalesce(func.sum(Bill.total), 0.0),
                func.count(Bill.id),
            )
            .filter(Bill.created_at >= trend_start)
            .group_by(func.date(Bill.created_at))
            .all()
        )
        mode_rows = (
            session.query(
                func.coalesce(Bill.payment_mode, "Cash"),
                func.coalesce(func.sum(Bill.total), 0.0),
            )
            .filter(Bill.created_at >= trend_start)
            .group_by(func.coalesce(Bill.payment_mode, "Cash"))
            .order_by(func.sum(Bill.total).desc())
            .limit(5)
            .all()
        )

        top_rows = (
            session.query(
                BillItem.product_name,
                func.coalesce(func.sum(BillItem.quantity), 0),
                func.coalesce(func.sum(BillItem.line_total), 0.0),
            )
            .join(Bill, Bill.id == BillItem.bill_id)
            .filter(Bill.created_at >= month_start)
            .group_by(BillItem.product_name)
            .order_by(func.sum(BillItem.line_total).desc())
            .limit(5)
            .all()
        )

        month_purchases, month_purchase_count = (
            session.query(
                func.coalesce(func.sum(Purchase.total), 0.0),
                func.count(Purchase.id),
            )
            .filter(Purchase.created_at >= month_start)
            .one()
        )
    finally:
        session.close()

    trend_lookup = {
        _day_key(day): (float(total or 0.0), int(count or 0))
        for day, total, count in trend_rows
    }
    sales_by_day = []
    for offset in range(days - 1, -1, -1):
        day = today - timedelta(days=offset)
        total, count = trend_lookup.get(day.isoformat(), (0.0, 0))
        sales_by_day.append(
            {
                "date": day.isoformat(),
                "label": day.strftime("%a %d %b"),
                "short": day.strftime("%d") if days > 7 else day.strftime("%a"),
                "total": total,
                "bills": count,
            }
        )

    due_rows = get_outstanding("sale")
    customer_dues = sum(row.due for row in due_rows)

    return {
        "days": days,
        "generated_at": datetime.now(),
        "today_sales": today_total,
        "today_bills": today_count,
        "yesterday_sales": yesterday_total,
        "yesterday_bills": yesterday_count,
        "today_change": _percent_change(today_total, yesterday_total),
        "month_sales": month_total,
        "month_bills": month_count,
        "previous_month_sales": previous_month_total,
        "previous_month_bills": previous_month_count,
        "month_change": _percent_change(month_total, previous_month_total),
        "stock_value": float(stock_value or 0.0),
        "product_count": int(product_count or 0),
        "low_stock_count": int(low_count or 0),
        "low_stock_products": low_stock,
        "customer_dues": customer_dues,
        "customer_due_count": len(due_rows),
        "supplier_payables": total_outstanding("purchase"),
        "month_purchases": float(month_purchases or 0.0),
        "month_purchase_count": int(month_purchase_count or 0),
        "average_bill": (month_total / month_count) if month_count else 0.0,
        "recent_bills": get_all_bills(limit=8),
        "sales_by_day": sales_by_day,
        "payment_modes": [
            {"mode": mode or "Other", "total": float(total or 0.0)}
            for mode, total in mode_rows
        ],
        "top_products": [
            {
                "name": name or "Unknown",
                "quantity": float(quantity or 0.0),
                "revenue": float(revenue or 0.0),
            }
            for name, quantity, revenue in top_rows
        ],
    }
