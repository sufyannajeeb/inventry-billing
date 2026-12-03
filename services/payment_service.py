"""Customer receivables, supplier payables and payment history."""

from dataclasses import dataclass
from datetime import datetime

from database.database import get_session
from database.models import Bill, Party, Payment, Purchase


@dataclass
class OutstandingDTO:
    id: int
    kind: str
    party_id: int | None
    party_name: str
    reference: str
    created_at: datetime | None
    total: float
    paid: float

    @property
    def due(self):
        return max((self.total or 0.0) - (self.paid or 0.0), 0.0)


@dataclass
class PaymentDTO:
    id: int
    kind: str
    reference: str
    amount: float
    mode: str
    note: str
    created_at: datetime | None


def _target(kind):
    return Bill if kind == "sale" else Purchase


def get_outstanding(kind, party_id=None):
    session = get_session()
    try:
        model = _target(kind)
        query = (
            session.query(model)
            .outerjoin(Party, Party.id == model.party_id)
            .filter(model.total > model.paid + 0.004)
        )
        if party_id:
            query = query.filter(model.party_id == party_id)
        rows = query.order_by(model.created_at.desc(), model.id.desc()).all()

        results = []
        for row in rows:
            if kind == "sale":
                party_name = row.party.name if row.party else row.customer_name
                reference = row.bill_number
            else:
                party_name = row.party.name if row.party else "Supplier"
                reference = row.purchase_number
            results.append(
                OutstandingDTO(
                    id=row.id,
                    kind=kind,
                    party_id=row.party_id,
                    party_name=party_name or "Walk-in Customer",
                    reference=reference,
                    created_at=row.created_at,
                    total=row.total or 0.0,
                    paid=row.paid or 0.0,
                )
            )
        return results
    finally:
        session.close()


def total_outstanding(kind):
    return sum(row.due for row in get_outstanding(kind))


def record_payment(kind, ref_id, amount, mode="Cash", note=""):
    session = get_session()
    try:
        model = _target(kind)
        target = session.query(model).filter(model.id == ref_id).first()
        if not target:
            raise ValueError("Bill or purchase not found.")
        amount = float(amount or 0.0)
        if amount <= 0:
            raise ValueError("Enter a valid payment amount.")
        target.paid = float(target.paid or 0.0) + amount
        if kind == "sale":
            target.payment_mode = mode or target.payment_mode or "Cash"
        session.add(
            Payment(
                kind=kind,
                ref_id=ref_id,
                amount=amount,
                mode=mode or "Cash",
                note=(note or "").strip(),
            )
        )
        session.commit()
        return amount
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def set_due(kind, ref_id, new_due, note="Due adjusted manually"):
    session = get_session()
    try:
        model = _target(kind)
        target = session.query(model).filter(model.id == ref_id).first()
        if not target:
            raise ValueError("Bill or purchase not found.")
        new_due = float(new_due or 0.0)
        if new_due < 0:
            raise ValueError("Due cannot be negative.")
        if new_due > float(target.total or 0.0) + 0.004:
            raise ValueError("Due cannot be greater than the total.")
        old_paid = float(target.paid or 0.0)
        new_paid = float(target.total or 0.0) - new_due
        target.paid = new_paid
        difference = new_paid - old_paid
        session.add(
            Payment(
                kind=kind,
                ref_id=ref_id,
                amount=difference,
                mode="Adjustment",
                note=(note or "").strip(),
            )
        )
        session.commit()
        return new_due
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_payment_history(limit=200):
    session = get_session()
    try:
        rows = (
            session.query(Payment)
            .order_by(Payment.id.desc())
            .limit(limit)
            .all()
        )
        results = []
        for row in rows:
            reference = "-"
            if row.kind == "sale":
                bill = session.query(Bill).filter(Bill.id == row.ref_id).first()
                reference = bill.bill_number if bill else "-"
            else:
                purchase = (
                    session.query(Purchase)
                    .filter(Purchase.id == row.ref_id)
                    .first()
                )
                reference = purchase.purchase_number if purchase else "-"
            results.append(
                PaymentDTO(
                    id=row.id,
                    kind=row.kind,
                    reference=reference,
                    amount=row.amount or 0.0,
                    mode=row.mode or "Cash",
                    note=row.note or "",
                    created_at=row.created_at,
                )
            )
        return results
    finally:
        session.close()
