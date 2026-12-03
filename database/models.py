from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from database.database import Base


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)

    products = relationship("Product", back_populates="category")


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), nullable=False)
    barcode = Column(String(50), unique=True, nullable=True)
    hsn_code = Column(String(20), nullable=True)

    price = Column(Float, nullable=False, default=0.0)
    purchase_price = Column(Float, nullable=True, default=0.0)
    gst_percent = Column(Float, nullable=True, default=0.0)

    stock_quantity = Column(Integer, default=0)
    reorder_level = Column(Integer, default=5)
    unit = Column(String(20), default="pcs")

    category_id = Column(Integer, ForeignKey("categories.id"), nullable=True)
    category = relationship("Category", back_populates="products")

    is_active = Column(Boolean, default=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    def __repr__(self):
        return f"<Product(id={self.id}, name='{self.name}', stock={self.stock_quantity})>"


class Setting(Base):
    """Simple key/value store used for the customisable bill template."""

    __tablename__ = "settings"

    key = Column(String(50), primary_key=True)
    value = Column(String(2000), nullable=True)

    def __repr__(self):
        return f"<Setting(key='{self.key}')>"


class Party(Base):
    """A customer or supplier."""

    __tablename__ = "parties"

    id = Column(Integer, primary_key=True, index=True)
    kind = Column(String(20), nullable=False, default="customer", index=True)
    name = Column(String(150), nullable=False, index=True)
    phone = Column(String(30), nullable=True, default="")
    address = Column(String(500), nullable=True, default="")
    gstin = Column(String(30), nullable=True, default="")

    bills = relationship("Bill", back_populates="party")
    purchases = relationship("Purchase", back_populates="party")

    def __repr__(self):
        return f"<Party(id={self.id}, kind='{self.kind}', name='{self.name}')>"


class Bill(Base):
    __tablename__ = "bills"

    id = Column(Integer, primary_key=True, index=True)
    bill_number = Column(String(50), unique=True, nullable=False, index=True)
    party_id = Column(Integer, ForeignKey("parties.id"), nullable=True)
    customer_name = Column(String(150), nullable=True, default="Walk-in Customer")
    customer_phone = Column(String(30), nullable=True, default="")

    subtotal = Column(Float, nullable=False, default=0.0)
    tax = Column(Float, nullable=False, default=0.0)
    discount = Column(Float, nullable=False, default=0.0)
    total = Column(Float, nullable=False, default=0.0)
    paid = Column(Float, nullable=False, default=0.0)
    payment_mode = Column(String(20), nullable=True, default="Cash")
    notes = Column(String(500), nullable=True, default="")

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    party = relationship("Party", back_populates="bills")
    items = relationship(
        "BillItem", back_populates="bill", cascade="all, delete-orphan"
    )
    refunds = relationship("Refund", back_populates="bill")

    def __repr__(self):
        return f"<Bill(id={self.id}, number='{self.bill_number}', total={self.total})>"


class BillItem(Base):
    __tablename__ = "bill_items"

    id = Column(Integer, primary_key=True, index=True)
    bill_id = Column(Integer, ForeignKey("bills.id"), nullable=False)

    product_id = Column(Integer, ForeignKey("products.id"), nullable=True)
    product_name = Column(String(150), nullable=False)

    quantity = Column(Integer, nullable=False, default=1)
    price = Column(Float, nullable=False, default=0.0)
    line_total = Column(Float, nullable=False, default=0.0)

    bill = relationship("Bill", back_populates="items")

    def __repr__(self):
        return f"<BillItem(name='{self.product_name}', qty={self.quantity})>"


class Purchase(Base):
    """Stock purchased from a supplier."""

    __tablename__ = "purchases"

    id = Column(Integer, primary_key=True, index=True)
    purchase_number = Column(String(50), unique=True, nullable=False, index=True)
    party_id = Column(Integer, ForeignKey("parties.id"), nullable=True)

    subtotal = Column(Float, nullable=False, default=0.0)
    tax = Column(Float, nullable=False, default=0.0)
    discount = Column(Float, nullable=False, default=0.0)
    total = Column(Float, nullable=False, default=0.0)
    paid = Column(Float, nullable=False, default=0.0)
    payment_mode = Column(String(20), nullable=True, default="Cash")
    reference = Column(String(100), nullable=True, default="")
    notes = Column(String(500), nullable=True, default="")

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    party = relationship("Party", back_populates="purchases")
    items = relationship(
        "PurchaseItem", back_populates="purchase", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Purchase(id={self.id}, number='{self.purchase_number}')>"


class PurchaseItem(Base):
    __tablename__ = "purchase_items"

    id = Column(Integer, primary_key=True, index=True)
    purchase_id = Column(Integer, ForeignKey("purchases.id"), nullable=False)

    product_id = Column(Integer, ForeignKey("products.id"), nullable=True)
    product_name = Column(String(150), nullable=False)

    quantity = Column(Integer, nullable=False, default=1)
    cost = Column(Float, nullable=False, default=0.0)
    gst_percent = Column(Float, nullable=False, default=0.0)
    line_total = Column(Float, nullable=False, default=0.0)

    purchase = relationship("Purchase", back_populates="items")

    def __repr__(self):
        return f"<PurchaseItem(name='{self.product_name}', qty={self.quantity})>"


class Payment(Base):
    """A payment received against a bill or paid against a purchase."""

    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    kind = Column(String(20), nullable=False, index=True)  # sale / purchase
    ref_id = Column(Integer, nullable=False, index=True)
    amount = Column(Float, nullable=False, default=0.0)
    mode = Column(String(20), nullable=True, default="Cash")
    note = Column(String(300), nullable=True, default="")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self):
        return f"<Payment(kind='{self.kind}', ref={self.ref_id}, amount={self.amount})>"


class Refund(Base):
    """A customer return / refund, optionally linked to the original bill."""

    __tablename__ = "refunds"

    id = Column(Integer, primary_key=True, index=True)
    refund_number = Column(String(50), unique=True, nullable=False, index=True)
    bill_id = Column(Integer, ForeignKey("bills.id"), nullable=True)
    bill_number = Column(String(50), nullable=True)

    customer_name = Column(String(150), nullable=True, default="Walk-in Customer")
    customer_phone = Column(String(30), nullable=True, default="")

    refund_type = Column(String(20), nullable=False, default="Refund")
    reason = Column(String(500), nullable=True, default="")
    amount = Column(Float, nullable=False, default=0.0)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    bill = relationship("Bill", back_populates="refunds")
    items = relationship(
        "RefundItem", back_populates="refund", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Refund(id={self.id}, number='{self.refund_number}', amount={self.amount})>"


class RefundItem(Base):
    __tablename__ = "refund_items"

    id = Column(Integer, primary_key=True, index=True)
    refund_id = Column(Integer, ForeignKey("refunds.id"), nullable=False)
    bill_item_id = Column(Integer, ForeignKey("bill_items.id"), nullable=True)

    product_id = Column(Integer, ForeignKey("products.id"), nullable=True)
    product_name = Column(String(150), nullable=False)

    quantity = Column(Integer, nullable=False, default=1)
    price = Column(Float, nullable=False, default=0.0)
    line_total = Column(Float, nullable=False, default=0.0)
    unit_cost = Column(Float, nullable=False, default=0.0)

    refund = relationship("Refund", back_populates="items")

    def __repr__(self):
        return f"<RefundItem(name='{self.product_name}', qty={self.quantity})>"