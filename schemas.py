from typing import Optional
from pydantic import BaseModel, Field, EmailStr
from datetime import datetime

# Flutter app nunchi backend ki pampiche data
class UserCreate(BaseModel):
    phone: str
    role: str
    zone: str = "TENALI"

# Backend nunchi Flutter app ki return iche data
class UserResponse(BaseModel):
    id: int
    phone: str
    role: str
    created_at: datetime

    class Config:
        from_attributes = True # This helps Pydantic read SQLAlchemy models
        # --- SHIFT SCHEMAS ---

class ShiftCreate(BaseModel):
    merchant_id: int
    role_category: str
    pay_rate: float
    start_time: datetime
    end_time: datetime
    is_campus_only: Optional[bool] = False
    target_college: Optional[str] = None
    zone: str = "TENALI"

class ShiftResponse(BaseModel):
    id: int
    merchant_id: int
    role_category: str
    pay_rate: float
    start_time: datetime
    end_time: datetime
    status: str

    class Config:
        from_attributes = True

# --- BOOKING SCHEMAS ---

class BookingCreate(BaseModel):
    shift_id: int
    partner_id: int

class BookingResponse(BaseModel):
    id: int
    shift_id: int
    partner_id: int
    payout_status: str

    class Config:
        from_attributes = True

# --- AUTH SCHEMAS ---
class Token(BaseModel):
    access_token: str
    token_type: str

# --- PARTNER PROFILE SCHEMAS ---
class PartnerProfileBase(BaseModel):
    # Enforce minimum lengths so empty strings ("") are instantly rejected
    full_name: str = Field(..., min_length=3, description="Full name cannot be empty")
    email: EmailStr = Field(...)
    mobile: str = Field(..., min_length=10, max_length=15)
    city: str = Field(..., min_length=2, description="City must be selected")

    # Enforce exactly 12 digits for the ID
    aadhaar_no: str = Field(..., min_length=12, max_length=12, pattern=r'^\d{12}$')

    # Images cannot be empty strings
    aadhaar_front_image: str = Field(..., min_length=5)
    aadhaar_back_image: str = Field(..., min_length=5)

    is_student: bool

    # Optional fields (Only validated if provided)
    college_name: Optional[str] = None
    college_id_image: Optional[str] = None

class PartnerProfileCreate(PartnerProfileBase):
    pass

class PartnerProfileResponse(PartnerProfileBase):
    user_id: int
    is_verified: bool
    verification_status: str
    is_online: bool

    class Config:
        from_attributes = True

# --- MERCHANT PROFILE SCHEMAS ---
class MerchantProfileCreate(BaseModel):
    business_name: str
    address: str
    business_type: str # e.g., CLOTHING, RESTAURANT, COMPUTER_SHOP, EDUCATION
    shop_size: Optional[str] = None
    shop_license_url: Optional[str] = None
    labor_license_url: Optional[str] = None

class MerchantProfileResponse(MerchantProfileCreate):
    user_id: int

    class Config:
        from_attributes = True

# --- EARNINGS SCHEMA ---
class EarningsResponse(BaseModel):
    partner_id: int
    total_shifts_completed: int
    total_earnings: float
    