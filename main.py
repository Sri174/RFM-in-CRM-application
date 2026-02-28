import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from database import create_tables
from routes.rfm import router as rfm_router
from routes.customers import router as customers_router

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


@app.get("/")
def root():
    return {"message": "CRM API Running"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="200.1.50.241", port=8060)
