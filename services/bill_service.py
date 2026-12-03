"""Bill repository: all database access for bills lives here.

The UI never touches SQLAlchemy directly. Every function returns plain
data-transfer objects (DTOs) so the widgets can hold on to a bill after the
database session has been closed.
"""

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.orm import joinedload

from database.database import get_session
from database.models import Bill, BillItem, Party, Payment, Product, Refund


@dataclass
class BillItemDTO:
    product_id: int | None
    product_name: str
    quantity: int
    price: float
    line_total: float


@dataclass
class BillDTO:
    id: int | None
    bill_number: str
    customer_name: str
    customer_phone: str
    created_at: datetime | None
    subtotal: float
    total: float
    tax: float = 0.0
    discount: float = 0.0
    paid: float = 0.0
    payment_mode: str = "Cash"
    party_id: int | None = None
    notes: str = ""
    items: list[BillItemDTO] = field(default_factory=list)

    @property
    def due(self):
        return max((self.total or 0.0) - (self.paid or 0.0), 0.0)


def _to_dto(bill):
    items = [
        BillItemDTO(
            product_id=item.product_id,
            product_name=item.product_name,
            quantity=item.quantity,
            price=item.price,
            line_total=item.line_total,
        )
        for item in bill.items
    ]
    return BillDTO(
        id=bill.id,
        bill_number=bill.bill_number,
        customer_name=bill.customer_name or "Walk-in Customer",
        customer_phone=bill.customer_phone or "",
        created_at=bill.created_at,
        subtotal=bill.subtotal,
        total=bill.total,
        tax=bill.tax or 0.0,
        discount=bill.discount or 0.0,
        paid=bill.paid or 0.0,
        payment_mode=bill.payment_mode or "Cash",
        party_id=bill.party_id,
        notes=bill.notes or "",
        items=items,
    )


def generate_bill_number(session):
    """Sequential, human friendly bill number: INV-00001."""
    from services.settings_service import get_template

    prefix = get_template().get("prefix") or "INV-"
    last = session.query(Bill).order_by(Bill.id.desc()).first()
    next_id = (last.id + 1) if last else 1
    return f"{prefix}{next_id:05d}"


def create_bill(customer_name, customer_phone, items, party_id=None,
                discount=0.0, tax=None, paid=None, payment_mode="Cash",
                notes=""):
    """Persist a bill, deduct stock and return a BillDTO.

    `items` is a list of dicts: {product_id, product_name, quantity, price,
    gst_percent}. The GST percent is optional and defaults to zero.
    """
    session = get_session()
    try:
        if not items:
            raise ValueError("Cannot create a bill without any items.")

        party = (
            session.query(Party).filter(Party.id == party_id).first()
            if party_id
            else None
        )
        customer_name = (customer_name or "").strip()
        if party:
            customer_name = customer_name or party.name
            customer_phone = customer_phone or party.phone or ""
        customer_phone = (customer_phone or "").strip()

        bill = Bill(
            bill_number=generate_bill_number(session),
            party_id=party.id if party else None,
            customer_name=customer_name or "Walk-in Customer",
            customer_phone=customer_phone,
            subtotal=0.0,
            tax=0.0,
            discount=float(discount or 0.0),
            total=0.0,
            paid=0.0,
            payment_mode=payment_mode or "Cash",
            notes=(notes or "").strip(),
        )

        subtotal = 0.0
        computed_tax = 0.0
        for row in items:
            quantity = int(row["quantity"])
            price = float(row["price"])
            gst_percent = float(row.get("gst_percent") or 0.0)
            line_total = quantity * price
            subtotal += line_total
            computed_tax += line_total * gst_percent / 100.0

            bill.items.append(
                BillItem(
                    product_id=row.get("product_id"),
                    product_name=row["product_name"],
                    quantity=quantity,
                    price=price,
                    line_total=line_total,
                )
            )

            product_id = row.get("product_id")
            if product_id:
                product = (
                    session.query(Product).filter(Product.id == product_id).first()
                )
                if product:
                    product.stock_quantity = max(
                        0, (product.stock_quantity or 0) - quantity
                    )

        if tax is None:
            tax = computed_tax
        bill.tax = float(tax or 0.0)
        bill.subtotal = subtotal
        bill.total = max(
            0.0, subtotal + bill.tax - bill.discount
        )
        if paid is None:
            paid = 0.0 if (payment_mode or "Cash") == "Credit" else bill.total
        bill.paid = float(paid or 0.0)

        session.add(bill)
        session.commit()
        session.refresh(bill)
        return _to_dto(bill)
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_all_bills(limit=None):
    session = get_session()
    try:
        query = (
            session.query(Bill)
            .options(joinedload(Bill.items))
            .order_by(Bill.id.desc())
        )
        if limit:
            query = query.limit(limit)
        return [_to_dto(b) for b in query.all()]
    finally:
        session.close()


def get_bill(bill_id):
    session = get_session()
    try:
        bill = (
            session.query(Bill)
            .options(joinedload(Bill.items))
            .filter(Bill.id == bill_id)
            .first()
        )
        return _to_dto(bill) if bill else None
    finally:
        session.close()


def delete_bill(bill_id):
    """Delete a bill and put its quantities back into stock."""
    session = get_session()
    try:
        bill = session.query(Bill).filter(Bill.id == bill_id).first()
        if not bill:
            return
        if session.query(Refund).filter(Refund.bill_id == bill_id).first():
            raise ValueError(
                "This bill has refunds/returns attached. Delete those first."
            )
        for item in bill.items:
            if item.product_id:
                product = (
                    session.query(Product)
                    .filter(Product.id == item.product_id)
                    .first()
                )
                if product:
                    product.stock_quantity = (
                        product.stock_quantity or 0
                    ) + item.quantity
        session.query(Payment).filter(
            Payment.kind == "sale", Payment.ref_id == bill_id
        ).delete(synchronize_session=False)
        session.delete(bill)
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
