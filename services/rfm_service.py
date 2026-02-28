import pandas as pd


def compute_rfm(df: pd.DataFrame, recency_col: str = "recency", frequency_col: str = "frequency", monetary_col: str = "monetary") -> pd.DataFrame:
    df = df.copy()
    # Simple placeholder scoring: rank into quintiles
    df['r_score'] = pd.qcut(df[recency_col].rank(method='first'), 5, labels=False, duplicates='drop') + 1
    df['f_score'] = pd.qcut(df[frequency_col].rank(method='first', ascending=False), 5, labels=False, duplicates='drop') + 1
    df['m_score'] = pd.qcut(df[monetary_col].rank(method='first', ascending=False), 5, labels=False, duplicates='drop') + 1
    df['rfm_score'] = df['r_score'].astype(str) + df['f_score'].astype(str) + df['m_score'].astype(str)
    return df
