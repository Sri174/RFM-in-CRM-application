from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime
import pandas as pd
from models.snapshot_models import CustomerVisitSnapshot


def calculate_rfm(db: Session):
    """
    Calculate RFM (Recency, Frequency, Monetary) values for all customers
    using the snapshot tables.
    """
    data = db.query(
        CustomerVisitSnapshot.cardnumber,
        func.max(CustomerVisitSnapshot.visitdate).label("last_visit"),
        func.count(CustomerVisitSnapshot.customervisitsnapshotid).label("frequency"),
        func.sum(CustomerVisitSnapshot.billtotal).label("monetary")
    ).group_by(
        CustomerVisitSnapshot.cardnumber
    ).all()

    result = []
    today = datetime.today().date()

    for row in data:
        recency = (today - row.last_visit).days

        result.append({
            "cardnumber": row.cardnumber,
            "recency": recency,
            "frequency": row.frequency,
            "monetary": float(row.monetary or 0)
        })

    return result


def compute_rfm(df: pd.DataFrame, recency_col: str = "recency", frequency_col: str = "frequency", monetary_col: str = "monetary") -> pd.DataFrame:
    """
    Legacy pandas-based RFM computation function for backward compatibility.
    """
    df = df.copy()
    # Simple placeholder scoring: rank into quintiles
    df['r_score'] = pd.qcut(df[recency_col].rank(method='first'), 5, labels=False, duplicates='drop') + 1
    df['f_score'] = pd.qcut(df[frequency_col].rank(method='first', ascending=False), 5, labels=False, duplicates='drop') + 1
    df['m_score'] = pd.qcut(df[monetary_col].rank(method='first', ascending=False), 5, labels=False, duplicates='drop') + 1
    df['rfm_score'] = df['r_score'].astype(str) + df['f_score'].astype(str) + df['m_score'].astype(str)
    return df
