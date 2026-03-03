"""
RFM Segmentation Utilities

This module provides unified RFM segmentation logic to ensure consistency
across all CRM endpoints. It contains the central segmentation algorithm
that should be used by all RFM-related APIs.
"""
import logging
from typing import Dict, Any

# Configure logging for debug tracking
logger = logging.getLogger(__name__)


def assign_segment(r_score: int, f_score: int, m_score: int) -> str:
    """
    Assign customer segment based on RFM scores using unified logic.
    
    This function implements the enterprise segmentation rules with clear,
    non-overlapping conditions to ensure consistent segment assignment
    across all CRM endpoints.
    
    Segmentation Rules (checked in order):
    - VIP: r >= 4 AND f >= 4 AND m >= 4 (highest value customers)
    - Loyal: r >= 4 AND f >= 4 (frequent recent customers)  
    - Potential Loyalist: r >= 3 (relatively recent customers)
    - At Risk: r <= 2 AND f <= 2 (low recency and frequency)
    - Others: default fallback for remaining cases
    
    Args:
        r_score (int): Recency score (1-5, where 5 is most recent)
        f_score (int): Frequency score (1-5, where 5 is most frequent)
        m_score (int): Monetary score (1-5, where 5 is highest spending)
        
    Returns:
        str: Customer segment name
        
    Example:
        >>> assign_segment(5, 5, 5)
        'VIP'
        >>> assign_segment(4, 4, 2)
        'Loyal'
        >>> assign_segment(3, 2, 1)
        'Potential Loyalist'
    """
    # Log input for debugging
    logger.debug(f"Assigning segment for R:{r_score}, F:{f_score}, M:{m_score}")
    
    # VIP: Highest tier - high on all dimensions
    if r_score >= 4 and f_score >= 4 and m_score >= 4:
        segment = "VIP"
        logger.debug(f"Assigned VIP segment (R:{r_score}>=4, F:{f_score}>=4, M:{m_score}>=4)")
        return segment
    
    # Loyal: High recency and frequency (monetary can vary)
    elif r_score >= 4 and f_score >= 4:
        segment = "Loyal"
        logger.debug(f"Assigned Loyal segment (R:{r_score}>=4, F:{f_score}>=4)")
        return segment
    
    # Potential Loyalist: Decent recency (can become loyal with engagement)
    elif r_score >= 3:
        segment = "Potential Loyalist"
        logger.debug(f"Assigned Potential Loyalist segment (R:{r_score}>=3)")
        return segment
    
    # At Risk: Low recency and frequency
    elif r_score <= 2 and f_score <= 2:
        segment = "At Risk"
        logger.debug(f"Assigned At Risk segment (R:{r_score}<=2, F:{f_score}<=2)")
        return segment
    
    # Others: Default fallback for any remaining combinations
    else:
        segment = "Others"
        logger.debug(f"Assigned Others segment (R:{r_score}, F:{f_score}, M:{m_score})")
        return segment


def calculate_rfm_scores_and_segments(rfm_data: list) -> Dict[str, Any]:
    """
    Calculate RFM scores and assign segments for a list of customer RFM data.
    
    This function standardizes the RFM scoring process across all endpoints,
    ensuring consistent quintile-based scoring and segment assignment.
    
    Args:
        rfm_data (list): List of dictionaries containing customer RFM metrics
                        Each dict must have: 'recency', 'frequency', 'monetary' keys
    
    Returns:
        Dict[str, Any]: Dictionary containing:
            - 'customers': List of customers with scores and segments
            - 'segment_counts': Count of customers per segment
            - 'total_customers': Total number of customers processed
    """
    import pandas as pd
    
    if not rfm_data:
        return {
            'customers': [],
            'segment_counts': {},
            'total_customers': 0
        }
    
    # Convert to DataFrame for scoring
    df = pd.DataFrame(rfm_data)
    customer_count = len(df)
    
    # Use appropriate number of bins based on customer count
    bins = 5 if customer_count >= 5 else customer_count
    
    # Calculate RFM scores using quintile ranking
    # Recency: Lower days = higher score (rank ascending=False)
    df['r_score'] = pd.qcut(
        df['recency'].rank(ascending=False, method='first'),
        bins,
        labels=False
    ) + 1
    
    # Frequency: Higher count = higher score
    df['f_score'] = pd.qcut(
        df['frequency'].rank(method='first'),
        bins,
        labels=False
    ) + 1
    
    # Monetary: Higher amount = higher score
    df['m_score'] = pd.qcut(
        df['monetary'].rank(method='first'),
        bins,
        labels=False
    ) + 1
    
    # Create RFM score string for reference
    df['rfm_score'] = (
        df['r_score'].astype(str) +
        df['f_score'].astype(str) +
        df['m_score'].astype(str)
    )
    
    # Assign segments using unified logic
    segments = []
    for _, row in df.iterrows():
        segment = assign_segment(
            int(row['r_score']),
            int(row['f_score']),
            int(row['m_score'])
        )
        segments.append(segment)
    
    df['segment'] = segments
    
    # Calculate segment counts
    segment_counts = df['segment'].value_counts().to_dict()
    
    # Convert to list of dictionaries for return
    customers = df.to_dict(orient='records')
    
    # Log summary for debugging
    logger.info(f"Processed {customer_count} customers with segments: {segment_counts}")
    
    return {
        'customers': customers,
        'segment_counts': segment_counts,
        'total_customers': customer_count
    }


def log_customer_debug_info(cardnumber: str, r_score: int, f_score: int, m_score: int, segment: str):
    """
    Log detailed debug information for a specific customer.
    
    This function provides standardized debug logging to help track
    segment assignment for specific customers across endpoints.
    
    Args:
        cardnumber (str): Customer card number
        r_score (int): Recency score
        f_score (int): Frequency score  
        m_score (int): Monetary score
        segment (str): Assigned segment
    """
    logger.info(f"Customer {cardnumber}: R={r_score}, F={f_score}, M={m_score} -> Segment: {segment}")