from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
import pandas as pd
from datetime import datetime
import logging

from database import get_db
from services.rfm_service import calculate_rfm
from models.customer_rfm_snapshot import CustomerRfmSnapshot
from rfm_utils import assign_segment, calculate_rfm_scores_and_segments, log_customer_debug_info

router = APIRouter(
    prefix="/api/rfm",
    tags=["RFM"]
)

@router.get("/compute")
def compute_rfm_all(db: Session = Depends(get_db)):
    """
    Enterprise-level RFM compute API using snapshot tables.
    Calculates RFM scores and customer segmentation.
    """
    try:
        rfm_data = calculate_rfm(db)

        if not rfm_data:
            return {
                "status": "success",
                "message": "No customers found",
                "total_customers": 0,
                "data": [],
                "timestamp": datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
            }

        df = pd.DataFrame(rfm_data)

        customer_count = len(df)

        bins = 5 if customer_count >= 5 else customer_count

        df['r_score'] = pd.qcut(
            df['recency'].rank(ascending=False, method='first'),
            bins,
            labels=False
        ) + 1

        df['f_score'] = pd.qcut(
            df['frequency'].rank(method='first'),
            bins,
            labels=False
        ) + 1

        df['m_score'] = pd.qcut(
            df['monetary'].rank(method='first'),
            bins,
            labels=False
        ) + 1

        # Use unified segmentation logic
        segments = []
        for _, row in df.iterrows():
            segment = assign_segment(
                int(row['r_score']),
                int(row['f_score']),
                int(row['m_score'])
            )
            segments.append(segment)
            
            # Add debug logging for troubleshooting
            if hasattr(row, 'cardnumber'):
                log_customer_debug_info(
                    row.get('cardnumber', 'unknown'),
                    int(row['r_score']),
                    int(row['f_score']),
                    int(row['m_score']),
                    segment
                )
        
        df['segment'] = segments
        df['rfm_score'] = (
            df['r_score'].astype(str) +
            df['f_score'].astype(str) +
            df['m_score'].astype(str)
        )

        result = df.to_dict(orient="records")
        
        # Log segment distribution for debugging
        segment_counts = df['segment'].value_counts().to_dict()
        logging.info(f"RFM Compute - Segment distribution: {segment_counts}")

        return {
            "status": "success",
            "message": "RFM analysis completed",
            "total_customers": customer_count,
            "data": result,
            "timestamp": datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )


@router.get("/list")
def get_rfm_list(db: Session = Depends(get_db)):
    """
    Get basic RFM list data without scoring and segmentation.
    """
    try:
        rfm_data = calculate_rfm(db)

        return {
            "status": "success",
            "message": "RFM list fetched",
            "total_customers": len(rfm_data),
            "data": rfm_data,
            "timestamp": datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )


@router.post("/persist")
def persist_rfm_data(db: Session = Depends(get_db)):
    """
    Compute RFM analysis and persist the results to the database.
    
    This endpoint:
    1. Calculates RFM scores for all customers
    2. Applies customer segmentation
    3. Saves the results to customer_rfm_snapshot table
    4. Returns a summary of the operation
    
    Use this endpoint to save RFM analysis results for historical tracking
    and to enable efficient querying of customer segments.
    """
    try:
        # Calculate RFM data
        rfm_data = calculate_rfm(db)

        if not rfm_data:
            return {
                "status": "success",
                "message": "No customers found to persist",
                "total_customers": 0,
                "persisted_records": 0,
                "timestamp": datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
            }

        df = pd.DataFrame(rfm_data)
        customer_count = len(df)

        # Calculate RFM scores
        bins = 5 if customer_count >= 5 else customer_count

        df['r_score'] = pd.qcut(
            df['recency'].rank(ascending=False, method='first'),
            bins,
            labels=False
        ) + 1

        df['f_score'] = pd.qcut(
            df['frequency'].rank(method='first'),
            bins,
            labels=False
        ) + 1

        df['m_score'] = pd.qcut(
            df['monetary'].rank(method='first'),
            bins,
            labels=False
        ) + 1

        df['rfm_score'] = (
            df['r_score'].astype(str) +
            df['f_score'].astype(str) +
            df['m_score'].astype(str)
        )

        # Apply unified segmentation logic
        segments = []
        for _, row in df.iterrows():
            segment = assign_segment(
                int(row['r_score']),
                int(row['f_score']),
                int(row['m_score'])
            )
            segments.append(segment)
            
            # Add debug logging for troubleshooting
            log_customer_debug_info(
                row.get('customer_id', 'unknown'),
                int(row['r_score']),
                int(row['f_score']),
                int(row['m_score']),
                segment
            )
        
        df['segment'] = segments

        # Clear existing RFM snapshot data
        db.query(CustomerRfmSnapshot).delete()

        # Persist new RFM data to database
        persisted_count = 0
        snapshot_timestamp = datetime.utcnow()
        
        for _, row in df.iterrows():
            rfm_record = CustomerRfmSnapshot(
                customer_id=row['customer_id'],
                recency=row['recency'],
                frequency=row['frequency'],
                monetary=row['monetary'],
                r_score=int(row['r_score']),
                f_score=int(row['f_score']),
                m_score=int(row['m_score']),
                rfm_score=row['rfm_score'],
                segment=row['segment'],
                snapshot_date=snapshot_timestamp
            )
            db.add(rfm_record)
            persisted_count += 1

        # Commit all changes
        db.commit()

        return {
            "status": "success",
            "message": f"RFM analysis computed and persisted successfully",
            "total_customers": customer_count,
            "persisted_records": persisted_count,
            "snapshot_date": snapshot_timestamp.strftime('%Y-%m-%d %H:%M:%S'),
            "segments_summary": df['segment'].value_counts().to_dict(),
            "timestamp": datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
        }

    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=f"Error persisting RFM data: {str(e)}"
        )
