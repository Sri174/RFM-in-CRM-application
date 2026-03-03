from sqlalchemy import Column, Integer, String, Date, Time, DECIMAL
from database import Base


class CustomerSnapshot(Base):
    __tablename__ = "customer_snapshot"
    
    customersnapshotid = Column(Integer, primary_key=True, autoincrement=True)
    customername = Column(String(150))
    mobile = Column(String(50))
    cardnumber = Column(String(50))
    issuedt = Column(Date)
    expirydt = Column(Date)
    issuebranch = Column(String(300))
    issuebranchcode = Column(String(50))


class CustomerVisitSnapshot(Base):
    __tablename__ = "customervisit_snapshot"
    
    customervisitsnapshotid = Column(Integer, primary_key=True, autoincrement=True)
    visitdate = Column(Date)
    visittime = Column(Time)
    branch = Column(String(150))
    billtotal = Column(DECIMAL(15, 2))
    nonoffertotal = Column(DECIMAL(15, 2))
    offertotal = Column(DECIMAL(15, 2))
    salesid = Column(Integer)
    cardnumber = Column(String(50))


class BranchSnapshot(Base):
    __tablename__ = "branch_snapshot"
    
    branchsnapshotid = Column(Integer, primary_key=True, autoincrement=True)
    branchcode = Column(String(150))
    branchname = Column(String(150))