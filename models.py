from sqlalchemy import Column, Integer, String, Boolean, Numeric, ForeignKey, DateTime, JSON
from sqlalchemy.sql import func
from datetime import datetime
from database import Base

# 1. Users Table
class User(Base):
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, index=True)
    phone = Column(String(15), unique=True, nullable=False)
    role = Column(String(20), nullable=False) # 'MERCHANT', 'PARTNER', 'ADMIN', 'ZONAL_MANAGER', 'MANAGER'
    
    # 🌍 THE NEW HIERARCHY
    zone = Column(String, index=True, nullable=True) # e.g., "VIJAYAWADA ZONE"
    city = Column(String, index=True, nullable=True) # e.g., "TENALI"
    business_type = Column(String(50), nullable=True)
    
    # 🔒 MTC-1: ACTIVE SESSION TRACKING
    current_session_token = Column(String, nullable=True)
    
    # 🚀 SPRINT 2.3: PUSH NOTIFICATION TOKEN
    push_token = Column(String, nullable=True)
    
    # 🕒 TIMESTAMP TRACKING
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


# 2. Partner Profiles Table
class PartnerProfile(Base):
    __tablename__ = "partner_profiles"

    user_id = Column(Integer, primary_key=True, index=True)

    # Personal & Contact Info
    full_name = Column(String(100), nullable=True)
    email = Column(String(255), nullable=True)
    mobile = Column(String(15), nullable=True)
    city = Column(String(100), nullable=True)

    # Aadhaar Details
    aadhaar_no = Column(String(12), nullable=True)
    aadhaar_front_image = Column(String, nullable=True)
    aadhaar_back_image = Column(String, nullable=True)

    # Student Details
    is_student = Column(Boolean, default=False)
    college_name = Column(String(150), nullable=True)
    college_id_image = Column(String, nullable=True)
    # NEW: Mobility Details
    has_driving_license = Column(Boolean, default=False) 
    # Verification & Status
    is_verified = Column(Boolean, default=False)
    verification_status = Column(String(50), default="PENDING")
    is_training_completed = Column(Boolean, default=False)

    # App Operations
    is_online = Column(Boolean, default=False)
    rating_avg = Column(Numeric(2, 1), default=0.0)
    lat = Column(Numeric(10, 8), nullable=True)
    lng = Column(Numeric(11, 8), nullable=True)

    # NEW: Financial Details (Filled after Manager Verification)
    bank_account_no = Column(String(50), nullable=True)
    ifsc_code = Column(String(20), nullable=True)
    upi_id = Column(String(50), nullable=True)
    selfie_image = Column(String(255), nullable=True)
    skills = Column(JSON, default=[])
    # 🚀 [v1.4-1] Soft Reject / Correction Loop
    correction_notes = Column(String(500), nullable=True)

    # 💰 NEW: The Partner's Prepaid Wallet Balance
    wallet_balance = Column(Numeric(10, 2), default=0.00)

    roaming_status = Column(String(50), default="ACTIVE") # 🚀 v2.2.7 Roaming Lock

    # 🚀 PTC-6: 8-minute training-video timelock after too many cancellations
    hold_until = Column(DateTime, nullable=True)

# 3. Manager Profiles Table
class ManagerProfile(Base):
    __tablename__ = "manager_profiles"
    
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    full_name = Column(String(100), nullable=False)
    email = Column(String(255), nullable=True)
    assigned_city = Column(String(100), nullable=False) # e.g., "TENALI", "VIJAYAWADA"
    
    # --- 🚀 [v1.3-1] NEW HR COLUMNS ---
    gender = Column(String(20), nullable=True)
    education_qualification = Column(String(150), nullable=True)
    education_certificate_image = Column(String, nullable=True)
    # ----------------------------------

    # KYC Details
    aadhaar_no = Column(String(12), nullable=False)
    aadhaar_front_image = Column(String, nullable=False)
    aadhaar_back_image = Column(String, nullable=False)
    current_address = Column(String(255), nullable=True)
    
    # Admin Controls (Super Admin manages these)
    verification_status = Column(String(50), default="PENDING")
    is_active = Column(Boolean, default=True) 
    hold_until = Column(DateTime, nullable=True) # Tracks when the suspension ends
    
    # Financial Details (Filled after Super Admin Verification)
    bank_account = Column(String(50), nullable=True) # <-- THE FIX
    ifsc_code = Column(String(20), nullable=True)
    upi_id = Column(String(50), nullable=True)
    selfie_image = Column(String(255), nullable=True)
    # 🚀 [v1.4-1] Soft Reject / Correction Loop
    correction_notes = Column(String(500), nullable=True)


# 4. Shifts Table
class Shift(Base):
    __tablename__ = "shifts"
    
    id = Column(Integer, primary_key=True, index=True)
    merchant_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    role_category = Column(String(50))
    pay_rate = Column(Numeric(10, 2))
    start_time = Column(DateTime)
    end_time = Column(DateTime)
    status = Column(String(20), default="OPEN")
    created_at = Column(DateTime, default=datetime.utcnow)  # 🚀 v2.2.3 Tracker
    shift_type = Column(String, default="INSTANT", index=True)  # "INSTANT" or "SCHEDULED"
    is_campus_only = Column(Boolean, default=False)
    target_college = Column(String(100), nullable=True)
    zone = Column(String, default="TENALI", index=True)
    is_remote_booking = Column(Boolean, default=False) # 🚀 v2.2.6 Off-Site Override Flag
    
    # KOTHA COLUMNS (Gig acceptance kosam):
    partner_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)  # Gig evaru theeskunnaro valla ID

# 5. Shift Bookings Table
class ShiftBooking(Base):
    __tablename__ = "shift_bookings"
    
    id = Column(Integer, primary_key=True, index=True)
    shift_id = Column(Integer, ForeignKey("shifts.id", ondelete="CASCADE"))
    partner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))

    # 🚀 NEW: Rapido-style OTP code
    start_otp = Column(String(4), nullable=True)

    check_in_time = Column(DateTime)
    check_out_time = Column(DateTime)
    payout_status = Column(String(20), default="PENDING")

    # 🚀 PTC-6: When the partner accepted (60-second grace period + daily cancellation counts)
    created_at = Column(DateTime, default=datetime.utcnow)

    # 🚀 v2.2.8: Twilio Call Recording Audit Array
    call_recordings = Column(JSON, default=list)

# 6. Transactions Table
class Transaction(Base):
    __tablename__ = "transactions"
    
    id = Column(Integer, primary_key=True, index=True)
    booking_id = Column(Integer, ForeignKey("shift_bookings.id"))
    total_amount = Column(Numeric(10, 2))
    platform_commission = Column(Numeric(10, 2))
    partner_payout = Column(Numeric(10, 2))
    utr_no = Column(String(100))

# 7. Merchant Profiles Table
class MerchantProfile(Base):
    __tablename__ = "merchant_profiles"
    
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    owner_name = Column(String(100), nullable=False)
    email = Column(String(255), nullable=True)
    mobile = Column(String(15), nullable=True)
    city = Column(String(100), nullable=False)
    
    # 🔥 TASK 2: Add GPS tracking for the shop
    lat = Column(Numeric(10, 8), nullable=True)
    lng = Column(Numeric(11, 8), nullable=True)
    
    # Business Info
    business_name = Column(String(150), nullable=False)
    business_type = Column(String(50), nullable=False) # e.g., RESTAURANT, CLOTHING, DAIRY
    address = Column(String(255), nullable=False)
    shop_license_image = Column(String, nullable=True)
    aadhaar_no = Column(String(12), nullable=False)
    aadhaar_front_image = Column(String, nullable=False)
    aadhaar_back_image = Column(String, nullable=False)
    verification_status = Column(String(50), default="PENDING")
    is_active = Column(Boolean, default=True)
    bank_account_no = Column(String(50), nullable=True)
    ifsc_code = Column(String(20), nullable=True)
    upi_id = Column(String(50), nullable=True)
    selfie_image = Column(String(255), nullable=True)
    # 🚀 [v1.4-1] Soft Reject / Correction Loop
    correction_notes = Column(String(500), nullable=True)

    # 💰 MTC-10: The Merchant's Postpaid Wallet Balance (For Tracking Debts/Fees)
    wallet_balance = Column(Numeric(10, 2), default=0.00)

    # 🚀 PTC-6: 8-minute training-video timelock after too many cancellations
    hold_until = Column(DateTime, nullable=True)

# 8. Zonal Manager (Macro-Zone Head) Profiles
class ZonalManagerProfile(Base):
    __tablename__ = "zone_manager_profiles"
    
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    full_name = Column(String(100), nullable=False)
    email = Column(String(255), nullable=True)
    
    # 🔥 TASK 1: Changed from assigned_state to assigned_zone
    assigned_zone = Column(String(100), nullable=False)
    
    # --- 🚀 [v1.3-1] NEW HR COLUMNS ---
    gender = Column(String(20), nullable=True)
    education_qualification = Column(String(150), nullable=True)
    education_certificate_image = Column(String, nullable=True)
    # ----------------------------------
    
    # KYC Details (Indian Citizenship Verification)
    aadhaar_no = Column(String(12), nullable=False)
    aadhaar_front_image = Column(String, nullable=False)
    aadhaar_back_image = Column(String, nullable=False)
    current_address = Column(String(255), nullable=True)
    
    # Admin Controls (CEO manages these)
    verification_status = Column(String(50), default="PENDING")
    is_active = Column(Boolean, default=True) 
    hold_until = Column(DateTime, nullable=True) # Tracks when the suspension ends
    
    # Payroll Details
    bank_account_no = Column(String(50), nullable=True)
    ifsc_code = Column(String(20), nullable=True)
    upi_id = Column(String(50), nullable=True)
    selfie_image = Column(String(255), nullable=True)
    is_verified = Column(Boolean, default=False)
    # 🚀 [v1.4-1] Soft Reject / Correction Loop
    correction_notes = Column(String(500), nullable=True)

# 9. Partner Wallet Transactions Table
class WalletTransaction(Base):
    __tablename__ = "wallet_transactions"
    
    id = Column(Integer, primary_key=True, index=True)
    partner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    amount = Column(Numeric(10, 2), nullable=False) # Positive = Recharge, Negative = Fee Deduction
    transaction_type = Column(String(50)) # 'RECHARGE', 'COMMISSION_FEE', 'CANCELLATION_PENALTY'
    description = Column(String(255))
    created_at = Column(DateTime, server_default=func.now())

# 10. Manager Action Audit Log Table
class ManagerActionLog(Base):
    __tablename__ = "manager_action_logs"
    id = Column(Integer, primary_key=True, index=True)
    manager_id = Column(Integer, index=True) 
    action_type = Column(String) # "APPROVED", "REJECTED", "HOLD"
    target_user_id = Column(Integer)
    target_role = Column(String) # "PARTNER", "MERCHANT", "MANAGER"
    created_at = Column(DateTime, default=datetime.utcnow)

# Add this to models.py
class Campaign(Base):
    __tablename__ = "campaigns"

    id = Column(Integer, primary_key=True, index=True)
    sponsor_name = Column(String, index=True)
    banner_image_url = Column(String)
    ad_type = Column(String, default="IMAGE")  # 🚀 MPTC-1: Media Type (IMAGE, GIF, VIDEO)
    target_dashboard = Column(String, index=True) # ZONAL, MANAGER, MERCHANT, PARTNER, or ALL
    redirect_url = Column(String, nullable=True)
    start_date = Column(DateTime)
    end_date = Column(DateTime)
    is_active = Column(Boolean, default=True)


class Incident(Base):
    __tablename__ = "incidents"

    id = Column(Integer, primary_key=True, index=True)
    merchant_id = Column(Integer, index=True)
    partner_id = Column(Integer, index=True)
    manager_id = Column(Integer, index=True, nullable=True)
    category = Column(String, index=True)
    text_description = Column(String, nullable=True)
    audio_url = Column(String, nullable=True)
    video_url = Column(String, nullable=True)
    status = Column(String, default="PENDING_MANAGER")
    created_at = Column(DateTime, default=datetime.utcnow)

class RoleCatalog(Base):
    __tablename__ = "role_catalog"

    id = Column(Integer, primary_key=True, index=True)
    business_category = Column(String, index=True, nullable=False)  # e.g., "RESTAURANT", "RETAIL SHOP"
    role_name = Column(String, unique=True, index=True, nullable=False)  # e.g., "Dishwasher", "Chef"
    tier = Column(Integer, default=1, nullable=False)  # 1 = General Labor, 2 = Skill-Verified
    is_active = Column(Boolean, default=True)

# 🚀 v2.2.7 Zone Transfer (HR Migration Ticket) Table
class ZoneTransferRequest(Base):
    __tablename__ = "zone_transfers"
    id = Column(Integer, primary_key=True, index=True)
    partner_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    from_zone = Column(String)
    to_zone = Column(String)
    status = Column(String, default="PENDING") # PENDING, APPROVED, REJECTED
    created_at = Column(DateTime, default=datetime.utcnow)

# 🚀 v2.2.8 In-App Chat Ledger
class BookingChatMessage(Base):
    __tablename__ = "booking_chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    booking_id = Column(Integer, ForeignKey("shift_bookings.id", ondelete="CASCADE"), index=True)
    sender_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    message_text = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)