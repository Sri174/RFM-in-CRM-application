from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
import pandas as pd

from database import get_db
from models import SalesTransaction, CustomerRfmSnapshot
from services.rfm_service import compute_rfm

router = APIRouter(prefix="/api/rfm", tags=["rfm"])


@router.get("/compute")
def compute_rfm_all(db: Session = Depends(get_db)):
    """Compute RFM for all customers and return a JSON list of RFM rows."""
    try:
        qs = db.query(
            SalesTransaction.invoice_no,
            SalesTransaction.invoice_date,
            SalesTransaction.customer_id,
            SalesTransaction.net_amount,
        ).all()

        if not qs:
            return {"message": "No transactions found", "data": []}

        df = pd.DataFrame([{
            "invoice_no": r.invoice_no,
            "invoice_date": r.invoice_date,
            "customer_id": r.customer_id,
            "net_amount": r.net_amount or 0.0,
        } for r in qs])

        agg = df.groupby('customer_id').agg(
            last_purchase_date=('invoice_date', 'max'),
            total_transactions=('invoice_no', 'count'),
            total_revenue=('net_amount', 'sum'),
            avg_bill_value=('net_amount', 'mean'),
        ).reset_index()

        now = pd.Timestamp('now')
        agg['recency_days'] = (now - pd.to_datetime(agg['last_purchase_date'])).dt.days
        agg['recency_days'] = agg['recency_days'].fillna(99999).astype(int)
        agg['frequency'] = agg['total_transactions']
        agg['monetary'] = agg['total_revenue']

        rfm_df = compute_rfm(agg, recency_col='recency_days', frequency_col='frequency', monetary_col='monetary')

        def segment_from_score(row):
            if row['r_score'] >= 4 and row['f_score'] >= 4 and row['m_score'] >= 4:
                return 'champion'
            if row['r_score'] >= 3 and row['f_score'] >= 3:
                return 'loyal'
            return 'needs_attention'

        rfm_df['segment'] = rfm_df.apply(segment_from_score, axis=1)

        result = rfm_df[['customer_id', 'last_purchase_date', 'recency_days', 'total_transactions', 'total_revenue', 'avg_bill_value', 'r_score', 'f_score', 'm_score', 'rfm_score', 'segment']]
        return {"message": "rfm_computed", "data": result.to_dict(orient='records')}

    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.post("/persist")
def persist_rfm(db: Session = Depends(get_db)):
    """Compute RFM for all customers and persist into `customer_rfm_snapshot` (upsert)."""
    try:
        qs = db.query(
            SalesTransaction.invoice_no,
            SalesTransaction.invoice_date,
            SalesTransaction.customer_id,
            SalesTransaction.net_amount,
        ).all()
        if not qs:
            return {"message": "No transactions found", "persisted": 0}

        df = pd.DataFrame([{
            "invoice_no": r.invoice_no,
            "invoice_date": r.invoice_date,
            "customer_id": r.customer_id,
            "net_amount": r.net_amount or 0.0,
        } for r in qs])

        agg = df.groupby('customer_id').agg(
            last_purchase_date=('invoice_date', 'max'),
            total_transactions=('invoice_no', 'count'),
            total_revenue=('net_amount', 'sum'),
            avg_bill_value=('net_amount', 'mean'),
        ).reset_index()

        now = pd.Timestamp('now')
        agg['recency_days'] = (now - pd.to_datetime(agg['last_purchase_date'])).dt.days
        agg['recency_days'] = agg['recency_days'].fillna(99999).astype(int)
        agg['frequency'] = agg['total_transactions']
        agg['monetary'] = agg['total_revenue']

        rfm_df = compute_rfm(agg, recency_col='recency_days', frequency_col='frequency', monetary_col='monetary')

        def segment_from_score(row):
            if row['r_score'] >= 4 and row['f_score'] >= 4 and row['m_score'] >= 4:
                return 'champion'
            if row['r_score'] >= 3 and row['f_score'] >= 3:
                return 'loyal'
            return 'needs_attention'

        rfm_df['segment'] = rfm_df.apply(segment_from_score, axis=1)

        persisted = 0
        for _, r in rfm_df.iterrows():
            customer_id = int(r['customer_id'])
            snap = db.query(CustomerRfmSnapshot).filter(CustomerRfmSnapshot.customer_id == customer_id).one_or_none()
            if snap is None:
                snap = CustomerRfmSnapshot(
                    customer_id=customer_id,
                    last_purchase_date=r['last_purchase_date'],
                    recency_days=int(r['recency_days']),
                    total_transactions=int(r['total_transactions']),
                    total_revenue=float(r['total_revenue']),
                    avg_bill_value=float(r['avg_bill_value']),
                    rfm_score=str(r['rfm_score']),
                    segment=r['segment'],
                )
                db.add(snap)
            else:
                snap.last_purchase_date = r['last_purchase_date']
                snap.recency_days = int(r['recency_days'])
                snap.total_transactions = int(r['total_transactions'])
                snap.total_revenue = float(r['total_revenue'])
                snap.avg_bill_value = float(r['avg_bill_value'])
                snap.rfm_score = str(r['rfm_score'])
                snap.segment = r['segment']
            persisted += 1

        db.commit()
        return {"message": "rfm_persisted", "persisted": persisted}

    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc))
