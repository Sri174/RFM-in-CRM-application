from sqlalchemy import Column, Integer, String, DateTime, func
from sqlalchemy.orm import relationship
from database import Base


class Customer(Base):
    __tablename__ = "customers"

    customer_id = Column(Integer, primary_key=True, index=True)
    customer_name = Column(String(255), nullable=False, index=True)
    mobile_number = Column(String(50), nullable=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=True)
    city = Column(String(100), nullable=True)
    registration_date = Column(DateTime(timezone=True), server_default=func.now())
    status = Column(String(50), nullable=True)

    # relationships
    transactions = relationship("SalesTransaction", back_populates="customer", cascade="all, delete-orphan")
    rfm_snapshots = relationship("CustomerRfmSnapshot", back_populates="customer", cascade="all, delete-orphan")
