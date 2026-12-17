# backend/app/schemas/company.py
"""
Company schemas.

Step 7: geofence fields are Optional for online-only companies.
"""
from pydantic import BaseModel
from typing import Optional


class CompanyCreate(BaseModel):
    """Create a new company."""
    name: str
    geofence_center_lat: Optional[float] = None    # ← was required
    geofence_center_lng: Optional[float] = None    # ← was required
    geofence_radius: Optional[float] = None        # ← was required


class CompanyResponse(BaseModel):
    id: int
    name: str
    geofence_center_lat: Optional[float] = None
    geofence_center_lng: Optional[float] = None
    geofence_radius: Optional[float] = None
    is_active: bool

    class Config:
        from_attributes = True


class CompanyUpdate(BaseModel):
    name: Optional[str] = None
    geofence_center_lat: Optional[float] = None
    geofence_center_lng: Optional[float] = None
    geofence_radius: Optional[float] = None
    is_active: Optional[bool] = None