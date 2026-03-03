from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
import pandas as pd

from database import get_db
from models.snapshot_models import CustomerVisitSnapshot, CustomerSnapshot, BranchSnapshot

router = APIRouter(prefix="/api/predict", tags=["churn"])


@router.post("/churn/{cardnumber}")
def predict_churn(cardnumber: str, db: Session = Depends(get_db)):
    """
    Predict customer churn probability based on visit patterns.
    
    Analyzes customer's recency, frequency, and monetary patterns
    to calculate churn risk and predict next visit.
    """
    try:
        # Get customer information
        customer = db.query(CustomerSnapshot).filter(
            CustomerSnapshot.cardnumber == cardnumber
        ).first()
        
        customer_name = customer.customername if customer else "Unknown"
        
        # Get customer visits
        visits = db.query(CustomerVisitSnapshot).filter(
            CustomerVisitSnapshot.cardnumber == cardnumber
        ).all()
        
        if not visits:
            raise HTTPException(
                status_code=404, 
                detail=f"No visit data found for card number: {cardnumber}"
            )
        
        # Get branch mapping
        branches = db.query(BranchSnapshot).all()
        branch_map = {b.branchcode: b.branchname for b in branches if b.branchcode and b.branchname}
        
        # Convert to DataFrame for analysis
        visits_df = pd.DataFrame([{
            "visitdate": v.visitdate,
            "billtotal": float(v.billtotal or 0),
            "branch": v.branch
        } for v in visits])
        
        # Calculate metrics
        today = datetime.today().date()
        
        # Recency: days since last visit
        last_visit_date = pd.to_datetime(visits_df['visitdate']).max().date()
        recency = (today - last_visit_date).days
        
        # Frequency: total number of visits
        frequency = len(visits_df)
        
        # Monetary: total amount spent
        monetary = float(visits_df['billtotal'].sum())
        
        # Get most visited branch
        if not visits_df.empty and 'branch' in visits_df.columns:
            branch_counts = visits_df['branch'].value_counts()
            most_visited_branch_code = branch_counts.index[0] if len(branch_counts) > 0 else None
            most_visited_branch_name = branch_map.get(most_visited_branch_code, most_visited_branch_code) if most_visited_branch_code else "Unknown"
        else:
            most_visited_branch_name = "Unknown"
        
        # Calculate churn probability
        base_churn_probability = recency / 365.0
        
        # Adjust based on frequency
        if frequency >= 10:
            churn_probability = base_churn_probability * 0.3
        elif frequency >= 5:
            churn_probability = base_churn_probability * 0.6
        else:
            churn_probability = base_churn_probability * 1.0
        
        # Cap at 1.0
        churn_probability = min(1.0, churn_probability)
        
        # Determine risk level
        if churn_probability > 0.6:
            risk_level = "HIGH"
        elif churn_probability > 0.3:
            risk_level = "MEDIUM"
        else:
            risk_level = "LOW"
        
        # Calculate next visit prediction
        next_visit_prediction = None
        if len(visits_df) > 1:
            # Calculate average visit interval
            visit_dates = pd.to_datetime(visits_df['visitdate']).sort_values()
            intervals = visit_dates.diff().dt.days.dropna()
            
            if len(intervals) > 0:
                avg_interval = int(intervals.mean())
                next_visit_prediction = (last_visit_date + timedelta(days=avg_interval)).strftime('%Y-%m-%d')
        
        return {
            "status": "success",
            "cardnumber": cardnumber,
            "customer_name": customer_name,
            "branch_name": most_visited_branch_name,
            "churn_probability": round(churn_probability, 3),
            "risk_level": risk_level,
            "next_visit_prediction": next_visit_prediction,
            "analytics": {
                "recency_days": recency,
                "frequency": frequency,
                "monetary": round(monetary, 2),
                "last_visit_date": last_visit_date.strftime('%Y-%m-%d'),
                "total_visits": frequency
            },
            "timestamp": datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error predicting churn: {str(e)}"
        )


@router.post("/churn-list")
def get_all_customer_churn(db: Session = Depends(get_db)):
    """
    Get churn prediction analysis for all customers with visit data.
    
    Analyzes all customers' visit patterns to calculate churn probability,
    risk levels, and predictions for the entire customer base.
    """
    try:
        # Get all customer visits
        visits = db.query(CustomerVisitSnapshot).all()
        
        if not visits:
            return {
                "status": "error",
                "message": "No visit data found",
                "total_customers": 0,
                "high_risk_count": 0,
                "medium_risk_count": 0,
                "low_risk_count": 0,
                "data": [],
                "timestamp": datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
            }
        
        # Get customer names mapping
        customers = db.query(CustomerSnapshot).all()
        customer_names = {c.cardnumber: c.customername for c in customers if c.cardnumber and c.customername}
        
        # Get branch mapping
        branches = db.query(BranchSnapshot).all()
        branch_map = {b.branchcode: b.branchname for b in branches if b.branchcode and b.branchname}
        
        # Convert to DataFrame for analysis
        visits_df = pd.DataFrame([{
            "cardnumber": v.cardnumber,
            "visitdate": v.visitdate,
            "billtotal": float(v.billtotal or 0),
            "branch": v.branch
        } for v in visits if v.cardnumber])
        
        if visits_df.empty:
            return {
                "status": "error",
                "message": "No valid visit data found",
                "total_customers": 0,
                "high_risk_count": 0,
                "medium_risk_count": 0,
                "low_risk_count": 0,
                "data": [],
                "timestamp": datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
            }
        
        # Calculate churn for each customer
        today = datetime.today().date()
        churn_results = []
        risk_counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
        
        for cardnumber in visits_df['cardnumber'].unique():
            try:
                customer_visits = visits_df[visits_df['cardnumber'] == cardnumber]
                
                # Recency: days since last visit
                last_visit_date = pd.to_datetime(customer_visits['visitdate']).max().date()
                recency = (today - last_visit_date).days
                
                # Frequency: total number of visits
                frequency = len(customer_visits)
                
                # Monetary: total amount spent
                monetary = float(customer_visits['billtotal'].sum())
                
                # Get most visited branch
                if not customer_visits.empty:
                    branch_counts = customer_visits['branch'].value_counts()
                    most_visited_branch_code = branch_counts.index[0] if len(branch_counts) > 0 else None
                    most_visited_branch_name = branch_map.get(most_visited_branch_code, most_visited_branch_code) if most_visited_branch_code else "Unknown"
                else:
                    most_visited_branch_name = "Unknown"
                
                # Calculate churn probability
                base_churn_probability = recency / 365.0
                
                # Adjust based on frequency
                if frequency >= 10:
                    churn_probability = base_churn_probability * 0.3
                elif frequency >= 5:
                    churn_probability = base_churn_probability * 0.6
                else:
                    churn_probability = base_churn_probability * 1.0
                
                # Cap at 1.0
                churn_probability = min(1.0, churn_probability)
                
                # Determine risk level
                if churn_probability > 0.6:
                    risk_level = "HIGH"
                elif churn_probability > 0.3:
                    risk_level = "MEDIUM"
                else:
                    risk_level = "LOW"
                
                risk_counts[risk_level] += 1
                
                # Calculate next visit prediction
                next_visit_prediction = None
                if len(customer_visits) > 1:
                    visit_dates = pd.to_datetime(customer_visits['visitdate']).sort_values()
                    intervals = visit_dates.diff().dt.days.dropna()
                    
                    if len(intervals) > 0:
                        avg_interval = int(intervals.mean())
                        next_visit_prediction = (last_visit_date + timedelta(days=avg_interval)).strftime('%Y-%m-%d')
                
                customer_churn = {
                    "cardnumber": cardnumber,
                    "customer_name": customer_names.get(cardnumber, "Unknown"),
                    "branch_name": most_visited_branch_name,
                    "churn_probability": round(churn_probability, 3),
                    "risk_level": risk_level,
                    "next_visit_prediction": next_visit_prediction,
                    "analytics": {
                        "recency_days": recency,
                        "frequency": frequency,
                        "monetary": round(monetary, 2),
                        "last_visit_date": last_visit_date.strftime('%Y-%m-%d')
                    }
                }
                
                churn_results.append(customer_churn)
                
            except Exception as customer_error:
                # Skip customers with data issues
                continue
        
        # Sort by churn probability (highest risk first)
        churn_results.sort(key=lambda x: x["churn_probability"], reverse=True)
        
        return {
            "status": "success",
            "message": "Churn analysis completed for all customers",
            "total_customers": len(churn_results),
            "high_risk_count": risk_counts["HIGH"],
            "medium_risk_count": risk_counts["MEDIUM"],
            "low_risk_count": risk_counts["LOW"],
            "data": churn_results,
            "timestamp": datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
        }
        
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error generating churn list: {str(e)}"
        )