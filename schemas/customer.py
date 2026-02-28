from pydantic import BaseModel, EmailStr
from typing import Optional


class CustomerBase(BaseModel):
    name: str
    email: Optional[EmailStr] = None


class CustomerCreate(CustomerBase):
    pass


class CustomerRead(CustomerBase):
    id: int
    recency: int
    frequency: int
    monetary: float
    r_score: int
    f_score: int
    m_score: int
    segment: Optional[str]

    class Config:
        orm_mode = True
