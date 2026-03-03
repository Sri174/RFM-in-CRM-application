import logging
from fastapi import FastAPI, Depends, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from config import settings
from database import create_tables, get_db
from routes.rfm import router as rfm_router
from routes.customers import router as customers_router
from routes.churn import router as churn_router
from routes.segments import router as segments_router
from services.rfm_service import calculate_rfm
from services.customer_service import get_customer_analytics

app = FastAPI(title="AI RFM CRM", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    logging.info("Starting AI RFM CRM")
    # import models so SQLAlchemy knows about them
    create_tables()


# Register routers
app.include_router(rfm_router)
app.include_router(customers_router)
app.include_router(churn_router)
app.include_router(segments_router)


@app.get("/")
def root():
    return {"message": "CRM API Running"}


@app.get("/api/v1/rfm")
def get_rfm(db: Session = Depends(get_db)):
    """
    Fetch RFM (Recency, Frequency, Monetary) data for all customers using snapshot tables.
    """
    data = calculate_rfm(db)
    
    return {
        "status": "success",
        "count": len(data),
        "data": data
    }


@app.get("/api/v1/customer-analytics")
def customer_analytics(limit: int = Query(50, ge=1, le=1000), offset: int = Query(0, ge=0), db: Session = Depends(get_db)):
    """
    Get comprehensive customer analytics data including membership, visits, purchases, 
    offers, RFM analysis, AI predictions, and recommendations.
    """
    return get_customer_analytics(db, limit=limit, offset=offset)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="200.1.50.241", port=8060)
