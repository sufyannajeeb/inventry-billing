"""Stock purchases from suppliers."""

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.orm import joinedload

from database.database import get_session
from database.models import Party, Payment, Product, Purchase, PurchaseItem


@dataclass
class PurchaseItemDTO:
    product_id: int | None
    product_name: str
    quantity: int
    cost: float
    gst_percent: float
    line_total: float


@dataclass
class PurchaseDTO:
    id: int | None
    purchase_number: str
    supplier_name: str
    reference: str
    created_at: datetime | None
    subtotal: float
    tax: float
    discount: float
    total: float
    paid: float
    payment_mode: str
    notes: str = ""
    party_id: int | None = None
    items: list[PurchaseItemDTO] = field(default_factory=list)

    @property
    def due(self):
        return max((self.total or 0.0) - (self.paid or 0.0), 0.0)


def _to_dto(purchase):
    return PurchaseDTO(
        id=purchase.id,
        purchase_number=purchase.purchase_number,
        supplier_name=purchase.party.name if purchase.party else "Supplier",
        reference=purchase.reference or "",
        created_at=purchase.created_at,
        subtotal=purchase.subtotal or 0.0,
        tax=purchase.tax or 0.0,
        discount=purchase.discount or 0.0,
        total=purchase.total or 0.0,
        paid=purchase.paid or 0.0,
        payment_mode=purchase.payment_mode or "Cash",
        notes=purchase.notes or "",
        party_id=purchase.party_id,
        items=[
            PurchaseItemDTO(
                product_id=item.product_id,
                product_name=item.product_name,
                quantity=item.quantity,
                cost=item.cost,
                gst_percent=item.gst_percent or 0.0,
                line_total=item.line_total,
            )
            for item in purchase.items
        ],
    )


def generate_purchase_number(session):
    last = session.query(Purchase).order_by(Purchase.id.desc()).first()
    next_id = (last.id + 1) if last else 1
    return f"PUR-{next_id:05d}"


def create_purchase(supplier_id, reference, items, discount=0.0, tax=None,
                    paid=None, payment_mode="Cash", notes=""):
    """Record a purchase, add the quantities to stock and update cost price."""
    session = get_session()
    try:
        if not items:
            raise ValueError("Add at least one item first.")
        supplier = (
            session.query(Party).filter(Party.id == supplier_id).first()
            if supplier_id
            else None
        )
        if not supplier:
            raise ValueError("Select a supplier first.")

        purchase = Purchase(
            purchase_number=generate_purchase_number(session),
            party_id=supplier.id,
            subtotal=0.0,
            tax=0.0,
            discount=float(discount or 0.0),
            total=0.0,
            paid=0.0,
            payment_mode=payment_mode or "Cash",
            reference=(reference or "").strip(),
            notes=(notes or "").strip(),
        )

        subtotal = 0.0
        computed_tax = 0.0
        for row in items:
            quantity = int(row["quantity"])
            cost = float(row["cost"])
            gst_percent = float(row.get("gst_percent") or 0.0)
            line_total = quantity * cost
            subtotal += line_total
            computed_tax += line_total * gst_percent / 100.0

            purchase.items.append(
                PurchaseItem(
                    product_id=row.get("product_id"),
                    product_name=row["product_name"],
                    quantity=quantity,
                    cost=cost,
                    gst_percent=gst_percent,
                    line_total=line_total,
                )
            )

            product_id = row.get("product_id")
            if product_id:
                product = (
                    session.query(Product).filter(Product.id == product_id).first()
                )
                if product:
                    product.stock_quantity = (
                        product.stock_quantity or 0
                    ) + quantity
                    product.purchase_price = cost

        if tax is None:
            tax = computed_tax
        purchase.tax = float(tax or 0.0)
        purchase.subtotal = subtotal
        purchase.total = max(0.0, subtotal + purchase.tax - purchase.discount)
        if paid is None:
            paid = 0.0 if (payment_mode or "Cash") == "Credit" else purchase.total
        purchase.paid = float(paid or 0.0)

        session.add(purchase)
        session.commit()
        session.refresh(purchase)
        return _to_dto(purchase)
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_all_purchases(limit=None):
    session = get_session()
    try:
        query = (
            session.query(Purchase)
            .options(joinedload(Purchase.items), joinedload(Purchase.party))
            .order_by(Purchase.id.desc())
        )
        if limit:
            query = query.limit(limit)
        return [_to_dto(row) for row in query.all()]
    finally:
        session.close()


def get_purchase(purchase_id):
    session = get_session()
    try:
        purchase = (
            session.query(Purchase)
            .options(joinedload(Purchase.items), joinedload(Purchase.party))
            .filter(Purchase.id == purchase_id)
            .first()
        )
        return _to_dto(purchase) if purchase else None
    finally:
        session.close()


def delete_purchase(purchase_id):
    """Remove a purchase and take its quantities back out of stock."""
    session = get_session()
    try:
        purchase = (
            session.query(Purchase)
            .options(joinedload(Purchase.items))
            .filter(Purchase.id == purchase_id)
            .first()
        )
        if not purchase:
            return
        for item in purchase.items:
            if not item.product_id:
                continue
            product = (
                session.query(Product).filter(Product.id == item.product_id).first()
            )
            if product:
                product.stock_quantity = max(
                    0, (product.stock_quantity or 0) - item.quantity
                )
        session.query(Payment).filter(
            Payment.kind == "purchase", Payment.ref_id == purchase_id
        ).delete(synchronize_session=False)
        session.delete(purchase)
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
