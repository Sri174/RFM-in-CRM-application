from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import inspect, text
from sqlalchemy.exc import OperationalError
from database import engine
from sqlalchemy.orm import Session
import pandas as pd
from datetime import datetime, timedelta

from database import get_db
from models import Customer, SalesTransaction
from services.rfm_service import compute_rfm

router = APIRouter(prefix="/api/customers", tags=["customers"])


def _visit_frequency_type(freq: int) -> str:
    if freq >= 20:
        return "High"
    if freq >= 10:
        return "Regular"
    if freq >= 3:
        return "Low"
    return "Rare"


def _membership_type(days: int) -> str:
    if days >= 365:
        return "Long Term"
    if days >= 30:
        return "Short Term"
    return "New"


@router.get("")
def list_customers(limit: int = Query(50, ge=1, le=1000), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    try:
        # attempt to use ORM query; if DB schema differs (missing columns) fall back
        try:
            customers = db.query(Customer).offset(offset).limit(limit).all()
        except OperationalError:
            inspector = inspect(engine)
            if 'customers' not in inspector.get_table_names():
                return {
                    "status": "error",
                    "message": "Table 'customers' not found in database",
                    "total_customers": 0,
                    "data": [],
                    "meta": {"generated_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"), "version": "v1"},
                }

            cols = [c['name'] for c in inspector.get_columns('customers')]
            required = ['customer_id', 'customer_name', 'mobile_number', 'email', 'city', 'registration_date', 'status']
            missing = [c for c in required if c not in cols]
            # perform a safe raw query to fetch whatever columns exist and map to simple objects
            with engine.connect() as conn:
                res = conn.execute(text(f"SELECT * FROM customers LIMIT :offset, :limit"), {"offset": offset, "limit": limit})
                rows = [dict(r) for r in res.mappings().all()]

            customers = []
            for r in rows:
                # build a lightweight object with attributes used by the logic below
                obj = type('C', (), {})()
                for k, v in r.items():
                    setattr(obj, k, v)
                # set missing attributes to None so downstream code works
                for k in required:
                    if not hasattr(obj, k):
                        setattr(obj, k, None)
                customers.append(obj)
        if not customers:
            return {
                "status": "error",
                "message": "No data found in the database",
                "total_customers": 0,
                "data": [],
                "meta": {"generated_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"), "version": "v1"},
            }

        customer_ids = [c.customer_id for c in customers]
        txs = db.query(SalesTransaction).filter(SalesTransaction.customer_id.in_(customer_ids)).all()

        tx_df = pd.DataFrame([{
            "invoice_no": t.invoice_no,
            "invoice_date": t.invoice_date,
            "customer_id": t.customer_id,
            "net_amount": float(t.net_amount or 0.0),
            "discount_amount": float(getattr(t, 'discount_amount', 0.0) or 0.0),
            "store_id": t.store_id,
        } for t in txs]) if txs else pd.DataFrame()

        # Aggregate per customer
        if not tx_df.empty:
            agg = tx_df.groupby('customer_id').agg(
                total_visits=('invoice_no', 'count'),
                first_visit_date=('invoice_date', 'min'),
                last_visit_date=('invoice_date', 'max'),
                total_spent=('net_amount', 'sum'),
                avg_visit_bill=('net_amount', 'mean'),
                highest_bill_value=('net_amount', 'max'),
                lowest_bill_value=('net_amount', 'min'),
                total_offer_amount=('discount_amount', 'sum'),
            ).reset_index()
        else:
            agg = pd.DataFrame([{"customer_id": cid, "total_visits": 0, "first_visit_date": None, "last_visit_date": None, "total_spent": 0.0, "avg_visit_bill": 0.0, "highest_bill_value": 0.0, "lowest_bill_value": 0.0, "total_offer_amount": 0.0} for cid in customer_ids])

        now = pd.Timestamp('now')
        agg['recency_days'] = agg['last_visit_date'].apply(lambda d: (now - pd.to_datetime(d)).days if pd.notnull(d) else 99999)
        agg['avg_visit_interval_days'] = 0
        # compute avg visit interval
        if not tx_df.empty:
            intervals = tx_df.sort_values(['customer_id', 'invoice_date']).groupby('customer_id').invoice_date.apply(lambda x: pd.to_datetime(x).diff().dt.days.dropna())
            avg_intervals = intervals.groupby('customer_id').mean().reset_index()
            avg_intervals.columns = ['customer_id', 'avg_interval']
            agg = agg.merge(avg_intervals, on='customer_id', how='left')
            agg['avg_visit_interval_days'] = agg['avg_interval'].fillna(0).astype(int)
        else:
            agg['avg_visit_interval_days'] = 0

        agg['visit_frequency_type'] = agg['total_visits'].apply(_visit_frequency_type)

        # branch analytics
        branch_dist = {}
        if not tx_df.empty:
            bd = tx_df.groupby(['customer_id', 'store_id']).size().reset_index(name='visits')
            for _, row in bd.iterrows():
                branch_dist.setdefault(row['customer_id'], []).append({'branch': row['store_id'], 'visits': int(row['visits'])})

        # Offer analytics
        agg['total_without_offer_amount'] = agg['total_spent'] - agg['total_offer_amount']
        agg['offer_usage_percentage'] = (agg['total_offer_amount'] / agg['total_spent']).replace([float('inf'), pd.NA], 0).fillna(0) * 100
        agg['offer_dependency'] = agg['offer_usage_percentage'].apply(lambda p: 'High' if p > 50 else ('Medium' if p > 20 else ('Low' if p > 0 else 'None')))
        agg['buys_without_offer'] = (agg['total_without_offer_amount'] > 0)

        # prepare rfm across the page customers
        rfm_input = agg[['customer_id', 'recency_days', 'total_visits', 'total_spent']].rename(columns={'total_visits': 'frequency', 'total_spent': 'monetary'})
        rfm_df = compute_rfm(rfm_input.rename(columns={'recency_days': 'recency'}), recency_col='recency', frequency_col='frequency', monetary_col='monetary')

        data = []
        for c in customers:
            row = agg[agg['customer_id'] == c.customer_id]
            if row.empty:
                # defaults
                r = {
                    'customer_id': c.customer_id,
                    'customer_name': c.customer_name,
                    'city': c.city,
                    'phone': c.mobile_number,
                    'membership': {
                        'join_date': c.registration_date.strftime('%Y-%m-%d') if c.registration_date else None,
                        'membership_days': (datetime.utcnow() - c.registration_date).days if c.registration_date else 0,
                        'membership_type': _membership_type((datetime.utcnow() - c.registration_date).days) if c.registration_date else 'New'
                    },
                    'visit_analytics': {
                        'total_visits': 0,
                        'first_visit_date': None,
                        'last_visit_date': None,
                        'avg_visit_interval_days': 0,
                        'visit_frequency_type': 'Rare'
                    },
                    'branch_analytics': {
                        'most_visited_branch': None,
                        'total_branches_visited': 0,
                        'branch_visit_distribution': []
                    },
                    'purchase_analytics': {
                        'total_spent': 0.0,
                        'average_bill_value': 0.0,
                        'highest_bill_value': 0.0,
                        'lowest_bill_value': 0.0,
                    },
                    'offer_analytics': {
                        'total_offer_amount': 0.0,
                        'total_without_offer_amount': 0.0,
                        'offer_usage_percentage': 0.0,
                        'offer_dependency': 'None',
                        'buys_without_offer': False
                    },
                    'product_analytics': {
                        'favourite_item': None,
                        'favourite_item_quantity': 0,
                        'favourite_category': None,
                        'top_5_items': []
                    },
                    'rfm_analytics': {
                        'recency_days': int(99999),
                        'frequency': 0,
                        'monetary': 0.0,
                        'rfm_score': None,
                        'segment': 'Lost'
                    },
                    'ai_predictions': {
                        'churn_probability': 1.0,
                        'churn_risk': 'High',
                        'customer_lifetime_value': 0.0,
                        'next_visit_prediction': None
                    },
                    'customer_status': {
                        'customer_type': 'Basic',
                        'loyalty_level': 'Low',
                        'profitability': 'Low Value'
                    },
                    'recommendation': {
                        'action': 'No Action',
                        'offer_percentage': 0,
                        'priority': 'Low',
                        'reason': 'No transactions'
                    }
                }
                data.append(r)
                continue

            r = row.iloc[0]
            cust_txs = tx_df[tx_df['customer_id'] == c.customer_id] if not tx_df.empty else pd.DataFrame()
            branches = branch_dist.get(c.customer_id, [])
            most_visited_branch = None
            if branches:
                most_visited_branch = max(branches, key=lambda x: x['visits'])['branch']

            # RFM row
            rfm_row = rfm_df[rfm_df['customer_id'] == c.customer_id]
            if not rfm_row.empty:
                rf = rfm_row.iloc[0]
                rfm_score = rf.get('rfm_score')
                r_score = int(rf.get('r_score'))
                f_score = int(rf.get('f_score'))
                m_score = int(rf.get('m_score'))
            else:
                rfm_score = None
                r_score = f_score = m_score = 0

            # churn heuristic
            recency_days = int(r['recency_days'])
            frequency = int(r['total_visits'])
            monetary = float(r['total_spent'])
            churn_probability = min(1.0, recency_days / 365.0)
            if frequency >= 10:
                churn_probability *= 0.2
            elif frequency >= 3:
                churn_probability *= 0.5

            churn_risk = 'High' if churn_probability > 0.6 else ('Medium' if churn_probability > 0.3 else 'Low')

            next_visit_prediction = None
            if r['avg_visit_interval_days'] and r['avg_visit_interval_days'] > 0:
                last = pd.to_datetime(r['last_visit_date'])
                next_visit_prediction = (last + pd.Timedelta(days=int(r['avg_visit_interval_days']))).strftime('%Y-%m-%d') if pd.notnull(last) else None

            recommendation_action = 'No Action'
            offer_percentage = 0
            priority = 'Low'
            reason = ''
            if churn_risk == 'High':
                recommendation_action = 'Call Customer'
                priority = 'High'
                reason = 'High churn probability'
            elif churn_risk == 'Medium':
                recommendation_action = 'Send Offer'
                offer_percentage = 10
                priority = 'Medium'
                reason = 'At risk of churn'

            item = {
                'customer_id': c.customer_id,
                'customer_name': c.customer_name,
                'city': c.city,
                'phone': c.mobile_number,

                'membership': {
                    'join_date': c.registration_date.strftime('%Y-%m-%d') if c.registration_date else None,
                    'membership_days': (datetime.utcnow() - c.registration_date).days if c.registration_date else 0,
                    'membership_type': _membership_type((datetime.utcnow() - c.registration_date).days) if c.registration_date else 'New'
                },

                'visit_analytics': {
                    'total_visits': int(r['total_visits']),
                    'first_visit_date': pd.to_datetime(r['first_visit_date']).strftime('%Y-%m-%d') if pd.notnull(r['first_visit_date']) else None,
                    'last_visit_date': pd.to_datetime(r['last_visit_date']).strftime('%Y-%m-%d') if pd.notnull(r['last_visit_date']) else None,
                    'avg_visit_interval_days': int(r['avg_visit_interval_days']),
                    'visit_frequency_type': r['visit_frequency_type']
                },

                'branch_analytics': {
                    'most_visited_branch': most_visited_branch,
                    'total_branches_visited': len(branches),
                    'branch_visit_distribution': branches
                },

                'purchase_analytics': {
                    'total_spent': float(r['total_spent']),
                    'average_bill_value': float(r['avg_visit_bill']),
                    'highest_bill_value': float(r['highest_bill_value']),
                    'lowest_bill_value': float(r['lowest_bill_value'])
                },

                'offer_analytics': {
                    'total_offer_amount': float(r['total_offer_amount']),
                    'total_without_offer_amount': float(r['total_without_offer_amount']),
                    'offer_usage_percentage': float(r['offer_usage_percentage']),
                    'offer_dependency': r['offer_dependency'],
                    'buys_without_offer': bool(r['buys_without_offer'])
                },

                'product_analytics': {
                    'favourite_item': None,
                    'favourite_item_quantity': 0,
                    'favourite_category': None,
                    'top_5_items': []
                },

                'rfm_analytics': {
                    'recency_days': recency_days,
                    'frequency': frequency,
                    'monetary': monetary,
                    'rfm_score': str(rfm_score) if rfm_score is not None else None,
                    'segment': ('VIP' if r_score>=4 and f_score>=4 and m_score>=4 else ('Loyal' if f_score>=3 and m_score>=3 else ('Regular' if f_score>=2 else ('At Risk' if recency_days>90 else 'Lost'))))
                },

                'ai_predictions': {
                    'churn_probability': float(round(churn_probability, 3)),
                    'churn_risk': churn_risk,
                    'customer_lifetime_value': float(round(monetary * 1.0, 2)),
                    'next_visit_prediction': next_visit_prediction
                },

                'customer_status': {
                    'customer_type': ('Premium' if monetary>10000 else ('Standard' if monetary>1000 else 'Basic')),
                    'loyalty_level': ('High' if frequency>20 else ('Medium' if frequency>5 else 'Low')),
                    'profitability': ('High Value' if monetary>10000 else ('Medium Value' if monetary>1000 else 'Low Value'))
                },

                'recommendation': {
                    'action': recommendation_action,
                    'offer_percentage': offer_percentage,
                    'priority': priority,
                    'reason': reason
                }
            }
            data.append(item)

        return {
            'status': 'success',
            'message': 'customer analytics',
            'total_customers': len(customers),
            'data': data,
            'meta': {'generated_at': datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S'), 'version': 'v1'}
        }
    except Exception as exc:
        return {
            'status': 'error',
            'message': str(exc),
            'total_customers': 0,
            'data': [],
            'meta': {'generated_at': datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S'), 'version': 'v1'}
        }
