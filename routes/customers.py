from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
import pandas as pd
from datetime import datetime, timedelta

from database import get_db
from models.snapshot_models import CustomerSnapshot, CustomerVisitSnapshot, BranchSnapshot

router = APIRouter(prefix="/api/customers", tags=["customers"])


@router.get("")
def list_customers(limit: int = Query(50, ge=1, le=1000), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    try:
        # Fetch customer data
        customers = db.query(CustomerSnapshot).offset(offset).limit(limit).all()
        
        if not customers:
            return {
                "status": "error",
                "message": "No customers found in database",
                "total_customers": 0,
                "data": [],
                "timestamp": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
            }

        # Get all customer card numbers for filtering visits
        card_numbers = [c.cardnumber for c in customers if c.cardnumber]
        
        # Fetch visit data for these customers
        visits = db.query(CustomerVisitSnapshot).filter(
            CustomerVisitSnapshot.cardnumber.in_(card_numbers)
        ).all() if card_numbers else []
        
        # Fetch branch data
        branches = db.query(BranchSnapshot).all()
        
        # Convert visits to DataFrame for easier calculations
        visits_df = pd.DataFrame([{
            "cardnumber": v.cardnumber,
            "visitdate": v.visitdate,
            "branch": v.branch,
            "billtotal": float(v.billtotal or 0),
            "offertotal": float(v.offertotal or 0)
        } for v in visits]) if visits else pd.DataFrame()

        data = []
        today = datetime.today().date()

        for customer in customers:
            if not customer.cardnumber:
                continue
                
            # Filter visits for this customer
            customer_visits = visits_df[visits_df['cardnumber'] == customer.cardnumber] if not visits_df.empty else pd.DataFrame()
            
            # Calculate analytics
            if not customer_visits.empty:
                # Recency calculation
                last_visit_date = pd.to_datetime(customer_visits['visitdate']).max().date()
                recency_days = (today - last_visit_date).days
                
                # Frequency calculation
                frequency = len(customer_visits)
                
                # Monetary calculation
                monetary = customer_visits['billtotal'].sum()
                
                # Offer total calculation
                offer_total = customer_visits['offertotal'].sum()
                
                # Most visited branch
                if not customer_visits.empty:
                    branch_counts = customer_visits['branch'].value_counts()
                    most_visited_branch = branch_counts.index[0] if len(branch_counts) > 0 else None
                else:
                    most_visited_branch = None
            else:
                recency_days = 99999  # No visits
                frequency = 0
                monetary = 0.0
                offer_total = 0.0
                most_visited_branch = None

            customer_data = {
                "cardnumber": customer.cardnumber,
                "customername": customer.customername,
                "recency_days": recency_days,
                "frequency": frequency,
                "monetary": round(monetary, 2),
                "offer_total": round(offer_total, 2),
                "branch": most_visited_branch
            }
            
            data.append(customer_data)

        return {
            "status": "success",
            "message": "Customer list retrieved successfully",
            "total_customers": len(data),
            "data": data,
            "timestamp": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        }
        
    except Exception as exc:
        return {
            "status": "error",
            "message": f"Error retrieving customers: {str(exc)}",
            "total_customers": 0,
            "data": [],
            "timestamp": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        }
