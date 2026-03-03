from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timedelta
import pandas as pd
from models.snapshot_models import CustomerSnapshot, CustomerVisitSnapshot, BranchSnapshot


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


def get_customer_analytics(db: Session, limit: int = 50, offset: int = 0):
    """
    Get comprehensive customer analytics data using snapshot tables.
    """
    try:
        # Get customers with pagination
        customers = db.query(CustomerSnapshot).offset(offset).limit(limit).all()
        
        if not customers:
            return {
                "status": "error",
                "message": "No customers found in database",
                "total_customers": 0,
                "data": [],
                "meta": {
                    "generated_at": datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S'),
                    "version": "v1"
                }
            }

        # Get all visit data efficiently
        visits = db.query(CustomerVisitSnapshot).all()
        visits_df = pd.DataFrame([{
            "cardnumber": v.cardnumber,
            "visitdate": v.visitdate,
            "branch": v.branch,
            "billtotal": float(v.billtotal or 0),
            "nonoffertotal": float(v.nonoffertotal or 0),
            "offertotal": float(v.offertotal or 0)
        } for v in visits if v.cardnumber]) if visits else pd.DataFrame()

        # Get branch data for mapping
        branches = db.query(BranchSnapshot).all()  
        branch_map = {b.branchcode: b.branchname for b in branches if b.branchcode and b.branchname}

        result_data = []
        today = datetime.today().date()

        for customer in customers:
            # Skip customers without card numbers
            if not customer.cardnumber:
                continue
                
            # Customer basic info
            customer_visits = visits_df[visits_df['cardnumber'] == customer.cardnumber] if not visits_df.empty else pd.DataFrame()
            
            # Membership analytics
            join_date = customer.issuedt
            membership_days = (today - join_date).days if join_date else 0
            
            # Visit analytics
            if not customer_visits.empty:
                total_visits = int(len(customer_visits))
                first_visit = customer_visits['visitdate'].min()
                last_visit = customer_visits['visitdate'].max()
                
                # Calculate average visit interval
                visit_dates = pd.to_datetime(customer_visits['visitdate']).sort_values()
                intervals = visit_dates.diff().dt.days.dropna()
                avg_interval = int(intervals.mean()) if len(intervals) > 0 else 0
                
                recency_days = int((today - last_visit).days)
            else:
                total_visits = 0
                first_visit = None
                last_visit = None
                avg_interval = 0
                recency_days = 99999

            # Branch analytics
            if not customer_visits.empty:
                branch_stats = customer_visits.groupby('branch').size().reset_index(name='visits')
                branch_distribution = [{
                    "branch": row['branch'], 
                    "branch_name": branch_map.get(row['branch'], row['branch']),
                    "visits": int(row['visits'])
                } for _, row in branch_stats.iterrows()]
                most_visited_branch_code = branch_stats.loc[branch_stats['visits'].idxmax(), 'branch'] if len(branch_stats) > 0 else None
                most_visited_branch = branch_map.get(most_visited_branch_code, most_visited_branch_code) if most_visited_branch_code else None
                total_branches = len(branch_stats)
            else:
                branch_distribution = []
                most_visited_branch = None
                total_branches = 0

            # Purchase analytics
            if not customer_visits.empty:
                total_spent = float(customer_visits['billtotal'].sum())
                avg_bill = float(customer_visits['billtotal'].mean())
                highest_bill = float(customer_visits['billtotal'].max())
                lowest_bill = float(customer_visits['billtotal'].min())
            else:
                total_spent = avg_bill = highest_bill = lowest_bill = 0.0

            # Offer analytics
            if not customer_visits.empty:
                total_offer_amount = float(customer_visits['offertotal'].sum())
                total_without_offer = float(customer_visits['nonoffertotal'].sum())
                offer_percentage = float((total_offer_amount / total_spent * 100) if total_spent > 0 else 0)
                
                if offer_percentage > 50:
                    offer_dependency = "High"
                elif offer_percentage > 20:
                    offer_dependency = "Medium"
                elif offer_percentage > 0:
                    offer_dependency = "Low"
                else:
                    offer_dependency = "None"
                    
                buys_without_offer = bool(total_without_offer > 0)
            else:
                total_offer_amount = total_without_offer = offer_percentage = 0.0
                offer_dependency = "None"
                buys_without_offer = False

            # RFM Analytics
            frequency = int(total_visits)
            monetary = float(total_spent)

            # Simple RFM scoring
            if recency_days <= 30:
                r_score = 5
            elif recency_days <= 90:
                r_score = 4
            elif recency_days <= 180:
                r_score = 3
            elif recency_days <= 365:
                r_score = 2
            else:
                r_score = 1

            if frequency >= 20:
                f_score = 5
            elif frequency >= 10:
                f_score = 4
            elif frequency >= 5:
                f_score = 3
            elif frequency >= 2:
                f_score = 2
            else:
                f_score = 1

            if monetary >= 10000:
                m_score = 5
            elif monetary >= 5000:
                m_score = 4
            elif monetary >= 2000:
                m_score = 3
            elif monetary >= 500:
                m_score = 2
            else:
                m_score = 1

            rfm_score = f"{r_score}{f_score}{m_score}"

            # Segment determination
            if r_score >= 4 and f_score >= 4 and m_score >= 4:
                segment = "VIP"
            elif f_score >= 3 and m_score >= 3:
                segment = "Loyal"
            elif f_score >= 2:
                segment = "Regular"
            elif recency_days > 180:
                segment = "At Risk"
            else:
                segment = "Lost"

            # AI Predictions
            churn_probability = float(min(1.0, recency_days / 365.0))
            if frequency >= 10:
                churn_probability *= 0.3
            elif frequency >= 3:
                churn_probability *= 0.6
            
            churn_probability = float(churn_probability)

            if churn_probability > 0.7:
                churn_risk = "High"
            elif churn_probability > 0.4:
                churn_risk = "Medium"
            else:
                churn_risk = "Low"

            clv = float(monetary * (1.2 if frequency > 10 else 1.0))
            
            next_visit = None
            if avg_interval > 0 and last_visit:
                next_visit = (last_visit + timedelta(days=avg_interval)).strftime('%Y-%m-%d')

            # Customer Status
            if monetary >= 10000:
                customer_type = "Premium"
            elif monetary >= 1000:
                customer_type = "Standard"
            else:
                customer_type = "Basic"

            if frequency >= 20:
                loyalty_level = "High"
            elif frequency >= 5:
                loyalty_level = "Medium"
            else:
                loyalty_level = "Low"

            if monetary >= 10000:
                profitability = "High Value"
            elif monetary >= 1000:
                profitability = "Medium Value"
            else:
                profitability = "Low Value"

            # Recommendations
            if churn_risk == "High":
                action = "Call Customer"
                offer_pct = 15
                priority = "High"
                reason = "High churn risk - immediate attention needed"
            elif churn_risk == "Medium":
                action = "Send Offer"
                offer_pct = 10
                priority = "Medium"
                reason = "Medium churn risk - retention offer recommended"
            elif segment == "VIP":
                action = "Give Reward"
                offer_pct = 5
                priority = "High"
                reason = "VIP customer - maintain loyalty"
            else:
                action = "No Action"
                offer_pct = 0
                priority = "Low"
                reason = "Customer is stable"

            customer_data = {
                "customer_id": customer.customersnapshotid,
                "customer_name": customer.customername,
                "card_number": customer.cardnumber,
                "city": None,  # Not available in snapshot
                "phone": customer.mobile,
                "membership": {
                    "join_date": join_date.strftime('%Y-%m-%d') if join_date else None,
                    "membership_days": membership_days,
                    "membership_type": _membership_type(membership_days)
                },
                "visit_analytics": {
                    "total_visits": total_visits,
                    "first_visit_date": first_visit.strftime('%Y-%m-%d') if first_visit else None,
                    "last_visit_date": last_visit.strftime('%Y-%m-%d') if last_visit else None,
                    "avg_visit_interval_days": avg_interval,
                    "visit_frequency_type": _visit_frequency_type(total_visits)
                },
                "branch_analytics": {
                    "most_visited_branch": most_visited_branch,
                    "total_branches_visited": total_branches,
                    "branch_visit_distribution": branch_distribution
                },
                "purchase_analytics": {
                    "total_spent": round(total_spent, 2),
                    "average_bill_value": round(avg_bill, 2),
                    "highest_bill_value": round(highest_bill, 2),
                    "lowest_bill_value": round(lowest_bill, 2)
                },
                "offer_analytics": {
                    "total_offer_amount": round(total_offer_amount, 2),
                    "total_without_offer_amount": round(total_without_offer, 2),
                    "offer_usage_percentage": round(offer_percentage, 2),
                    "offer_dependency": offer_dependency,
                    "buys_without_offer": buys_without_offer
                },
                "product_analytics": {
                    "favourite_item": None,
                    "favourite_item_quantity": 0,
                    "favourite_category": None,
                    "top_5_items": []
                },
                "rfm_analytics": {
                    "recency_days": recency_days,
                    "frequency": frequency,
                    "monetary": round(monetary, 2),
                    "rfm_score": rfm_score,
                    "segment": segment
                },
                "ai_predictions": {
                    "churn_probability": round(churn_probability, 3),
                    "churn_risk": churn_risk,
                    "customer_lifetime_value": round(clv, 2),
                    "next_visit_prediction": next_visit
                },
                "customer_status": {
                    "customer_type": customer_type,
                    "loyalty_level": loyalty_level,
                    "profitability": profitability
                },
                "recommendation": {
                    "action": action,
                    "offer_percentage": offer_pct,
                    "priority": priority,
                    "reason": reason
                }
            }
            result_data.append(customer_data)

        return {
            "status": "success",
            "message": "Customer analytics generated successfully",
            "total_customers": len(result_data),
            "data": result_data,
            "meta": {
                "generated_at": datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S'),
                "version": "v1"
            }
        }

    except Exception as e:
        return {
            "status": "error",
            "message": f"Error generating customer analytics: {str(e)}",
            "total_customers": 0,
            "data": [],
            "meta": {
                "generated_at": datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S'),
                "version": "v1"
            }
        }