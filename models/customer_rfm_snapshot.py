from sqlalchemy import Column, Integer, String, DateTime, Float, ForeignKey, func
from sqlalchemy.orm import relationship
from database import Base


class CustomerRfmSnapshot(Base):
    __tablename__ = "customer_rfm_snapshot"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.customer_id"), nullable=False, index=True)
    last_purchase_date = Column(DateTime(timezone=True), nullable=True)
    recency_days = Column(Integer, nullable=True)
    total_transactions = Column(Integer, default=0)
    total_revenue = Column(Float, default=0.0)
    avg_bill_value = Column(Float, default=0.0)
    rfm_score = Column(String(50), nullable=True)
    segment = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    customer = relationship("Customer", back_populates="rfm_snapshots")
