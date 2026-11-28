import math
from typing import Optional, List
from pydantic import BaseModel, Field, EmailStr, model_validator
from datetime import datetime, timedelta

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
    zone: Optional[str] = None
    city: Optional[str] = None 
    business_type: Optional[str] = None 
    created_at: datetime

    class Config:
        from_attributes = True

class ShiftCreate(BaseModel):
    merchant_id: int
    role_category: str
    pay_rate: float
    start_time: datetime
    end_time: datetime
    shift_type: Optional[str] = "INSTANT"  # "INSTANT" or "SCHEDULED"
    is_campus_only: Optional[bool] = False
    target_college: Optional[str] = None
    device_lat: Optional[float] = None # 🚀 v2.2.6 Live Phone GPS
    device_lng: Optional[float] = None # 🚀 v2.2.6 Live Phone GPS

    # 🛑 MTC-3: 1-Hour Minimum Shift Validation (Pydantic v2)
    @model_validator(mode='after')
    def check_time_difference(self):
        if self.start_time and self.end_time:
            # Strip timezone info if present to allow clean math
            start_clean = self.start_time.replace(tzinfo=None)
            end_clean = self.end_time.replace(tzinfo=None)

            shift_duration = end_clean - start_clean

            # Reject if the duration is less than 60 minutes
            if shift_duration < timedelta(hours=1):
                raise ValueError("Invalid shift duration! The minimum allowed working time is 1 hour.")

            # Reject if end_time is before start_time
            if end_clean <= start_clean:
                raise ValueError("End time must be strictly after the start time.")

        return self

class ShiftResponse(BaseModel):
    id: int
    merchant_id: int
    role_category: str
    pay_rate: float
    start_time: datetime
    end_time: datetime
    shift_type: str
    status: str
    is_campus_only: bool
    target_college: Optional[str] = None
    zone: Optional[str] = None
    is_remote_booking: bool # 🚀 v2.2.6 Read-only flag

    # 🚀 B2.6-1: Strict Coordinate Sanitization Shield
    merchant_lat: Optional[float] = None
    merchant_lng: Optional[float] = None

    @model_validator(mode='after')
    def check_pure_coordinates(self):
        if self.merchant_lat is not None and (math.isnan(self.merchant_lat) or math.isinf(self.merchant_lat)):
            self.merchant_lat = 16.2375
        if self.merchant_lng is not None and (math.isnan(self.merchant_lng) or math.isinf(self.merchant_lng)):
            self.merchant_lng = 80.6475
        return self

    class Config:
        from_attributes = True

# 🚀 B2.6-1: Active Booking Shield
class ActiveBookingResponse(BaseModel):
    id: int
    shift_id: int
    status: str
    start_otp: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    check_in_time: Optional[str] = None
    server_time: str
    remaining_seconds: int
    is_shift_completed: bool
    role_category: str
    pay_rate: float
    merchant_name: str
    merchant_phone: str
    merchant_address: str
    merchant_lat: float
    merchant_lng: float

    @model_validator(mode='after')
    def check_pure_coordinates(self):
        if math.isnan(self.merchant_lat) or math.isinf(self.merchant_lat):
            self.merchant_lat = 16.2375
        if math.isnan(self.merchant_lng) or math.isinf(self.merchant_lng):
            self.merchant_lng = 80.6475
        return self

# --- 🚀 [v2.2.3] SHIFT BOOST SCHEMA ---
class ShiftBoostRequest(BaseModel):
    boost_amount: float = Field(..., gt=0)  # e.g., 30.0, 50.0, 100.0 (must be positive)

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

# --- OTP AUTH SCHEMAS ---
class OTPRequest(BaseModel):
    phone: str = Field(..., min_length=10, max_length=15)

class OTPVerify(BaseModel):
    phone: str = Field(..., min_length=10, max_length=15)
    otp: str = Field(..., min_length=4, max_length=6)

# --- AUTH SCHEMAS ---
class Token(BaseModel):
    access_token: str
    token_type: str

# --- PARTNER PROFILE SCHEMAS ---
class PartnerProfileBase(BaseModel):
    full_name: str = Field(..., min_length=3, description="Full name cannot be empty")
    email: EmailStr = Field(...)
    mobile: str = Field(..., min_length=10, max_length=15)
    city: str = Field(..., min_length=2, description="City must be selected")

    aadhaar_no: str = Field(..., min_length=12, max_length=12, pattern=r'^\d{12}$')
    aadhaar_front_image: str = Field(..., min_length=5)
    aadhaar_back_image: str = Field(..., min_length=5)

    is_student: bool
    has_driving_license: bool = False

    college_name: Optional[str] = None
    college_id_image: Optional[str] = None

    ifsc_code: Optional[str] = None
    upi_id: Optional[str] = None

    skills: Optional[List[str]] = []

class PartnerProfileCreate(PartnerProfileBase):
    pass

class PartnerStatusUpdate(BaseModel):
    is_online: bool
    lat: Optional[float] = None
    lng: Optional[float] = None

class PartnerProfileResponse(PartnerProfileBase):
    user_id: int
    is_verified: bool
    verification_status: str
    is_online: bool

    class Config:
        from_attributes = True

# --- 🚀 [v2.2.7] ZONE TRANSFER SCHEMAS ---
class ZoneTransferCreate(BaseModel):
    target_zone: str

class ZoneTransferResponse(BaseModel):
    id: int
    partner_id: int
    from_zone: str
    to_zone: str
    status: str
    created_at: datetime

    class Config:
        from_attributes = True

# --- MERCHANT PROFILE SCHEMAS ---
class MerchantProfileBase(BaseModel):
    owner_name: str = Field(..., min_length=3)
    email: Optional[EmailStr] = None
    mobile: str = Field(..., min_length=10, max_length=15)
    city: str = Field(..., min_length=2)
    
    lat: float = Field(..., description="Live GPS Latitude")
    lng: float = Field(..., description="Live GPS Longitude")
    
    business_name: str = Field(..., min_length=2)
    business_type: str = Field(...)
    address: str = Field(..., min_length=5)
    shop_license_image: Optional[str] = None
    
    aadhaar_no: str = Field(..., min_length=12, max_length=12, pattern=r'^\d{12}$')
    aadhaar_front_image: str = Field(..., min_length=5)
    aadhaar_back_image: str = Field(..., min_length=5)

    bank_account_no: Optional[str] = None
    ifsc_code: Optional[str] = None
    upi_id: Optional[str] = None
    selfie_image: Optional[str] = None
    is_active: Optional[bool] = False

    # 🚀 B2.6-1: Database Injection Shield
    @model_validator(mode='after')
    def check_pure_coordinates(self):
        if math.isnan(self.lat) or math.isinf(self.lat):
            self.lat = 16.2375
        if math.isnan(self.lng) or math.isinf(self.lng):
            self.lng = 80.6475
        return self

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

# --- WALLET SCHEMAS ---
class WalletTransactionResponse(BaseModel):
    id: int
    amount: float
    transaction_type: str
    description: str
    created_at: datetime

    class Config:
        from_attributes = True

class WalletDashboardResponse(BaseModel):
    wallet_balance: float
    transactions: List[WalletTransactionResponse]

# --- MANAGER PROFILE SCHEMAS ---
class ManagerProfileBase(BaseModel):
    full_name: str
    email: str
    assigned_city: str
    current_address: str

    gender: Optional[str] = None
    education_qualification: Optional[str] = None
    education_certificate_image: Optional[str] = None

    aadhaar_no: str
    aadhaar_front_image: str
    aadhaar_back_image: str

    bank_account: Optional[str] = None
    ifsc_code: Optional[str] = None
    upi_id: Optional[str] = None
    selfie_image: Optional[str] = None

class ManagerProfileCreate(ManagerProfileBase):
    pass

class ManagerProfileResponse(ManagerProfileBase):
    user_id: int
    verification_status: str
    is_active: bool

    class Config:
        orm_mode = True

# --- ZONAL MANAGER PROFILE SCHEMAS ---
class ZonalManagerProfileBase(BaseModel):
    full_name: str = Field(..., min_length=3)
    email: EmailStr = Field(...)
    
    assigned_zone: str = Field(..., min_length=2)
    
    gender: Optional[str] = None
    education_qualification: Optional[str] = None
    education_certificate_image: Optional[str] = None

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
    status: str  # "APPROVED", "HOLD", "REJECTED", or "REQUIRES_CORRECTION"
    hold_until: Optional[datetime] = None 
    correction_notes: Optional[str] = None 
    documents_verified: bool = False 

class ProfileActivation(BaseModel):
    selfie_image: str
    bank_account: str
    ifsc_code: str
    upi_id: str

# --- ADMIN INVITE SCHEMAS ---
class InviteZonalManagerRequest(BaseModel):
    phone: str = Field(..., min_length=10, max_length=15, description="Manager's mobile number")
    assigned_zone: str = Field(..., min_length=2, description="The macro-region they control")

class InviteCityManagerRequest(BaseModel):
    phone: str = Field(..., min_length=10, max_length=15, description="City Manager's mobile number")
    assigned_city: str = Field(..., min_length=2, description="The specific city they will control")

# --- PARTNER PUBLIC REGISTRATION SCHEMA ---
class PartnerRegisterRequest(BaseModel):
    phone: str = Field(..., min_length=10, max_length=15, description="Partner's mobile number")
    city: str = Field(..., min_length=2, description="The city they want to work in (e.g., Tenali)")

class InviteMerchantRequest(BaseModel):
    phone: str = Field(..., min_length=10, max_length=15, description="Merchant's mobile number")
    business_type: str = Field(..., description="Selected from dropdown or 'Other' input")

# --- ADMIN MASTER DASHBOARD SCHEMAS ---
class AdminTransactionResponse(BaseModel):
    id: int
    booking_id: int
    total_amount: float
    platform_commission: float
    partner_payout: float
    utr_no: str

    class Config:
        from_attributes = True

class AdminDashboardResponse(BaseModel):
    total_revenue: float
    total_merchants: int
    total_partners: int
    active_gigs_count: int
    recent_transactions: List[AdminTransactionResponse]

class CampaignBase(BaseModel):
    sponsor_name: str
    banner_image_url: str
    ad_type: Optional[str] = "IMAGE" 
    target_dashboard: str
    redirect_url: Optional[str] = None
    start_date: datetime
    end_date: datetime
    is_active: bool = True

class CampaignCreate(CampaignBase):
    pass

class CampaignResponse(CampaignBase):
    id: int

    class Config:
        from_attributes = True

class IncidentActionRequest(BaseModel):
    action: str  # "RESOLVED" or "REJECTED"
    notes: Optional[str] = None

class FreezeRequest(BaseModel):
    user_id: int
    reason: str        

class RoleCatalogBase(BaseModel):
    business_category: str
    role_name: str
    tier: int = 1
    is_active: bool = True

class RoleCatalogCreate(RoleCatalogBase):
    pass

class RoleCatalogResponse(RoleCatalogBase):
    id: int

    class Config:
        from_attributes = True

# --- 🚀 [v2.2.8] CHAT AUDIT SCHEMAS ---
class ChatMessageCreate(BaseModel):
    message_text: str = Field(..., min_length=1, max_length=1000)

class ChatMessageResponse(BaseModel):
    id: int
    booking_id: int
    sender_id: int
    message_text: str
    created_at: datetime

    class Config:
        from_attributes = True

class PushTokenUpdate(BaseModel):
    push_token: str = Field(..., description="The Expo Push Token generated by the user's device")

class BroadcastPushRequest(BaseModel):
    target_role: str = Field(..., description="E.g., PARTNER, MERCHANT, MANAGER, or ALL")
    target_zone: Optional[str] = Field(None, description="Optional: Limit broadcast to a specific macro-zone")
    target_city: Optional[str] = Field(None, description="Optional: Limit broadcast to a specific micro-city")
    title: str = Field(..., min_length=1, max_length=100)
    message: str = Field(..., min_length=1, max_length=500)
    data_payload: Optional[dict] = Field(default_factory=dict, description="Hidden JSON data to trigger specific app screens on tap")

class DisputeRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500, description="The reason for the dispute")