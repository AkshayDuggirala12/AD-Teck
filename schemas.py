from typing import Optional
from pydantic import BaseModel, Field, EmailStr
from datetime import datetime
from typing import Optional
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

    # NEW: Optional Financial Details
    bank_account_no: Optional[str] = None
    ifsc_code: Optional[str] = None
    upi_id: Optional[str] = None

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
class MerchantProfileBase(BaseModel):
    # Owner Info
    owner_name: str = Field(..., min_length=3)
    email: Optional[EmailStr] = None
    mobile: str = Field(..., min_length=10, max_length=15)
    city: str = Field(..., min_length=2)
    
    # Business Info
    business_name: str = Field(..., min_length=2)
    business_type: str = Field(...)
    address: str = Field(..., min_length=5)
    shop_license_image: Optional[str] = None
    
    # KYC Info
    aadhaar_no: str = Field(..., min_length=12, max_length=12, pattern=r'^\d{12}$')
    aadhaar_front_image: str = Field(..., min_length=5)
    aadhaar_back_image: str = Field(..., min_length=5)

    # Optional Financial Info
    bank_account_no: Optional[str] = None
    ifsc_code: Optional[str] = None
    upi_id: Optional[str] = None

class MerchantProfileCreate(MerchantProfileBase):
    pass

class MerchantProfileResponse(MerchantProfileBase):
    user_id: int
    verification_status: str
    is_active: bool

    class Config:
        from_attributes = True

# --- EARNINGS SCHEMA ---
class EarningsResponse(BaseModel):
    partner_id: int
    total_shifts_completed: int
    total_earnings: float

# --- MANAGER PROFILE SCHEMAS ---
class ManagerProfileBase(BaseModel):
    full_name: str = Field(..., min_length=3)
    email: EmailStr = Field(...)
    assigned_city: str = Field(..., min_length=2)
    
    aadhaar_no: str = Field(..., min_length=12, max_length=12, pattern=r'^\d{12}$')
    aadhaar_front_image: str = Field(..., min_length=5)
    aadhaar_back_image: str = Field(..., min_length=5)
    
    current_address: Optional[str] = None
    bank_account_no: Optional[str] = None
    ifsc_code: Optional[str] = None
    upi_id: Optional[str] = None

class ManagerProfileCreate(ManagerProfileBase):
    pass

class ManagerProfileResponse(ManagerProfileBase):
    user_id: int
    verification_status: str
    is_active: bool

    class Config:
        from_attributes = True

# --- ZONAL MANAGER PROFILE SCHEMAS ---
class ZonalManagerProfileBase(BaseModel):
    full_name: str = Field(..., min_length=3)
    email: EmailStr = Field(...)
    assigned_state: str = Field(..., min_length=2)
    
    aadhaar_no: str = Field(..., min_length=12, max_length=12, pattern=r'^\d{12}$')
    aadhaar_front_image: str = Field(..., min_length=5)
    aadhaar_back_image: str = Field(..., min_length=5)
    
    current_address: Optional[str] = None
    bank_account_no: Optional[str] = None
    ifsc_code: Optional[str] = None
    upi_id: Optional[str] = None

class ZonalManagerProfileCreate(ZonalManagerProfileBase):
    pass

class ZonalManagerProfileResponse(ZonalManagerProfileBase):
    user_id: int
    verification_status: str
    is_active: bool

    class Config:
        from_attributes = True

# --- VERIFICATION REQUEST SCHEMA ---
class VerifyRequest(BaseModel):
    status: str  # "VERIFIED" or "REJECTED"

# Create a new schema just for the final activation step
class ProfileActivation(BaseModel):
    selfie_image: str
    bank_account: str
    ifsc_code: str
    upi_id: str