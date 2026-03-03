from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from datetime import datetime
import pandas as pd
import logging

from database import get_db
from models.snapshot_models import CustomerVisitSnapshot, CustomerSnapshot
from rfm_utils import assign_segment, log_customer_debug_info

router = APIRouter(prefix="/api", tags=["segments"])


@router.post("/segments-list")
def get_customer_segments(db: Session = Depends(get_db)):
    """
    Get customer segmentation analysis based on RFM scoring.
    
    Analyzes all customers' visit patterns to calculate RFM scores
    and categorize them into segments: VIP, LOYAL, AT_RISK, LOST.
    """
    try:
        # Get all customer visits
        visits = db.query(CustomerVisitSnapshot).all()
        
        if not visits:
            return {
                "status": "error",
                "message": "No visit data found",
                "VIP_count": 0,
                "Loyal_count": 0,
                "Potential_Loyalist_count": 0,
                "At_Risk_count": 0,
                "Others_count": 0,
                "VIP": [],
                "Loyal": [],
                "Potential Loyalist": [],
                "At Risk": [],
                "Others": [],
                "timestamp": datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
            }
        
        # Get customer names mapping
        customers = db.query(CustomerSnapshot).all()
        customer_names = {c.cardnumber: c.customername for c in customers if c.cardnumber and c.customername}
        
        # Convert to DataFrame for RFM analysis
        visits_df = pd.DataFrame([{
            "cardnumber": v.cardnumber,
            "visitdate": v.visitdate,
            "billtotal": float(v.billtotal or 0)
        } for v in visits if v.cardnumber])
        
        if visits_df.empty:
            return {
                "status": "error",
                "message": "No valid visit data found",
                "VIP_count": 0,
                "Loyal_count": 0,
                "Potential_Loyalist_count": 0,
                "At_Risk_count": 0,
                "Others_count": 0,
                "VIP": [],
                "Loyal": [],
                "Potential Loyalist": [],
                "At Risk": [],
                "Others": [],
                "timestamp": datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
            }
        
        # Calculate RFM metrics for each customer
        today = datetime.today().date()
        
        # Group by customer and calculate metrics
        customer_rfm = []
        
        for cardnumber in visits_df['cardnumber'].unique():
            customer_visits = visits_df[visits_df['cardnumber'] == cardnumber]
            
            # Recency: days since last visit
            last_visit_date = pd.to_datetime(customer_visits['visitdate']).max().date()
            recency = (today - last_visit_date).days
            
            # Frequency: total number of visits
            frequency = len(customer_visits)
            
            # Monetary: total amount spent
            monetary = customer_visits['billtotal'].sum()
            
            customer_rfm.append({
                'cardnumber': cardnumber,
                'customer_name': customer_names.get(cardnumber, 'Unknown'),
                'recency': recency,
                'frequency': frequency,
                'monetary': float(monetary)
            })
        
        # Convert to DataFrame for scoring
        rfm_df = pd.DataFrame(customer_rfm)
        
        # Calculate RFM scores (1-5 scale)
        customer_count = len(rfm_df)
        bins = 5 if customer_count >= 5 else customer_count
        
        # Recency score (lower recency = higher score)
        rfm_df['r_score'] = pd.qcut(
            rfm_df['recency'].rank(ascending=False, method='first'),
            bins,
            labels=False
        ) + 1
        
        # Frequency score (higher frequency = higher score)  
        rfm_df['f_score'] = pd.qcut(
            rfm_df['frequency'].rank(method='first'),
            bins,
            labels=False
        ) + 1
        
        # Monetary score (higher monetary = higher score)
        rfm_df['m_score'] = pd.qcut(
            rfm_df['monetary'].rank(method='first'),
            bins,
            labels=False
        ) + 1
        
        # Assign segments using unified logic from rfm_utils
        segments_list = []
        for _, row in rfm_df.iterrows():
            segment = assign_segment(
                int(row['r_score']),
                int(row['f_score']),
                int(row['m_score'])
            )
            
            # Add debug logging for the specific customer mentioned in issue
            log_customer_debug_info(
                row['cardnumber'],
                int(row['r_score']),
                int(row['f_score']),
                int(row['m_score']),
                segment
            )
            
            segments_list.append(segment)
        
        rfm_df['segment'] = segments_list
        
        # Group customers by segment (using updated segment names)
        segments = {
            'VIP': [],
            'Loyal': [],
            'Potential Loyalist': [],
            'At Risk': [],
            'Others': []
        }
        
        for _, row in rfm_df.iterrows():
            customer_info = {
                'cardnumber': row['cardnumber'],
                'customer_name': row['customer_name'],
                'recency_days': int(row['recency']),
                'frequency': int(row['frequency']),
                'monetary': round(row['monetary'], 2),
                'rfm_score': f"{int(row['r_score'])}{int(row['f_score'])}{int(row['m_score'])}"
            }
            
            segments[row['segment']].append(customer_info)
        
        # Calculate counts (using updated segment names)
        segment_counts = {
            'VIP_count': len(segments['VIP']),
            'Loyal_count': len(segments['Loyal']),
            'Potential_Loyalist_count': len(segments['Potential Loyalist']),
            'At_Risk_count': len(segments['At Risk']),
            'Others_count': len(segments['Others'])
        }
        
        # Log segment distribution for debugging
        logging.info(f"Segments List - Segment distribution: {segment_counts}")
        
        return {
            "status": "success",
            "message": "Customer segmentation completed successfully",
            **segment_counts,
            **segments,
            "timestamp": datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
        }
        
    except Exception as e:
        return {
            "status": "error",
            "message": f"Error generating customer segments: {str(e)}",
            "VIP_count": 0,
            "Loyal_count": 0,
            "Potential_Loyalist_count": 0,
            "At_Risk_count": 0,
            "Others_count": 0,
            "VIP": [],
            "Loyal": [],
            "Potential Loyalist": [],
            "At Risk": [],
            "Others": [],
            "timestamp": datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
        }