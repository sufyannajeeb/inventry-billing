"""Customers and suppliers, with their outstanding balances."""

from dataclasses import dataclass

from sqlalchemy import func

from database.database import get_session
from database.models import Bill, Party, Purchase


@dataclass
class PartyDTO:
    id: int
    kind: str
    name: str
    phone: str = ""
    address: str = ""
    gstin: str = ""
    due: float = 0.0


def _dto(party, due=0.0):
    return PartyDTO(
        id=party.id,
        kind=party.kind,
        name=party.name,
        phone=party.phone or "",
        address=party.address or "",
        gstin=party.gstin or "",
        due=float(due or 0.0),
    )


def _due_by_party(session, kind):
    if kind == "customer":
        query = session.query(
            Bill.party_id,
            func.coalesce(func.sum(Bill.total - Bill.paid), 0.0),
        )
    else:
        query = session.query(
            Purchase.party_id,
            func.coalesce(func.sum(Purchase.total - Purchase.paid), 0.0),
        )
    return {
        party_id: float(total or 0.0)
        for party_id, total in query.group_by("party_id").all()
        if party_id is not None
    }


def get_parties(kind, search=None):
    session = get_session()
    try:
        query = session.query(Party).filter(Party.kind == kind)
        if search:
            like = f"%{search.strip()}%"
            query = query.filter(
                Party.name.ilike(like)
                | Party.phone.ilike(like)
                | Party.gstin.ilike(like)
            )
        parties = query.order_by(Party.name).all()
        dues = _due_by_party(session, kind)
        return [_dto(party, dues.get(party.id, 0.0)) for party in parties]
    finally:
        session.close()


def get_party(party_id):
    session = get_session()
    try:
        party = session.query(Party).filter(Party.id == party_id).first()
        if not party:
            return None
        dues = _due_by_party(session, party.kind)
        return _dto(party, dues.get(party.id, 0.0))
    finally:
        session.close()


def find_party(kind, name):
    text = (name or "").strip().casefold()
    if not text:
        return None
    session = get_session()
    try:
        party = (
            session.query(Party)
            .filter(Party.kind == kind, func.lower(Party.name) == text)
            .first()
        )
        return _dto(party) if party else None
    finally:
        session.close()


def resolve_party(kind, name, phone="", gstin="", address=""):
    """Return an existing party id for a name, creating or filling it in."""
    text = (name or "").strip()
    if not text or text.casefold() == "walk-in":
        return None

    session = get_session()
    try:
        party = (
            session.query(Party)
            .filter(Party.kind == kind, func.lower(Party.name) == text.casefold())
            .first()
        )
        if party:
            for attribute, value in (
                ("phone", phone), ("gstin", gstin), ("address", address)
            ):
                if value and not (getattr(party, attribute) or "").strip():
                    setattr(party, attribute, str(value).strip())
            session.commit()
            return party.id

        party = Party(
            kind=kind,
            name=text,
            phone=(phone or "").strip(),
            address=(address or "").strip(),
            gstin=(gstin or "").strip(),
        )
        session.add(party)
        session.commit()
        return party.id
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def add_party(kind, name, phone="", address="", gstin=""):
    session = get_session()
    try:
        name = (name or "").strip()
        if not name:
            raise ValueError("Name is required.")
        existing = (
            session.query(Party)
            .filter(Party.kind == kind, func.lower(Party.name) == name.casefold())
            .first()
        )
        if existing:
            raise ValueError(f"That {kind} already exists.")
        party = Party(
            kind=kind,
            name=name,
            phone=(phone or "").strip(),
            address=(address or "").strip(),
            gstin=(gstin or "").strip(),
        )
        session.add(party)
        session.commit()
        return party.id
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def update_party(party_id, name, phone="", address="", gstin=""):
    session = get_session()
    try:
        party = session.query(Party).filter(Party.id == party_id).first()
        if not party:
            raise ValueError("Record not found.")
        name = (name or "").strip()
        if not name:
            raise ValueError("Name is required.")
        party.name = name
        party.phone = (phone or "").strip()
        party.address = (address or "").strip()
        party.gstin = (gstin or "").strip()
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def delete_party(party_id):
    session = get_session()
    try:
        party = session.query(Party).filter(Party.id == party_id).first()
        if not party:
            return
        linked = (
            session.query(Bill.id).filter(Bill.party_id == party_id).first()
            or session.query(Purchase.id)
            .filter(Purchase.party_id == party_id)
            .first()
        )
        if linked:
            raise ValueError(
                "This record has bills or purchases attached and cannot be deleted."
            )
        session.delete(party)
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
