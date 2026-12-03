"""Refunds and product returns.

A refund records what came back and puts the quantity straight back into
stock. Items are linked to the original bill line so the same quantity cannot
be returned twice.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from sqlalchemy import func
from sqlalchemy.orm import joinedload

from database.database import get_session
from database.models import Bill, BillItem, Product, Refund, RefundItem

REFUND_TYPES = ["Refund", "Return"]


@dataclass
class RefundItemDTO:
    product_id: int | None
    product_name: str
    quantity: int
    price: float
    line_total: float
    unit_cost: float = 0.0


@dataclass
class RefundDTO:
    id: int | None
    refund_number: str
    bill_id: int | None
    bill_number: str
    customer_name: str
    customer_phone: str
    refund_type: str
    reason: str
    amount: float
    created_at: datetime | None
    items: list[RefundItemDTO] = field(default_factory=list)


def _to_dto(refund):
    return RefundDTO(
        id=refund.id,
        refund_number=refund.refund_number,
        bill_id=refund.bill_id,
        bill_number=refund.bill_number or "-",
        customer_name=refund.customer_name or "Walk-in Customer",
        customer_phone=refund.customer_phone or "",
        refund_type=refund.refund_type or "Refund",
        reason=refund.reason or "",
        amount=refund.amount or 0.0,
        created_at=refund.created_at,
        items=[
            RefundItemDTO(
                product_id=item.product_id,
                product_name=item.product_name,
                quantity=item.quantity,
                price=item.price,
                line_total=item.line_total,
                unit_cost=item.unit_cost or 0.0,
            )
            for item in refund.items
        ],
    )


def _apply_range(query, start=None, end=None):
    if start is not None:
        start_dt = (
            start if isinstance(start, datetime) else datetime.combine(start, time.min)
        )
        query = query.filter(Refund.created_at >= start_dt)
    if end is not None:
        if isinstance(end, datetime):
            end_dt = end
        else:
            end_dt = datetime.combine(end, time.min) + timedelta(days=1)
        query = query.filter(Refund.created_at < end_dt)
    return query


def generate_refund_number(session):
    last = session.query(Refund).order_by(Refund.id.desc()).first()
    next_id = (last.id + 1) if last else 1
    return f"RFD-{next_id:05d}"


def get_refundable_items(bill_id):
    """Bill lines that still have quantity available to return."""
    session = get_session()
    try:
        bill = (
            session.query(Bill)
            .options(joinedload(Bill.items))
            .filter(Bill.id == bill_id)
            .first()
        )
        if not bill:
            return []

        item_ids = [item.id for item in bill.items]
        refunded = {}
        if item_ids:
            rows = (
                session.query(
                    RefundItem.bill_item_id, func.sum(RefundItem.quantity)
                )
                .filter(RefundItem.bill_item_id.in_(item_ids))
                .group_by(RefundItem.bill_item_id)
                .all()
            )
            refunded = {row[0]: int(row[1] or 0) for row in rows}

        products = {
            p.id: p
            for p in session.query(Product)
            .filter(Product.id.in_([i.product_id for i in bill.items if i.product_id]))
            .all()
        } if any(i.product_id for i in bill.items) else {}

        items = []
        for item in bill.items:
            already = refunded.get(item.id, 0)
            remaining = int(item.quantity or 0) - already
            if remaining <= 0:
                continue
            product = products.get(item.product_id)
            items.append(
                {
                    "bill_item_id": item.id,
                    "product_id": item.product_id,
                    "product_name": item.product_name,
                    "sold_quantity": int(item.quantity or 0),
                    "already_returned": already,
                    "remaining_quantity": remaining,
                    "price": float(item.price or 0.0),
                    "unit_cost": float(product.purchase_price or 0.0)
                    if product
                    else 0.0,
                    "unit": (product.unit if product else "pcs") or "pcs",
                }
            )
        return items
    finally:
        session.close()


def create_refund(bill_id, items, refund_type="Refund", reason=""):
    """Persist a refund, restock the returned quantity and return a DTO.

    ``items`` is a list of dicts: ``{bill_item_id, quantity}``.
    """
    session = get_session()
    try:
        bill = (
            session.query(Bill)
            .options(joinedload(Bill.items))
            .filter(Bill.id == bill_id)
            .first()
        )
        if not bill:
            raise ValueError("Bill not found.")

        wanted = {}
        for row in items or []:
            bill_item_id = row.get("bill_item_id")
            quantity = int(row.get("quantity") or 0)
            if not bill_item_id or quantity <= 0:
                continue
            wanted[bill_item_id] = wanted.get(bill_item_id, 0) + quantity

        if not wanted:
            raise ValueError("Select at least one item and quantity to return.")

        bill_items = {item.id: item for item in bill.items}

        refunded_rows = (
            session.query(RefundItem.bill_item_id, func.sum(RefundItem.quantity))
            .filter(RefundItem.bill_item_id.in_(list(wanted.keys())))
            .group_by(RefundItem.bill_item_id)
            .all()
        )
        already_refunded = {row[0]: int(row[1] or 0) for row in refunded_rows}

        refund = Refund(
            refund_number=generate_refund_number(session),
            bill_id=bill.id,
            bill_number=bill.bill_number,
            customer_name=bill.customer_name or "Walk-in Customer",
            customer_phone=bill.customer_phone or "",
            refund_type=(refund_type or "Refund").strip() or "Refund",
            reason=(reason or "").strip(),
            amount=0.0,
        )

        total = 0.0
        for bill_item_id, quantity in wanted.items():
            bill_item = bill_items.get(bill_item_id)
            if not bill_item:
                raise ValueError("One of the selected items is not part of this bill.")

            available = int(bill_item.quantity or 0) - already_refunded.get(
                bill_item_id, 0
            )
            if quantity > available:
                raise ValueError(
                    f"Cannot return {quantity} of '{bill_item.product_name}'. "
                    f"Only {max(0, available)} available."
                )

            product = (
                session.query(Product)
                .filter(Product.id == bill_item.product_id)
                .first()
                if bill_item.product_id
                else None
            )
            unit_cost = float(product.purchase_price or 0.0) if product else 0.0
            price = float(bill_item.price or 0.0)
            line_total = quantity * price
            total += line_total

            refund.items.append(
                RefundItem(
                    bill_item_id=bill_item.id,
                    product_id=bill_item.product_id,
                    product_name=bill_item.product_name,
                    quantity=quantity,
                    price=price,
                    line_total=line_total,
                    unit_cost=unit_cost,
                )
            )

            if product:
                product.stock_quantity = (product.stock_quantity or 0) + quantity

        refund.amount = total
        session.add(refund)
        session.commit()
        session.refresh(refund)
        return _to_dto(refund)
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_all_refunds(start=None, end=None, limit=None):
    session = get_session()
    try:
        query = session.query(Refund).options(joinedload(Refund.items))
        query = _apply_range(query, start, end)
        query = query.order_by(Refund.id.desc())
        if limit:
            query = query.limit(limit)
        return [_to_dto(row) for row in query.all()]
    finally:
        session.close()


def get_refund(refund_id):
    session = get_session()
    try:
        refund = (
            session.query(Refund)
            .options(joinedload(Refund.items))
            .filter(Refund.id == refund_id)
            .first()
        )
        return _to_dto(refund) if refund else None
    finally:
        session.close()


def delete_refund(refund_id):
    """Remove a refund and take the returned quantity back out of stock."""
    session = get_session()
    try:
        refund = (
            session.query(Refund)
            .options(joinedload(Refund.items))
            .filter(Refund.id == refund_id)
            .first()
        )
        if not refund:
            return
        for item in refund.items:
            if not item.product_id:
                continue
            product = (
                session.query(Product).filter(Product.id == item.product_id).first()
            )
            if product:
                product.stock_quantity = max(
                    0, (product.stock_quantity or 0) - item.quantity
                )
        session.delete(refund)
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
