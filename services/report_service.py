"""Sales analytics used by the Inventory and Reports pages.

Everything here is read-only and returns plain dictionaries so the widgets do
not have to hold on to an open database session.
"""

from datetime import date, datetime, time, timedelta

from sqlalchemy import func

from database.database import get_session
from database.models import (
    Bill, BillItem, Product, Purchase, Refund, RefundItem,
)


# --------------------------------------------------------------------------- #
# Date helpers
# --------------------------------------------------------------------------- #
def _apply_range(query, column, start=None, end=None):
    """Filter ``column`` by an inclusive day/date range."""
    if start is not None:
        start_dt = (
            start
            if isinstance(start, datetime)
            else datetime.combine(start, time.min)
        )
        query = query.filter(column >= start_dt)
    if end is not None:
        if isinstance(end, datetime):
            end_dt = end
        else:
            end_dt = datetime.combine(end, time.min) + timedelta(days=1)
        query = query.filter(column < end_dt)
    return query


def _key_for(product_id, product_name):
    return product_id if product_id is not None else f"name:{product_name}"


# --------------------------------------------------------------------------- #
# Product performance
# --------------------------------------------------------------------------- #
def get_product_sales(start=None, end=None):
    """Per-product quantities, revenue, cost and profit for a date range.

    The numbers are net of refunds / returns. Active products that were never
    sold are included with zero quantities so dead stock can be spotted.
    """
    session = get_session()
    try:
        products = {p.id: p for p in session.query(Product).all()}

        sales_query = (
            session.query(
                BillItem.product_id,
                BillItem.product_name,
                func.coalesce(func.sum(BillItem.quantity), 0),
                func.coalesce(func.sum(BillItem.line_total), 0.0),
            )
            .join(Bill, Bill.id == BillItem.bill_id)
        )
        sales_query = _apply_range(sales_query, Bill.created_at, start, end)
        sales_query = sales_query.group_by(
            BillItem.product_id, BillItem.product_name
        )

        rows = {}
        for product_id, product_name, quantity, revenue in sales_query.all():
            product = products.get(product_id)
            rows[_key_for(product_id, product_name)] = {
                "product_id": product_id,
                "product_name": product_name,
                "sold_qty": float(quantity or 0),
                "sold_revenue": float(revenue or 0),
                "refunded_qty": 0.0,
                "refund_amount": 0.0,
                "returned_cost": 0.0,
                "unit_cost": float(product.purchase_price or 0) if product else 0.0,
                "stock": product.stock_quantity if product else 0,
                "reorder_level": int(product.reorder_level or 5) if product else 5,
                "is_active": bool(product.is_active) if product else False,
            }

        refund_query = (
            session.query(
                RefundItem.product_id,
                RefundItem.product_name,
                func.coalesce(func.sum(RefundItem.quantity), 0),
                func.coalesce(func.sum(RefundItem.line_total), 0.0),
                func.coalesce(func.sum(RefundItem.quantity * RefundItem.unit_cost), 0.0),
            )
            .join(Refund, Refund.id == RefundItem.refund_id)
        )
        refund_query = _apply_range(refund_query, Refund.created_at, start, end)
        refund_query = refund_query.group_by(
            RefundItem.product_id, RefundItem.product_name
        )

        for product_id, product_name, quantity, amount, cost in refund_query.all():
            key = _key_for(product_id, product_name)
            row = rows.get(key)
            if row is None:
                product = products.get(product_id)
                row = {
                    "product_id": product_id,
                    "product_name": product_name,
                    "sold_qty": 0.0,
                    "sold_revenue": 0.0,
                    "refunded_qty": 0.0,
                    "refund_amount": 0.0,
                    "returned_cost": 0.0,
                    "unit_cost": (
                        float(product.purchase_price or 0) if product else 0.0
                    ),
                    "stock": product.stock_quantity if product else 0,
                    "reorder_level": (
                        int(product.reorder_level or 5) if product else 5
                    ),
                    "is_active": bool(product.is_active) if product else False,
                }
                rows[key] = row
            row["refunded_qty"] += float(quantity or 0)
            row["refund_amount"] += float(amount or 0)
            row["returned_cost"] += float(cost or 0)

        # Products on the shelf that have not sold anything yet.
        for product in products.values():
            if not product.is_active:
                continue
            rows.setdefault(
                product.id,
                {
                    "product_id": product.id,
                    "product_name": product.name,
                    "sold_qty": 0.0,
                    "sold_revenue": 0.0,
                    "refunded_qty": 0.0,
                    "refund_amount": 0.0,
                    "returned_cost": 0.0,
                    "unit_cost": float(product.purchase_price or 0),
                    "stock": product.stock_quantity,
                    "reorder_level": int(product.reorder_level or 5),
                    "is_active": True,
                },
            )

        results = []
        for row in rows.values():
            row["net_qty"] = row["sold_qty"] - row["refunded_qty"]
            row["net_revenue"] = row["sold_revenue"] - row["refund_amount"]
            row["cost"] = (row["sold_qty"] * row["unit_cost"]) - row["returned_cost"]
            row["profit"] = row["net_revenue"] - row["cost"]
            results.append(row)
        return results
    finally:
        session.close()


def get_best_selling_products(limit=5, start=None, end=None):
    """Top products by net quantity sold."""
    rows = [r for r in get_product_sales(start, end) if r["net_qty"] > 0]
    rows.sort(key=lambda r: (r["net_qty"], r["net_revenue"]), reverse=True)
    return rows[:limit]


def get_least_selling_products(limit=5, start=None, end=None):
    """Bottom products by net quantity sold (includes zero-sale stock)."""
    rows = get_product_sales(start, end)
    rows.sort(key=lambda r: (r["net_qty"], r["net_revenue"]))
    return rows[:limit]


def get_most_profitable_product(start=None, end=None):
    """Product with the highest net profit in a date range."""
    rows = get_product_sales(start, end)
    if not rows:
        return None
    rows.sort(key=lambda r: (r["profit"], r["net_revenue"]), reverse=True)
    return rows[0]


def get_least_sold_product(start=None, end=None):
    """Lowest-selling product that actually has at least one sale."""
    rows = [r for r in get_product_sales(start, end) if r["net_qty"] > 0]
    if not rows:
        return None
    rows.sort(key=lambda r: (r["net_qty"], r["net_revenue"]))
    return rows[0]


def get_most_returned_product(start=None, end=None):
    """Product with the highest returned quantity in a date range."""
    rows = [r for r in get_product_sales(start, end) if r["refunded_qty"] > 0]
    if not rows:
        return None
    rows.sort(
        key=lambda r: (r["refunded_qty"], r["refund_amount"]), reverse=True
    )
    return rows[0]


# --------------------------------------------------------------------------- #
# Profit & loss
# --------------------------------------------------------------------------- #
def get_profit_loss(start=None, end=None):
    """Estimated profit and loss statement for a date range."""
    session = get_session()
    try:
        bill_query = session.query(
            func.coalesce(func.sum(Bill.total), 0.0),
            func.count(Bill.id),
        )
        bill_query = _apply_range(bill_query, Bill.created_at, start, end)
        gross_sales, bill_count = bill_query.one()

        gst_query = session.query(func.coalesce(func.sum(Bill.tax), 0.0))
        gst_query = _apply_range(gst_query, Bill.created_at, start, end)
        gst_collected = gst_query.scalar() or 0.0

        purchase_query = session.query(
            func.coalesce(func.sum(Purchase.total), 0.0),
            func.count(Purchase.id),
            func.coalesce(func.sum(Purchase.tax), 0.0),
        )
        purchase_query = _apply_range(
            purchase_query, Purchase.created_at, start, end
        )
        purchase_total, purchase_count, purchase_tax = purchase_query.one()

        receivable_query = session.query(
            func.coalesce(func.sum(Bill.total - Bill.paid), 0.0)
        )
        receivable_query = _apply_range(
            receivable_query, Bill.created_at, start, end
        )
        receivable = receivable_query.scalar() or 0.0

        payable_query = session.query(
            func.coalesce(func.sum(Purchase.total - Purchase.paid), 0.0)
        )
        payable_query = _apply_range(
            payable_query, Purchase.created_at, start, end
        )
        payable = payable_query.scalar() or 0.0

        refund_query = session.query(
            func.coalesce(func.sum(Refund.amount), 0.0),
            func.count(Refund.id),
        )
        refund_query = _apply_range(refund_query, Refund.created_at, start, end)
        refund_total, refund_count = refund_query.one()

        cogs_query = (
            session.query(
                func.coalesce(
                    func.sum(BillItem.quantity * func.coalesce(Product.purchase_price, 0.0)),
                    0.0,
                )
            )
            .join(Bill, Bill.id == BillItem.bill_id)
            .outerjoin(Product, Product.id == BillItem.product_id)
        )
        cogs_query = _apply_range(cogs_query, Bill.created_at, start, end)
        cost_of_goods = cogs_query.scalar() or 0.0

        returned_query = (
            session.query(
                func.coalesce(
                    func.sum(RefundItem.quantity * RefundItem.unit_cost), 0.0
                )
            )
            .join(Refund, Refund.id == RefundItem.refund_id)
        )
        returned_query = _apply_range(returned_query, Refund.created_at, start, end)
        returned_cost = returned_query.scalar() or 0.0

        gross_sales = float(gross_sales or 0.0)
        refund_total = float(refund_total or 0.0)
        cost_of_goods = float(cost_of_goods or 0.0)
        returned_cost = float(returned_cost or 0.0)

        net_revenue = gross_sales - refund_total
        net_cost = cost_of_goods - returned_cost
        gross_profit = net_revenue - net_cost
        margin = (gross_profit / net_revenue * 100.0) if net_revenue else 0.0

        return {
            "gross_sales": gross_sales,
            "refunds": refund_total,
            "net_revenue": net_revenue,
            "cost_of_goods": cost_of_goods,
            "returned_cost": returned_cost,
            "net_cost": net_cost,
            "gross_profit": gross_profit,
            "net_profit": gross_profit,
            "margin": margin,
            "bill_count": int(bill_count or 0),
            "refund_count": int(refund_count or 0),
            "gst_collected": float(gst_collected or 0.0),
            "purchase_total": float(purchase_total or 0.0),
            "purchase_count": int(purchase_count or 0),
            "gst_paid": float(purchase_tax or 0.0),
            "net_gst": float((gst_collected or 0.0) - (purchase_tax or 0.0)),
            "receivable": float(receivable or 0.0),
            "payable": float(payable or 0.0),
        }
    finally:
        session.close()


def get_customer_sales(start=None, end=None, limit=10):
    """Customers ranked by revenue for a date range."""
    session = get_session()
    try:
        query = session.query(
            func.coalesce(Bill.customer_name, "Walk-in Customer"),
            func.count(Bill.id),
            func.coalesce(func.sum(Bill.total), 0.0),
        )
        query = _apply_range(query, Bill.created_at, start, end)
        rows = (
            query.group_by(func.coalesce(Bill.customer_name, "Walk-in Customer"))
            .order_by(func.sum(Bill.total).desc())
            .limit(limit)
            .all()
        )
        return [
            {"customer_name": name, "bills": int(count or 0),
             "revenue": float(revenue or 0.0)}
            for name, count, revenue in rows
        ]
    finally:
        session.close()
