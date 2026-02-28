from sqlalchemy import Column, Integer, String, DateTime, Float, ForeignKey, func
from sqlalchemy.orm import relationship
from database import Base


class SalesTransaction(Base):
    __tablename__ = "sales_transaction"

    id = Column(Integer, primary_key=True, index=True)
    invoice_no = Column(String(100), nullable=False, index=True)
    invoice_date = Column(DateTime(timezone=True), server_default=func.now())
    customer_id = Column(Integer, ForeignKey("customers.customer_id"), nullable=False, index=True)
    net_amount = Column(Float, default=0.0)
    gross_amount = Column(Float, default=0.0)
    discount_amount = Column(Float, default=0.0)
    payment_mode = Column(String(50), nullable=True)
    store_id = Column(String(50), nullable=True)
    quantity_total = Column(Integer, default=0)

    customer = relationship("Customer", back_populates="transactions")
